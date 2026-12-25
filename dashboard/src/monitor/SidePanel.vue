<script setup>
// 右側欄：上 = 最近 2 分鐘用量（btop 風格的直條，每秒一根，藍下橘上；標出開始壅塞的時間點）；
// 下 = 最近 4 筆決策，點攤位時換成攤位詳情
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
  const cw = dx * 0.7, cols = [], base = ys(0);
  for (let t = start; t <= end; t++) {
    const r = h[t];
    if (!r) continue;
    const yi = ys(r[2]), ya = ys(r[3]), x = xs(t) - cw / 2;
    cols.push({ t, x, yi, hi: base - yi, ya, he: yi - ya });
  }
  const onsets = mon.onsets.filter(t => t >= start && t <= end).map(t => ({ t, x: xs(t) }));
  return { onsets, cols, cw };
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
    <section class="box trend">
      <h2 class="bt"><span class="bn">3</span>最近 2 分鐘</h2>
      <p class="br"><i class="sw in"></i>不能等 <i class="sw el"></i>可以等</p>
      <svg :viewBox="`0 0 ${TW} ${TH}`" class="chart" :font-family="FONT" role="img"
        aria-label="最近兩分鐘全場用量，藍色為不能等，橘色為可以等，虛線為 500 Mbps 上限">
        <line v-for="v in [0, cap / 2, cap]" :key="v" :x1="PL" :x2="TW - PR" :y1="ys(v)" :y2="ys(v)"
          :stroke="v === cap ? C.muted : C.grid" :stroke-dasharray="v === cap ? '6 6' : null" />
        <text v-for="v in [0, cap / 2, cap]" :key="'t' + v" :x="PL - 8" :y="ys(v) + 5" text-anchor="end" :fill="C.muted" font-size="16"
          style="font-variant-numeric:tabular-nums">{{ v }}</text>
        <g v-for="c in trend.cols" :key="c.t">
          <rect :x="c.x" :y="c.yi" :width="trend.cw" :height="Math.max(0, c.hi)" :fill="C.in" />
          <rect :x="c.x" :y="c.ya" :width="trend.cw" :height="Math.max(0, c.he)" :fill="C.el" />
        </g>
        <text :x="TW - PR" :y="ys(cap) - 8" text-anchor="end" :fill="C.muted" font-size="16">上限 {{ cap }} Mbps</text>
        <g v-for="o in trend.onsets" :key="o.t">
          <line :x1="o.x" :x2="o.x" :y1="26" :y2="PT + PH" :stroke="C.warn" stroke-width="2" stroke-dasharray="4 4" />
          <text :x="Math.max(PL + 4, Math.min(o.x + 6, TW - 150))" :y="20" :fill="C.warn" font-size="16" font-weight="700">開始壅塞 {{ mmss(o.t) }}</text>
        </g>
        <text :x="PL" :y="TH - 6" :fill="C.muted" font-size="16">−2 分</text>
        <text :x="TW - PR" :y="TH - 6" text-anchor="end" :fill="C.muted" font-size="16">現在</text>
      </svg>
    </section>

    <section class="box lower">
      <h2 class="bt"><span class="bn">4</span>{{ mon.selected ? `攤位 ${mon.selected}` : "系統決策" }}</h2>
      <p v-if="!mon.selected" class="br">最新的在最上面</p>
      <BoothDetail v-if="mon.selected" :g="mon.selected" @back="mon.selected = ''" />
      <template v-else>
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
.side{display:grid;grid-template-rows:auto minmax(0,1fr);gap:24px;min-height:0}
.sw{display:inline-block;width:14px;height:14px;border-radius:2px}
.sw.in{background:var(--in)}.sw.el{background:var(--el);margin-left:8px}
.chart{width:100%;height:auto;display:block}
.lower{display:flex;flex-direction:column}
.feed{overflow:hidden;min-height:0}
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
