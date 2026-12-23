<script setup>
// 右側：現在的狀態、關鍵數字、最近兩分鐘的用量、系統的決策流
import { computed } from "vue";
import { state, hist, events } from "../composables/useSim.js";
import { C, KIND, mmss } from "./colors.js";

const tick = computed(() => state.latest[1]);
const cap = computed(() => state.meta?.venue_cap || 500);

const status = computed(() => {
  const t = tick.value;
  if (!t) return { color: C.muted, title: "等待資料", sub: "按下播放開始監控" };
  if (t.stutter_now > 0)
    return { color: C.bad, title: `${t.stutter_now} 組卡住`, sub: t.shortage ? "頻寬真的不夠：系統整組保住其他攤位，這幾組暫時降級" : "有攤位拿不到需要的頻寬" };
  if (t.shortage) return { color: C.warn, title: "頻寬吃緊", sub: "系統正在取捨：不能等的先顧，下載讓路" };
  return { color: C.ok, title: "全部順暢", sub: "每個攤位都拿到需要的頻寬" };
});

const kpis = computed(() => {
  const t = tick.value, s = t?.stats;
  return [
    { label: "全場用量", value: t ? Math.round(t.used) : "—", unit: `/ ${cap.value} M`, bar: t ? t.used / cap.value : 0 },
    { label: "不能等流量滿足率", value: s ? s.stream_ok.toFixed(1) : "—", unit: "%", bar: s ? s.stream_ok / 100 : 0 },
    { label: "累計卡住", value: s ? s.stutter_s : "—", unit: "組‧秒" },
    { label: "下載完成", value: s ? s.jobs_done : "—", unit: s ? `/ ${s.jobs_total} 個` : "" },
  ];
});

// 最近 120 秒：不能等（藍）疊在下面，可以等（橘）疊在上面
const TW = 320, TH = 96, SPAN = 120;
const trend = computed(() => {
  const h = hist.value[1] || [];
  const end = Math.max(0, state.t), start = Math.max(0, end - SPAN + 1);
  const xs = t => ((t - start) / (SPAN - 1)) * TW, ys = v => TH - (Math.min(v, cap.value) / cap.value) * TH;
  const ptsIn = [], ptsAll = [];
  for (let t = start; t <= end; t++) {
    const r = h[t];
    if (!r) continue;
    ptsIn.push([xs(t), ys(r[2])]);
    ptsAll.push([xs(t), ys(r[3])]);
  }
  if (ptsIn.length < 2) return null;
  const line = p => p.map(([x, y], i) => `${i ? "L" : "M"}${x.toFixed(1)} ${y.toFixed(1)}`).join("");
  const x0 = ptsIn[0][0], x1 = ptsIn[ptsIn.length - 1][0];
  return {
    inArea: `${line(ptsIn)}L${x1} ${TH}L${x0} ${TH}Z`,
    elArea: `${line(ptsAll)}${[...ptsIn].reverse().map(([x, y]) => `L${x.toFixed(1)} ${y.toFixed(1)}`).join("")}Z`,
    top: line(ptsAll),
  };
});

// 每筆決策一個固定的 id（同一秒可能有內容相同的紀錄）
const ids = new WeakMap();
let nextId = 0;
const idOf = e => { if (!ids.has(e)) ids.set(e, ++nextId); return ids.get(e); };
const feed = computed(() => events.value.filter(e => e.side === 1).slice(-40).reverse());
</script>

<template>
  <aside class="side">
    <section class="card status" :style="{ '--c': status.color }" aria-live="polite">
      <span class="beacon"></span>
      <div>
        <p class="st">{{ status.title }}</p>
        <p class="sub">{{ status.sub }}</p>
      </div>
    </section>

    <section class="kpis">
      <div v-for="k in kpis" :key="k.label" class="card kpi">
        <p class="lbl">{{ k.label }}</p>
        <p class="val num"><b>{{ k.value }}</b> <span>{{ k.unit }}</span></p>
        <div v-if="k.bar !== undefined" class="bar"><i :style="{ width: Math.min(100, k.bar * 100) + '%' }"></i></div>
      </div>
    </section>

    <section class="card">
      <h2>最近兩分鐘的用量</h2>
      <svg :viewBox="`0 0 ${TW} ${TH}`" class="trend" role="img" aria-label="最近兩分鐘全場用量，藍色為不能等，橘色為可以等">
        <line x1="0" y1="0.5" :x2="TW" y2="0.5" :stroke="C.dim" stroke-dasharray="3 4" />
        <template v-if="trend">
          <path :d="trend.inArea" :fill="C.in" fill-opacity="0.55" />
          <path :d="trend.elArea" :fill="C.el" fill-opacity="0.45" />
          <path :d="trend.top" fill="none" :stroke="C.ink" stroke-width="1.2" stroke-opacity="0.7" />
        </template>
      </svg>
      <p class="axis"><span>−2 分</span><span>上限 {{ cap }} M</span><span>現在</span></p>
    </section>

    <section class="card feedbox">
      <h2>系統決策 <span class="live">即時</span></h2>
      <TransitionGroup tag="ol" name="ev" class="feed">
        <li v-for="e in feed" :key="idOf(e)">
          <span class="time num">{{ mmss(e.t) }}</span>
          <span class="kd" :style="{ color: (KIND[e.kind] || KIND.learn).color }">{{ (KIND[e.kind] || KIND.learn).label }}</span>
          <span class="txt">{{ e.text }}</span>
        </li>
        <li v-if="!feed.length" key="none" class="none">還沒有決策紀錄</li>
      </TransitionGroup>
    </section>
  </aside>
</template>

<style scoped>
.side{display:grid;gap:12px;align-content:start;min-height:0;grid-template-rows:auto auto auto minmax(0,1fr)}
.card{background:rgba(16,23,34,.85);border:1px solid var(--line);border-radius:14px;padding:14px 16px;backdrop-filter:blur(6px)}
h2{font-size:13px;font-weight:700;color:var(--muted);margin:0 0 8px;letter-spacing:.04em;display:flex;align-items:center;gap:8px}
.status{display:flex;gap:14px;align-items:center;border-color:color-mix(in srgb,var(--c) 45%,var(--line));
  background:linear-gradient(120deg,color-mix(in srgb,var(--c) 14%,transparent),rgba(16,23,34,.85) 60%)}
.beacon{width:14px;height:14px;border-radius:50%;background:var(--c);flex:none;box-shadow:0 0 0 0 var(--c);animation:beacon 1.8s infinite}
@keyframes beacon{0%{box-shadow:0 0 0 0 color-mix(in srgb,var(--c) 60%,transparent)}100%{box-shadow:0 0 0 12px transparent}}
.st{margin:0;font-size:26px;font-weight:800;color:var(--c);line-height:1.15}
.sub{margin:2px 0 0;font-size:13px;color:var(--muted)}
.kpis{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.kpi{padding:12px 14px}
.lbl{margin:0;font-size:12px;color:var(--muted)}
.val{margin:2px 0 0;white-space:nowrap}.val b{font-size:26px;font-weight:800}.val span{font-size:12px;color:var(--muted)}
.bar{height:4px;border-radius:2px;background:#1a2330;margin-top:8px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,var(--in),var(--sys));border-radius:2px;transition:width .6s}
.trend{width:100%;height:96px;display:block}
.axis{display:flex;justify-content:space-between;margin:4px 0 0;font-size:11px;color:var(--muted)}
.live{font-size:11px;color:var(--sys);border:1px solid currentColor;border-radius:10px;padding:0 6px;letter-spacing:0}
.feedbox{display:flex;flex-direction:column;min-height:160px}
.feed{list-style:none;margin:0;padding:0;overflow:auto;flex:1;min-height:0;display:grid;gap:2px;align-content:start}
.feed li{display:grid;grid-template-columns:44px 40px 1fr;gap:6px;font-size:13px;padding:6px 4px;border-bottom:1px solid #151d2a;align-items:baseline}
.time{color:var(--muted);font-size:12px}
.kd{font-weight:700;font-size:12px}
.txt{line-height:1.4}
.none{color:var(--muted);display:block!important}
.ev-enter-active{transition:all .45s ease}
.ev-enter-from{opacity:0;transform:translateX(16px);background:rgba(167,139,250,.18)}
</style>
