// ECharts 畫在 canvas 上，要用實際的顏色值：從 CSS 變數讀出來，深淺色切換時更新
import { ref } from "vue";

const read = () => {
  const s = getComputedStyle(document.body);
  const v = k => s.getPropertyValue(k).trim();
  const probe = document.createElement("i");
  document.body.appendChild(probe);
  const resolve = k => { probe.style.color = `var(${k})`; return getComputedStyle(probe).color; };
  const out = { font: v("--font") };
  for (const k of ["ink", "muted", "line", "in", "el", "base", "ours", "bad"]) out[k] = resolve(`--${k}`);
  probe.remove();
  return out;
};

export const palette = ref({});
export function initTheme() {
  palette.value = read();
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { palette.value = read(); });
}
