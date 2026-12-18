<script setup>
import { computed } from "vue";
import { state } from "../composables/useSim.js";
import { ICONS } from "../icons.js";

// 經驗庫學到的：每種設備被壓縮時會卡住的比例（> 50% 就優先照顧）
const items = computed(() => {
  if (!state.info) return [];
  const sens = state.info.memory.sens;
  const here = new Set((state.meta?.devices || []).map(d => d.type));
  return state.info.types.map(t => {
    const s = sens[t.key];
    return { ...t, here: here.has(t.key), known: s !== undefined, p: s === undefined ? null : s * 100,
      prio: s === undefined || s > 0.5 };
  }).sort((a, b) => b.here - a.here || (b.p ?? 101) - (a.p ?? 101));
});
</script>

<template>
  <section class="panel">
    <h2>系統從經驗學到的</h2>
    <p class="sub">訓練 {{ state.info?.memory.days }} 天的模擬展覽後，每種設備「頻寬被壓縮時會卡住」的比例。超過 50% 就優先照顧；沒見過的先當重要。</p>
    <ul>
      <li v-for="t in items" :key="t.key" :class="{ dim: !t.here }">
        <span class="nm"><svg class="ic" viewBox="0 0 24 24" v-html="ICONS[t.icon]"></svg>{{ t.short }}</span>
        <span class="bar"><i v-if="t.known" :style="{ width: t.p + '%' }" :class="{ hi: t.prio }"></i><b></b></span>
        <span class="v num">{{ t.known ? Math.round(t.p) + '%' : '沒見過' }}</span>
        <span class="chip" :class="t.prio ? 'ok' : 'wait'">{{ t.prio ? '優先' : '可以等' }}</span>
      </li>
    </ul>
    <p class="note muted">灰色的是這個情境沒有出現的設備。</p>
  </section>
</template>

<style scoped>
ul{list-style:none;padding:0;margin:0}
li{display:grid;grid-template-columns:minmax(0,8.5em) minmax(60px,1fr) 3.6em 4.6em;gap:8px;align-items:center;padding:3px 0;font-size:14px}
li.dim{opacity:.45}
.nm{display:inline-flex;gap:6px;align-items:center;white-space:nowrap;overflow:hidden}
.bar{position:relative;height:10px;background:var(--track);border-radius:3px;overflow:hidden}
.bar i{position:absolute;inset:0 auto 0 0;background:var(--muted)}.bar i.hi{background:var(--in)}
.bar b{position:absolute;left:50%;top:0;bottom:0;width:1px;background:var(--ink);opacity:.5}
.v{text-align:right;color:var(--muted);font-size:13px}
.chip{text-align:center}.chip.ok::before{content:""}
.note{font-size:12px;margin:8px 0 0}
</style>
