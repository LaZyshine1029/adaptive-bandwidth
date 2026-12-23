<script setup>
import { state, restart, togglePlay, setSpeed, seek, changedCount } from "../composables/useSim.js";

function pickScenario(k) { state.scenario = k; restart(); }
</script>

<template>
  <header class="bar">
    <div class="title">
      <h1>展覽館頻寬分配 Dashboard</h1>
      <p class="muted">12 組攤位共用 500M。左右兩種做法跑同一份模擬流量，即時比較。</p>
    </div>
    <div class="row" v-if="state.info">
      <div class="seg" role="tablist" aria-label="情境">
        <button v-for="s in state.info.scenarios" :key="s.key" role="tab"
          :aria-selected="s.key === state.scenario" @click="pickScenario(s.key)">{{ s.short }}</button>
      </div>
      <a class="tomon" href="/monitor.html">監控畫面 →</a>
      <button class="rules" @click="state.showSettings = true">規則設定<span v-if="changedCount()" class="badge">已改 {{ changedCount() }} 項</span></button>
      <div class="cmp">
        <label><i class="dot base"></i>
          <select v-model="state.left" @change="restart" aria-label="比較基準">
            <option v-for="p in state.info.policies" :key="p.key" :value="p.key">{{ p.plain }}</option>
          </select></label>
        <span class="muted">對比</span>
        <label><i class="dot ours"></i>
          <select v-model="state.right" @change="restart" aria-label="我們的做法">
            <option v-for="p in state.info.policies" :key="p.key" :value="p.key">{{ p.plain }}</option>
          </select></label>
      </div>
    </div>
  </header>
  <div class="row player">
      <button class="play" :aria-label="state.playing ? '暫停' : '播放'" @click="togglePlay">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="state.playing ? 'M7 5h3v14H7zM14 5h3v14h-3z' : 'M8 5v14l11-7z'"/></svg>
      </button>
      <input type="range" min="0" :max="state.T - 1" :value="Math.max(0, state.t)" aria-label="時間軸"
        @change="e => seek(+e.target.value)">
      <span class="clock num"><b>{{ state.t + 1 }}</b> / {{ state.T }} 秒</span>
      <div class="seg small" aria-label="播放速度">
        <button v-for="v in [1, 5, 20]" :key="v" :aria-pressed="state.speed === v" @click="setSpeed(v)">{{ v }}×</button>
      </div>
  </div>
</template>

<style scoped>
.bar{background:var(--panel);border-top:6px solid var(--accent);padding:14px max(3vw,16px) 6px;display:grid;gap:10px}
.player{background:var(--panel);border-bottom:1px solid var(--line);padding:8px max(3vw,16px);position:sticky;top:0;z-index:5}
h1{font-size:clamp(22px,3vw,30px);line-height:1.1;font-weight:800;font-stretch:110%;margin:0}
.title p{margin:2px 0 0;font-size:14px}
.row{display:flex;flex-wrap:wrap;gap:10px 18px;align-items:center}
.seg{display:flex;flex-wrap:wrap}
.seg button{border-radius:0;margin-left:-1px;font-weight:600}
.seg button:first-child{border-radius:8px 0 0 8px;margin-left:0}.seg button:last-child{border-radius:0 8px 8px 0}
.seg button[aria-selected=true],.seg button[aria-pressed=true]{background:var(--ink);color:var(--panel);border-color:var(--ink)}
.tomon{font-weight:700;color:var(--ours);text-decoration:none}
.rules{font-weight:700;display:inline-flex;align-items:center;gap:8px}
.badge{font-size:12px;background:var(--accent);color:#fff;border-radius:10px;padding:0 8px}
.cmp{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.cmp label{display:flex;align-items:center;gap:6px}
.player input{flex:1 1 240px;accent-color:var(--ink);min-height:40px}
.play{width:44px;height:44px;border-radius:50%;padding:0;background:var(--ink);border-color:var(--ink);display:grid;place-items:center}
.play svg{width:20px;height:20px;fill:var(--panel)}
.clock{color:var(--muted);white-space:nowrap}.clock b{font-size:20px;color:var(--ink)}
@media(max-width:899px){.player{position:static}}
</style>
