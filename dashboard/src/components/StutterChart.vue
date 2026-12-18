<script setup>
import { computed } from "vue";
import VChart from "vue-echarts";
import { state, hist, polName } from "../composables/useSim.js";
import { palette } from "../theme.js";

const option = computed(() => {
  const h = hist.value, T = state.T, c = palette.value;
  const series = [0, 1].map(side => ({
    name: polName(side), type: "line", step: "end", showSymbol: false,
    lineStyle: { width: side ? 2.5 : 2, color: side ? c.ours : c.base }, itemStyle: { color: side ? c.ours : c.base },
    data: h[side].map((x, t) => (x ? [t + 1, x[1]] : null)).filter(Boolean),
  }));
  return {
    animation: false, textStyle: { fontFamily: c.font },
    grid: { left: 36, right: 16, top: 36, bottom: 28 },
    legend: { top: 0, left: 0, textStyle: { color: c.ink }, icon: "circle", itemWidth: 10 },
    tooltip: { trigger: "axis", valueFormatter: v => `${v} 組` },
    xAxis: { type: "value", min: 1, max: T, axisLabel: { color: c.muted, formatter: "{value} 秒" }, splitLine: { show: false }, axisLine: { lineStyle: { color: c.line } } },
    yAxis: { type: "value", min: 0, max: state.meta ? new Set(state.meta.devices.map(d => d.group)).size : 12, minInterval: 1,
      axisLabel: { color: c.muted }, splitLine: { lineStyle: { color: c.line } } },
    series,
  };
});
</script>

<template>
  <section class="panel">
    <h2>每秒卡住的組數</h2>
    <p class="sub">越低越好。不能等的流量拿不到需求的 9 成，就算這組卡住。</p>
    <v-chart class="chart" :option="option" autoresize />
  </section>
</template>

<style scoped>.chart{height:240px}</style>
