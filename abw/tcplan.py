"""把分配結果轉成 Linux tc HTB 指令（不需要 root 就能產生、測試；實際套用要 root）。

HTB 結構（掛在往設備方向的出口網卡上，依目的 IP 分類）：
    1:1      展覽館 500M（rate = ceil = 500M）
     ├─ 組別 class（rate = 組內設備 rate 總和，ceil = 100M 交換器埠）
     │    └─ 設備 class（rate = 保證值，ceil = 100M，prio 0 = 高優先、1 = 低優先）
     └─ 1:ffff 預設 class（ARP 等沒分類到的封包）

HTB 本身就會把沒用完的頻寬借給別人（work-conserving）；
借的時候 prio 小的先借。我們的程式只負責決定 rate 與 prio。

policy：
  fifo      - 不管理：所有流量擠同一個 500M class（對照組）
  htb       - B：每組固定保證 500/組數，組內設備平分，大家同優先
  evolve    - D：priority_fill 算 rate，經驗庫學到的敏感度決定 prio
  admission - E：D 再加上真的不夠時整組保住一部分組別
"""
from .allocator import FLOOR, group_clip, priority_fill
from .traffic import GROUP_CAP, VENUE_CAP

DEFAULT_CLASS = 0xFFFF


def plan(devices, need, policy, sensitive=None):
    """devices：[Device]；need：每台設備（量測到的）需求 Mbps；sensitive：每台是否不可延遲。
    回傳 dict(groups={group: rate}, devices=[dict(rate, ceil, prio)])"""
    n = len(devices)
    group_of = [d.group for d in devices]
    groups = list(dict.fromkeys(group_of))
    if policy == "fifo":
        return dict(groups={}, devices=[])
    if policy == "htb":
        share = VENUE_CAP / len(groups)
        rate = [share / group_of.count(g) for g in group_of]
        prio = [0] * n
    elif policy in ("evolve", "admission"):
        sens = sensitive if sensitive is not None else [True] * n
        need = [max(FLOOR, x) for x in need]
        a, b = group_clip([need[i] if sens[i] else 0.0 for i in range(n)],
                          [0.0 if sens[i] else need[i] for i in range(n)], group_of, GROUP_CAP)
        need = [x + y for x, y in zip(a, b)]
        mode = "admission" if policy == "admission" else "fair"
        rank = [groups.index(g) for g in group_of]
        rate = priority_fill(need, sens, VENUE_CAP, mode, rank, need=need)
        # 保證值最多給到需求：priority_fill 平均分出去的緩衝不寫進 rate（否則組別 rate 會超過 100M），
        # 留在上層由 HTB 依 prio 借出，效果一樣
        rate = [min(r, x) for r, x in zip(rate, need)]
        prio = [0 if s else 1 for s in sens]
        if mode == "admission":   # 被降級的組改成低優先，不和保住的組搶借用的頻寬
            prio = [1 if rate[i] < need[i] - 1e-6 else prio[i] for i in range(n)]
    else:
        raise ValueError(policy)
    grate = {g: sum(rate[i] for i in range(n) if group_of[i] == g) for g in groups}
    return dict(groups=grate,
                devices=[dict(rate=rate[i], ceil=GROUP_CAP, prio=prio[i]) for i in range(n)])


def _cls(dev, parent, cid, rate, ceil, prio=None):
    s = (f"tc class add dev {dev} parent {parent} classid 1:{cid:x} htb "
         f"rate {max(rate, 0.1):.1f}mbit ceil {ceil:.1f}mbit quantum 15140")
    return s + (f" prio {prio}" if prio is not None else "")


def commands(dev, devices, ips, p):
    """產生套用 plan p 的 tc 指令（第一條是刪除舊設定，失敗可忽略）"""
    cmds = [f"tc qdisc del dev {dev} root",
            f"tc qdisc add dev {dev} root handle 1: htb default {DEFAULT_CLASS:x}",
            f"tc class add dev {dev} parent 1: classid 1:1 htb "
            f"rate {VENUE_CAP:.0f}mbit ceil {VENUE_CAP:.0f}mbit quantum 15140"]
    if not p["devices"]:   # fifo：全部走預設 class
        cmds.append(_cls(dev, "1:1", DEFAULT_CLASS, VENUE_CAP, VENUE_CAP))
        return cmds
    cmds.append(_cls(dev, "1:1", DEFAULT_CLASS, 1, VENUE_CAP))
    gid = {}
    for k, (g, r) in enumerate(p["groups"].items()):
        gid[g] = 0x100 + k
        cmds.append(_cls(dev, "1:1", gid[g], r, GROUP_CAP))
    for i, (d, spec) in enumerate(zip(devices, p["devices"])):
        cid = 0x1000 + i
        cmds.append(_cls(dev, f"1:{gid[d.group]:x}", cid, spec["rate"], spec["ceil"], spec["prio"]))
        cmds.append(f"tc filter add dev {dev} parent 1: protocol ip prio 1 u32 "
                    f"match ip dst {ips[i]}/32 flowid 1:{cid:x}")
    return cmds
