<script setup>
// 監控畫面（1920×1080 一頁看完，btop 風格）：頂部狀態列、左側全場頻寬條與各攤位長條、右側趨勢與決策、底部細控制列。
// 只看「我們的系統」（兩側跑同一種做法）。展示模式：全螢幕、藏控制列、播完自動重播，錄影用。
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { state, init, restart, togglePlay, setSpeed, seek } from "../composables/useSim.js";
import { mmss } from "./colors.js";
import { mon, curTick } from "./store.js";
import Capacity from "./Capacity.vue";
import Bars from "./Bars.vue";
import SidePanel from "./SidePanel.vue";

state.left = "evolve_adm";
state.right = "evolve_adm";
state.speed = 5;

const presenting = ref(false);
const tick = curTick;
const cap = computed(() => state.meta?.venue_cap || 500);

// 一句白話狀態。連不能等的流量都不夠（shortage）時要老實講有幾組卡住，不能說「已保住」
const status = computed(() => {
  const t = tick.value;
  if (!t) return { lv: "ok", text: "等待資料" };
  if (t.shortage && t.stutter_now > 0) return { lv: "bad", text: `連不能等的都不夠：保住大部分攤位，${t.stutter_now} 組暫時降級` };
  if (mon.congested) return { lv: "warn", text: "頻寬不足，已優先保住不能等的流量" };
  return { lv: "ok", text: "全部順暢" };
});
const kpis = computed(() => {
  const t = tick.value, s = t?.stats;
  return [
    { label: "總用量", value: t ? Math.round(t.used) : "—", unit: `/ ${cap.value} Mbps` },
    { label: "不能等流量滿足率", value: s ? s.stream_ok.toFixed(1) : "—", unit: "%" },
    { label: "累計卡住", value: s ? s.stutter_s : "—", unit: "組‧秒" },
  ];
});

onMounted(init);
function pickScenario(k) { state.scenario = k; mon.selected = ""; restart(); }

async function present() {
  presenting.value = true;
  if (!state.playing) togglePlay();
  try { await document.documentElement.requestFullscreen?.(); } catch { /* 不能全螢幕也沒關係 */ }
}
function onFs() { if (!document.fullscreenElement) presenting.value = false; }
function onKey(e) {
  if (e.key === "Escape") presenting.value = false;
  if (e.key === " " && e.target === document.body) { e.preventDefault(); togglePlay(); }
}
onMounted(() => { document.addEventListener("fullscreenchange", onFs); addEventListener("keydown", onKey); });
onBeforeUnmount(() => { document.removeEventListener("fullscreenchange", onFs); removeEventListener("keydown", onKey); });
watch(() => state.playing, p => { if (!p && presenting.value && state.t >= state.T - 1) restart(); });

// 匯出：把全場頻寬條和攤位長條疊成一張 SVG（各自的 viewBox 是 1160×112、1160×696）
function exportSvg() {
  const a1 = document.querySelector("svg.cap"), a2 = document.querySelector("svg.bars");
  if (!a1 || !a2) return;
  const NS = "http://www.w3.org/2000/svg", GAP = 24, h1 = 112, h2 = 696;
  const copy = document.createElementNS(NS, "svg");
  copy.setAttribute("xmlns", NS);
  copy.setAttribute("viewBox", `0 0 1160 ${h1 + GAP + h2}`);
  copy.setAttribute("width", "1160");
  copy.setAttribute("height", String(h1 + GAP + h2));
  const bg = document.createElementNS(NS, "rect");
  Object.entries({ width: 1160, height: h1 + GAP + h2, fill: "#0E1116" }).forEach(([k, v]) => bg.setAttribute(k, v));
  copy.append(bg);
  [[a1, 0], [a2, h1 + GAP]].forEach(([el, y]) => {
    const g = document.createElementNS(NS, "g");
    g.setAttribute("transform", `translate(0 ${y})`);
    g.setAttribute("font-family", el.getAttribute("font-family"));
    g.innerHTML = el.innerHTML;
    copy.append(g);
  });
  const blob = new Blob([new XMLSerializer().serializeToString(copy)], { type: "image/svg+xml" });
  const a = Object.assign(document.createElement("a"), {
    href: URL.createObjectURL(blob), download: `abw-${state.scenario}-${mmss(state.t).replace(":", "m")}s.svg`,
  });
  a.click();
  URL.revokeObjectURL(a.href);
}
</script>

<template>
  <div class="app" :class="{ presenting }">
    <header class="top">
      <div class="brand">
        <h1>ABW 頻寬監控</h1>
        <p>展覽館共用 {{ cap }} Mbps</p>
      </div>
      <p class="status" :class="status.lv" aria-live="polite"><i></i>{{ status.text }}</p>
      <dl class="kpis">
        <div v-for="k in kpis" :key="k.label"><dt>{{ k.label }}</dt><dd class="num"><b>{{ k.value }}</b> {{ k.unit }}</dd></div>
      </dl>
      <p class="clock num" aria-label="模擬時間">{{ mmss(state.t + 1) }}</p>
    </header>

    <p v-if="state.error" class="err">{{ state.error }}</p>

    <main class="stage">
      <div class="left">
        <section class="box"><h2 class="bt"><span class="bn">1</span>全場頻寬</h2><Capacity /></section>
        <section class="box booths"><h2 class="bt"><span class="bn">2</span>各攤位</h2>
          <p class="br">點攤位看設備</p><Bars /></section>
      </div>
      <SidePanel />
    </main>

    <footer class="ctl">
      <button class="play" :aria-label="state.playing ? '暫停' : '播放'" @click="togglePlay">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="state.playing ? 'M7 5h3v14H7zM14 5h3v14h-3z' : 'M8 5v14l11-7z'" /></svg>
      </button>
      <span class="num t">{{ mmss(state.t + 1) }} / {{ mmss(state.T) }}</span>
      <input type="range" min="0" :max="state.T - 1" :value="Math.max(0, state.t)" aria-label="時間軸" @change="e => seek(+e.target.value)">
      <div class="seg" aria-label="播放速度">
        <button v-for="v in [1, 5, 20]" :key="v" :aria-pressed="state.speed === v" @click="setSpeed(v)">{{ v }}×</button>
      </div>
      <select :value="state.scenario" aria-label="情境" @change="e => pickScenario(e.target.value)">
        <option v-for="s in state.info?.scenarios || []" :key="s.key" :value="s.key">{{ s.short }}</option>
      </select>
      <button @click="exportSvg" title="把當下的頻寬條與攤位長條存成 SVG 向量檔">匯出 SVG</button>
      <button @click="present" title="全螢幕、藏控制列、播完自動重播；按 Esc 離開">展示模式</button>
      <a href="/" class="link">方法比較 →</a>
    </footer>
  </div>
</template>

<style scoped>
.app{height:100vh;display:grid;grid-template-rows:auto auto minmax(0,1fr) 64px;overflow:hidden}
.top{display:grid;grid-template-columns:auto minmax(0,1fr) auto auto;gap:32px;align-items:center;
  margin:16px 24px 0;padding:8px 24px;border:1px solid var(--frame);border-radius:8px}
h1{margin:0;font-size:24px;font-weight:700}
.brand p{margin:0;font-size:16px;color:var(--muted)}
.status{margin:0;font-size:28px;font-weight:700;display:flex;align-items:center;gap:16px;justify-content:center;text-align:center}
.status i{width:16px;height:16px;border-radius:50%;background:var(--muted);flex:none}
.status.warn i{background:var(--warn)}.status.bad i{background:var(--bad)}
.kpis{display:flex;gap:32px;margin:0}
.kpis dt{font-size:16px;color:var(--muted)}
.kpis dd{margin:0;font-size:16px;color:var(--muted);white-space:nowrap}
.kpis b{font-size:36px;font-weight:700;color:var(--ink);line-height:1.1}
.clock{margin:0;font-size:36px;font-weight:700;padding-left:32px;border-left:1px solid var(--line)}
.err{margin:8px 24px 0;color:var(--bad)}
.stage{display:grid;grid-template-columns:minmax(0,65fr) minmax(0,35fr);gap:24px;padding:24px 24px 8px;min-height:0}
.left{display:grid;grid-template-rows:auto minmax(0,1fr);gap:24px;min-height:0}
.booths{display:grid;grid-template-rows:minmax(0,1fr);min-height:0;padding-top:16px}
.ctl{display:flex;gap:16px;align-items:center;padding:8px 24px 16px;flex-wrap:wrap}
.play{width:40px;height:40px;padding:0;display:grid;place-items:center;background:var(--ink);border-color:var(--ink)}
.play svg{width:16px;height:16px;fill:var(--bg)}
.t{color:var(--muted);white-space:nowrap}
input[type=range]{flex:1 1 240px;accent-color:var(--muted)}
.seg{display:flex}
.seg button{border-radius:0;margin-left:-1px}
.seg button:first-child{border-radius:8px 0 0 8px;margin-left:0}.seg button:last-child{border-radius:0 8px 8px 0}
.seg button[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.link{color:var(--muted);text-decoration:none;margin-left:auto}
.link:hover{color:var(--ink)}
.presenting .ctl{display:none}
.presenting{grid-template-rows:auto auto minmax(0,1fr)}
@media(max-width:1400px){
  .app{height:auto;overflow:visible}
  .top{grid-template-columns:1fr;gap:8px}
  .status{justify-content:flex-start;text-align:left}
  .stage{grid-template-columns:minmax(0,1fr)}
}
</style>
