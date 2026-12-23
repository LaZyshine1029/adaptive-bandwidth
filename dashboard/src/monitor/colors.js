// SVG 直接寫死顏色值（不用 CSS 變數），匯出的 SVG 在 Figma / Illustrator / AE 裡顏色才會正確
export const C = {
  bg: "#0a0e16", panel: "#101722", line: "#1e2836", track: "#1a2330",
  ink: "#e8edf5", muted: "#8b97a9", dim: "#465266",
  in: "#3b9eff",   // 不能等（直播、串流、控制）
  el: "#ff8a3d",   // 可以等（下載、更新）
  ok: "#34d399", bad: "#ff4d5e", warn: "#fbbf24", def: "#6b7280",
  sys: "#a78bfa",  // 系統的決策
};
export const FONT = '"Noto Sans TC","PingFang TC","Microsoft JhengHei",system-ui,sans-serif';

export const STATUS = {
  ok: { color: C.ok, label: "順暢" },
  wait: { color: C.warn, label: "下載排隊" },
  bad: { color: C.bad, label: "卡住" },
  def: { color: C.def, label: "暫時降級" },
};

export const KIND = {
  raise: { color: C.in, label: "調高" },
  release: { color: C.muted, label: "釋出" },
  short: { color: C.warn, label: "取捨" },
  defer: { color: C.def, label: "降級" },
  ok: { color: C.ok, label: "保住" },
  bad: { color: C.bad, label: "卡住" },
  learn: { color: C.sys, label: "經驗" },
};

export const mmss = t => {
  t = Math.max(0, t);
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
};
