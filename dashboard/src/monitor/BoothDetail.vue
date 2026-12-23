<script setup>
// 點攤位後浮出的卡片：這個攤位每台設備的需求、拿到多少、系統給的保證值、優先與否
import { computed } from "vue";
import { state, typeOf, groupState } from "../composables/useSim.js";
import { ICONS } from "../icons.js";
import { STATUS } from "./colors.js";

const props = defineProps({ g: String });
const emit = defineEmits(["close"]);

const ids = computed(() => (state.meta?.devices || []).map((d, i) => (d.group === props.g ? i : -1)).filter(i => i >= 0));
const tick = computed(() => state.latest[1]);
const gs = computed(() => (tick.value ? groupState(tick.value, ids.value) : null));
const cap = computed(() => state.meta?.group_cap || 100);

const rows = computed(() => ids.value.map(i => {
  const ty = typeOf(state.meta.devices[i].type);
  const [d, , alloc, u, ui, f] = tick.value ? tick.value.dev[i] : [0, 0, 0, 0, 0, 0];
  const st = f & 4 ? "def" : f & 1 ? "bad" : d - u > 1 ? "wait" : "ok";
  return { i, ty, d, alloc, u, ui, prio: !!(f & 2), st };
}));
const pct = v => Math.min(100, (v / cap.value) * 100) + "%";
</script>

<template>
  <section class="detail" :aria-label="`${g} 的設備`">
    <header>
      <div>
        <p class="g">{{ g }}</p>
        <p v-if="gs" class="sum num">用了 <b>{{ gs.used.toFixed(1) }}</b> / 需要 {{ gs.need.toFixed(1) }} Mbps</p>
      </div>
      <span v-if="gs" class="st" :style="{ color: STATUS[gs.cls].color }">{{ STATUS[gs.cls].label }}</span>
      <button class="x" aria-label="關閉" @click="emit('close')">✕</button>
    </header>
    <ul>
      <li v-for="r in rows" :key="r.i">
        <svg viewBox="0 0 24 24" class="ic" aria-hidden="true" v-html="ICONS[r.ty.icon] || ICONS.pc"></svg>
        <div class="info">
          <p class="nm">{{ r.ty.short }}
            <span class="tag" :class="r.prio ? 'pri' : 'can'">{{ r.prio ? "優先照顧" : "可以等" }}</span>
            <span class="dst" :style="{ color: STATUS[r.st].color }">{{ STATUS[r.st].label }}</span>
          </p>
          <div class="track" :title="`需要 ${r.d.toFixed(1)}、拿到 ${r.u.toFixed(1)}、保證 ${r.alloc.toFixed(1)} Mbps`">
            <i class="got in" :style="{ width: pct(r.ui) }"></i>
            <i class="got el" :style="{ left: pct(r.ui), width: pct(r.u - r.ui) }"></i>
            <i class="need" :style="{ left: pct(r.d) }"></i>
            <i class="alloc" :style="{ left: pct(r.alloc) }"></i>
          </div>
          <p class="nums num">拿到 {{ r.u.toFixed(1) }} · 需要 {{ r.d.toFixed(1) }} · 保證 {{ r.alloc.toFixed(1) }} Mbps</p>
        </div>
      </li>
    </ul>
    <p class="key"><i class="k kn"></i>需要　<i class="k ka"></i>系統給的保證值　條長 = 拿到（滿格 {{ cap }}M）</p>
  </section>
</template>

<style scoped>
.detail{position:absolute;left:16px;bottom:16px;width:min(360px,calc(100% - 32px));background:rgba(12,18,28,.94);
  border:1px solid #2b3647;border-radius:14px;padding:14px 16px;box-shadow:0 20px 50px rgba(0,0,0,.45);backdrop-filter:blur(8px)}
header{display:flex;align-items:flex-start;gap:10px}
header>div{flex:1}
.g{margin:0;font-size:22px;font-weight:800}
.sum{margin:0;font-size:13px;color:var(--muted)}.sum b{color:var(--ink)}
.st{font-weight:800;font-size:14px;margin-top:4px}
.x{min-height:32px;width:32px;padding:0;border-radius:8px}
ul{list-style:none;margin:10px 0 0;padding:0;display:grid;gap:12px}
li{display:flex;gap:10px;align-items:flex-start}
.ic{width:22px;height:22px;fill:none;stroke:var(--ink);stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round;flex:none;margin-top:2px}
.info{flex:1}
.nm{margin:0;font-size:14px;font-weight:700;display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.tag{font-size:11px;border-radius:10px;padding:0 7px;border:1px solid}
.tag.pri{color:var(--in)}.tag.can{color:var(--muted)}
.dst{font-size:12px;margin-left:auto}
.track{position:relative;height:8px;border-radius:4px;background:#1a2330;margin:6px 0 4px}
.got{position:absolute;left:0;top:0;bottom:0;border-radius:4px;transition:width .6s,left .6s}
.got.in{background:var(--in)}.got.el{background:var(--el)}
.need,.alloc{position:absolute;top:-3px;bottom:-3px;width:2px;transition:left .6s}
.need{background:var(--ink)}.alloc{background:var(--sys)}
.nums{margin:0;font-size:12px;color:var(--muted)}
.key{margin:12px 0 0;font-size:11px;color:var(--muted)}
.k{display:inline-block;width:2px;height:10px;vertical-align:-1px;margin-right:4px}
.kn{background:var(--ink)}.ka{background:var(--sys)}
</style>
