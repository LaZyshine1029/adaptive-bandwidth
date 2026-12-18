# adaptive-bandwidth：自適應頻寬分配 + 自我演化 demo

情境：一個展覽館共用 500M，裡面約 12 組，每組有 1～多台設備（電腦或機器：攝影機、機器人、感測器……），
每台設備的流量特性不同，需求還會隨時變化。目標是讓頻寬依實際需求自動流動，並從經驗中學會「壅塞時該保誰」。

目前全部用**假資料**模擬，只用 Python 標準庫，不需要安裝任何套件。

## Demo Dashboard（Go + Vue）

後端是 Go（模擬核心與 API，只用標準函式庫），前端是 Vue 3 + Vite + ECharts（`dashboard/`）。
打包好的前端已經放在 `cmd/abw-demo/web/` 並嵌入 Go 執行檔，**只想看 demo 不需要 Node.js**：

```bash
go run ./cmd/abw-demo        # 開啟 http://localhost:8080
go test ./...                # 單元測試 + 和 Python 版的一致性測試
```

改前端時：

```bash
go run ./cmd/abw-demo                  # 終端機 1：後端 :8080
cd dashboard && npm install && npm run dev   # 終端機 2：http://localhost:5173（/api 自動轉給後端）
npm run build                          # 改完後打包進 cmd/abw-demo/web/，再 go build
```

畫面：關鍵指標（現在卡住幾組、累計卡住時間、不能等流量滿足率、全場用量、下載完成）、每秒卡住組數、
頻寬用在哪裡（不能等 / 可以等）、系統從經驗學到的、各組比較表（可展開看設備）、可篩選的決策紀錄。

## Python 版（參考實作、Mininet 實驗）


需要 Python 3.8 以上。

```bash
python3 gen_fake_data.py              # 產生情境假資料 -> data/scenarios/*.csv
python3 run_scenarios.py              # 訓練經驗庫 + 比較各策略 -> results/results.csv, data/memory.json
python3 -m unittest discover tests    # 單元測試
python3 plot_trace.py                 # 逐秒圖：動態上限 vs HTB 借用 -> results/dyncap_trace.html
```

### Mininet 實測（需要 root）

用 Mininet 虛擬出外網主機、交換器與每台設備，在出口設真的 `tc` HTB（500M），用 iperf3 送真實流量，
比較不管理 / B / D / E。要用系統的 Python（有 mininet 模組）：

```bash
sudo /usr/bin/python3 lab/htb_lab.py                         # 情境 3
sudo /usr/bin/python3 lab/htb_lab.py --scenario 4_overload   # 情境 4
sudo mn -c                                                   # 中途中斷時清理
```

專案的背景、設計決策與下一步，記錄在 `CLAUDE.md`。

## 架構

```
展覽館 500M
 ├─ G1（交換器埠上限 100M）── 電腦、機器人……
 ├─ G2 ── 電腦
 ├─ ...
 └─ G12 ── 感測器 x3
```

頻寬依**設備**分配（實際上可用 IP 分類），同組設備共用交換器埠，報表依**組別**統計。
每秒執行一次：**量測 → 估計需求 → 分配 → 執行**

| 檔案 | 內容 |
|---|---|
| `abw/traffic.py` | 設備類型（電腦/機器）、情境、假資料產生、CSV 讀寫 |
| `abw/allocator.py` | max-min 公平分配、組內上限、優先權分配、整組保住（admission）、即時借用（類似 HTB） |
| `abw/controller.py` | 控制迴圈與各項指標 |
| `abw/evolve.py` | 經驗庫：各設備類型的敏感度與高峰、容量缺口紀錄、給管理者的建議 |
| `abw/tcplan.py` | 把分配結果轉成 `tc` HTB 指令（組別 class → 設備 class，依目的 IP 分類） |
| `lab/htb_lab.py` | Mininet 實驗：真的 HTB + iperf3 流量 |

## 策略

| 代號 | 策略 | 說明 |
|---|---|---|
| A | 靜態硬切 | 每組固定 500/12 ≈ 41.7M，組內設備平分，用不完也不能借 |
| B | HTB 借用 | 固定保證值，閒置的頻寬即時借給別人（Linux `tc` HTB 已經做得到） |
| C | 自適應 | B 再加上：依觀察動態調整每台設備的保證值 |
| D | 演化-平分 | C 再加上：經驗庫學到的優先權（不可延遲流量先保） |
| E | 演化-保住部分 | D 再加上：真的不夠時，整組完整保住一部分組別，不讓所有人一起卡 |

## 「大家都要 100M」怎麼辦

總需求 > 總容量時，沒有演算法能變出頻寬，只能把損失降到最低：

1. **分辨誰能等**：串流、機器人控制不能等，下載可以晚一點完成，壅塞時讓下載讓路（情境 3）。
   同一組裡的設備也分開處理：機器人照保，同組的大量下載讓路。
2. **保底**：低優先的設備也有最低頻寬，不會完全斷線。
3. **真的不夠時要取捨**：大家平分 → 全部一起卡；或整組保住一部分組別（情境 4）。
   只需要幾 M 的輕量組不論順序都先保，大組再依登記順序。
4. **記錄缺口**：自動統計缺多少、缺多久，作為擴充頻寬或錯開展示時段的依據。

## 已知限制 / 下一步

- 目前每台設備只有一種流量類型。實際上同一台電腦可能同時在串流和下載，需要依 flow 分類（DSCP、port）。
- 上傳和下載當成共用同一個 500M。實際網路是雙向的，上下行各自有頻寬。
- 卡頓回饋是模擬出來的。實際上要用延遲、封包遺失或重傳率，或是應用程式主動回報。
- 「保住部分」目前依登記順序決定保誰（輕量組除外），之後可以改成組別事先申報優先級，或輪流降級。
- 下一步：加上即時視覺化介面 → 改用 Mininet 或實機 `tc` 實際跑流量。
