<script setup>
import { computed, ref } from "vue";
import { state, groupState, typeOf, polName } from "../composables/useSim.js";
import { ICONS } from "../icons.js";

const open = ref(new Set());
const toggle = g => { const s = new Set(open.value); s.has(g) ? s.delete(g) : s.add(g); open.value = s; };
const pct = v => Math.max(0, Math.min(100, v / (state.meta?.group_cap || 100) * 100)) + "%"; // 長條全長 = 每組上限

const groups = computed(() => {
  const m = state.meta;
  if (!m) return [];
  const out = [];
  m.devices.forEach((d, i) => {
    let g = out.find(x => x.name === d.group);
    if (!g) out.push(g = { name: d.group, ids: [] });
    g.ids.push(i);
  });
  return out;
});

const rows = computed(() => {
  const [a, b] = state.latest;
  if (!a || !b) return [];
  return groups.value.map(g => ({
    ...g,
    sides: [groupState(a, g.ids), groupState(b, g.ids)],
    devs: g.ids.map(i => ({
      name: state.meta.devices[i].name, type: typeOf(state.meta.devices[i].type),
      sides: [a, b].map(s => {
        const [d, , , u, , f] = s.dev[i];
        return { d, u, tag: f & 4 ? "降級" : f & 2 ? "優先照顧" : "可以等", bad: !!(f & 1) };
      }),
    })),
  }));
});
</script>

<template>
  <section class="panel">
    <h2>各組現在的狀況</h2>
    <p class="sub">長條全長 {{ state.meta?.group_cap }}M（每組網路孔上限）：<i class="sw in"></i>不能等 <i class="sw el"></i>可以等 <i class="mk"></i>需要。點一列看每台設備。</p>
    <div class="scroll">
      <table>
        <thead>
          <tr><th>組別</th><th>設備</th>
            <th v-for="s in [0, 1]" :key="s"><i class="dot" :class="s ? 'ours' : 'base'"></i> {{ polName(s) }}</th></tr>
        </thead>
        <tbody>
          <template v-for="r in rows" :key="r.name">
            <tr class="grp" :class="{ open: open.has(r.name) }" @click="toggle(r.name)">
              <th scope="row"><button class="exp" :aria-expanded="open.has(r.name)">{{ r.name }}</button></th>
              <td class="icons"><svg v-for="d in r.devs" :key="d.name" class="ic" viewBox="0 0 24 24" v-html="ICONS[d.type.icon]"></svg></td>
              <td v-for="(s, k) in r.sides" :key="k" :class="{ badcell: s.cls === 'bad' }">
                <div class="cell">
                  <div class="bar"><i class="in" :style="{ width: pct(s.uin) }"></i><i class="el" :style="{ width: pct(s.uel) }"></i><b :style="{ left: pct(s.need) }"></b></div>
                  <span class="num nums">{{ Math.round(s.used) }} / {{ Math.round(s.need) }}M</span>
                  <span class="chip" :class="s.cls">{{ s.label }}</span>
                </div>
              </td>
            </tr>
            <template v-if="open.has(r.name)">
              <tr v-for="d in r.devs" :key="d.name" class="dev">
                <td class="muted">{{ d.name }}</td>
                <td><span class="dn"><svg class="ic" viewBox="0 0 24 24" v-html="ICONS[d.type.icon]"></svg>{{ d.type.short }}</span></td>
                <td v-for="(s, k) in d.sides" :key="k" class="num">
                  {{ Math.round(s.u) }} / {{ Math.round(s.d) }}M · {{ s.tag }}<b v-if="s.bad" class="badtxt"> · ✕ 卡住</b>
                </td>
              </tr>
            </template>
          </template>
        </tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.scroll{overflow-x:auto}
table{width:100%;border-collapse:collapse;font-size:14px}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:middle}
thead th{font-size:13px;color:var(--muted);font-weight:600;white-space:nowrap}
.grp{cursor:pointer}
.grp:hover{background:var(--track)}
.exp{border:0;background:none;padding:0;min-height:32px;font-weight:800;font-size:15px}
.exp::after{content:" ▸";color:var(--muted);font-weight:400}
.grp.open .exp::after{content:" ▾"}
.icons{display:flex;gap:4px;color:var(--muted);border-bottom-width:0}
.grp .icons{border-bottom:1px solid var(--line)}
.cell{display:grid;grid-template-columns:minmax(80px,1fr) 7.5em auto;gap:8px;align-items:center}
.bar{position:relative;display:flex;height:10px;background:var(--track);border-radius:3px}
.bar i{display:block;height:100%}.bar .in{background:var(--in);border-radius:3px 0 0 3px}.bar .el{background:var(--el)}
.bar b{position:absolute;top:-3px;bottom:-3px;width:2px;margin-left:-1px;background:var(--ink)}
.nums{text-align:right;color:var(--muted);font-size:13px;white-space:nowrap}
.badcell{background:var(--badbg)}
.dev td{font-size:13px;background:color-mix(in srgb,var(--track) 50%,transparent)}
.dn{display:inline-flex;gap:6px;align-items:center}
.badtxt{color:var(--bad)}
.sw{display:inline-block;width:12px;height:9px;border-radius:2px;margin:0 2px 0 6px}
.sw.in{background:var(--in)}.sw.el{background:var(--el)}
.mk{display:inline-block;width:2px;height:12px;background:var(--ink);margin:0 4px 0 8px;vertical-align:-1px}
</style>
