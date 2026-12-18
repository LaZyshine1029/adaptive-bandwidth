<script setup>
import { computed } from "vue";
import VChart from "vue-echarts";
import { state, hist, polName } from "../composables/useSim.js";
import { palette } from "../theme.js";

const props = defineProps({ side: Number });

const option = computed(() => {
  const h = hist.value[props.side], c = palette.value, cap = state.meta?.venue_cap || 500;
  const pts = h.map((x, t) => (x ? [t + 1, x] : null)).filter(Boolean);
  const area = (name, color, f) => ({
    name, type: "line", stack: "u", showSymbol: false, lineStyle: { width: 0 }, itemStyle: { color },
    areaStyle: { color, opacity: 0.85 }, data: pts.map(([t, x]) => [t, f(x)]),
  });
  return {
    animation: false, textStyle: { fontFamily: c.font },
    grid: { left: 40, right: 16, top: 36, bottom: 28 },
    legend: { top: 0, left: 0, textStyle: { color: c.ink }, itemWidth: 14 },
    tooltip: { trigger: "axis", valueFormatter: v => `${Math.round(v)}M` },
    xAxis: { type: "value", min: 1, max: state.T, axisLabel: { color: c.muted, formatter: "{value} 秒" }, splitLine: { show: false }, axisLine: { lineStyle: { color: c.line } } },
    yAxis: { type: "value", min: 0, max: cap, axisLabel: { color: c.muted, formatter: "{value}M" }, splitLine: { lineStyle: { color: c.line } } },
    series: [
      area("不能等（直播、攝影機、機器人）", c.in, x => x[2]),
      { ...area("可以等（下載、更新）", c.el, x => x[3] - x[2]),
        markLine: { silent: true, symbol: "none", lineStyle: { color: c.muted, type: "dashed" },
          label: { formatter: `全場上限 ${cap}M`, color: c.muted, position: "insideEndTop" }, data: [{ yAxis: cap }] } },
    ],
  };
});
</script>

<template>
  <section class="panel">
    <h2><i class="dot" :class="side ? 'ours' : 'base'"></i> {{ polName(side) }}：頻寬用在哪裡</h2>
    <p class="sub">全場 {{ state.meta?.venue_cap }}M 每秒的用量，依「能不能等」分類。</p>
    <v-chart class="chart" :option="option" autoresize />
  </section>
</template>

<style scoped>.chart{height:220px}h2 .dot{margin-right:4px}</style>
