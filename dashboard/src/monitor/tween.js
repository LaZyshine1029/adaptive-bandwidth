// 數值過渡：資料每秒跳一次，畫面在 400ms 內補間過去（有「減少動態效果」設定時直接跳）
import { onBeforeUnmount, ref, watch } from "vue";

const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

export function useTween(source, ms = 400) {
  const shown = ref([]);
  let anim = 0;
  watch(source, to => {
    const from = to.map((v, i) => shown.value[i] ?? v);
    cancelAnimationFrame(anim);
    if (still) { shown.value = to; return; }
    const t0 = performance.now();
    const step = now => {
      const p = Math.min(1, (now - t0) / ms), e = 1 - (1 - p) ** 3;
      shown.value = to.map((v, i) => from[i] + (v - from[i]) * e);
      if (p < 1) anim = requestAnimationFrame(step);
    };
    anim = requestAnimationFrame(step);
  }, { immediate: true });
  onBeforeUnmount(() => cancelAnimationFrame(anim));
  return shown;
}

// 把數值換成格數：每格 unit Mbps；很小但不是 0 的值至少給 1 格才看得見
export function cellsOf(v, unit) {
  if (v <= 0.3) return 0;
  return Math.max(1, Math.round(v / unit));
}
