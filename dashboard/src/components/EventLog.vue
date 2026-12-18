<script setup>
import { computed, ref } from "vue";
import { events, polName } from "../composables/useSim.js";

const side = ref(1);
const KINDS = [["all", "全部"], ["raise", "調高"], ["release", "釋出"], ["short", "取捨"], ["defer", "降級"], ["learn", "經驗"], ["bad", "卡住"]];
const kind = ref("all");
const list = computed(() => events.value.filter(e => e.side === side.value && (kind.value === "all" || e.kind === kind.value ||
  (kind.value === "short" && e.kind === "ok"))).slice(-150).reverse());
</script>

<template>
  <section class="panel log">
    <h2>控制器的決策紀錄</h2>
    <div class="tabs">
      <button v-for="s in [1, 0]" :key="s" :aria-pressed="side === s" @click="side = s"><i class="dot" :class="s ? 'ours' : 'base'"></i> {{ polName(s) }}</button>
    </div>
    <div class="kinds" role="group" aria-label="篩選">
      <button v-for="[k, l] in KINDS" :key="k" :aria-pressed="kind === k" @click="kind = k">{{ l }}</button>
    </div>
    <ol>
      <li v-for="(e, n) in list" :key="n" :class="'k-' + e.kind"><span class="t num">{{ e.t }} 秒</span><i class="kd"></i><span>{{ e.text }}</span></li>
      <li v-if="!list.length" class="muted">還沒有紀錄</li>
    </ol>
  </section>
</template>

<style scoped>
.log{display:flex;flex-direction:column;min-height:0}
.tabs,.kinds{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:8px}
.tabs button{display:inline-flex;align-items:center;gap:6px}
.kinds button{min-height:32px;font-size:13px;padding:0 10px;border-radius:16px}
button[aria-pressed=true]{background:var(--ink);color:var(--panel);border-color:var(--ink)}
ol{list-style:none;padding:0;margin:0;overflow-y:auto;max-height:560px;font-size:14px}
li{display:grid;grid-template-columns:4em 10px 1fr;gap:8px;align-items:baseline;padding:5px 0;border-bottom:1px solid var(--line)}
.t{color:var(--muted);font-size:13px}
.kd{width:8px;height:8px;border-radius:50%;background:var(--muted)}
.k-bad .kd{background:var(--bad)}.k-ok .kd,.k-release .kd{background:var(--ok)}.k-raise .kd{background:var(--in)}
.k-learn .kd{background:var(--ours)}.k-short .kd,.k-defer .kd{background:var(--accent)}
</style>
