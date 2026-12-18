"""Mininet 動態實驗：流量隨時間變化，控制器每秒讀真的 tc 統計、即時調整 HTB。

拓撲同 htb_lab.py：srv ── s1 ── 24 台設備（12 組），srv-eth0 出口 HTB 500M。
控制器只看「每個 IP 的流量」：送出多少、丟了多少封包，不知道設備是什麼。

流量時間表（90 秒，大部分時間總需求 > 500M）：
  G1～G4  8K 串流（UDP 80M）輪流開播；攝影機（UDP 12M）一直開
  G5～G12 大量下載（TCP 全速）一波一波來；機器人（UDP 3M）一直開

比較：
  htb      B：固定設定，每組保證 500/12，大家同優先，不調整
  dyn      每秒調整，**不辨識設備**：沒見過的 IP 先當重要，從丟包即時學誰能讓
  dyn_reg  每秒調整，**人工登記**每個 IP 的設備類型，用經驗庫的類型規則當起始值，再用流量修正

需要 root、系統 Python：
    sudo /usr/bin/python3 lab/dynamic_lab.py
    sudo /usr/bin/python3 lab/dynamic_lab.py --policies dyn --duration 60
"""
import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from abw import tcplan                                  # noqa: E402
from abw.evolve import Memory                           # noqa: E402
from abw.online import BAD_DROP, OnlineController       # noqa: E402
from abw.traffic import Device, TYPES                   # noqa: E402
from htb_lab import ELASTIC, chown_to_user, make_net    # noqa: E402

DEV = "srv-eth0"

# (組別, 類型, [(開始秒, 結束秒), ...])
SCHEDULE = [
    ("G1", "pc_hd", [(10, 70)]), ("G1", "cam", [(0, 90)]),
    ("G2", "pc_hd", [(25, 85)]), ("G2", "cam", [(0, 90)]),
    ("G3", "pc_hd", [(40, 90)]), ("G3", "cam", [(0, 90)]),
    ("G4", "pc_hd", [(0, 45), (60, 90)]), ("G4", "cam", [(0, 90)]),
    ("G5", "pc_heavy", [(0, 35)]), ("G5", "robot", [(0, 90)]),
    ("G6", "pc_heavy", [(5, 45)]), ("G6", "robot", [(0, 90)]),
    ("G7", "pc_heavy", [(15, 60)]), ("G7", "robot", [(0, 90)]),
    ("G8", "pc_heavy", [(30, 75)]), ("G8", "robot", [(0, 90)]),
    ("G9", "pc_heavy", [(35, 90)]), ("G9", "robot", [(0, 90)]),
    ("G10", "pc_heavy", [(45, 85)]), ("G10", "robot", [(0, 90)]),
    ("G11", "pc_heavy", [(55, 90)]), ("G11", "robot", [(0, 90)]),
    ("G12", "pc_heavy", [(65, 90)]), ("G12", "robot", [(0, 90)]),
]


def build(scale):
    devs, segs, count = [], [], {}
    for g, ty, windows in SCHEDULE:
        count[g] = count.get(g, 0) + 1
        devs.append(Device(g, f"{g}-{count[g]}", ty))
        segs.append([(int(a * scale), int(b * scale)) for a, b in windows])
    return devs, segs


def active(segs, t):
    return any(a <= t < b for a, b in segs)


def start_flow(srv, ip, ty, secs):
    cmd = ["iperf3", "-c", ip, "-t", str(secs)]
    if ty not in ELASTIC:
        cmd += ["-u", "-b", f"{TYPES[ty]['peak']}M", "-l", "1400"]
    import subprocess
    return srv.popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def run_policy(srv, devs, segs, ips, policy, T, prior):
    n = len(devs)
    ctl = None
    if policy == "htb":
        p = tcplan.plan(devs, [0] * n, "htb")
    else:
        ctl = OnlineController(devs, prior=prior if policy == "dyn_reg" else None)
        p = tcplan.from_rates(devs, ctl.rate, [0 if x else 1 for x in ctl.prio])
    for k, c in enumerate(tcplan.commands(DEV, devs, ips, p)):
        msg = srv.cmd(c + " 2>&1").strip()
        if msg and k > 0:
            print(f"  ! {c}\n    {msg}")

    prev = tcplan.parse_stats(srv.cmd(f"tc -s qdisc show dev {DEV}"))
    procs, log = [], []
    t0 = time.time()
    for t in range(T):
        for i, d in enumerate(devs):
            for a, b in segs[i]:
                if a == t:
                    procs.append(start_flow(srv, ips[i], d.type, b - a))
        time.sleep(max(0.0, t0 + t + 1 - time.time()))

        cur = tcplan.parse_stats(srv.cmd(f"tc -s qdisc show dev {DEV}"))
        used, pkts, drops = [], [], []
        for i in range(n):
            a, b = prev.get(i, cur[i]), cur[i]
            used.append((b["bytes"] - a["bytes"]) * 8 / 1e6)
            pkts.append(b["pkts"] - a["pkts"])
            drops.append(b["drops"] - a["drops"])
        prev = cur

        rate = [s["rate"] for s in p["devices"]]
        prio = [s["prio"] for s in p["devices"]]
        sens = list(ctl.sens) if ctl else [None] * n
        for i, d in enumerate(devs):
            ratio = drops[i] / max(1, pkts[i] + drops[i])
            log.append(dict(policy=policy, t=t, device=d.name, group=d.group, type=d.type, ip=ips[i],
                            active=int(active(segs[i], t)), rate=round(rate[i], 2), prio=prio[i],
                            sens=round(sens[i], 3) if sens[i] is not None else "",
                            used=round(used[i], 2), pkts=pkts[i], drops=drops[i], drop_ratio=round(ratio, 4)))
        if ctl:
            r, pr = ctl.step(used, pkts, drops)
            p = tcplan.from_rates(devs, r, pr)
            srv.cmd(" ; ".join(tcplan.change_commands(DEV, devs, p)) + " 2>&1")
        if t % 10 == 9:
            print(f"  {t + 1:3d} 秒  全場 {sum(used):5.0f}M")
    for pr in procs:
        pr.wait(timeout=10)
    return log


def summarize(devs, segs, log, T):
    by = {(r["t"], r["device"]): r for r in log}
    groups = list(dict.fromkeys(d.group for d in devs))
    bad_gs, sent_in, drop_in, dl, total = 0, 0, 0, 0.0, 0.0
    learned = {}
    for t in range(T):
        bad = set()
        for i, d in enumerate(devs):
            r = by[(t, d.name)]
            total += r["used"]
            if d.type in ELASTIC:
                dl += r["used"]
            # 不可延遲流量：剛開播的第 1 秒不算（iperf3 啟動）
            elif r["active"] and active(segs[i], t - 1):
                sent_in += r["pkts"]
                drop_in += r["drops"]
                if r["drop_ratio"] > BAD_DROP:
                    bad.add(d.group)
            if r["sens"] != "" and d.name not in learned:
                ok = (r["sens"] < 0.5) == (d.type in ELASTIC)
                if ok and (d.type not in ELASTIC or r["active"]):
                    learned[d.name] = t
        bad_gs += len(bad)
    tcp = [d.name for d in devs if d.type in ELASTIC]
    return dict(stutter=bad_gs, groups=len(groups),
                stream_ok=100.0 * sent_in / max(1, sent_in + drop_in),
                dl=dl / T, total=total / T,
                learned=[learned.get(x) for x in tcp])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--policies", default="htb,dyn,dyn_reg")
    ap.add_argument("--duration", type=int, default=90, help="總秒數（時間表等比例縮放）")
    args = ap.parse_args()
    import os
    if os.geteuid() != 0:
        sys.exit("需要 root：sudo /usr/bin/python3 lab/dynamic_lab.py")
    from mininet.log import setLogLevel

    T = args.duration
    devs, segs = build(T / 90)
    ips = [f"10.0.0.{i + 1}" for i in range(len(devs))]
    mem = Memory.load(ROOT / "data" / "memory.json")
    prior = [mem.sens.get(d.type, 1.0) for d in devs]   # 人工登記：IP -> 類型 -> 經驗庫的敏感度

    print(f"動態實驗：{len(devs)} 台設備、{T} 秒、做法 {args.policies}")
    print("人工登記的起始規則（類型 -> 敏感度）：",
          {ty: round(mem.sens.get(ty, 1.0), 2) for ty in dict.fromkeys(d.type for d in devs)})
    setLogLevel("warning")
    net, srv, hosts = make_net(devs, ips)
    logs, summary = [], []
    try:
        time.sleep(1)
        for policy in args.policies.split(","):
            print(f"\n--- {policy} ---")
            log = run_policy(srv, devs, segs, ips, policy, T, prior)
            logs += log
            summary.append((policy, summarize(devs, segs, log, T)))
            time.sleep(3)
    finally:
        for h in hosts:
            h.cmd("pkill -f 'iperf3 -s'")
        net.stop()

    print(f"\n{'做法':<9}{'卡頓組秒':>8}{'串流滿足':>10}{'下載Mbps':>10}{'全場Mbps':>10}   學會「下載可以讓」的秒數（G5～G12）")
    for policy, s in summary:
        lr = " ".join("-" if x is None else str(x) for x in s["learned"]) if policy != "htb" else ""
        print(f"{policy:<9}{s['stutter']:>8}{s['stream_ok']:>9.1f}%{s['dl']:>10.0f}{s['total']:>10.0f}   {lr}")
    print(f"（卡頓組秒：每秒有任一不可延遲設備丟包 > {BAD_DROP:.0%} 的組數加總，最多 {summary[0][1]['groups']} 組 x {T} 秒）")

    out = ROOT / "results" / "mininet_dynamic.csv"
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(logs[0]))
        w.writeheader()
        w.writerows(logs)
    chown_to_user(out.parent, out)
    print(f"\n逐秒紀錄：{out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
