<script setup>
import { computed, ref, watch } from "vue";
import { state, applyParams } from "../composables/useSim.js";

// 草稿：拉滑桿不會馬上生效，按「套用」才從頭重跑
const draft = ref({});
watch(() => state.showSettings, open => { if (open) draft.value = { ...state.params }; });

const sections = computed(() => {
  const out = [];
  for (const s of state.info?.params || []) {
    let sec = out.find(x => x.name === s.section);
    if (!sec) out.push(sec = { name: s.section, items: [] });
    sec.items.push(s);
  }
  return out;
});
const def = k => state.info.defaults[k];
const isChanged = k => String(draft.value[k]) !== String(def(k));
const fmt = (s, v) => `${+(+v).toFixed(2)}${s.unit || ""}`;

function apply() { applyParams(draft.value); state.showSettings = false; }
function reset() { draft.value = { ...state.info.defaults }; }
</script>

<template>
  <div v-if="state.showSettings" class="scrim" @click.self="state.showSettings = false">
    <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="set-title" @keydown.esc="state.showSettings = false">
      <header>
        <h2 id="set-title">規則設定</h2>
        <button class="x" aria-label="關閉" @click="state.showSettings = false">✕</button>
      </header>
      <p class="muted intro">調整後按「套用」，兩種做法都會用新規則從頭重跑。每條規則的詳細說明在專案的 docs/rules.md。</p>
      <section v-for="sec in sections" :key="sec.name">
        <h3>{{ sec.name }}</h3>
        <div v-for="s in sec.items" :key="s.key" class="item" :class="{ changed: isChanged(s.key) }">
          <div class="top">
            <label :for="'p-' + s.key">{{ s.label }}</label>
            <b v-if="!s.options" class="num">{{ fmt(s, draft[s.key]) }}</b>
          </div>
          <select v-if="s.options" :id="'p-' + s.key" v-model="draft[s.key]">
            <option v-for="o in s.options" :key="o.value" :value="o.value">{{ o.label }}</option>
          </select>
          <input v-else :id="'p-' + s.key" type="range" :min="s.min" :max="s.max" :step="s.step" v-model.number="draft[s.key]">
          <p class="desc">{{ s.desc }}
            <span v-if="isChanged(s.key)" class="def">（預設：{{ s.options ? s.options.find(o => o.value === def(s.key))?.label : fmt(s, def(s.key)) }}）</span></p>
        </div>
      </section>
      <footer>
        <button @click="reset">恢復預設</button>
        <button class="primary" @click="apply">套用並重跑</button>
      </footer>
    </aside>
  </div>
</template>

<style scoped>
.scrim{position:fixed;inset:0;background:rgba(0,0,0,.35);z-index:20;display:flex;justify-content:flex-end}
.drawer{background:var(--panel);width:min(440px,100%);height:100%;overflow-y:auto;padding:18px 20px 0;display:flex;flex-direction:column;gap:6px;box-shadow:-8px 0 24px rgba(0,0,0,.2)}
header{display:flex;justify-content:space-between;align-items:center}
h2{font-size:20px;margin:0}
.x{border:0;background:none;font-size:18px}
.intro{font-size:13px;margin:0 0 6px}
h3{font-size:14px;margin:14px 0 4px;padding-bottom:4px;border-bottom:2px solid var(--ink)}
.item{padding:8px 0;border-bottom:1px solid var(--line)}
.item.changed label{color:var(--accent)}
.top{display:flex;justify-content:space-between;align-items:baseline;font-weight:600}
input[type=range]{width:100%;accent-color:var(--ink);min-height:36px}
select{width:100%;margin:6px 0}
.desc{font-size:13px;color:var(--muted);margin:2px 0 0}
.def{color:var(--accent)}
footer{position:sticky;bottom:0;background:var(--panel);display:flex;gap:10px;justify-content:flex-end;padding:12px 0 16px;margin-top:auto;border-top:1px solid var(--line)}
.primary{background:var(--ink);color:var(--panel);border-color:var(--ink);font-weight:700}
</style>
