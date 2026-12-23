<script setup>
// 監控畫面：只看「我們的系統」怎麼即時分配。展示模式（全螢幕、藏控制列、播完自動重播）方便錄影；
// 「匯出 SVG」把當下的拓撲存成向量檔，可以拿去 Figma / Illustrator / After Effects 做動畫。
import { computed, onMounted, onBeforeUnmount, ref, watch } from "vue";
import { state, init, restart, togglePlay, setSpeed, seek } from "../composables/useSim.js";
import { mmss } from "./colors.js";
import Topology from "./Topology.vue";
import SidePanel from "./SidePanel.vue";
import BoothDetail from "./BoothDetail.vue";

state.left = "evolve_adm"; // 監控只看我們的系統（兩側跑同一種做法）
state.right = "evolve_adm";
state.speed = 5;

const selected = ref("");
const presenting = ref(false);
const nGroups = computed(() => new Set((state.meta?.devices || []).map(d => d.group)).size);
const scenarios = computed(() => state.info?.scenarios || []);

onMounted(init);

function pickScenario(k) { state.scenario = k; selected.value = ""; restart(); }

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

// 展示模式播完自動從頭再播，錄影時不用守著
watch(() => state.playing, p => { if (!p && presenting.value && state.t >= state.T - 1) restart(); });

function exportSvg() {
  const svg = document.querySelector("svg.topo");
  if (!svg) return;
  const copy = svg.cloneNode(true);
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("width", "1100");
  copy.setAttribute("height", "700");
  copy.querySelectorAll(".pulse,.flash").forEach(n => n.remove()); // 動畫用的暫態圖形不匯出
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
        <svg viewBox="0 0 32 32" class="logo" aria-hidden="true">
          <circle cx="16" cy="16" r="5" fill="#a78bfa" />
          <circle cx="16" cy="16" r="10" fill="none" stroke="#3b9eff" stroke-width="2.2" stroke-dasharray="20 43" transform="rotate(-60 16 16)" />
          <circle cx="16" cy="16" r="14.5" fill="none" stroke="#ff8a3d" stroke-width="2.2" stroke-dasharray="16 75" transform="rotate(40 16 16)" />
        </svg>
        <div>
          <h1>ABW 智慧頻寬監控</h1>
          <p>展覽館 · {{ nGroups || "—" }} 個攤位 · 共用 {{ state.meta?.venue_cap || 500 }} Mbps</p>
        </div>
      </div>
      <div class="meta">
        <span class="livepill" :class="{ on: state.playing }"><i></i>{{ state.playing ? "LIVE" : "暫停" }}</span>
        <span class="clock num">{{ mmss(state.t + 1) }}</span>
      </div>
    </header>

    <p v-if="state.error" class="err">{{ state.error }}</p>

    <main class="stage">
      <div class="map">
        <Topology :selected="selected" @select="g => (selected = selected === g ? '' : g)" />
        <BoothDetail v-if="selected" :g="selected" @close="selected = ''" />
        <p v-else class="hint">點一個攤位，看裡面每台設備</p>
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
        <option v-for="s in scenarios" :key="s.key" :value="s.key">{{ s.short }}</option>
      </select>
      <button @click="exportSvg" title="把當下的拓撲存成 SVG 向量檔">匯出 SVG</button>
      <button class="pri" @click="present" title="全螢幕、藏控制列、播完自動重播；按 Esc 離開">展示模式</button>
      <a href="/" class="link">方法比較 →</a>
    </footer>
  </div>
</template>

<style scoped>
.app{height:100vh;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:0}
.top{display:flex;justify-content:space-between;align-items:center;padding:14px 24px 6px}
.brand{display:flex;gap:12px;align-items:center}
.logo{width:40px;height:40px}
h1{margin:0;font-size:22px;font-weight:800;letter-spacing:.02em}
.brand p{margin:0;font-size:13px;color:var(--muted)}
.meta{display:flex;gap:14px;align-items:center}
.livepill{display:inline-flex;align-items:center;gap:6px;font-size:12px;font-weight:800;letter-spacing:.08em;color:var(--muted);
  border:1px solid var(--line);border-radius:20px;padding:3px 10px}
.livepill i{width:8px;height:8px;border-radius:50%;background:var(--muted)}
.livepill.on{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 40%,var(--line))}
.livepill.on i{background:var(--bad);animation:blink 1.2s infinite}
@keyframes blink{50%{opacity:.25}}
.clock{font-size:26px;font-weight:800}
.err{margin:0 24px;color:var(--bad)}
.stage{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:16px;padding:6px 24px 12px;min-height:0}
.map{position:relative;min-height:0;display:grid;place-items:center;border:1px solid var(--line);border-radius:18px;overflow:hidden;background:#0a0e16}
.map :deep(svg.topo){max-height:100%}
.hint{position:absolute;left:18px;bottom:12px;margin:0;font-size:12px;color:var(--muted)}
.ctl{display:flex;gap:12px;align-items:center;padding:10px 24px 14px;flex-wrap:wrap;border-top:1px solid var(--line);background:rgba(10,14,22,.8)}
.play{width:44px;height:44px;border-radius:50%;padding:0;display:grid;place-items:center;background:var(--sys);border-color:var(--sys)}
.play svg{width:20px;height:20px;fill:#0a0e16}
.t{color:var(--muted);font-size:13px;white-space:nowrap}
input[type=range]{flex:1 1 200px;accent-color:var(--sys)}
.seg{display:flex}
.seg button{border-radius:0;margin-left:-1px}
.seg button:first-child{border-radius:8px 0 0 8px;margin-left:0}.seg button:last-child{border-radius:0 8px 8px 0}
.seg button[aria-pressed=true]{background:var(--ink);color:#0a0e16;border-color:var(--ink)}
.pri{background:color-mix(in srgb,var(--sys) 20%,#141c29);border-color:var(--sys);font-weight:700}
.link{color:var(--muted);font-size:14px;text-decoration:none;margin-left:auto}
.link:hover{color:var(--ink)}
.presenting .ctl,.presenting .hint{display:none}
.presenting{grid-template-rows:auto auto minmax(0,1fr)}
@media(max-width:1100px){
  .app{height:auto}
  .stage{grid-template-columns:minmax(0,1fr)}
}
</style>
