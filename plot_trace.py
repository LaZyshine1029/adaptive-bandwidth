"""畫出「動態上限」逐秒怎麼變化 -> results/dyncap_trace.html（只用標準庫，瀏覽器打開即可）

比較兩種做法，看同一台設備每秒的 需求 / 上限 / 實際用量：
  dyncap   純動態上限：上限是硬上限，一直頂到就調高、用得少就調降，不能借
  adaptive 動態保證 + HTB 借用：同樣動態調整，但沒用完的頻寬可以即時借（最多到交換器埠 100M）

用法：python3 plot_trace.py [--scenario 2_one_needs_more] [--start 240] [--end 460]
"""
import argparse
import json
from pathlib import Path

from abw.controller import simulate
from abw.traffic import GROUP_CAP, SCENARIOS, TYPES, load_csv

ROOT = Path(__file__).parent
POLICIES = [("dyncap", "純動態上限（不能借）", "上限"),
            ("adaptive", "動態保證 + HTB 借用", "保證值")]


def collect(scenario, devices, start, end):
    sc = load_csv(ROOT / "data" / "scenarios" / f"{scenario}.csv")
    names = [d.name for d in sc.devices]
    panels, summary = [], []
    for pol, title, cap_label in POLICIES:
        trace = []
        r = simulate(sc, pol, trace=trace)
        summary.append(dict(policy=title, stutter=r["stutter_s"], severe=r["severe_groups"],
                            groups=r["groups"], stream_ok=round(r["stream_ok"], 1)))
        for name in devices:
            i = names.index(name)
            ts = list(range(start, end))
            inel = [sc.inel[i][t] for t in ts]
            used = [trace[t]["served"][i] for t in ts]
            panels.append(dict(
                policy=title, cap_label=cap_label, device=name,
                label=TYPES[sc.devices[i].type]["label"],
                t=ts,
                demand=[round(trace[t]["demand"][i], 2) for t in ts],
                cap=[round(min(trace[t]["alloc"][i], GROUP_CAP), 2) for t in ts],   # 緩衝可能讓保證值超過埠上限，顯示時截在 100M
                used=[round(u, 2) for u in used],
                bad=[1 if x > 1.0 and u < 0.9 * x else 0 for x, u in zip(inel, used)],
            ))
    return panels, summary


PAGE = """<!DOCTYPE html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<title>動態上限逐秒變化</title>
<style>
.viz-root{color-scheme:light;--surface-1:#fff;--text-primary:#191919;--text-secondary:#666;
 --grid:#e7e7e7;--series-1:#257de0;--series-2:#f47230;--critical:#dc3c3d;--ring:rgba(11,11,11,.10)}
@media (prefers-color-scheme:dark){.viz-root{color-scheme:dark;--surface-1:#191919;--text-primary:#efefef;
 --text-secondary:#9c9c9c;--grid:#303030;--series-1:#338ced;--series-2:#e76624;--ring:rgba(255,255,255,.10)}}
body{margin:0}
.viz-root{background:var(--surface-1);color:var(--text-primary);font:14px/1.5 system-ui,"Noto Sans TC",sans-serif;
 padding:24px;min-height:100vh;box-sizing:border-box}
h1{font-size:20px;margin:0 0 4px}
p.sub{color:var(--text-secondary);margin:0 0 16px;max-width:900px}
.legend{display:flex;gap:20px;flex-wrap:wrap;margin:0 0 12px;color:var(--text-secondary);font-size:13px}
.legend span{display:inline-flex;align-items:center;gap:6px}
.key{display:inline-block;width:18px;height:0;border-top:2px solid}
.grid{display:grid;grid-template-columns:repeat(2,minmax(380px,1fr));gap:20px 28px}
.panel h2{font-size:14px;margin:0;font-weight:600}
.panel .meta{font-size:12px;color:var(--text-secondary);margin:0 0 4px}
.panel{position:relative}
svg text{fill:var(--text-secondary);font-size:11px}
.tip{position:absolute;pointer-events:none;background:var(--surface-1);border:1px solid var(--ring);
 box-shadow:0 2px 8px rgba(0,0,0,.12);border-radius:6px;padding:6px 8px;font-size:12px;display:none;white-space:nowrap}
.tip b{font-weight:600}
.col-h{font-size:15px;font-weight:600;margin:4px 0 -8px}
details{margin-top:24px}
table{border-collapse:collapse;font-size:13px;margin-top:8px}
td,th{border-bottom:1px solid var(--grid);padding:4px 12px;text-align:right}
td:first-child,th:first-child{text-align:left}
</style></head>
<body><div class="viz-root">
<h1>動態上限：一直頂到就調高，用得少就調降</h1>
<p class="sub">情境 __SC__（第 __START__～__END__ 秒）。左：純動態上限，上限是硬限制；右：同樣動態調整保證值，
但 HTB 會把別人沒用的頻寬即時借出去（最多到交換器埠 100M）。紅色刻度是卡頓的秒數（不可延遲流量拿到不到需求的 90%）。
滑鼠移到圖上可看每秒數值。</p>
<div class="legend">
 <span><i class="key" style="border-color:var(--series-1)"></i>上限 / 保證值（控制器設定）</span>
 <span><i class="key" style="border-color:var(--series-2)"></i>實際用量</span>
 <span><i class="key" style="border-color:var(--text-secondary);border-top-style:dashed"></i>需求（真實需求，控制器看不到）</span>
 <span><i class="key" style="border-color:var(--critical);border-top-width:6px;width:3px"></i>✕ 卡頓</span>
</div>
<div class="grid" id="grid"></div>
<details><summary>表格檢視</summary><div id="tables"></div></details>
</div>
<script>
const PANELS = __PANELS__;
const SUMMARY = __SUMMARY__;
const W = 460, H = 220, M = {l: 36, r: 64, t: 10, b: 34}, YMAX = 100;
const NS = "http://www.w3.org/2000/svg";
const el = (n, a, p) => { const e = document.createElementNS(NS, n); for (const k in a) e.setAttribute(k, a[k]); p && p.appendChild(e); return e; };
const grid = document.getElementById("grid");
const cols = [...new Set(PANELS.map(p => p.policy))];
cols.forEach(c => { const h = document.createElement("div"); h.className = "col-h"; h.textContent = c; grid.appendChild(h); });
const order = [];
const devs = [...new Set(PANELS.map(p => p.device))];
devs.forEach(d => cols.forEach(c => order.push(PANELS.find(p => p.device === d && p.policy === c))));
order.forEach(P => {
  const box = document.createElement("div"); box.className = "panel"; grid.appendChild(box);
  const nb = P.bad.reduce((a, b) => a + b, 0);
  box.innerHTML = `<h2>${P.device}　${P.label}</h2><p class="meta">這段期間卡頓 ${nb} 秒</p>`;
  const svg = el("svg", {viewBox: `0 0 ${W} ${H}`, width: "100%", role: "img",
    "aria-label": `${P.device} ${P.policy}：需求、${P.cap_label}、實際用量`}, box);
  const x = t => M.l + (t - P.t[0]) / (P.t.length - 1) * (W - M.l - M.r);
  const y = v => M.t + (1 - Math.min(v, YMAX) / YMAX) * (H - M.t - M.b);
  [0, 25, 50, 75, 100].forEach(v => {
    el("line", {x1: M.l, x2: W - M.r, y1: y(v), y2: y(v), stroke: "var(--grid)", "stroke-width": 1}, svg);
    el("text", {x: M.l - 6, y: y(v) + 4, "text-anchor": "end"}, svg).textContent = v;
  });
  const step = Math.ceil(P.t.length / 5 / 10) * 10;
  for (let t = Math.ceil(P.t[0] / step) * step; t <= P.t[P.t.length - 1]; t += step)
    el("text", {x: x(t), y: H - M.b + 16, "text-anchor": "middle"}, svg).textContent = t + "s";
  el("text", {x: M.l, y: H - 4}, svg).textContent = "Mbps";
  P.bad.forEach((b, k) => b && el("rect", {x: x(P.t[k]) - 1, y: H - M.b + 2, width: 2, height: 6, fill: "var(--critical)"}, svg));
  const path = arr => arr.map((v, k) => (k ? "L" : "M") + x(P.t[k]).toFixed(1) + " " + y(v).toFixed(1)).join("");
  el("path", {d: path(P.used) + `L${x(P.t[P.t.length - 1])} ${y(0)}L${x(P.t[0])} ${y(0)}Z`, fill: "var(--series-2)", opacity: .1}, svg);
  el("path", {d: path(P.demand), fill: "none", stroke: "var(--text-secondary)", "stroke-width": 1.5, "stroke-dasharray": "6 4"}, svg);
  el("path", {d: path(P.used), fill: "none", stroke: "var(--series-2)", "stroke-width": 2, "stroke-linejoin": "round"}, svg);
  el("path", {d: path(P.cap), fill: "none", stroke: "var(--series-1)", "stroke-width": 2, "stroke-linejoin": "round"}, svg);
  const last = P.t.length - 1;
  const ends = [[P.cap[last], P.cap_label], [P.used[last], "用量"]].sort((a, b) => b[0] - a[0]);
  let prev = -99;
  ends.forEach(([v, name]) => { let yy = Math.max(y(v) + 4, prev + 12); prev = yy;
    el("text", {x: W - M.r + 6, y: yy}, svg).textContent = name; });
  const cross = el("line", {y1: M.t, y2: H - M.b, stroke: "var(--text-secondary)", "stroke-width": 1, visibility: "hidden"}, svg);
  const tip = document.createElement("div"); tip.className = "tip"; box.appendChild(tip);
  const hit = el("rect", {x: M.l, y: M.t, width: W - M.l - M.r, height: H - M.t - M.b, fill: "transparent"}, svg);
  hit.addEventListener("mousemove", e => {
    const r = svg.getBoundingClientRect(), sx = (e.clientX - r.left) / r.width * W;
    const k = Math.max(0, Math.min(last, Math.round((sx - M.l) / (W - M.l - M.r) * last)));
    cross.setAttribute("x1", x(P.t[k])); cross.setAttribute("x2", x(P.t[k])); cross.setAttribute("visibility", "visible");
    tip.style.display = "block";
    tip.innerHTML = `<b>${P.t[k]} 秒</b>${P.bad[k] ? "　✕ 卡頓" : ""}<br>需求 ${P.demand[k].toFixed(1)}M<br>` +
      `${P.cap_label} ${P.cap[k].toFixed(1)}M<br>實際用量 ${P.used[k].toFixed(1)}M`;
    const px = (x(P.t[k]) / W) * r.width;
    tip.style.left = (px > r.width / 2 ? px - tip.offsetWidth - 12 : px + 12) + "px";
    tip.style.top = "48px";
  });
  hit.addEventListener("mouseleave", () => { cross.setAttribute("visibility", "hidden"); tip.style.display = "none"; });
});
let html = "<p>整個情境（600 秒、所有組別）</p><table><tr><th>做法</th><th>卡頓組秒</th><th>嚴重卡頓組</th><th>串流滿足</th></tr>" +
  SUMMARY.map(s => `<tr><td>${s.policy}</td><td>${s.stutter}</td><td>${s.severe}/${s.groups}</td><td>${s.stream_ok}%</td></tr>`).join("") + "</table>";
html += "<p>上圖各面板（這段期間）</p><table><tr><th>設備</th><th>做法</th><th>卡頓秒</th><th>平均需求</th><th>平均上限/保證</th><th>平均用量</th></tr>" +
  order.map(P => { const avg = a => (a.reduce((x, y) => x + y, 0) / a.length).toFixed(1);
    return `<tr><td>${P.device} ${P.label}</td><td>${P.policy}</td><td>${P.bad.reduce((a, b) => a + b, 0)}</td><td>${avg(P.demand)}</td><td>${avg(P.cap)}</td><td>${avg(P.used)}</td></tr>`; }).join("") + "</table>";
document.getElementById("tables").innerHTML = html;
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="2_one_needs_more", choices=list(SCENARIOS))
    ap.add_argument("--devices", default="G1-1,G7-1", help="要畫的設備，逗號分隔")
    ap.add_argument("--start", type=int, default=240)
    ap.add_argument("--end", type=int, default=460)
    args = ap.parse_args()
    panels, summary = collect(args.scenario, args.devices.split(","), args.start, args.end)
    html = (PAGE.replace("__PANELS__", json.dumps(panels, ensure_ascii=False))
                .replace("__SUMMARY__", json.dumps(summary, ensure_ascii=False))
                .replace("__SC__", args.scenario).replace("__START__", str(args.start))
                .replace("__END__", str(args.end)))
    out = ROOT / "results" / "dyncap_trace.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"寫出 {out.relative_to(ROOT)}")
    for s in summary:
        print(f"  {s['policy']}: 卡頓 {s['stutter']} 組秒，嚴重卡頓 {s['severe']}/{s['groups']} 組")


if __name__ == "__main__":
    main()
