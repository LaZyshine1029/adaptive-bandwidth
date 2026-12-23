<script setup>
// 場館拓撲：外網 → 閘道器（500M）→ 各攤位。線的粗細 = 用量，流動速度 = 流量大小，顏色 = 流量類型。
// 全部用 SVG 屬性與 inline style 畫（不靠外部 CSS 上色），所以「匯出 SVG」得到的就是畫面本身。
import { computed, ref, watch, onMounted, onBeforeUnmount } from "vue";
import { state, events, typeOf, groupState } from "../composables/useSim.js";
import { ICONS } from "../icons.js";
import { C, FONT, STATUS } from "./colors.js";

const props = defineProps({ selected: String });
const emit = defineEmits(["select"]);

const W = 1100, H = 700, CX = 550, CY = 370, RX = 440, RY = 240;
const R_GW = 86, R_NODE = 36, R_RING = 44;
const CIRC_GW = 2 * Math.PI * R_GW, CIRC = 2 * Math.PI * R_RING;

const venueCap = computed(() => state.meta?.venue_cap || 500);
const groupCap = computed(() => state.meta?.group_cap || 100);
const tick = computed(() => state.latest[1]);

// 攤位排成橢圓，頂端留給外網的連線
const groups = computed(() => {
  const m = state.meta;
  if (!m) return [];
  const order = [], ids = {};
  m.devices.forEach((d, i) => {
    if (!ids[d.group]) { ids[d.group] = []; order.push(d.group); }
    ids[d.group].push(i);
  });
  const n = order.length, gap = 56;
  return order.map((g, k) => {
    const deg = -90 + gap / 2 + (n > 1 ? (k * (360 - gap)) / (n - 1) : 180);
    const a = (deg * Math.PI) / 180;
    const x = CX + RX * Math.cos(a), y = CY + RY * Math.sin(a);
    const len = Math.hypot(x - CX, y - CY), ux = (x - CX) / len, uy = (y - CY) / len;
    return {
      g, ids: ids[g], x, y,
      x1: CX + ux * (R_GW + 14), y1: CY + uy * (R_GW + 14),
      x2: x - ux * (R_RING + 10), y2: y - uy * (R_RING + 10),
    };
  });
});

const empty = { need: 0, uin: 0, uel: 0, used: 0, cls: "ok", label: "—" };
const gs = computed(() => groups.value.map(G => (tick.value ? groupState(tick.value, G.ids) : empty)));
const total = computed(() => ({ used: tick.value?.used || 0, uin: tick.value?.used_in || 0 }));

const flowColor = s => (s.used < 0.5 ? C.dim : s.uin >= s.uel ? C.in : C.el);
const flowWidth = s => 1.5 + (Math.min(s.used, groupCap.value) / groupCap.value) * 9;

function devColor(f) {
  if (f & 1) return C.bad;
  if (f & 4) return C.def;
  return C.ink;
}
const devFlags = i => (tick.value ? tick.value.dev[i][5] : 0);

// 決策發生時，相關攤位閃一下
const flash = ref({});
let seenEvents = 0;
watch(() => events.value.length, n => {
  if (n < seenEvents) seenEvents = 0;
  const fresh = events.value.slice(seenEvents).filter(e => e.side === 1);
  seenEvents = n;
  const f = { ...flash.value };
  for (const e of fresh) for (const g of new Set(e.text.match(/G\d+/g) || [])) f[g] = (f[g] || 0) + 1;
  flash.value = f;
});

// 流動動畫：每一幀推進虛線的位移，速度跟著流量
const linkEls = ref([]), upEl = ref(null);
let raf = 0, last = 0;
const offs = [];
let upOff = 0;
const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
function frame(now) {
  const dt = last ? Math.min(0.05, (now - last) / 1000) : 0;
  last = now;
  linkEls.value.forEach((el, k) => {
    if (!el) return;
    const s = gs.value[k] || empty;
    offs[k] = (offs[k] || 0) - (s.used < 0.5 ? 0 : 16 + s.used * 1.3) * dt;
    el.style.strokeDashoffset = offs[k].toFixed(1);
  });
  if (upEl.value) {
    upOff -= (total.value.used < 1 ? 0 : 20 + total.value.used * 0.25) * dt;
    upEl.value.style.strokeDashoffset = upOff.toFixed(1);
  }
  raf = requestAnimationFrame(frame);
}
onMounted(() => { if (!still) raf = requestAnimationFrame(frame); });
onBeforeUnmount(() => cancelAnimationFrame(raf));

const arc = (v, cap, circ) => `${Math.max(0, (Math.min(v, cap) / cap) * circ).toFixed(1)} ${circ.toFixed(1)}`;
</script>

<template>
  <svg class="topo" :viewBox="`0 0 ${W} ${H}`" xmlns="http://www.w3.org/2000/svg" :font-family="FONT"
    role="img" aria-label="場館網路拓撲：外網經過閘道器分給各攤位">
    <defs>
      <radialGradient id="gwGlow" cx="50%" cy="50%" r="50%">
        <stop offset="0%" :stop-color="C.sys" stop-opacity="0.28" />
        <stop offset="100%" :stop-color="C.sys" stop-opacity="0" />
      </radialGradient>
      <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
        <path d="M40 0H0V40" fill="none" :stroke="C.line" stroke-width="0.6" opacity="0.5" />
      </pattern>
    </defs>
    <rect :width="W" :height="H" :fill="C.bg" />
    <rect :width="W" :height="H" fill="url(#grid)" />
    <ellipse :cx="CX" :cy="CY" :rx="RX" :ry="RY" fill="none" :stroke="C.line" stroke-dasharray="2 8" />

    <!-- 外網 → 閘道器 -->
    <g>
      <line :x1="CX" y1="78" :x2="CX" :y2="CY - R_GW - 14" :stroke="C.track" stroke-width="14" stroke-linecap="round" />
      <line ref="upEl" :x1="CX" y1="78" :x2="CX" :y2="CY - R_GW - 14" :stroke="C.sys" stroke-linecap="round"
        stroke-dasharray="2 12" :style="{ strokeWidth: 2 + (total.used / venueCap) * 9, transition: 'stroke-width .6s' }" />
      <rect :x="CX - 78" y="24" width="156" height="50" rx="25" :fill="C.panel" :stroke="C.line" />
      <g :transform="`translate(${CX - 62} 37)`" fill="none" :stroke="C.sys" stroke-width="1.7" stroke-linecap="round">
        <circle cx="12" cy="12" r="10" /><path d="M2 12h20M12 2c3 3 4.5 6.5 4.5 10S15 19 12 22M12 2C9 5 7.5 8.5 7.5 12S9 19 12 22" />
      </g>
      <text :x="CX - 30" y="47" :fill="C.ink" font-size="15" font-weight="700">外網</text>
      <text :x="CX - 30" y="64" :fill="C.muted" font-size="12">{{ venueCap }} Mbps 上限</text>
    </g>

    <!-- 閘道器 → 攤位 -->
    <g v-for="(G, k) in groups" :key="'l' + G.g">
      <line :x1="G.x1" :y1="G.y1" :x2="G.x2" :y2="G.y2" :stroke="C.track" stroke-width="12" stroke-linecap="round" />
      <line :ref="el => (linkEls[k] = el)" :x1="G.x1" :y1="G.y1" :x2="G.x2" :y2="G.y2" stroke-linecap="round"
        stroke-dasharray="2 10" :stroke="flowColor(gs[k])"
        :style="{ strokeWidth: flowWidth(gs[k]), transition: 'stroke-width .6s, stroke .4s' }" />
    </g>

    <!-- 閘道器 -->
    <g>
      <circle :cx="CX" :cy="CY" :r="R_GW + 60" fill="url(#gwGlow)" />
      <circle :cx="CX" :cy="CY" :r="R_GW" fill="none" :stroke="C.track" stroke-width="12" />
      <circle :cx="CX" :cy="CY" :r="R_GW" fill="none" :stroke="C.in" stroke-width="12" :transform="`rotate(-90 ${CX} ${CY})`"
        :style="{ strokeDasharray: arc(total.uin, venueCap, CIRC_GW), transition: 'stroke-dasharray .6s' }" />
      <circle :cx="CX" :cy="CY" :r="R_GW" fill="none" :stroke="C.el" stroke-width="12" :transform="`rotate(-90 ${CX} ${CY})`"
        :style="{ strokeDasharray: arc(total.used - total.uin, venueCap, CIRC_GW),
          strokeDashoffset: -(Math.min(total.uin, venueCap) / venueCap) * CIRC_GW, transition: 'stroke-dasharray .6s, stroke-dashoffset .6s' }" />
      <circle :cx="CX" :cy="CY" :r="R_GW - 14" :fill="C.panel" :stroke="C.line" />
      <text :x="CX" :y="CY - 26" text-anchor="middle" :fill="C.muted" font-size="13">閘道器</text>
      <text :x="CX" :y="CY + 12" text-anchor="middle" :fill="C.ink" font-size="38" font-weight="800"
        style="font-variant-numeric:tabular-nums">{{ Math.round(total.used) }}</text>
      <text :x="CX" :y="CY + 34" text-anchor="middle" :fill="C.muted" font-size="13">/ {{ venueCap }} Mbps</text>
      <g v-if="tick?.shortage">
        <rect :x="CX - 62" :y="CY + R_GW + 16" width="124" height="26" rx="13" :fill="C.warn" opacity="0.16" />
        <text :x="CX" :y="CY + R_GW + 34" text-anchor="middle" :fill="C.warn" font-size="13" font-weight="700">頻寬不足 · 取捨中</text>
      </g>
    </g>

    <!-- 攤位 -->
    <g v-for="(G, k) in groups" :key="'n' + G.g" class="booth" :class="{ sel: selected === G.g }"
      @click="emit('select', G.g)" role="button" :aria-label="`${G.g}：${STATUS[gs[k].cls].label}，用了 ${Math.round(gs[k].used)} Mbps`">
      <title>{{ G.g }}：{{ STATUS[gs[k].cls].label }}，用了 {{ gs[k].used.toFixed(1) }} / 需要 {{ gs[k].need.toFixed(1) }} Mbps</title>
      <circle v-if="gs[k].cls === 'bad'" class="pulse" :cx="G.x" :cy="G.y" :r="R_RING + 8" fill="none" :stroke="C.bad" stroke-width="2" />
      <circle v-if="flash[G.g]" :key="flash[G.g]" class="flash" :cx="G.x" :cy="G.y" :r="R_RING + 4" fill="none" :stroke="C.sys" stroke-width="3" />
      <circle :cx="G.x" :cy="G.y" :r="R_RING + 14" fill="transparent" />
      <circle :cx="G.x" :cy="G.y" :r="R_RING" fill="none" :stroke="C.track" stroke-width="6" />
      <circle :cx="G.x" :cy="G.y" :r="R_RING" fill="none" :stroke="C.in" stroke-width="6" :transform="`rotate(-90 ${G.x} ${G.y})`"
        :style="{ strokeDasharray: arc(gs[k].uin, groupCap, CIRC), transition: 'stroke-dasharray .6s' }" />
      <circle :cx="G.x" :cy="G.y" :r="R_RING" fill="none" :stroke="C.el" stroke-width="6" :transform="`rotate(-90 ${G.x} ${G.y})`"
        :style="{ strokeDasharray: arc(gs[k].uel, groupCap, CIRC),
          strokeDashoffset: -(Math.min(gs[k].uin, groupCap) / groupCap) * CIRC, transition: 'stroke-dasharray .6s, stroke-dashoffset .6s' }" />
      <circle :cx="G.x" :cy="G.y" :r="R_NODE" :fill="C.panel" :stroke="selected === G.g ? C.sys : STATUS[gs[k].cls].color"
        :stroke-width="selected === G.g ? 2.5 : 1.5" :stroke-dasharray="gs[k].cls === 'def' ? '4 4' : null" />
      <text :x="G.x" :y="G.y - 9" text-anchor="middle" :fill="STATUS[gs[k].cls].color" font-size="12" font-weight="700">{{ G.g }}</text>
      <text :x="G.x" :y="G.y + 13" text-anchor="middle" :fill="C.ink" font-size="21" font-weight="800"
        style="font-variant-numeric:tabular-nums">{{ Math.round(gs[k].used) }}</text>
      <!-- 攤位裡的設備 -->
      <g v-for="(i, j) in G.ids" :key="i" :transform="`translate(${G.x - (G.ids.length * 24 - 4) / 2 + j * 24} ${G.y + R_RING + 12})`">
        <rect width="20" height="20" rx="5" :fill="C.panel" :stroke="devFlags(i) & 1 ? C.bad : C.line" />
        <g transform="translate(3 3) scale(0.583)" fill="none" :stroke="devColor(devFlags(i))" stroke-width="2"
          stroke-linecap="round" stroke-linejoin="round" v-html="ICONS[typeOf(state.meta.devices[i].type).icon] || ICONS.pc" />
        <circle v-if="devFlags(i) & 2" cx="18" cy="2" r="3" :fill="C.in" :stroke="C.bg" stroke-width="1.5" />
      </g>
    </g>

    <!-- 圖例 -->
    <g transform="translate(28 36)" font-size="12" :fill="C.muted">
      <line x1="0" y1="0" x2="22" y2="0" :stroke="C.in" stroke-width="4" stroke-linecap="round" />
      <text x="30" y="4">不能等（直播、串流、遠端控制）</text>
      <line x1="0" y1="22" x2="22" y2="22" :stroke="C.el" stroke-width="4" stroke-linecap="round" />
      <text x="30" y="26">可以等（下載、更新）</text>
      <circle cx="11" cy="44" r="4" :fill="C.in" />
      <text x="30" y="48">優先照顧的設備</text>
      <text x="0" y="70">圓環 = 攤位用量 / {{ groupCap }}M，數字單位 Mbps</text>
    </g>
  </svg>
</template>

<style scoped>
.topo{width:100%;height:100%;display:block}
.booth{cursor:pointer}
.booth:focus{outline:none}
.pulse,.flash{transform-box:fill-box;transform-origin:center}
.pulse{animation:pulse 1.4s ease-out infinite}
.flash{animation:flash .9s ease-out forwards}
@keyframes pulse{0%{opacity:.9;transform:scale(1)}100%{opacity:0;transform:scale(1.35)}}
@keyframes flash{0%{opacity:1;transform:scale(1)}100%{opacity:0;transform:scale(1.5)}}
</style>
