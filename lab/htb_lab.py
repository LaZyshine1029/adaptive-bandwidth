"""Mininet 實驗：用真的 Linux tc HTB 和真實流量（iperf3），驗證模擬的結論。

拓撲：
    srv（外網）── s1（交換器）── 每台設備一台主機（G1-1、G1-2、……）
    在 srv 往交換器的出口網卡（srv-eth0）上設 HTB，總頻寬 500M。

流量（srv 送往各設備）：
    不可延遲的設備（串流、攝影機、機器人……）→ UDP 固定速率（= 該類型的高峰）
    可延遲的設備（大量下載、韌體更新……）  → TCP 全速

比較（每種跑一次）：
    fifo      不管理，全部擠在同一個 500M
    htb       B：每組固定保證 500/組數，大家同優先（現成 HTB 的典型用法）
    evolve    D：我們算的 rate + 經驗庫學到的優先權
    admission E：D 再加上真的不夠時整組保住一部分組別

需要 root，且要用系統的 Python（Homebrew 的 python3 沒有 mininet 模組）：
    sudo /usr/bin/python3 lab/htb_lab.py                     # 預設情境 3
    sudo /usr/bin/python3 lab/htb_lab.py --scenario 4_overload
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from abw import tcplan                                          # noqa: E402
from abw.evolve import Memory                                   # noqa: E402
from abw.traffic import GROUP_CAP, SCENARIOS, TYPES, Device     # noqa: E402

ELASTIC = {ty for ty, cfg in TYPES.items() if "job_p" in cfg}   # TCP 下載類
OK_RATIO = 0.9    # 不可延遲流量收到 < 90% 就算卡頓（和模擬相同）


def build_devices(groups):
    devs = []
    for g, types in enumerate(groups):
        for k, ty in enumerate(types):
            devs.append(Device(f"G{g + 1}", f"G{g + 1}-{k + 1}", ty))
    return devs


def make_net(devs, ips):
    """srv ── s1 ── 每台設備一台主機；回傳 (net, srv, hosts)。需要 root。"""
    from mininet.net import Mininet
    from mininet.node import OVSBridge
    net = Mininet(switch=OVSBridge, controller=None, autoSetMacs=True)
    s1 = net.addSwitch("s1")
    srv = net.addHost("srv", ip="10.0.0.254/24")
    net.addLink(srv, s1)
    hosts = []
    for i in range(len(devs)):
        h = net.addHost(f"h{i + 1}", ip=f"{ips[i]}/24")
        net.addLink(h, s1)
        hosts.append(h)
    net.start()
    # 關掉 TSO/GSO，HTB 才能以實際封包大小準確限速
    srv.cmd("ethtool -K srv-eth0 tso off gso off gro off >/dev/null 2>&1")
    for h in hosts:
        h.cmd("iperf3 -s -D")
    return net, srv, hosts


def chown_to_user(*paths):
    """用 sudo 跑時，把產生的檔案還給原本的使用者"""
    uid, gid = int(os.environ.get("SUDO_UID", -1)), int(os.environ.get("SUDO_GID", -1))
    if uid >= 0:
        for p in paths:
            os.chown(p, uid, gid)


def run_traffic(srv, devs, ips, duration):
    """srv 同時送流量給所有設備，回傳每台的結果"""
    procs = []
    for d, ip in zip(devs, ips):
        cmd = ["iperf3", "-c", ip, "-t", str(duration), "-O", "2", "-J"]
        if d.type not in ELASTIC:
            cmd += ["-u", "-b", f"{TYPES[d.type]['peak']}M", "-l", "1400"]
        procs.append(srv.popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE))
    out = []
    for d, p in zip(devs, procs):
        raw, err = p.communicate(timeout=duration + 30)
        try:
            end = json.loads(raw)["end"]
        except (ValueError, KeyError):
            print(f"  ! {d.name} iperf3 失敗：{err.decode()[:200]}")
            out.append(dict(got=0.0, offered=0.0, loss=100.0))
            continue
        if d.type in ELASTIC:
            got = end["sum_received"]["bits_per_second"] / 1e6
            out.append(dict(got=got, offered=None, loss=0.0))
        else:
            s = end["sum"]
            loss = s.get("lost_percent", 0.0)
            rx = end.get("sum_received", {}).get("bits_per_second", 0.0) / 1e6
            got = rx if rx > 0 else s["bits_per_second"] / 1e6 * (1 - loss / 100)
            out.append(dict(got=got, offered=TYPES[d.type]["peak"], loss=loss))
    return out


def summarize(devs, res):
    groups = list(dict.fromkeys(d.group for d in devs))
    bad = {d.group for d, r in zip(devs, res) if r["offered"] and r["got"] < OK_RATIO * r["offered"]}
    off = sum(r["offered"] for r in res if r["offered"])
    got_in = sum(r["got"] for r in res if r["offered"])
    return dict(bad=len(bad), groups=len(groups),
                stream_ok=100.0 * got_in / off if off else 100.0,
                dl=sum(r["got"] for r in res if r["offered"] is None),
                total=sum(r["got"] for r in res))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="3_all_100", choices=list(SCENARIOS))
    ap.add_argument("--policies", default="fifo,htb,evolve,admission")
    ap.add_argument("--duration", type=int, default=15)
    args = ap.parse_args()
    if os.geteuid() != 0:
        sys.exit("需要 root：sudo /usr/bin/python3 lab/htb_lab.py")

    from mininet.log import setLogLevel

    devs = build_devices(SCENARIOS[args.scenario]["groups"])
    ips = [f"10.0.0.{i + 1}" for i in range(len(devs))]
    mem_path = ROOT / "data" / "memory.json"
    if not mem_path.exists():
        sys.exit("找不到 data/memory.json，請先執行 python3 run_scenarios.py")
    mem = Memory.load(mem_path)
    sensitive = [mem.is_sensitive(d.type) for d in devs]
    # 量測到的需求：控制器收斂後看到的值。UDP = 送出速率；TCP 下載想要多少就吃多少 = 交換器埠上限
    need = [GROUP_CAP if d.type in ELASTIC else TYPES[d.type]["peak"] for d in devs]

    print(f"情境 {args.scenario}：{SCENARIOS[args.scenario]['desc']}")
    print(f"設備 {len(devs)} 台，每種做法跑 {args.duration} 秒\n")

    setLogLevel("warning")
    net, srv, hosts = make_net(devs, ips)
    rows, summary = [], []
    try:
        time.sleep(1)
        for policy in args.policies.split(","):
            p = tcplan.plan(devs, need, policy, sensitive)
            for k, c in enumerate(tcplan.commands("srv-eth0", devs, ips, p)):
                msg = srv.cmd(c + " 2>&1").strip()
                if msg and k > 0:
                    print(f"  ! {c}\n    {msg}")
            print(f"--- {policy} ---")
            res = run_traffic(srv, devs, ips, args.duration)
            for d, spec, r in zip(devs, p["devices"] or [None] * len(devs), res):
                rate = f"{spec['rate']:5.1f}" if spec else "    -"
                pr = spec["prio"] if spec else "-"
                want = f"{r['offered']:.0f}M UDP" if r["offered"] else "TCP 全速"
                flag = "  卡頓" if r["offered"] and r["got"] < OK_RATIO * r["offered"] else ""
                print(f"  {d.name:6s} {TYPES[d.type]['label']:<14s} 要 {want:>9s}  保證 {rate} prio {pr}"
                      f"  收到 {r['got']:6.1f}M{flag}")
                rows.append(dict(scenario=args.scenario, policy=policy, device=d.name, group=d.group,
                                 type=d.type, rate=spec["rate"] if spec else "", prio=pr,
                                 offered=r["offered"] or "", got=round(r["got"], 2),
                                 loss=round(r["loss"], 2)))
            s = summarize(devs, res)
            summary.append((policy, s))
            print()
            time.sleep(2)
    finally:
        for h in hosts:
            h.cmd("pkill -f 'iperf3 -s'")
        net.stop()

    print(f"{'做法':<10}{'卡頓組':>8}{'串流滿足':>10}{'下載Mbps':>10}{'全場Mbps':>10}")
    for policy, s in summary:
        print(f"{policy:<10}{s['bad']:>5}/{s['groups']:<3}{s['stream_ok']:>9.1f}%{s['dl']:>10.0f}{s['total']:>10.0f}")

    out = ROOT / "results" / f"mininet_{args.scenario}.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    chown_to_user(out.parent, out)
    print(f"\n逐台結果：{out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
