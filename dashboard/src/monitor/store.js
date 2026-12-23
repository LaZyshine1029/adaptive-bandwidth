// 監控畫面共用的狀態：選到的攤位、每秒是否壅塞、壅塞開始的時間點（標在趨勢圖上）
// 壅塞 = 這一秒所有設備的需求加起來超過總頻寬（全部來自模擬資料，不另外編）
import { computed, reactive, watch } from "vue";
import { state } from "../composables/useSim.js";

// 這一秒的資料；切換情境時新的設備清單會先到，設備數對不上的舊資料先不用
export const curTick = computed(() => {
  const t = state.latest[1];
  return t && state.meta && t.dev.length === state.meta.devices.length ? t : null;
});

export const mon = reactive({ selected: "", congested: false, onsets: [] });

export const isCongested = tick =>
  !!tick && tick.dev.reduce((s, d) => s + d[0], 0) > (state.meta?.venue_cap || 500) + 0.5;

let prevT = -1, prev = false;
watch(() => state.t, t => {
  if (t < prevT) { mon.onsets = []; prev = false; } // 重新開始或往回跳
  prevT = t;
  if (t < 0) { mon.congested = false; return; } // 還沒有新情境的資料，不拿舊資料判斷
  const c = isCongested(curTick.value);
  if (c && !prev) mon.onsets = [...mon.onsets, t];
  prev = c;
  mon.congested = c;
});
