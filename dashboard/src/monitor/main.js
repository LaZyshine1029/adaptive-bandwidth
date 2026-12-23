// 監控畫面（monitor.html）：只看「我們的系統」，用 SVG 畫場館拓撲，方便匯出做向量動畫
import { createApp } from "vue";
import Monitor from "./Monitor.vue";
import "../style.css";
import "./monitor.css";

document.documentElement.style.colorScheme = "dark";
createApp(Monitor).mount("#app");
