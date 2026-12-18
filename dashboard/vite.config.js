import { defineConfig } from "vite";
import vue from "@vitejs/plugin-vue";

// 開發：npm run dev（http://localhost:5173），/api 轉給 Go 伺服器（go run ./cmd/abw-demo，:8080）
// 打包：npm run build，輸出到 Go 嵌入的目錄，go build 後就是單一執行檔
export default defineConfig({
  plugins: [vue()],
  // host: true = 聽所有網卡；WSL 裡只聽 127.0.0.1 的話，Windows 的瀏覽器連不進來
  server: { host: true, proxy: { "/api": "http://localhost:8080" } },
  build: { outDir: "../cmd/abw-demo/web", emptyOutDir: true, chunkSizeWarningLimit: 1200 },
});
