"""控制迴圈：每秒 量測 -> 估計需求 -> 分配 -> (下一秒) 執行

頻寬依設備分配，同組的設備共用一個交換器埠（GROUP_CAP）。
控制器看得到的只有：每台設備實際用量、是否還想要更多、不可延遲流量有沒有卡頓（QoE 回饋）。
真實需求在被限速時是看不到的。

policy:
  static   - 硬切：每組固定 500/組數，組內設備平分，不能借
  htb      - 同樣的固定保證值，但沒用完的可以即時借給別人（= 現成的 Linux tc HTB）
  dyncap   - 純動態上限：每台設備一個硬上限，一直頂到上限就調高，用得少就調降；不能借
  adaptive - htb + 依觀察動態調整每台設備的保證值
  evolve   - adaptive + 經驗庫（學到的優先權與高峰）
mode（只對 evolve 有意義）：
  fair      - 不可延遲流量不夠分時，大家平分
  admission - 不夠分時，依登記順序整組完整服務，其餘組降級
"""
from collections import deque
from statistics import median

from .allocator import FLOOR, group_clip, priority_fill, work_conserve
from .traffic import GROUP_CAP, VENUE_CAP

SEVERE = 0.05   # 卡頓超過 5% 時間的組別算「嚴重卡頓」


def _static_alloc(group_of):
    groups = list(dict.fromkeys(group_of))
    share = VENUE_CAP / len(groups)
    return [share / group_of.count(g) for g in group_of]


def simulate(sc, policy="adaptive", memory=None, mode="fair", beta=0.5, head=0.2, trace=None):
    """trace：給一個 list，會逐秒附加 dict(demand, alloc, served)，用來畫圖"""
    devices, T, n = sc.devices, sc.T, len(sc.devices)
    group_of = [dv.group for dv in devices]
    groups = list(dict.fromkeys(group_of))
    rank = [groups.index(g) for g in group_of]   # 登記順序
    types = [dv.type for dv in devices]
    use_mem = policy == "evolve" and memory is not None
    prio = [memory.is_sensitive(ty) for ty in types] if use_mem else [True] * n
    adaptive = policy in ("adaptive", "evolve", "dyncap")
    hard_cap = policy in ("static", "dyncap")   # 上限就是上限，不能借

    alloc = _static_alloc(group_of)
    est = list(alloc)
    seen = list(alloc)   # 量到的需求：完整服務時就是真實需求，被限速時只稍微往上修
    queues = [deque() for _ in range(n)]
    jobs_total, done_times = 0, []
    stutter = {g: 0 for g in groups}   # 組內任一設備卡頓，就算這組這一秒卡頓
    inel_need, inel_got, el_got = 0.0, 0.0, 0.0
    total_used = 0.0
    starved, complain, peak = {}, {}, {}
    shortage_s, max_deficit = 0, 0.0

    for t in range(T):
        # 1) 這一秒各設備的需求（同組總和不超過交換器埠）
        inel, el = [0.0] * n, [0.0] * n
        for i in range(n):
            if sc.jobs[i][t] > 0:
                queues[i].append([t, sc.jobs[i][t] * 8])   # MB -> Mbit
                jobs_total += 1
            inel[i] = sc.inel[i][t]
            el[i] = sum(q[1] for q in queues[i])
        inel, el = group_clip(inel, el, group_of, GROUP_CAP)
        demand = [inel[i] + el[i] for i in range(n)]

        # 2) 實際能用多少（static 不能借，其他都是 work-conserving）
        if hard_cap:
            served = [min(demand[i], alloc[i]) for i in range(n)]
        else:
            served = work_conserve(alloc, demand, prio, group_of)

        if trace is not None:
            trace.append(dict(demand=demand, alloc=list(alloc), served=served))

        # 3) 量測 + 估計
        bad_groups = set()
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
                    done_times.append(t - q[0] + 1)

            used = served[i]
            total_used += used
            inel_need += inel[i]
            inel_got += s_in
            el_got += s_el
            bad_inel = inel[i] > 1.0 and s_in < 0.9 * inel[i]
            if bad_inel:
                bad_groups.add(group_of[i])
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
                est[i] = min(e, GROUP_CAP)
                # 被限速時看不到真實需求：保留之前量到的值，只稍微往上修，不跟著估計值暴衝
                seen[i] = min(GROUP_CAP, max(seen[i], used * 1.1))
            else:
                seen[i] = used   # 完整服務時，用量就是真實需求
                est[i] = used if used >= est[i] else 0.7 * est[i] + 0.3 * used
        for g in bad_groups:
            stutter[g] += 1

        # 4) 決定下一秒的保證值（高優先的設備在組內先拿到交換器埠的頻寬）
        if not adaptive:
            continue
        #    need：判斷能否完整服務用（不含緩衝）；req：實際要給的（估計值 + 緩衝）
        split = lambda v: [a + b for a, b in zip(*group_clip(
            [v[i] if prio[i] else 0.0 for i in range(n)],
            [0.0 if prio[i] else v[i] for i in range(n)], group_of, GROUP_CAP))]
        need = split([max(FLOOR, seen[i]) for i in range(n)])
        req = split([max(FLOOR, est[i], seen[i]) * (1 + head) for i in range(n)])
        alloc = priority_fill(req, prio, VENUE_CAP, mode if use_mem else "fair",
                              rank, need=need, spread=not hard_cap)
        if use_mem:
            need_hi = sum(need[i] for i in range(n) if prio[i])
            if need_hi > VENUE_CAP:
                shortage_s += 1
                max_deficit = max(max_deficit, need_hi - VENUE_CAP)

    return dict(
        groups=len(groups),
        stutter_s=sum(stutter.values()),
        severe_groups=sum(1 for g in groups if stutter[g] > SEVERE * T),
        stream_ok=100.0 * inel_got / inel_need if inel_need > 0 else 100.0,
        jobs_done=len(done_times), jobs_total=jobs_total,
        job_median_s=median(done_times) if done_times else None,
        dl_mbps=el_got / T,
        venue_mbps=total_used / T,
        util=100.0 * total_used / T / VENUE_CAP,
        learn=dict(starved=starved, complain=complain, peak=peak,
                   shortage_s=shortage_s, max_deficit=max_deficit),
    )
