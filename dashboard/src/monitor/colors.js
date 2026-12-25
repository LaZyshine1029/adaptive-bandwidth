// 監控畫面的配色（參考 btop、Grafana 深色主題）。SVG 直接寫死顏色值，匯出的 SVG 顏色才正確。
// 顏色只有一種意思：藍 = 不能等、橘 = 可以等、黃 = 被限速、紅 = 卡住；正常用灰色。
export const C = {
  bg: "#0E1116", panel: "#161B22", line: "#262C36", frame: "#323A47", grid: "#1F2630", idle: "#2A313C",
  ink: "#E6EAF0", muted: "#8B95A5",
  in: "#4C9AFF", el: "#F2994A", warn: "#F5C542", bad: "#F0524F",
};
// 等寬字（btop 風格）；中文字會自動落到 Noto Sans TC／微軟正黑體
export const FONT = '"Cascadia Mono","JetBrains Mono",Consolas,"Noto Sans TC","Microsoft JhengHei",monospace';

// 攤位狀態（groupState 的 cls）
export const STATUS = {
  ok: { color: C.muted, label: "正常" },
  wait: { color: C.warn, label: "被限速" },
  bad: { color: C.bad, label: "卡住" },
  def: { color: C.bad, label: "暫時降級" },
};

// 決策種類：只有卡住、降級用紅，取捨用黃，其他用灰（藍橘保留給流量類型）
export const KIND = {
  raise: { color: C.muted, label: "調高", act: "調高保證值" },
  release: { color: C.muted, label: "釋出", act: "把多的頻寬還給大家" },
  short: { color: C.warn, label: "取捨", act: "開始取捨" },
  defer: { color: C.bad, label: "降級", act: "整組暫時降級" },
  ok: { color: C.muted, label: "恢復", act: "恢復正常分配" },
  bad: { color: C.bad, label: "卡住", act: "已標記卡住" },
  learn: { color: C.muted, label: "經驗", act: "依經驗設定優先順序" },
};

export const mmss = t => {
  t = Math.max(0, t);
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}`;
};
