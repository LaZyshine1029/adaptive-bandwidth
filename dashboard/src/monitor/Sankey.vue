<script setup>
// 流向圖：外網 → 不能等 / 可以等 → G1–G12。線寬 = 實際 Mbps（同一個比例尺），數值變化時 400ms 平滑過渡。
// 攤位固定順序、等距排列；很小的流量給 2px 的最小線寬，才看得見。
// 全部用 SVG 屬性上色，「匯出 SVG」拿到的就是畫面本身。
import { computed, onBeforeUnmount, reactive, watch } from "vue";
import { state, typeOf, groupState } from "../composables/useSim.js";
import { ICONS } from "../icons.js";
import { C, FONT, STATUS } from "./colors.js";
import { mon, curTick } from "./store.js";

const W = 1200, H = 860, PAD = 24;
const X = { src: 24, srcW: 24, mid: 520, midW: 24, booth: 880, boothW: 8, label: 904 };
const MIN_W = 2, GAP = 64;

const venueCap = computed(() => state.meta?.venue_cap || 500);
const groupCap = computed(() => state.meta?.group_cap || 100);
const tick = curTick;

const groups = computed(() => {
  const m = state.meta;
  if (!m) return [];
  const order = [], ids = {};
  m.devices.forEach((d, i) => {
    if (!ids[d.group]) { ids[d.group] = []; order.push(d.group); }
    ids[d.group].push(i);
  });
  return order.map(g => ({ g, ids: ids[g] }));
});
const empty = { need: 0, uin: 0, uel: 0, used: 0, cls: "ok" };
const gs = computed(() => groups.value.map(G => (tick.value ? groupState(tick.value, G.ids) : empty)));

// 400ms 補間：畫線用的是 shown（過渡中的值），文字顯示的是這一秒的實際值
const shown = reactive({ uin: [], uel: [] });
let anim = 0;
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
watch(gs, now => {
  const to = { uin: now.map(s => s.uin), uel: now.map(s => s.uel) };
  const from = { uin: to.uin.map((v, i) => shown.uin[i] ?? v), uel: to.uel.map((v, i) => shown.uel[i] ?? v) };
  cancelAnimationFrame(anim);
  if (still) { shown.uin = to.uin; shown.uel = to.uel; return; }
  const t0 = performance.now();
  const step = now => {
    const p = Math.min(1, (now - t0) / 400), e = 1 - (1 - p) ** 3;
    shown.uin = to.uin.map((v, i) => from.uin[i] + (v - from.uin[i]) * e);
    shown.uel = to.uel.map((v, i) => from.uel[i] + (v - from.uel[i]) * e);
    if (p < 1) anim = requestAnimationFrame(step);
  };
  anim = requestAnimationFrame(step);
}, { immediate: true });
onBeforeUnmount(() => cancelAnimationFrame(anim));

const n = computed(() => groups.value.length || 12);
const rowH = computed(() => (H - 2 * PAD) / n.value);
const k = computed(() => (rowH.value * 0.8) / groupCap.value); // 每 Mbps 幾 px：一個攤位滿載（100M）佔一列的 80%
const wOf = v => (v > 0.05 ? Math.max(MIN_W, v * k.value) : 0);

// 曲線帶：(x0, a0..b0) → (x1, a1..b1)
const band = (x0, a0, b0, x1, a1, b1) => {
  const m = (x0 + x1) / 2;
  return `M${x0} ${a0}C${m} ${a0} ${m} ${a1} ${x1} ${a1}L${x1} ${b1}C${m} ${b1} ${m} ${b0} ${x0} ${b0}Z`;
};

const L = computed(() => {
  const N = groups.value.length;
  const wi = [], we = [], rows = [];
  for (let i = 0; i < N; i++) { wi.push(wOf(shown.uin[i] || 0)); we.push(wOf(shown.uel[i] || 0)); }
  const inH = wi.reduce((a, b) => a + b, 0), elH = we.reduce((a, b) => a + b, 0);
  const cy = H / 2;
  const inTop = cy - GAP / 2 - inH, elTop = cy + GAP / 2;
  const capH = venueCap.value * k.value, srcH = Math.max(capH, inH + elH), srcTop = cy - srcH / 2;
  const links = [];
  links.push({ key: "s-in", d: band(X.src + X.srcW, srcTop, srcTop + inH, X.mid, inTop, inTop + inH), c: C.in, on: inH > 0 });
  links.push({ key: "s-el", d: band(X.src + X.srcW, srcTop + inH, srcTop + inH + elH, X.mid, elTop, elTop + elH), c: C.el, on: elH > 0 });
  let ci = inTop, ce = elTop;
  for (let i = 0; i < N; i++) {
    const y = PAD + rowH.value * (i + 0.5), top = y - (wi[i] + we[i]) / 2;
    rows.push({ y, top, wi: wi[i], we: we[i] });
    if (wi[i]) links.push({ key: "i" + i, d: band(X.mid + X.midW, ci, ci + wi[i], X.booth, top, top + wi[i]), c: C.in, on: true });
    if (we[i]) links.push({ key: "e" + i, d: band(X.mid + X.midW, ce, ce + we[i], X.booth, top + wi[i], top + wi[i] + we[i]), c: C.el, on: true });
    ci += wi[i]; ce += we[i];
  }
  // 類別標籤放在流向帶的外側，流量很小時也不會壓到線
  const inLabel = Math.min(inTop, srcTop) - 16, elLabel = Math.max(elTop + elH, srcTop + srcH) + 28;
  return { inH, elH, inTop, elTop, srcTop, srcH, usedH: inH + elH, links, rows, inLabel, elLabel };
});

const totals = computed(() => ({ uin: tick.value?.used_in || 0, used: tick.value?.used || 0 }));
const fmt = v => (v >= 10 ? Math.round(v) : v.toFixed(1));
const devFlags = i => (tick.value ? tick.value.dev[i][5] : 0);
const devColor = f => (f & 1 ? C.bad : C.muted);
const select = g => { mon.selected = mon.selected === g ? "" : g; };
</script>

<template>
  <svg class="sankey" :viewBox="`0 0 ${W} ${H}`" xmlns="http://www.w3.org/2000/svg" :font-family="FONT"
    role="img" aria-label="流向圖：外網的頻寬分成不能等與可以等兩類，再分到各攤位">
    <rect :width="W" :height="H" :fill="C.bg" />

    <!-- 流向 -->
    <g fill-opacity="0.5">
      <path v-for="l in L.links" v-show="l.on" :key="l.key" :d="l.d" :fill="l.c" />
    </g>

    <!-- 外網 -->
    <g>
      <text :x="X.src" y="48" :fill="C.ink" font-size="20" font-weight="700">外網</text>
      <text :x="X.src" y="76" :fill="C.muted" font-size="16">已用 <tspan :fill="C.ink" font-weight="700"
        style="font-variant-numeric:tabular-nums">{{ Math.round(totals.used) }}</tspan> / {{ venueCap }} Mbps</text>
      <rect :x="X.src" :y="L.srcTop" :width="X.srcW" :height="L.srcH" :fill="C.idle" rx="2" />
      <rect :x="X.src" :y="L.srcTop" :width="X.srcW" :height="L.inH" :fill="C.in" />
      <rect :x="X.src" :y="L.srcTop + L.inH" :width="X.srcW" :height="L.elH" :fill="C.el" />
      <text v-if="L.srcH - L.usedH > 22" :x="X.src + X.srcW + 8" :y="L.srcTop + L.usedH + (L.srcH - L.usedH) / 2 + 6"
        :fill="C.muted" font-size="16">閒置 {{ Math.round(Math.max(0, venueCap - totals.used)) }}</text>
    </g>

    <!-- 不能等 / 可以等 -->
    <g>
      <rect v-if="L.inH" :x="X.mid" :y="L.inTop" :width="X.midW" :height="L.inH" :fill="C.in" />
      <rect v-if="L.elH" :x="X.mid" :y="L.elTop" :width="X.midW" :height="L.elH" :fill="C.el" />
      <text :x="X.mid - 12" :y="L.inLabel - 24" text-anchor="end" :fill="C.in" font-size="20" font-weight="700">不能等</text>
      <text :x="X.mid - 12" :y="L.inLabel" text-anchor="end" :fill="C.muted" font-size="16">直播・串流・遠端控制
        <tspan :fill="C.ink" font-weight="700" style="font-variant-numeric:tabular-nums">{{ Math.round(totals.uin) }}</tspan> M</text>
      <text :x="X.mid - 12" :y="L.elLabel" text-anchor="end" :fill="C.el" font-size="20" font-weight="700">可以等</text>
      <text :x="X.mid - 12" :y="L.elLabel + 24" text-anchor="end" :fill="C.muted" font-size="16">下載・更新
        <tspan :fill="C.ink" font-weight="700" style="font-variant-numeric:tabular-nums">{{ Math.round(totals.used - totals.uin) }}</tspan> M</text>
    </g>

    <!-- 攤位 -->
    <g v-for="(G, i) in groups" :key="G.g" class="row" role="button" tabindex="0"
      :aria-label="`${G.g}：${STATUS[gs[i].cls].label}，用了 ${fmt(gs[i].used)} Mbps`"
      @click="select(G.g)" @keydown.enter="select(G.g)">
      <rect :x="X.booth - 12" :y="L.rows[i].y - rowH / 2 + 2" :width="W - X.booth + 8" :height="rowH - 4" rx="8"
        :fill="mon.selected === G.g ? C.panel : 'transparent'" :stroke="mon.selected === G.g ? C.line : 'none'" />
      <rect :x="X.booth" :y="L.rows[i].top" :width="X.boothW" :height="Math.max(L.rows[i].wi, 0)" :fill="C.in" />
      <rect :x="X.booth" :y="L.rows[i].top + L.rows[i].wi" :width="X.boothW" :height="Math.max(L.rows[i].we, 0)" :fill="C.el" />
      <text :x="X.label" :y="L.rows[i].y + 7" :fill="C.ink" font-size="18" font-weight="700">{{ G.g }}</text>
      <g v-for="(d, j) in G.ids" :key="d" :transform="`translate(${X.label + 48 + j * 26} ${L.rows[i].y - 10})`"
        fill="none" :stroke="devColor(devFlags(d))" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <g transform="scale(0.833)" v-html="ICONS[typeOf(state.meta.devices[d].type).icon] || ICONS.pc" />
      </g>
      <text :x="X.label + 196" :y="L.rows[i].y + 7" text-anchor="end" :fill="C.ink" font-size="20" font-weight="700"
        style="font-variant-numeric:tabular-nums">{{ fmt(gs[i].used) }}<tspan :fill="C.muted" font-size="16" font-weight="400"> M</tspan></text>
      <text :x="X.label + 208" :y="L.rows[i].y + 7" :fill="STATUS[gs[i].cls].color" font-size="16"
        :font-weight="gs[i].cls === 'ok' ? 400 : 700">{{ STATUS[gs[i].cls].label }}</text>
    </g>
  </svg>
</template>

<style scoped>
.sankey{width:100%;height:100%;display:block}
.row{cursor:pointer;outline:none}
.row:focus-visible rect:first-child{stroke:#E6EAF0}
</style>
