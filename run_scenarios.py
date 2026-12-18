"""1) 用隨機假資料訓練經驗庫  2) 在各情境比較四種策略  3) 輸出結果與經驗庫"""
import csv
import random
from pathlib import Path

import gen_fake_data
from abw.controller import simulate
from abw.evolve import Memory
from abw.traffic import SCENARIOS, load_csv, random_day

ROOT = Path(__file__).parent
TRAIN_DAYS = 15

POLICIES = [
    ("A 靜態硬切", dict(policy="static")),
    ("B HTB借用", dict(policy="htb")),
    ("C 自適應", dict(policy="adaptive")),
    ("D 演化-平分", dict(policy="evolve", mode="fair")),
    ("E 演化-保住部分", dict(policy="evolve", mode="admission")),
]


def train():
    mem = Memory()
    rng = random.Random(42)
    for day in range(TRAIN_DAYS):
        sc = random_day(rng, 600, seed=5000 + day)
        res = simulate(sc, "evolve", memory=mem)
        mem.update(res["learn"], label=f"train-{day + 1}")
    return mem


def main():
    if not (ROOT / "data" / "scenarios").exists():
        gen_fake_data.main()

    mem = train()
    print(f"經驗庫訓練 {mem.days} 天")
    print("  學到的敏感度:", {k: round(v, 2) for k, v in sorted(mem.sens.items())})
    print("  學到的高峰  :", {k: round(v, 1) for k, v in sorted(mem.peak.items())})

    frozen = mem.frozen_copy()      # 評估時不再學習，比較公平
    rows = []
    for name, cfg in SCENARIOS.items():
        sc = load_csv(ROOT / "data" / "scenarios" / f"{name}.csv")
        print(f"\n=== {name}：{cfg['desc']} ===")
        print(f"{'策略':<14}{'卡頓秒':>7}{'嚴重卡頓組':>7}{'串流滿足':>9}{'下載完成':>10}"
              f"{'下載中位秒':>10}{'展覽館Mbps':>11}{'其他場域':>9}{'利用率':>8}")
        for label, kw in POLICIES:
            r = simulate(sc, memory=frozen, **kw)
            med = f"{r['job_median_s']:.0f}" if r["job_median_s"] is not None else "-"
            print(f"{label:<12}{r['stutter_s']:>8}{r['severe_groups']:>6}/8"
                  f"{r['stream_ok']:>9.1f}%{r['jobs_done']:>6}/{r['jobs_total']:<4}"
                  f"{med:>9}{r['expo_mbps']:>11.0f}{r['others_ok']:>9.1f}%{r['util']:>7.0f}%")
            if kw["policy"] == "evolve" and kw["mode"] == "fair":
                mem.update(r["learn"], label=name)    # 缺口紀錄寫進經驗庫
            rows.append(dict(scenario=name, policy=label,
                             **{k: v for k, v in r.items() if k != "learn"}))

    print("\n給管理者的建議：")
    for line in mem.advice():
        print("  -", line)

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    with open(out / "results.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    mem.save(ROOT / "data" / "memory.json")
    print(f"\n結果: results/results.csv   經驗庫: data/memory.json")


if __name__ == "__main__":
    main()
