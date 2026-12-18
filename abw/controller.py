"""控制迴圈：每秒 量測 -> 估計需求 -> 分配 -> (下一秒) 執行

控制器看得到的只有：每組實際用量、是否還想要更多、不可延遲流量有沒有卡頓（QoE 回饋）。
真實需求在被限速時是看不到的。

policy:
  static   - 硬切：場域拿保證值、場域內平均分（展覽館每組 62.5M），不能借
  htb      - 同樣的固定保證值，但沒用完的可以即時借給別人（= 現成的 Linux tc HTB）
  adaptive - htb + 依觀察動態調整每組保證值 + 階層公平分配
  evolve   - adaptive + 經驗庫（學到的優先權與高峰）
mode（只對 evolve 有意義）：
  fair      - 不可延遲流量不夠分時，大家平分
  admission - 不夠分時，依登記順序完整服務一部分人，其餘降級
"""
from collections import deque
from statistics import median

from .allocator import FLOOR, hierarchical, work_conserve
from .traffic import CAMPUS_CAP, NIC_CAP, SITES

SEVERE = 0.05   # 卡頓超過 5% 時間的組別算「嚴重卡頓」


def _static_alloc(nodes):
    alloc = []
    for nd in nodes:
        k = sum(1 for x in nodes if x.site == nd.site)
        alloc.append(SITES[nd.site].guarantee / k)
    return alloc


def simulate(sc, policy="adaptive", memory=None, mode="fair", beta=0.5, head=0.2):
    nodes, T, n = sc.nodes, sc.T, len(sc.nodes)
    site_of = [nd.site for nd in nodes]
    types = [nd.type for nd in nodes]
    cap = [NIC_CAP if s == "expo" else SITES[s].ceil for s in site_of]
    is_expo = [s == "expo" for s in site_of]
    use_mem = policy == "evolve" and memory is not None
    prio = [memory.is_sensitive(ty) for ty in types] if use_mem else [True] * n
    adaptive = policy in ("adaptive", "evolve")

    alloc = _static_alloc(nodes)
    est = list(alloc)
    queues = [deque() for _ in range(n)]
    jobs_total, done_times = 0, []
    stutter = [0] * n
    inel_need, inel_got, el_got = [0.0] * n, [0.0] * n, [0.0] * n
    total_used = 0.0
    starved, complain, peak = {}, {}, {}
    shortage_s, max_deficit = 0, 0.0

    for t in range(T):
        # 1) 這一秒各組的需求
        inel, el = [0.0] * n, [0.0] * n
        for i in range(n):
            if sc.jobs[i][t] > 0:
                queues[i].append([t, sc.jobs[i][t] * 8])   # MB -> Mbit
                jobs_total += is_expo[i]
            inel[i] = min(sc.inel[i][t], cap[i])
            el[i] = min(cap[i] - inel[i], sum(q[1] for q in queues[i]))
        demand = [inel[i] + el[i] for i in range(n)]

        # 2) 實際能用多少（static 不能借，其他都是 work-conserving）
        if policy == "static":
            served = [min(demand[i], alloc[i]) for i in range(n)]
        else:
            served = work_conserve(alloc, demand, prio, site_of)

        # 3) 量測 + 估計
        for i in range(n):
            s_in = min(inel[i], served[i])
            s_el = served[i] - s_in
            x = s_el
            while x > 1e-9 and queues[i]:
                q = queues[i][0]
                take = min(x, q[1])
                q[1] -= take
                x -= take
                if q[1] <= 1e-9:
                    queues[i].popleft()
                    if is_expo[i]:
                        done_times.append(t - q[0] + 1)

            used = served[i]
            total_used += used
            inel_need[i] += inel[i]
            inel_got[i] += s_in
            el_got[i] += s_el
            bad_inel = inel[i] > 1.0 and s_in < 0.9 * inel[i]
            stutter[i] += bad_inel
            ty, d = types[i], demand[i]
            if d > 1.0 and used < 0.8 * d:
                starved[ty] = starved.get(ty, 0) + 1
                complain[ty] = complain.get(ty, 0) + bad_inel

            want_more = d > used * 1.02
            if not want_more:
                peak[ty] = max(peak.get(ty, 0.0), used)
            if not adaptive:
                continue
            if want_more:
                e = max(alloc[i], used) * (1 + beta)
                if use_mem and ty in memory.peak:
                    e = max(e, memory.peak[ty])
                est[i] = min(e, cap[i])
            else:
                est[i] = used if used >= est[i] else 0.7 * est[i] + 0.3 * used

        # 4) 決定下一秒的保證值
        if not adaptive:
            continue
        need = [min(cap[i], max(FLOOR, est[i])) for i in range(n)]
        req = [min(cap[i], need[i] * (1 + head)) for i in range(n)]
        alloc, salloc = hierarchical(req, prio, site_of, SITES, CAMPUS_CAP,
                                     mode if use_mem else "fair", need=need)
        if use_mem:
            need_hi = sum(need[i] for i in range(n) if is_expo[i] and prio[i])
            if need_hi > salloc["expo"]:
                shortage_s += 1
                max_deficit = max(max_deficit, need_hi - salloc["expo"])

    expo = [i for i in range(n) if is_expo[i]]
    bg = [i for i in range(n) if not is_expo[i]]
    pct = lambda got, need: 100.0 * got / need if need > 0 else 100.0
    return dict(
        stutter_s=sum(stutter[i] for i in expo),
        severe_groups=sum(1 for i in expo if stutter[i] > SEVERE * T),
        stream_ok=pct(sum(inel_got[i] for i in expo), sum(inel_need[i] for i in expo)),
        jobs_done=len(done_times), jobs_total=jobs_total,
        job_median_s=median(done_times) if done_times else None,
        dl_mbps=sum(el_got[i] for i in expo) / T,
        expo_mbps=sum(inel_got[i] + el_got[i] for i in expo) / T,
        others_ok=pct(sum(inel_got[i] for i in bg), sum(inel_need[i] for i in bg)),
        util=100.0 * total_used / T / CAMPUS_CAP,
        learn=dict(starved=starved, complain=complain, peak=peak,
                   shortage_s=shortage_s, max_deficit=max_deficit),
    )
