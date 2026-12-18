<script setup>
import { computed, onMounted } from "vue";
import { state, init, polName } from "./composables/useSim.js";
import { initTheme } from "./theme.js";
import "./echarts.js";
import ControlBar from "./components/ControlBar.vue";
import KpiRow from "./components/KpiRow.vue";
import StutterChart from "./components/StutterChart.vue";
import UsageChart from "./components/UsageChart.vue";
import GroupTable from "./components/GroupTable.vue";
import MemoryPanel from "./components/MemoryPanel.vue";
import EventLog from "./components/EventLog.vue";
import SettingsPanel from "./components/SettingsPanel.vue";

onMounted(() => { initTheme(); init(); });

const scenario = computed(() => state.info?.scenarios.find(s => s.key === state.scenario));
const verdict = computed(() => {
  const [a, b] = state.latest;
  if (!a || !b) return null;
  return [a, b].map((s, side) => ({ name: polName(side), n: s.stutter_now }));
});
</script>

<template>
  <ControlBar />
  <SettingsPanel />
  <main>
    <p v-if="state.error" class="panel err">{{ state.error }}</p>
    <section class="head" v-if="scenario">
      <p class="desc muted">情境：{{ scenario.desc }}</p>
      <p class="verdict" v-if="verdict" aria-live="polite">現在：
        <template v-for="(v, k) in verdict" :key="k">
          <span>{{ v.name }}</span><b :class="v.n ? 'bad' : 'ok'">{{ v.n ? `${v.n} 組卡住` : '全部順暢' }}</b><span v-if="!k">；</span>
        </template>
      </p>
    </section>
    <KpiRow />
    <div class="g2">
      <StutterChart />
      <MemoryPanel />
    </div>
    <div class="g2 even">
      <UsageChart :side="0" />
      <UsageChart :side="1" />
    </div>
    <div class="g2 wide">
      <GroupTable />
      <EventLog />
    </div>
  </main>
</template>

<style scoped>
main{padding:16px max(3vw,16px) 40px;display:grid;gap:14px;max-width:1500px;margin:0 auto}
.head p{margin:0}
.desc{font-size:14px}
.verdict{font-size:clamp(20px,2.4vw,28px);font-weight:800;line-height:1.3}
.verdict b{margin-left:6px}.verdict .bad{color:var(--bad)}.verdict .ok{color:var(--ok)}
.g2{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:14px}
.g2.even{grid-template-columns:1fr 1fr}
.g2.wide{grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);align-items:start}
@media(max-width:1000px){.g2,.g2.even,.g2.wide{grid-template-columns:minmax(0,1fr)}}
.err{color:var(--bad)}
</style>
