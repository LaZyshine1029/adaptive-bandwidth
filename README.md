# adaptive-bandwidth：展覽館頻寬分配 demo

模擬一個展覽館：約 12 組攤位、每組 1～多台設備（電腦、攝影機、機器人、感測器），共用 500M 對外頻寬。
重點是**線路塞住時誰該讓路**：可以等的下載先讓，不能等的直播和遠端控制要保住；真的不夠時，整組保住一部分攤位，不讓所有人一起卡。
所有結果都和現成的 Linux `tc` HTB 比較。

**目前定位**：這是一個可以展示的 demo，用來說明頻寬分配的概念、現成工具做到哪裡、我們的做法差在哪裡。
「自適應＋自我演化」已經不是專題主軸；專題方向還在討論，討論紀錄見 [`docs/discussion.md`](docs/discussion.md)。

資料全部是**假資料**。

## 快速開始：啟動 dashboard

需要 **Go 1.23 以上**。打包好的前端已經放在 `cmd/abw-demo/web/`，並嵌入 Go 執行檔，所以**只看 demo 不需要 Node.js**。

```bash
go run ./cmd/abw-demo
```

啟動時會先用假資料訓練 15 天的經驗庫（幾秒鐘），接著開啟：

| 網址 | 畫面 |
|---|---|
| http://localhost:8080 | **比較 dashboard**：現成做法和我們的做法並排，同時播放 |
| http://localhost:8080/monitor.html | **監控畫面**：給人 demo 用，一頁式 1920×1080，只看我們的做法 |

可用的參數：

```bash
go run ./cmd/abw-demo -addr :9090   # 換監聽位址（預設 :8080）
go run ./cmd/abw-demo -days 30      # 換訓練天數（預設 15）
```

在 WSL 裡執行時，Windows 的瀏覽器直接開 `http://localhost:8080` 就可以。

### 比較 dashboard（`/`）

- 上方選情境（一般展覽、一組要 80M、12 組都要 100M、真的不夠），以及要比較的兩種做法。
- 關鍵指標：現在卡住幾組、累計卡住時間、不能等流量的滿足率、全場用量、下載完成量。
- 圖表：每秒卡住組數、頻寬用在哪裡（不能等／可以等）、系統學到的敏感度。
- 各組比較表（點開看每台設備），以及可篩選的決策紀錄。
- 右上「規則設定」可以調整 11 項參數，說明見 [`docs/rules.md`](docs/rules.md)。

### 監控畫面（`/monitor.html`）

- 風格參考 btop：等寬字、細框線、分格長條。
- 頂部：一句白話狀態，例如「全部順暢」「頻寬不足，已優先保住不能等的流量」，加上總用量、不能等流量滿足率、累計卡住。
- 全場頻寬條：500 Mbps 切成 100 格。藍色是不能等、橘色是可以等、暗格是閒置。
- 各攤位長條：每格 2 Mbps，黃色暗格代表「需要但沒拿到」。點攤位可以看每台設備拿到、需要、保證多少。
- 右側：最近 2 分鐘的用量直條，以及最近 4 筆系統決策。
- **匯出 SVG**：把當下的畫面存成向量檔，可以拿到 Figma、Illustrator、After Effects 使用。
- **展示模式**：全螢幕、隱藏控制列、播完自動重播，錄影用。按 Esc 離開，空白鍵播放／暫停。

## 修改前端

前端是 Vue 3 + Vite + ECharts（`dashboard/`），需要 Node.js。

```bash
go run ./cmd/abw-demo                         # 終端機 1：後端 :8080
cd dashboard && npm install && npm run dev    # 終端機 2：http://localhost:5173（/api 自動轉給後端）
npm run build                                 # 改完後打包到 cmd/abw-demo/web/
```

- `npm run build` 的輸出 `cmd/abw-demo/web/` 要一起提交進 git，沒有 Node.js 的人才能直接 `go run`。
- Vite 設了 `server.host: true`，WSL 裡的開發伺服器才連得到 Windows 的瀏覽器。

## 測試

```bash
go test ./...                         # Go 單元測試 + 和 Python 版的一致性測試
python3 -m unittest discover tests    # Python 單元測試
python3 tools/parity_expected.py      # 改演算法後，重新產生一致性測試的預期值
```

## Python 版與 Mininet 實驗

Python 版（`abw/`）是參考實作和研究腳本，只用標準函式庫，需要 Python 3.8 以上。

```bash
python3 gen_fake_data.py      # 產生情境假資料 -> data/scenarios/*.csv
python3 run_scenarios.py      # 比較各種做法 -> results/results.csv
python3 plot_trace.py         # 逐秒圖 -> results/dyncap_trace.html
```

Mininet 實測會在虛擬網路的出口設真的 `tc` HTB（500M），用 iperf3 送真實流量。需要 root，而且要用系統的 Python：

```bash
sudo /usr/bin/python3 lab/htb_lab.py                         # 情境 3
sudo /usr/bin/python3 lab/htb_lab.py --scenario 4_overload   # 情境 4
sudo mn -c                                                   # 中途中斷時清理
```

## 做法比較

| 代號 | 做法 | 說明 |
|---|---|---|
| A | 靜態硬切 | 每組固定 500/12 ≈ 41.7M，用不完也不能借 |
| B | HTB 借用 | 固定保證值，閒置的頻寬即時借給別人（Linux `tc` HTB 本來就做得到） |
| C | 每秒調整保證值 | B 再加上依用量調整每台設備的保證值 |
| D | 不能等的先保 | C 再加上：依「被壓縮時會不會卡」排優先，下載讓路 |
| E | 整組保住一部分 | D 再加上：連不能等的都不夠時，完整保住一部分攤位，其他暫時降級 |

程式裡的名稱：C = `adaptive`、D = `evolve`、E = `evolve_adm`，另有只靠「頂到上限就調高」的 `dyncap`。

### 目前的結果

| 情境 | B HTB 借用 | D | E |
|---|---|---|---|
| 一般展覽、一組要 80M | 0 卡頓 | 0 | 0 |
| 12 組都要約 100M（4 組直播＋8 組下載） | 4 組嚴重卡頓 | **0 組** | 0 組 |
| 8 組 90M 直播，總量不夠 | 8 組卡頓 | 8 組 | **3 組** |

Mininet 用真的 `tc` HTB 實測，結論和模擬一致：12 組都要 100M 時，HTB 平分只讓直播拿到需要的 47%，比完全不管理（80%）還差。

## 已知限制

- **還沒和 CAKE、也還沒和「網管手動設優先權」比較。** 目前只和 HTB 平分比，對照組偏弱。
- demo 依設備類型學習，等於事先知道誰是下載；真實網路裡只看得到每個 IP 的流量。
- 每台設備只有一種流量。實際上同一台電腦可能一邊直播一邊下載。
- 上傳和下載當成共用同一個 500M。實際上兩個方向各自有頻寬，而且下載方向在閘道器很難管。
- 卡頓是模擬出來的：不能等的流量拿到不到需要的 90%，就算卡頓。

## 檔案結構

| 位置 | 內容 |
|---|---|
| `cmd/abw-demo/` | Go 伺服器：訓練經驗庫、提供 `/api/stream`（SSE），內嵌打包好的前端 |
| `internal/sim/` | Go 模擬核心：流量（`traffic.go`）、分配演算法（`allocator.go`）、每秒流程（`engine.go`）、經驗庫（`memory.go`）、可調參數（`params.go`） |
| `dashboard/` | Vue 前端：比較 dashboard（`src/`）與監控畫面（`src/monitor/`） |
| `abw/` | Python 參考實作；`tcplan.py` 把分配結果轉成 `tc` 指令 |
| `lab/` | Mininet 實驗：`htb_lab.py`（靜態，已實跑）、`dynamic_lab.py`（每秒調整，已寫好、還沒實跑） |
| `data/scenarios/` | 情境假資料（CSV） |
| `docs/` | 討論紀錄、常見問題、規則說明、路線圖 |

## 文件

| 文件 | 內容 |
|---|---|
| [`docs/discussion.md`](docs/discussion.md) | **專題方向討論**：問題在不同環境成不成立、bufferbloat、現成工具、極端情況、逢甲校園網路 |
| [`docs/faq.md`](docs/faq.md) | demo 時可能被問的問題 |
| [`docs/rules.md`](docs/rules.md) | 分配規則與 11 項可調參數 |
| [`docs/roadmap.md`](docs/roadmap.md) | 目前狀態與下一步 |
| `CLAUDE.md` | 開發背景、做過的決策與測試發現 |
