"""產生測試情境的假資料到 data/scenarios/*.csv"""
from pathlib import Path

from abw.traffic import SCENARIOS, generate, save_csv

ROOT = Path(__file__).parent
T = 600


def main():
    for k, (name, cfg) in enumerate(SCENARIOS.items()):
        sc = generate(cfg["expo"], cfg["load"], T, seed=1000 + k, desc=cfg["desc"])
        path = ROOT / "data" / "scenarios" / f"{name}.csv"
        save_csv(sc, path)
        print(f"wrote {path.relative_to(ROOT)}  ({cfg['desc']})")


if __name__ == "__main__":
    main()
