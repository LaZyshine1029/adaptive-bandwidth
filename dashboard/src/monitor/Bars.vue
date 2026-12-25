<script setup>
// 各攤位長條：每格 2 Mbps，滿格 = 每組上限（100M）。藍 = 不能等的用量、橘 = 可以等的用量、
// 黃色暗格 = 需要但沒拿到（被限速）、灰暗格 = 沒用到。攤位固定順序。SVG 用屬性上色，可以匯出。
import { computed } from "vue";
import { state, typeOf, groupState } from "../composables/useSim.js";
import { ICONS } from "../icons.js";
import { C, FONT, STATUS } from "./colors.js";
import { mon, curTick } from "./store.js";
import { useTween, cellsOf } from "./tween.js";

const W = 1160, H = 696, TOP = 40, N = 50;
const X = { name: 16, icon: 72, cells: 176, val: 1056, st: 1072 };
const CW = 15; // 每格寬（含 3px 間距）

const groupCap = computed(() => state.meta?.group_cap || 100);
const unit = computed(() => groupCap.value / N);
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
const gs = computed(() => groups.value.map(G => (curTick.value ? groupState(curTick.value, G.ids) : empty)));
const shown = useTween(computed(() => gs.value.flatMap(s => [s.uin, s.uel, s.need])));

const rowH = computed(() => (H - TOP) / (groups.value.length || 12));
const rows = computed(() => groups.value.map((G, i) => {
  const [ui, ue, nd] = [0, 1, 2].map(k => shown.value[i * 3 + k] || 0);
  const a = Math.min(N, cellsOf(ui, unit.value));
  const b = Math.min(N, Math.max(a + (ue > 0.3 ? 1 : 0), Math.round((ui + ue) / unit.value)));
  const c = Math.min(N, Math.max(b, Math.round(nd / unit.value)));
  const cells = Array.from({ length: N }, (_, j) => (j < a ? C.in : j < b ? C.el : j < c ? "short" : C.grid));
  return { y: TOP + rowH.value * (i + 0.5), cells };
}));

const fmt = v => (v >= 10 ? Math.round(v) : v.toFixed(1));
const devColor = f => (f & 1 ? C.bad : C.muted);
const select = g => { mon.selected = mon.selected === g ? "" : g; };
</script>

<template>
  <svg class="bars" :viewBox="`0 0 ${W} ${H}`" xmlns="http://www.w3.org/2000/svg" :font-family="FONT"
    role="img" aria-label="各攤位用量：藍色為不能等，橘色為可以等，黃色暗格為需要但沒拿到">
    <rect :width="W" :height="H" :fill="C.bg" />
    <g font-size="16" :fill="C.muted">
      <text :x="X.name" y="20">攤位</text>
      <text :x="X.icon" y="20">設備</text>
      <text :x="X.cells" y="20">用量（每格 {{ unit }} Mbps，滿格 {{ groupCap }}）</text>
      <rect x="700" y="8" width="14" height="14" rx="2" :fill="C.warn" fill-opacity="0.12" :stroke="C.warn" stroke-opacity="0.4" />
      <text x="720" y="20">需要但沒拿到</text>
      <text :x="X.val" y="20" text-anchor="end">拿到/需要</text>
      <text :x="X.st" y="20">狀態</text>
    </g>

    <g v-for="(G, i) in groups" :key="G.g" class="row" role="button" tabindex="0"
      :aria-label="`${G.g}：${STATUS[gs[i].cls].label}，拿到 ${fmt(gs[i].used)}，需要 ${fmt(gs[i].need)} Mbps`"
      @click="select(G.g)" @keydown.enter="select(G.g)">
      <rect x="4" :y="rows[i].y - rowH / 2 + 3" :width="W - 8" :height="rowH - 6" rx="8"
        :fill="mon.selected === G.g ? C.panel : C.bg" :stroke="mon.selected === G.g ? C.frame : 'none'" />
      <text :x="X.name" :y="rows[i].y + 7" :fill="C.ink" font-size="20" font-weight="700">{{ G.g }}</text>
      <g v-for="(d, j) in G.ids" :key="d" :transform="`translate(${X.icon + j * 28} ${rows[i].y - 12})`"
        fill="none" :stroke="devColor(curTick ? curTick.dev[d][5] : 0)" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"
        v-html="ICONS[typeOf(state.meta.devices[d].type).icon] || ICONS.pc" />
      <template v-for="(c, j) in rows[i].cells" :key="j">
        <rect v-if="c === 'short'" :x="X.cells + j * CW + 0.5" :y="rows[i].y - 11.5" :width="CW - 4" height="23" rx="2"
          :fill="C.warn" fill-opacity="0.12" :stroke="C.warn" stroke-opacity="0.4" />
        <rect v-else :x="X.cells + j * CW" :y="rows[i].y - 12" :width="CW - 3" height="24" rx="2" :fill="c" />
      </template>
      <text :x="X.val" :y="rows[i].y + 8" text-anchor="end" :fill="C.ink" font-size="22" font-weight="700"
        style="font-variant-numeric:tabular-nums">{{ fmt(gs[i].used) }}<tspan :fill="C.muted" font-size="16"
        font-weight="400">/{{ fmt(gs[i].need) }}</tspan></text>
      <text :x="X.st" :y="rows[i].y + 7" :fill="STATUS[gs[i].cls].color" font-size="16"
        :font-weight="gs[i].cls === 'ok' ? 400 : 700">{{ STATUS[gs[i].cls].label }}</text>
    </g>
  </svg>
</template>

<style scoped>
.bars{width:100%;height:100%;display:block}
.row{cursor:pointer;outline:none}
.row:focus-visible rect:first-child{stroke:#E6EAF0}
</style>
