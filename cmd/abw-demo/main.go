// abw-demo：展覽館頻寬分配的即時模擬 demo。
//
// 啟動時先用隨機的展覽日訓練經驗庫，然後提供網頁：左右並排比較兩種分配做法，
// 一秒一秒看每台設備的需求、分到的頻寬、實際用量，以及控制器的決策。
//
//	go run ./cmd/abw-demo            # http://localhost:8080
//	go run ./cmd/abw-demo -addr :9000
package main

import (
	"embed"
	"encoding/json"
	"flag"
	"fmt"
	"io/fs"
	"log"
	"net/http"
	"strconv"
	"time"

	"adaptive-bandwidth/internal/sim"
)

//go:embed web
var webFS embed.FS

const T = 600 // 每個情境 600 秒

type server struct {
	mem       *sim.Memory
	scenarios map[string]*sim.Scenario
}

func main() {
	addr := flag.String("addr", ":8080", "監聽位址")
	days := flag.Int("days", 15, "訓練經驗庫的天數")
	flag.Parse()

	start := time.Now()
	mem := sim.Train(*days, T)
	log.Printf("經驗庫訓練 %d 天（%.1f 秒）", mem.Days, time.Since(start).Seconds())
	for _, t := range sim.TypeList {
		if s, ok := mem.Sens[t.Key]; ok {
			log.Printf("  %-22s 被壓縮會卡頓 %3.0f%%  → 高優先=%v", t.Label, s*100, mem.IsSensitive(t.Key))
		}
	}
	s := &server{mem: mem.Frozen(), scenarios: map[string]*sim.Scenario{}}
	for k, spec := range sim.Scenarios {
		s.scenarios[spec.Key] = sim.Generate(spec.Groups, T, uint64(1000+k), spec.Desc)
	}

	web, _ := fs.Sub(webFS, "web")
	http.Handle("/", http.FileServer(http.FS(web)))
	http.HandleFunc("/api/info", s.info)
	http.HandleFunc("/api/stream", s.stream)
	log.Printf("開啟 http://localhost%s", *addr)
	log.Fatal(http.ListenAndServe(*addr, nil))
}

type typeInfo struct {
	sim.TypeSpec
	Elastic bool `json:"elastic"`
}

func (s *server) info(w http.ResponseWriter, r *http.Request) {
	var types []typeInfo
	for _, t := range sim.TypeList {
		types = append(types, typeInfo{t, t.Elastic()})
	}
	writeJSON(w, map[string]any{
		"venue_cap": sim.VenueCap, "group_cap": sim.GroupCap, "T": T,
		"scenarios": sim.Scenarios, "policies": sim.Policies, "types": types,
		"memory": map[string]any{"days": s.mem.Days, "sens": s.mem.Sens, "peak": s.mem.Peak},
		"params": sim.ParamSpecs, "defaults": sim.DefaultParams().UIValues(),
	})
}

// 傳給前端的一秒（數字四捨五入，減少傳輸量）
type sideTick struct {
	Dev       [][6]float64 `json:"dev"` // 需求, 不可延遲需求, 保證值, 用量, 不可延遲用量, 旗標(1卡頓 2高優先 4降級)
	Used      float64      `json:"used"`
	UsedIn    float64      `json:"used_in"`
	Bad       []string     `json:"bad"`
	Shortage  bool         `json:"shortage"`
	Events    []sim.Event  `json:"events"`
	Stats     sim.Stats    `json:"stats"`
	StutterAt int          `json:"stutter_now"`
}

func pack(t sim.Tick) sideTick {
	out := sideTick{Used: sim.Round1(t.Used), UsedIn: sim.Round1(t.UsedIn), Bad: t.BadGroups,
		Shortage: t.Shortage, Events: t.Events, Stats: t.Cumulative, StutterAt: len(t.BadGroups)}
	for _, d := range t.Dev {
		f := 0.0
		if d.Stutter {
			f += 1
		}
		if d.Prio {
			f += 2
		}
		if d.Deferred {
			f += 4
		}
		out.Dev = append(out.Dev, [6]float64{sim.Round1(d.Demand), sim.Round1(d.Inel), sim.Round1(d.Alloc),
			sim.Round1(d.Served), sim.Round1(d.ServedIn), f})
	}
	out.Stats.StreamOK = sim.Round1(out.Stats.StreamOK)
	out.Stats.Util = sim.Round1(out.Stats.Util)
	out.Stats.DLMbps = sim.Round1(out.Stats.DLMbps)
	out.Stats.VenueMbps = sim.Round1(out.Stats.VenueMbps)
	return out
}

// stream：SSE，左右兩種做法同步一秒一秒推送。
// 參數：scenario、left、right、from（從第幾秒開始）、speed（每秒播幾秒模擬，1～50），
// 以及可調整的規則（sim.ParamSpecs 的 key，介面上的單位；沒給的用預設值）
func (s *server) stream(w http.ResponseWriter, r *http.Request) {
	q := r.URL.Query()
	sc, ok := s.scenarios[q.Get("scenario")]
	if !ok {
		http.Error(w, "沒有這個情境", http.StatusBadRequest)
		return
	}
	from, _ := strconv.Atoi(q.Get("from"))
	speed, _ := strconv.Atoi(q.Get("speed"))
	speed = min(max(speed, 1), 50)
	pols := [2]sim.Policy{sim.PolicyByKey(q.Get("left")), sim.PolicyByKey(q.Get("right"))}
	params := sim.ParseParams(q.Get)
	engines := [2]*sim.Engine{sim.NewEngineWith(sc, pols[0], s.mem, params), sim.NewEngineWith(sc, pols[1], s.mem, params)}

	flusher, ok := w.(http.Flusher)
	if !ok {
		http.Error(w, "不支援串流", http.StatusInternalServerError)
		return
	}
	w.Header().Set("Content-Type", "text/event-stream")
	w.Header().Set("Cache-Control", "no-cache")
	send := func(event string, v any) bool {
		b, _ := json.Marshal(v)
		if _, err := fmt.Fprintf(w, "event: %s\ndata: %s\n\n", event, b); err != nil {
			return false
		}
		flusher.Flush()
		return true
	}

	var meta []map[string]any
	for i, e := range engines {
		meta = append(meta, map[string]any{"policy": pols[i], "prio_events": e.PrioEvents(), "prio": e.Prio()})
	}
	if !send("meta", map[string]any{"devices": sc.Devices, "T": sc.T, "desc": sc.Desc, "sides": meta,
		"venue_cap": params.VenueCap, "group_cap": params.GroupCap, "params": params.UIValues()}) {
		return
	}
	// 快轉到 from：略過的每一秒只送摘要（畫時間序列用）：[累計卡住組秒, 這一秒卡住組數, 不能等用量, 全場用量]
	var skipped [][2][4]float64
	for t := 0; t < min(from, sc.T); t++ {
		a, b := engines[0].Step(), engines[1].Step()
		skipped = append(skipped, [2][4]float64{summary(a), summary(b)})
	}
	if len(skipped) > 0 && !send("skip", skipped) {
		return
	}
	tick := time.NewTicker(time.Second / time.Duration(speed))
	defer tick.Stop()
	for !engines[0].Done() {
		select {
		case <-r.Context().Done():
			return
		case <-tick.C:
		}
		a, b := engines[0].Step(), engines[1].Step()
		if !send("tick", map[string]any{"t": a.T, "sides": [2]sideTick{pack(a), pack(b)}}) {
			return
		}
	}
	send("end", map[string]any{"t": sc.T})
}

func summary(t sim.Tick) [4]float64 {
	return [4]float64{float64(t.Cumulative.StutterS), float64(len(t.BadGroups)), sim.Round1(t.UsedIn), sim.Round1(t.Used)}
}

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	json.NewEncoder(w).Encode(v)
}
