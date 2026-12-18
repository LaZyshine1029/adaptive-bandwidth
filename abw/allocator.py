"""分配演算法（單位：設備；同組的設備共用一個交換器埠）：
  waterfill     - max-min 公平：小需求先滿足，剩下的平分給大需求者
  group_clip    - 每組總和不超過交換器埠上限：不可延遲的先，可延遲的拿剩下的
  admit         - 真的不夠時：依登記順序「整組」完整服務，裝不下的組再分剩下的
  priority_fill - 全場：不可延遲（高優先）的設備先分，可延遲的拿剩下的（但有保底）
  work_conserve - 即時借用（模擬 HTB）：先借給同組，再借給全場
"""

FLOOR = 2.0         # 每台設備保底，不會被完全餓死
LIGHT_GROUP = 20.0  # admission 時，總需求在這以下的「輕量組」先保：花很少頻寬就能保住一整組


def waterfill(req, cap):
    n = len(req)
    alloc = [0.0] * n
    left = max(cap, 0.0)
    for k, i in enumerate(sorted(range(n), key=lambda i: req[i])):
        give = min(req[i], left / (n - k))
        alloc[i] = give
        left -= give
    return alloc


def _ids_by_group(group_of):
    out = {}
    for i, g in enumerate(group_of):
        out.setdefault(g, []).append(i)
    return out


def group_clip(inel, el, group_of, cap):
    """每組 inel + el 的總和不超過 cap。不可延遲的先拿，可延遲的拿剩下的。"""
    inel, el = list(inel), list(el)
    for ids in _ids_by_group(group_of).values():
        for x, i in zip(waterfill([inel[i] for i in ids], cap), ids):
            inel[i] = x
        room = cap - sum(inel[i] for i in ids)
        for x, i in zip(waterfill([el[i] for i in ids], room), ids):
            el[i] = x
    return inel, el


def admit(need, cap, rank, want=None):
    """容量真的不夠時：依登記順序（rank）把人「完整」服務，裝不下的再分剩下的。
    rank 相同的設備（同一組）一起判斷，要嘛整組保住，要嘛整組降級。
    寧可少數組降級，也不要全部一起卡。輕量組（總需求 <= LIGHT_GROUP）不論順序都先保。

    用 need（不含緩衝）判斷裝不裝得下；裝得下的組再從剩餘頻寬補到 want（含緩衝），
    讓保住的組能吸收突發，最後剩下的才給降級的組。"""
    n = len(need)
    want = want if want is not None else need
    alloc = [0.0] * n
    left = cap
    admitted, deferred = [], []
    groups = {}
    for i in range(n):
        groups.setdefault(rank[i], []).append(i)
    order = sorted(groups, key=lambda r: (sum(need[i] for i in groups[r]) > LIGHT_GROUP, r))
    for r in order:
        ids = groups[r]
        total = sum(need[i] for i in ids)
        if total <= left:
            for i in ids:
                alloc[i] = need[i]
            left -= total
            admitted += ids
        else:
            deferred += ids
    if admitted and left > 1e-9:
        extra = [max(0.0, want[i] - need[i]) for i in admitted]
        for x, i in zip(waterfill(extra, left), admitted):
            alloc[i] += x
            left -= x
    if deferred:
        for x, i in zip(waterfill([need[i] for i in deferred], left), deferred):
            alloc[i] = x
    return alloc


def work_conserve(alloc, demand, prio, group_of):
    """即時借用（模擬 HTB 的 work-conserving）：分到但沒用完的頻寬，
    先借給同組還不夠的設備，再借給全場；不可延遲（高優先）的先借。"""
    n = len(alloc)
    served = [min(demand[i], alloc[i]) for i in range(n)]

    def lend(pool, ids):
        for sub in ([i for i in ids if prio[i]], [i for i in ids if not prio[i]]):
            want = [demand[i] - served[i] for i in sub]
            if pool <= 1e-9 or sum(want) <= 1e-9:
                continue
            for x, i in zip(waterfill(want, pool), sub):
                served[i] += x
                pool -= x
        return pool

    pool_all = 0.0
    for ids in _ids_by_group(group_of).values():
        pool_all += lend(sum(alloc[i] - served[i] for i in ids), ids)
    lend(pool_all, list(range(n)))
    return served


def priority_fill(req, prio, cap, mode="fair", rank=None, floor=FLOOR, need=None, spread=True):
    n = len(req)
    rank = rank if rank is not None else list(range(n))
    need = need if need is not None else req
    hi = [i for i in range(n) if prio[i]]
    lo = [i for i in range(n) if not prio[i]]
    alloc = [0.0] * n

    reserve = min(sum(min(floor, req[i]) for i in lo), cap)   # 低優先的保底
    if hi:
        if mode == "admission":   # 用不含預留緩衝的需求判斷能否完整服務，避免浪費
            part = admit([need[i] for i in hi], cap - reserve, [rank[i] for i in hi],
                         want=[req[i] for i in hi])
        else:
            part = waterfill([req[i] for i in hi], cap - reserve)
        for x, i in zip(part, hi):
            alloc[i] = x
    if lo:
        part = waterfill([req[i] for i in lo], cap - sum(alloc))
        for x, i in zip(part, lo):
            alloc[i] = x
    left = cap - sum(alloc)
    if spread and left > 1e-9 and n:
        for i in range(n):   # 剩下的平均當緩衝，吸收突發
            alloc[i] += left / n
    return alloc
