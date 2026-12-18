"""自我演化：經驗庫。

每次運作完，從觀察資料學到：
  sens  - 各類型「被壓縮時會不會卡頓」的機率（QoE 回饋）→ 決定壅塞時的優先權
  peak  - 各類型的典型高峰 → 被卡住時直接給到位，不用慢慢爬
  shortages - 容量缺口紀錄 → 給管理者的擴充 / 錯峰建議
"""
import json
from pathlib import Path


class Memory:
    def __init__(self):
        self.sens = {}
        self.peak = {}
        self.shortages = []
        self.days = 0

    def is_sensitive(self, ty):
        return self.sens.get(ty, 1.0) > 0.5   # 沒見過的類型，先當作重要（保守）

    def update(self, stats, label="", rate=0.3):
        for ty, s in stats["starved"].items():
            r = stats["complain"].get(ty, 0) / s
            self.sens[ty] = r if ty not in self.sens else (1 - rate) * self.sens[ty] + rate * r
        for ty, pk in stats["peak"].items():
            self.peak[ty] = pk if ty not in self.peak else (1 - rate) * self.peak[ty] + rate * pk
        if stats["shortage_s"] > 0:
            self.shortages.append(dict(label=label, seconds=stats["shortage_s"],
                                       max_deficit=round(stats["max_deficit"], 1)))
        self.days += 1

    def advice(self):
        if not self.shortages:
            return ["目前沒有偵測到容量缺口。"]
        worst = max(self.shortages, key=lambda x: x["max_deficit"])
        return [f"共 {len(self.shortages)} 次運作出現「不可延遲流量 > 可用頻寬」。",
                f"最嚴重：{worst['label']}，持續 {worst['seconds']} 秒，最大缺口約 {worst['max_deficit']} Mbps。",
                "建議：提高該場域保證頻寬、與其他場域錯開尖峰，或請組別事先登記優先順序/改用較低畫質。"]

    def to_dict(self):
        return dict(days=self.days, sens=self.sens, peak=self.peak, shortages=self.shortages)

    def save(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path):
        m = cls()
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        m.days, m.sens, m.peak, m.shortages = d["days"], d["sens"], d["peak"], d["shortages"]
        return m

    def frozen_copy(self):
        m = Memory()
        m.sens, m.peak, m.days = dict(self.sens), dict(self.peak), self.days
        return m
