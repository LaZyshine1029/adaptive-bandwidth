<script setup>
// 右側欄：上 = 最近 2 分鐘堆疊面積圖（標出開始壅塞的時間點）；下 = 最近 4 筆決策，點攤位時換成攤位詳情
import { computed } from "vue";
import { state, hist, events } from "../composables/useSim.js";
import { C, FONT, KIND, mmss } from "./colors.js";
import { mon } from "./store.js";
import BoothDetail from "./BoothDetail.vue";

const cap = computed(() => state.meta?.venue_cap || 500);

// 圖的座標（viewBox），左邊留給刻度文字
const TW = 600, TH = 276, PL = 48, PR = 8, PT = 40, PB = 32, SPAN = 120;
const PW = TW - PL - PR, PH = TH - PT - PB;
const yMax = computed(() => cap.value * 1.1);
const ys = v => PT + PH - (Math.min(v, yMax.value) / yMax.value) * PH;

const trend = computed(() => {
  const h = hist.value[1] || [];
  const end = Math.max(0, state.t), start = Math.max(0, end - SPAN + 1);
  const dx = PW / (SPAN - 1), xs = t => PL + PW - (end - t) * dx; // 最新一秒貼齊右側
  const pin = [], pall = [];
  for (let t = start; t <= end; t++) {
    const r = h[t];
    if (!r) continue;
    pin.push([xs(t), ys(r[2])]);
    pall.push([xs(t), ys(r[3])]);
  }
  const onsets = mon.onsets.filter(t => t >= start && t <= end).map(t => ({ t, x: xs(t) }));
  if (pin.length < 2) return { onsets, ok: false };
  const f = ([x, y]) => `${x.toFixed(1)} ${y.toFixed(1)}`;
  const base = ys(0), x0 = pin[0][0], x1 = pin[pin.length - 1][0];
  return {
    ok: true, onsets,
    inArea: `M${pin.map(f).join("L")}L${x1} ${base}L${x0} ${base}Z`,
    elArea: `M${pall.map(f).join("L")}L${[...pin].reverse().map(f).join("L")}Z`,
  };
});

// 每筆寫成「發生什麼 → 系統做了什麼」：文字裡有「→」或「：」就從那裡切開，沒有就用決策種類補上動作
const feed = computed(() => events.value.filter(e => e.side === 1).slice(-4).reverse().map(e => {
  const kd = KIND[e.kind] || KIND.learn;
  let what = e.text, act = kd.act;
  const cut = e.text.includes("→") ? "→" : e.text.includes("：") ? "：" : "";
  if (cut) {
    const i = e.text.indexOf(cut);
    what = e.text.slice(0, i).trim();
    act = e.text.slice(i + 1).trim() || act;
  }
  return { t: e.t, kd, what, act };
}));
</script>

<template>
  <aside class="side">
    <section class="card trend">
      <header>
        <h2>最近 2 分鐘的用量</h2>
        <p class="legend"><i class="sw in"></i>不能等 <i class="sw el"></i>可以等</p>
      </header>
      <svg :viewBox="`0 0 ${TW} ${TH}`" class="chart" :font-family="FONT" role="img"
        aria-label="最近兩分鐘全場用量，藍色為不能等，橘色為可以等，虛線為 500 Mbps 上限">
        <line v-for="v in [0, cap / 2, cap]" :key="v" :x1="PL" :x2="TW - PR" :y1="ys(v)" :y2="ys(v)"
          :stroke="v === cap ? C.muted : C.grid" :stroke-dasharray="v === cap ? '6 6' : null" />
        <text v-for="v in [0, cap / 2, cap]" :key="'t' + v" :x="PL - 8" :y="ys(v) + 5" text-anchor="end" :fill="C.muted" font-size="16"
          style="font-variant-numeric:tabular-nums">{{ v }}</text>
        <template v-if="trend.ok">
          <path :d="trend.inArea" :fill="C.in" fill-opacity="0.85" />
          <path :d="trend.elArea" :fill="C.el" fill-opacity="0.85" />
        </template>
        <text :x="TW - PR" :y="ys(cap) - 8" text-anchor="end" :fill="C.muted" font-size="16">上限 {{ cap }} Mbps</text>
        <g v-for="o in trend.onsets" :key="o.t">
          <line :x1="o.x" :x2="o.x" :y1="26" :y2="PT + PH" :stroke="C.warn" stroke-width="2" stroke-dasharray="4 4" />
          <text :x="Math.max(PL + 4, Math.min(o.x + 6, TW - 150))" :y="20" :fill="C.warn" font-size="16" font-weight="700">開始壅塞 {{ mmss(o.t) }}</text>
        </g>
        <text :x="PL" :y="TH - 6" :fill="C.muted" font-size="16">−2 分</text>
        <text :x="TW - PR" :y="TH - 6" text-anchor="end" :fill="C.muted" font-size="16">現在</text>
      </svg>
    </section>

    <section class="card lower">
      <BoothDetail v-if="mon.selected" :g="mon.selected" @back="mon.selected = ''" />
      <template v-else>
        <header><h2>系統決策</h2><p class="muted small">最新的在最上面</p></header>
        <ol class="feed">
          <li v-for="(e, i) in feed" :key="i">
            <p class="meta"><span class="num">{{ mmss(e.t) }}</span><span class="kd" :style="{ color: e.kd.color }">{{ e.kd.label }}</span></p>
            <p class="what">{{ e.what }}</p>
            <p class="act">→ {{ e.act }}</p>
          </li>
          <li v-if="!feed.length" class="muted">還沒有決策紀錄</li>
        </ol>
      </template>
    </section>
  </aside>
</template>

<style scoped>
.side{display:grid;grid-template-rows:auto minmax(0,1fr);gap:16px;min-height:0}
.card{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:16px 24px;min-height:0}
header{display:flex;justify-content:space-between;align-items:baseline;gap:16px;margin-bottom:8px}
h2{margin:0;font-size:18px;font-weight:700}
.legend{margin:0;font-size:16px;color:var(--muted);display:flex;align-items:center;gap:8px}
.sw{display:inline-block;width:16px;height:16px;border-radius:4px}
.sw.in{background:var(--in)}.sw.el{background:var(--el);margin-left:8px}
.chart{width:100%;height:auto;display:block}
.lower{display:flex;flex-direction:column;overflow:hidden}
.small{font-size:16px;margin:0}
.muted{color:var(--muted)}
.feed{list-style:none;margin:0;padding:0;display:grid;gap:8px;align-content:start}
.feed li{padding:8px 0 8px;border-top:1px solid var(--line)}
.feed li:first-child{border-top:0}
.feed p{margin:0}
.meta{display:flex;gap:16px;color:var(--muted);font-size:16px}
.kd{font-weight:700}
.what{font-size:16px;color:var(--muted);line-height:1.4}
.act{font-size:16px;font-weight:700;line-height:1.4}
</style>
