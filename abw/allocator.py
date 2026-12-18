"""分配演算法：
  waterfill     - max-min 公平：小需求先滿足，剩下的平分給大需求者
  priority_fill - 場域內：不可延遲（高優先）先分，可延遲的拿剩下的（但有保底）
  hierarchical  - 兩層（類似 Linux tc HTB）：
                  第 1 層 校園 -> 場域：每個場域先拿到保證值，閒置的頻寬借給需要的人
                  第 2 層 場域 -> 組別：priority_fill
"""

FLOOR = 2.0   # 每組保底，不會被完全餓死


def waterfill(req, cap):
    n = len(req)
    alloc = [0.0] * n
    left = max(cap, 0.0)
    for k, i in enumerate(sorted(range(n), key=lambda i: req[i])):
        give = min(req[i], left / (n - k))
        alloc[i] = give
        left -= give
    return alloc


def admit(req, cap, rank):
    """容量真的不夠時：依登記順序（rank）把人「完整」服務，裝不下的再分剩下的。
    寧可少數人降級，也不要全部一起卡。"""
    alloc = [0.0] * len(req)
    left = cap
    deferred = []
    for i in sorted(range(len(req)), key=lambda i: rank[i]):
        if req[i] <= left:
            alloc[i] = req[i]
            left -= req[i]
        else:
            deferred.append(i)
    if deferred:
        part = waterfill([req[i] for i in deferred], left)
        for x, i in zip(part, deferred):
            alloc[i] = x
    return alloc


def work_conserve(alloc, demand, prio, site_of):
    """即時借用（模擬 HTB 的 work-conserving）：分到但沒用完的頻寬，
    先借給同場域還不夠的人，再借給全校；不可延遲（高優先）的先借。"""
    n = len(alloc)
    served = [min(demand[i], alloc[i]) for i in range(n)]

    def lend(pool, ids):
        for group in ([i for i in ids if prio[i]], [i for i in ids if not prio[i]]):
            want = [demand[i] - served[i] for i in group]
            if pool <= 1e-9 or sum(want) <= 1e-9:
                continue
            for x, i in zip(waterfill(want, pool), group):
                served[i] += x
                pool -= x
        return pool

    pool_all = 0.0
    for s in dict.fromkeys(site_of):
        ids = [i for i in range(n) if site_of[i] == s]
        pool_all += lend(sum(alloc[i] - served[i] for i in ids), ids)
    lend(pool_all, list(range(n)))
    return served


def priority_fill(req, prio, cap, mode="fair", rank=None, floor=FLOOR, need=None):
    n = len(req)
    rank = rank if rank is not None else list(range(n))
    need = need if need is not None else req
    hi = [i for i in range(n) if prio[i]]
    lo = [i for i in range(n) if not prio[i]]
    alloc = [0.0] * n

    reserve = min(sum(min(floor, req[i]) for i in lo), cap)   # 低優先的保底
    if hi:
        hreq = [req[i] for i in hi]
        if mode == "admission":   # 用不含預留緩衝的需求判斷能否完整服務，避免浪費
            part = admit([need[i] for i in hi], cap - reserve, [rank[i] for i in hi])
        else:
            part = waterfill(hreq, cap - reserve)
        for x, i in zip(part, hi):
            alloc[i] = x
    if lo:
        part = waterfill([req[i] for i in lo], cap - sum(alloc))
        for x, i in zip(part, lo):
            alloc[i] = x
    left = cap - sum(alloc)
    if left > 1e-9 and n:
        for i in range(n):   # 剩下的平均當緩衝，吸收突發
            alloc[i] += left / n
    return alloc


def hierarchical(req, prio, site_of, sites, capacity, mode="fair", rank=None, need=None):
    n = len(req)
    rank = rank if rank is not None else list(range(n))
    need = need if need is not None else req
    names = list(sites)
    idx = {s: [i for i in range(n) if site_of[i] == s] for s in names}

    sreq = {s: min(sum(req[i] for i in idx[s]), sites[s].ceil) for s in names}
    first = {s: min(sreq[s], sites[s].guarantee) for s in names}
    extra = waterfill([sreq[s] - first[s] for s in names], capacity - sum(first.values()))
    salloc = {s: first[s] + e for s, e in zip(names, extra)}

    left = capacity - sum(salloc.values())
    gsum = sum(sites[s].guarantee for s in names)
    for s in names:
        salloc[s] += left * sites[s].guarantee / gsum

    alloc = [0.0] * n
    for s in names:
        ids = idx[s]
        if not ids:
            continue
        part = priority_fill([req[i] for i in ids], [prio[i] for i in ids], salloc[s],
                             mode, [rank[i] for i in ids], need=[need[i] for i in ids])
        for x, i in zip(part, ids):
            alloc[i] = x
    return alloc, salloc
