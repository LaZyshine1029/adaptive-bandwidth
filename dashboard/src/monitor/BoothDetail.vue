<script setup>
// 攤位詳情（放在右側欄下半部，不蓋住主圖）：每台設備拿到、需要、系統給的保證值
import { computed } from "vue";
import { state, typeOf, groupState } from "../composables/useSim.js";
import { ICONS } from "../icons.js";
import { STATUS } from "./colors.js";
import { curTick } from "./store.js";

const props = defineProps({ g: String });
const emit = defineEmits(["back"]);

const ids = computed(() => (state.meta?.devices || []).map((d, i) => (d.group === props.g ? i : -1)).filter(i => i >= 0));
const tick = curTick;
const gs = computed(() => (tick.value ? groupState(tick.value, ids.value) : null));
const cap = computed(() => state.meta?.group_cap || 100);

const rows = computed(() => ids.value.map(i => {
  const ty = typeOf(state.meta.devices[i].type);
  const [d, , alloc, u, ui, f] = tick.value ? tick.value.dev[i] : [0, 0, 0, 0, 0, 0];
  const st = f & 4 ? "def" : f & 1 ? "bad" : d - u > 1 ? "wait" : "ok";
  return { i, ty, d, alloc, u, ui, prio: !!(f & 2), st };
}));
const pct = v => Math.max(0, Math.min(100, (v / cap.value) * 100)) + "%";
const f1 = v => v.toFixed(1);
</script>

<template>
  <section class="detail" :aria-label="`${g} 的設備`">
    <header>
      <button class="back" @click="emit('back')">← 返回決策</button>
      <span v-if="gs" class="st" :style="{ color: STATUS[gs.cls].color }">{{ STATUS[gs.cls].label }}</span>
    </header>
    <p class="title"><b>{{ g }}</b>
      <span v-if="gs" class="num sum"><b>{{ f1(gs.used) }}</b> / 需要 {{ f1(gs.need) }} Mbps</span></p>
    <ul>
      <li v-for="r in rows" :key="r.i">
        <p class="nm">
          <svg viewBox="0 0 24 24" class="ic" aria-hidden="true" v-html="ICONS[r.ty.icon] || ICONS.pc"></svg>
          {{ r.ty.short }}
          <span class="tag" :class="r.prio ? 'pri' : 'can'">{{ r.prio ? "不能等・優先" : "可以等" }}</span>
          <span class="dst" :style="{ color: STATUS[r.st].color }">{{ STATUS[r.st].label }}</span>
        </p>
        <div class="track" :title="`拿到 ${f1(r.u)}、需要 ${f1(r.d)}、保證 ${f1(r.alloc)} Mbps`">
          <i class="got in" :style="{ width: pct(r.ui) }"></i>
          <i class="got el" :style="{ left: pct(r.ui), width: pct(r.u - r.ui) }"></i>
          <i class="mk need" :style="{ left: pct(r.d) }"></i>
        </div>
        <dl class="nums num">
          <div><dt>拿到</dt><dd>{{ f1(r.u) }}</dd></div>
          <div><dt>需要</dt><dd>{{ f1(r.d) }}</dd></div>
          <div><dt>保證值</dt><dd>{{ f1(r.alloc) }}</dd></div>
        </dl>
      </li>
    </ul>
    <p class="key">條長 = 拿到（滿格 {{ cap }} Mbps），白線 = 需要；單位 Mbps</p>
  </section>
</template>

<style scoped>
.detail{display:flex;flex-direction:column;min-height:0;overflow:auto}
header{display:flex;justify-content:space-between;align-items:center}
.back{min-height:40px;padding:0 16px;font-weight:700}
.st{font-weight:700}
.title{margin:8px 0;font-size:16px;display:flex;align-items:baseline;gap:16px}
.title>b{font-size:36px;line-height:1.1}
.sum{color:var(--muted)}.sum b{color:var(--ink);font-size:24px}
ul{list-style:none;margin:0;padding:0;display:grid;gap:16px}
li{border-top:1px solid var(--line);padding-top:8px}
.nm{margin:0;font-size:16px;font-weight:700;display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.ic{width:24px;height:24px;fill:none;stroke:var(--muted);stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.tag{font-size:16px;font-weight:400;border-radius:8px;padding:0 8px;border:1px solid}
.tag.pri{color:var(--in)}.tag.can{color:var(--el)}
.dst{margin-left:auto}
/* 分格長條（btop 風格）：用遮罩切出 2 Mbps 一格 */
.track{position:relative;height:16px;background:var(--grid);margin:8px 0;
  -webkit-mask:repeating-linear-gradient(90deg,#000 0 calc(2% - 3px),transparent calc(2% - 3px) 2%);
  mask:repeating-linear-gradient(90deg,#000 0 calc(2% - 3px),transparent calc(2% - 3px) 2%)}
.got{position:absolute;left:0;top:0;bottom:0;transition:width .4s,left .4s}
.got.in{background:var(--in)}.got.el{background:var(--el)}
.mk{position:absolute;top:0;bottom:0;width:3px;background:var(--ink);transition:left .4s}
.nums{display:grid;grid-template-columns:repeat(3,1fr);margin:0;gap:8px}
.nums div{display:flex;gap:8px;align-items:baseline}
dt{color:var(--muted);font-size:16px}dd{margin:0;font-size:20px;font-weight:700}
.key{margin:16px 0 0;font-size:16px;color:var(--muted)}
</style>
