// 和 Go 伺服器連線：/api/info 取得情境、做法、經驗庫；/api/stream（SSE）每秒推送兩種做法的結果。
// 暫停、跳轉、調速度都是重新連線（from = 從第幾秒開始）。
import { reactive, shallowRef, triggerRef } from "vue";

export const state = reactive({
  info: null, meta: null, error: "",
  scenario: "3_all_100", left: "htb", right: "evolve_adm",
  speed: 5, playing: false, t: -1, T: 600,
  params: {}, // 目前套用的規則（介面上的單位）
  showSettings: false,
  latest: [null, null], // 最新一秒的完整資料（每側）
});
// 時間序列：hist[side][t] = [累計卡住組秒, 這一秒卡住組數, 不能等用量, 全場用量]
export const hist = shallowRef([[], []]);
export const events = shallowRef([]); // {t, side, kind, text}

let es = null;

export async function init() {
  try {
    state.info = await (await fetch("/api/info")).json();
    state.params = { ...state.info.defaults, ...loadParams() };
    restart();
  } catch {
    state.error = "連不到模擬伺服器：請先執行 go run ./cmd/abw-demo";
  }
}

export function restart() {
  hist.value = [[], []];
  events.value = [];
  state.t = -1;
  connect(0);
}

export function connect(from) {
  if (es) es.close();
  hist.value = hist.value.map(h => h.slice(0, from));
  events.value = events.value.filter(e => e.t <= from);
  const q = new URLSearchParams({ scenario: state.scenario, left: state.left, right: state.right, from, speed: state.speed, ...state.params });
  es = new EventSource("/api/stream?" + q);
  state.playing = true;
  es.addEventListener("meta", e => {
    const m = JSON.parse(e.data);
    state.meta = m;
    state.T = m.T;
    if (from === 0) {
      const ev = [];
      m.sides.forEach((s, side) => (s.prio_events || []).forEach(x => ev.push({ t: 0, side, ...x })));
      events.value = ev;
    }
  });
  es.addEventListener("skip", e => {
    JSON.parse(e.data).forEach((pair, t) => { hist.value[0][t] = pair[0]; hist.value[1][t] = pair[1]; });
    triggerRef(hist);
  });
  es.addEventListener("tick", e => onTick(JSON.parse(e.data)));
  es.addEventListener("end", stop);
}

function onTick(m) {
  state.t = m.t;
  const ev = [];
  m.sides.forEach((s, side) => {
    hist.value[side][m.t] = [s.stats.stutter_s, s.stutter_now, s.used_in, s.used];
    (s.events || []).forEach(x => ev.push({ t: m.t + 1, side, ...x }));
  });
  state.latest = m.sides;
  triggerRef(hist);
  if (ev.length) events.value = [...events.value, ...ev].slice(-600);
}

export function stop() {
  if (es) es.close();
  es = null;
  state.playing = false;
}

export function togglePlay() {
  if (state.playing) stop();
  else if (state.t >= state.T - 1) restart();
  else connect(state.t + 1);
}

export function setSpeed(v) {
  state.speed = v;
  if (state.playing) connect(state.t + 1);
}

export function seek(t) { connect(t); }

export const typeOf = k => state.info?.types.find(x => x.key === k) || { short: k, icon: "pc", elastic: false };
export const polName = side => state.meta?.sides[side].policy.plain || "";

// 一組在這一秒的狀態
export function groupState(sideTick, ids) {
  let need = 0, uin = 0, uel = 0, bad = false, def = false, wait = false;
  for (const i of ids) {
    const [d, , , u, ui, f] = sideTick.dev[i];
    need += d; uin += ui; uel += u - ui;
    bad ||= !!(f & 1); def ||= !!(f & 4); wait ||= d - u > 1;
  }
  const st = def ? ["def", "降級"] : bad ? ["bad", "卡住"] : wait ? ["wait", "下載排隊"] : ["ok", "順暢"];
  return { need, uin, uel, used: uin + uel, bad, cls: st[0], label: st[1] };
}

// 規則設定：套用後從頭重跑；記在瀏覽器裡，下次打開還在
const KEY = "abw-params";
function loadParams() {
  try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; }
}
export function applyParams(p) {
  state.params = { ...p };
  try { localStorage.setItem(KEY, JSON.stringify(p)); } catch { /* 無法儲存也沒關係 */ }
  restart();
}
export const changedCount = () => state.info
  ? Object.keys(state.info.defaults).filter(k => String(state.params[k]) !== String(state.info.defaults[k])).length : 0;
