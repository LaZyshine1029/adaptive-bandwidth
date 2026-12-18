"""線上控制器：每秒讀真實量測（tc 統計），決定下一秒每個 IP 的保證值與優先權。

和 controller.simulate 的估計邏輯相同，差別是輸入來自真實網路，而且「敏感度」是依 IP 即時學：
  - 這一秒有封包被丟 = 頂住了，需要更多
  - 被擠壓（有丟封包）時，丟包率 > 10% → 這個 IP 被壓就會出事（像 UDP 串流，不會自己降速）
                          丟包率很低   → 會自己讓路（像 TCP 下載，會降速）
  - 沒有經驗的 IP 預設當作重要（prior = 1.0）；有人工登記時，prior 由登記的類型 + 經驗庫決定

只用標準庫，不需要 root，可以單元測試。
"""
from .allocator import FLOOR, group_clip, priority_fill
from .traffic import GROUP_CAP, VENUE_CAP

BAD_DROP = 0.10      # 被擠壓時丟包率超過這個 = 壓了會出事
LEARN_BAD = 0.5      # 出事的證據學得快
LEARN_OK = 0.2       # 沒事的證據學得慢（寧可誤保，不要誤砍）


class OnlineController:
    def __init__(self, devices, prior=None, mode="fair", beta=0.5, head=0.2):
        self.devices = devices
        self.n = n = len(devices)
        self.group_of = [d.group for d in devices]
        groups = list(dict.fromkeys(self.group_of))
        self.rank = [groups.index(g) for g in self.group_of]
        share = min(GROUP_CAP, VENUE_CAP / len(groups))
        self.rate = [share / self.group_of.count(g) for g in self.group_of]
        self.est = list(self.rate)
        self.seen = list(self.rate)
        self.sens = list(prior) if prior is not None else [1.0] * n
        self.mode, self.beta, self.head = mode, beta, head

    @property
    def prio(self):
        return [s > 0.5 for s in self.sens]

    def step(self, used, sent_pkts, drops):
        """used：這一秒每個 IP 實際送出的 Mbps；sent_pkts / drops：這一秒送出 / 丟掉的封包數。
        回傳 (rate, prio)：下一秒每個 IP 的保證值與 HTB prio（0 = 高優先）"""
        n = self.n
        for i in range(n):
            pressed = drops[i] > 0
            if pressed:
                ratio = drops[i] / max(1, sent_pkts[i] + drops[i])
                bad = ratio > BAD_DROP
                w = LEARN_BAD if bad else LEARN_OK
                self.sens[i] = (1 - w) * self.sens[i] + w * (1.0 if bad else 0.0)
                self.est[i] = min(GROUP_CAP, max(self.rate[i], used[i]) * (1 + self.beta))
                self.seen[i] = min(GROUP_CAP, max(self.seen[i], used[i] * 1.1))
            else:
                self.est[i] = used[i] if used[i] >= self.est[i] else 0.7 * self.est[i] + 0.3 * used[i]
                self.seen[i] = used[i]

        prio = self.prio
        split = lambda v: [a + b for a, b in zip(*group_clip(
            [v[i] if prio[i] else 0.0 for i in range(n)],
            [0.0 if prio[i] else v[i] for i in range(n)], self.group_of, GROUP_CAP))]
        need = split([max(FLOOR, x) for x in self.seen])
        req = split([max(FLOOR, e, s) * (1 + self.head) for e, s in zip(self.est, self.seen)])
        alloc = priority_fill(req, prio, VENUE_CAP, self.mode, self.rank, need=need, spread=False)
        # 保證值最多給到 req；沒分出去的留在上層，由 HTB 依 prio 借出
        self.rate = [max(0.5, min(a, r)) for a, r in zip(alloc, req)]
        return self.rate, [0 if p else 1 for p in prio]
