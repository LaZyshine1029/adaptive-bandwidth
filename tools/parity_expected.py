"""產生 Go 版一致性測試的預期結果：internal/sim/testdata/parity.json

用 data/scenarios/*.csv 與 data/memory.json，以 Python 版 simulate 跑每種做法。
Go 測試（internal/sim/parity_test.go）用同樣的輸入跑，結果必須一致。
改了 Python 或 Go 的演算法後，兩邊都要同步，然後重新執行：
    python3 tools/parity_expected.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from abw.controller import simulate          # noqa: E402
from abw.evolve import Memory                # noqa: E402
from abw.traffic import SCENARIOS, load_csv  # noqa: E402

POLICIES = {
    "static": dict(policy="static"), "htb": dict(policy="htb"), "dyncap": dict(policy="dyncap"),
    "adaptive": dict(policy="adaptive"), "evolve": dict(policy="evolve", mode="fair"),
    "evolve_adm": dict(policy="evolve", mode="admission"),
}

mem = Memory.load(ROOT / "data" / "memory.json").frozen_copy()
out = dict(memory=dict(sens=mem.sens, peak=mem.peak), results={})
for name in SCENARIOS:
    sc = load_csv(ROOT / "data" / "scenarios" / f"{name}.csv")
    out["results"][name] = {}
    for key, kw in POLICIES.items():
        r = simulate(sc, memory=mem, **kw)
        out["results"][name][key] = dict(
            stutter_s=r["stutter_s"], severe_groups=r["severe_groups"], stream_ok=r["stream_ok"],
            jobs_done=r["jobs_done"], jobs_total=r["jobs_total"],
            job_median_s=r["job_median_s"] if r["job_median_s"] is not None else -1,
            dl_mbps=r["dl_mbps"], venue_mbps=r["venue_mbps"])
path = ROOT / "internal" / "sim" / "testdata" / "parity.json"
path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"寫出 {path.relative_to(ROOT)}")
