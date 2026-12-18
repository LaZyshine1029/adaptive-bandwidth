<script setup>
import { computed } from "vue";
import { state, polName } from "../composables/useSim.js";

// 每張卡：兩種做法的數值，較好的那邊加粗
const cards = computed(() => {
  const [a, b] = state.latest;
  if (!a || !b) return [];
  const cap = state.meta.venue_cap;
  const mk = (label, hint, va, vb, fmt, lowerBetter) => ({
    label, hint, vals: [va, vb].map(fmt),
    better: va === vb ? -1 : (lowerBetter ? (va < vb ? 0 : 1) : (va > vb ? 0 : 1)),
  });
  return [
    mk("現在卡住的組", `共 ${a.stats.groups} 組`, a.stutter_now, b.stutter_now, v => `${v} 組`, true),
    mk("累計卡住時間", "各組卡住的秒數加總", a.stats.stutter_s, b.stats.stutter_s, v => `${v} 秒`, true),
    mk("不能等的流量滿足率", "直播、攝影機、機器人拿到需求的比例", a.stats.stream_ok, b.stats.stream_ok, v => `${v.toFixed(1)}%`, false),
    mk("全場用量（現在）", `上限 ${cap}M`, a.used, b.used, v => `${Math.round(v)}M`, false),
    mk("下載完成", "已完成 / 已出現的下載工作", a.stats.jobs_done, b.stats.jobs_done, v => `${v} / ${a.stats.jobs_total}`, false),
  ];
});
</script>

<template>
  <section class="kpis" aria-label="關鍵指標">
    <article class="panel kpi" v-for="c in cards" :key="c.label">
      <h2>{{ c.label }}</h2>
      <p class="sub">{{ c.hint }}</p>
      <div v-for="(v, side) in c.vals" :key="side" class="v" :class="{ win: c.better === side }">
        <i class="dot" :class="side ? 'ours' : 'base'"></i>
        <span class="who">{{ polName(side) }}</span>
        <b class="num">{{ v }}</b>
      </div>
    </article>
  </section>
</template>

<style scoped>
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.kpi .v{display:grid;grid-template-columns:10px minmax(0,1fr) auto;gap:8px;align-items:center;padding:3px 0}
.kpi .who{font-size:13px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.kpi b{font-size:22px;font-weight:600;color:var(--muted)}
.kpi .win b{font-weight:800;color:var(--ink)}
</style>
