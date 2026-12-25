<script setup>
// 全場頻寬條：500 Mbps 切成 100 格（每格 5M），藍 = 不能等、橘 = 可以等、暗格 = 閒置。
// 壅塞時下方寫出需求合計超出多少。SVG 用屬性上色，可以匯出。
import { computed } from "vue";
import { state } from "../composables/useSim.js";
import { C, FONT } from "./colors.js";
import { mon, curTick } from "./store.js";
import { useTween, cellsOf } from "./tween.js";

const W = 1160, H = 112, X0 = 16, N = 100;
const cap = computed(() => state.meta?.venue_cap || 500);
const unit = computed(() => cap.value / N);
const cw = (W - 2 * X0) / N;

const t = curTick;
const raw = computed(() => {
  const x = t.value;
  if (!x) return [0, 0, 0];
  return [x.used_in, x.used - x.used_in, x.dev.reduce((s, d) => s + d[0], 0)];
});
const shown = useTween(raw);
const cells = computed(() => {
  const [ui, ue] = shown.value.length ? shown.value : [0, 0];
  const a = Math.min(N, cellsOf(ui, unit.value));
  const b = Math.min(N, Math.max(a + (ue > 0.3 ? 1 : 0), Math.round((ui + ue) / unit.value)));
  return Array.from({ length: N }, (_, i) => (i < a ? C.in : i < b ? C.el : C.grid));
});
const r = v => Math.round(v);
const need = computed(() => raw.value[2]);
const over = computed(() => need.value - cap.value);
</script>

<template>
  <svg class="cap" :viewBox="`0 0 ${W} ${H}`" xmlns="http://www.w3.org/2000/svg" :font-family="FONT"
    role="img" :aria-label="`全場 ${cap} Mbps：不能等 ${r(raw[0])}、可以等 ${r(raw[1])}`">
    <rect :width="W" :height="H" :fill="C.bg" />
    <text :x="X0" y="26" :fill="C.ink" font-size="20" font-weight="700">已用 <tspan
      style="font-variant-numeric:tabular-nums">{{ r(raw[0] + raw[1]) }}</tspan><tspan :fill="C.muted" font-weight="400"> / {{ cap }} Mbps</tspan></text>
    <g font-size="18" style="font-variant-numeric:tabular-nums">
      <rect x="520" y="12" width="16" height="16" rx="2" :fill="C.in" />
      <text x="544" y="26" :fill="C.ink">不能等 <tspan font-weight="700">{{ r(raw[0]) }}</tspan></text>
      <rect x="720" y="12" width="16" height="16" rx="2" :fill="C.el" />
      <text x="744" y="26" :fill="C.ink">可以等 <tspan font-weight="700">{{ r(raw[1]) }}</tspan></text>
      <rect x="920" y="12" width="16" height="16" rx="2" :fill="C.grid" />
      <text x="944" y="26" :fill="C.ink">閒置 <tspan font-weight="700">{{ r(Math.max(0, cap - raw[0] - raw[1])) }}</tspan></text>
    </g>
    <rect v-for="(c, i) in cells" :key="i" :x="X0 + i * cw" y="44" :width="cw - 3" height="32" rx="2" :fill="c" />
    <text :x="X0" y="102" font-size="16" :fill="mon.congested ? C.warn : C.muted"
      :font-weight="mon.congested ? 700 : 400" style="font-variant-numeric:tabular-nums">需求合計 {{ r(need) }} Mbps<tspan
      v-if="mon.congested">，超出 {{ r(over) }}：不夠分，開始取捨</tspan></text>
    <text :x="W - X0" y="102" text-anchor="end" font-size="16" :fill="C.muted">每格 {{ unit }} Mbps</text>
  </svg>
</template>

<style scoped>
.cap{width:100%;height:auto;display:block}
</style>
