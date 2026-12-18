package sim

import (
	"fmt"
	"math"
	"sort"
	"strings"
)

// 控制迴圈：每秒 量測 -> 估計需求 -> 分配 -> (下一秒) 執行。
// 控制器看得到的只有：每台設備實際用量、是否還想要更多、不可延遲流量有沒有卡頓。
// 真實需求在被限速時是看不到的。

const Severe = 0.05 // 卡頓超過 5% 時間的組別算「嚴重卡頓」

// Policy 是一種分配做法。
type Policy struct {
	Key       string `json:"key"`
	Label     string `json:"label"`
	Plain     string `json:"plain"` // 給一般觀眾看的名稱
	Desc      string `json:"desc"`
	Kind      string `json:"-"` // static / htb / dyncap / adaptive / evolve
	Admission bool   `json:"-"`
}

var Policies = []Policy{
	{"static", "A 靜態硬切", "固定切好", "每組固定分 500/12，用不完也不能借給別人", "static", false},
	{"htb", "B HTB 借用（現成技術）", "現成做法", "現在網路設備就做得到：每組固定一份，沒用完的借給別人，但不分輕重緩急", "htb", false},
	{"dyncap", "純動態上限", "只會調上限", "一直頂到上限就調高、用得少就調降；上限是硬限制，不能借", "dyncap", false},
	{"adaptive", "C 自適應", "會調整但不分輕重", "每秒依用量調整每台設備的頻寬，但不知道誰比較急", "adaptive", false},
	{"evolve", "D 演化-平分", "我們的系統（平分版）", "從經驗學會誰不能等：直播、攝影機先顧，下載晚一點沒關係；真的不夠時大家平分", "evolve", false},
	{"evolve_adm", "E 演化-保住部分", "我們的系統", "從經驗學會誰不能等：直播、攝影機先顧，下載晚一點沒關係；真的不夠時，先把一部分組完整顧好，不讓大家一起卡", "evolve", true},
}

func PolicyByKey(k string) Policy {
	for _, p := range Policies {
		if p.Key == k {
			return p
		}
	}
	return Policies[1]
}

// DevTick 是一台設備這一秒的狀態（Mbps）。
type DevTick struct {
	Demand   float64 `json:"d"`  // 需求（不可延遲 + 下載佇列，控制器看不到）
	Inel     float64 `json:"i"`  // 其中不可延遲的部分
	Alloc    float64 `json:"a"`  // 控制器設定的保證值 / 上限
	Served   float64 `json:"u"`  // 實際用量
	ServedIn float64 `json:"ui"` // 實際用量中不可延遲的部分
	Stutter  bool    `json:"s"`  // 卡頓
	Prio     bool    `json:"p"`  // 高優先
	Deferred bool    `json:"x"`  // admission 降級
}

// Stats 是到目前為止的累計指標。
type Stats struct {
	StutterS     int     `json:"stutter_s"`     // 卡頓組秒
	SevereGroups int     `json:"severe_groups"` // 嚴重卡頓組數
	Groups       int     `json:"groups"`
	StreamOK     float64 `json:"stream_ok"` // 不可延遲流量滿足率 %
	JobsDone     int     `json:"jobs_done"`
	JobsTotal    int     `json:"jobs_total"`
	JobMedianS   float64 `json:"job_median_s"` // 下載完成時間中位數（-1 = 無）
	DLMbps       float64 `json:"dl_mbps"`
	VenueMbps    float64 `json:"venue_mbps"`
	Util         float64 `json:"util"`
}

// Tick 是一秒的結果。
type Tick struct {
	T          int       `json:"t"`
	Dev        []DevTick `json:"dev"`
	Used       float64   `json:"used"`     // 全場用量
	UsedIn     float64   `json:"used_in"`  // 其中不可延遲
	BadGroups  []string  `json:"bad"`      // 這一秒卡頓的組
	Shortage   bool      `json:"shortage"` // 不可延遲需求 > 總頻寬
	Events     []Event   `json:"events"`
	Cumulative Stats     `json:"stats"`
}

// Event 是控制器的一個決策或觀察，Kind：learn / raise / release / short / defer / ok / bad。
type Event struct {
	Kind string `json:"kind"`
	Text string `json:"text"`
}

func ev(kind, format string, a ...any) Event { return Event{kind, fmt.Sprintf(format, a...)} }

// Result 是整個情境跑完的結果。
type Result struct {
	Stats
	Learn Learn `json:"learn"`
}

type job struct {
	start int
	left  float64
}

// Engine 一秒一秒地跑一個情境。
type Engine struct {
	sc       *Scenario
	pol      Policy
	p        Params
	mem      *Memory
	n        int
	groupOf  []string
	groups   []string
	rank     []int
	types    []string
	prio     []bool
	useMem   bool
	adaptive bool
	hardCap  bool

	alloc, est, seen []float64
	queues           [][]job
	t                int

	jobsTotal          int
	doneTimes          []int
	stutter            map[string]int
	inelNeed, inelGot  float64
	elGot, totalUsed   float64
	starved, complain  map[string]int
	peak               map[string]float64
	shortageS          int
	maxDeficit         float64
	prevWant, prevBad  []bool
	prevShort          bool
	prevDeferredGroups string
}

func NewEngine(sc *Scenario, pol Policy, mem *Memory) *Engine {
	return NewEngineWith(sc, pol, mem, DefaultParams())
}

// NewEngineWith 用自訂規則建立引擎。
func NewEngineWith(sc *Scenario, pol Policy, mem *Memory, p Params) *Engine {
	n := len(sc.Devices)
	e := &Engine{sc: sc, pol: pol, p: p, mem: mem, n: n,
		stutter: map[string]int{}, starved: map[string]int{}, complain: map[string]int{},
		peak: map[string]float64{}, prevWant: make([]bool, n), prevBad: make([]bool, n)}
	for _, d := range sc.Devices {
		e.groupOf = append(e.groupOf, d.Group)
		e.types = append(e.types, d.Type)
		if _, ok := e.stutter[d.Group]; !ok {
			e.groups = append(e.groups, d.Group)
			e.stutter[d.Group] = 0
		}
	}
	for _, g := range e.groupOf {
		for k, x := range e.groups {
			if x == g {
				e.rank = append(e.rank, k)
			}
		}
	}
	e.useMem = pol.Kind == "evolve" && mem != nil
	e.adaptive = pol.Kind == "adaptive" || pol.Kind == "evolve" || pol.Kind == "dyncap"
	e.hardCap = pol.Kind == "static" || pol.Kind == "dyncap"
	e.prio = make([]bool, n)
	for i := range e.prio {
		e.prio[i] = !e.useMem || mem.SensitiveAt(e.types[i], p.SensThreshold)
	}
	share := p.VenueCap / float64(len(e.groups))
	count := map[string]int{}
	for _, g := range e.groupOf {
		count[g]++
	}
	for _, g := range e.groupOf {
		e.alloc = append(e.alloc, share/float64(count[g]))
	}
	e.est = append([]float64{}, e.alloc...)
	e.seen = append([]float64{}, e.alloc...)
	e.queues = make([][]job, n)
	return e
}

func (e *Engine) Done() bool   { return e.t >= e.sc.T }
func (e *Engine) Prio() []bool { return e.prio }

// PrioEvents 說明經驗庫對每種類型的判斷（只有 evolve 有）。
func (e *Engine) PrioEvents() []Event {
	if !e.useMem {
		return nil
	}
	var out []Event
	seen := map[string]bool{}
	for i, ty := range e.types {
		if seen[ty] {
			continue
		}
		seen[ty] = true
		s, known := e.mem.Sens[ty]
		switch {
		case !known:
			out = append(out, ev("learn", "沒見過「%s」，先當作重要的設備照顧", Types[ty].Short))
		case e.prio[i]:
			out = append(out, ev("learn", "過去經驗：「%s」頻寬一少就會卡（%.0f%%）→ 優先照顧", Types[ty].Short, s*100))
		default:
			out = append(out, ev("learn", "過去經驗：「%s」慢一點沒關係（卡頓 %.0f%%）→ 不夠時先讓別人", Types[ty].Short, s*100))
		}
	}
	return out
}

// Step 跑一秒。
func (e *Engine) Step() Tick {
	sc, n, t := e.sc, e.n, e.t
	tick := Tick{T: t, Dev: make([]DevTick, n)}

	// 1) 這一秒各設備的需求（同組總和不超過交換器埠）
	inel, el := make([]float64, n), make([]float64, n)
	for i := 0; i < n; i++ {
		if sc.Jobs[i][t] > 0 {
			e.queues[i] = append(e.queues[i], job{t, sc.Jobs[i][t] * 8}) // MB -> Mbit
			e.jobsTotal++
		}
		inel[i] = sc.Inel[i][t]
		for _, q := range e.queues[i] {
			el[i] += q.left
		}
	}
	inel, el = GroupClip(inel, el, e.groupOf, e.p.GroupCap)
	demand := make([]float64, n)
	for i := range demand {
		demand[i] = inel[i] + el[i]
	}

	// 2) 實際能用多少（硬上限不能借，其他都是 work-conserving）
	var served []float64
	if e.hardCap {
		served = make([]float64, n)
		for i := range served {
			served[i] = min(demand[i], e.alloc[i])
		}
	} else {
		served = WorkConserve(e.alloc, demand, e.prio, e.groupOf)
	}
	prevAlloc := append([]float64{}, e.alloc...)

	// 3) 量測 + 估計
	bad := map[string]bool{}
	want := make([]bool, n)
	for i := 0; i < n; i++ {
		sIn := min(inel[i], served[i])
		sEl := served[i] - sIn
		x := sEl
		for x > 1e-9 && len(e.queues[i]) > 0 {
			q := &e.queues[i][0]
			take := min(x, q.left)
			q.left -= take
			x -= take
			if q.left <= 1e-9 {
				e.doneTimes = append(e.doneTimes, t-q.start+1)
				e.queues[i] = e.queues[i][1:]
			}
		}
		used := served[i]
		e.totalUsed += used
		e.inelNeed += inel[i]
		e.inelGot += sIn
		e.elGot += sEl
		badIn := inel[i] > 1.0 && sIn < e.p.StutterRatio*inel[i]
		if badIn {
			bad[e.groupOf[i]] = true
		}
		ty, d := e.types[i], demand[i]
		if d > 1.0 && used < 0.8*d {
			e.starved[ty]++
			if badIn {
				e.complain[ty]++
			}
		}
		wantMore := d > used*1.02
		want[i] = wantMore
		if !wantMore {
			e.peak[ty] = max(e.peak[ty], used)
		}
		tick.Dev[i] = DevTick{Demand: d, Inel: inel[i], Alloc: prevAlloc[i], Served: used, ServedIn: sIn,
			Stutter: badIn, Prio: e.prio[i]}
		tick.Used += used
		tick.UsedIn += sIn
		if !e.adaptive {
			continue
		}
		if wantMore {
			est := max(e.alloc[i], used) * (1 + e.p.Beta)
			if e.useMem {
				if pk, ok := e.mem.Peak[ty]; ok {
					est = max(est, pk)
				}
			}
			e.est[i] = min(est, e.p.GroupCap)
			// 被限速時看不到真實需求：保留之前量到的值，只稍微往上修，不跟著估計值暴衝
			e.seen[i] = min(e.p.GroupCap, max(e.seen[i], used*1.1))
		} else {
			e.seen[i] = used // 完整服務時，用量就是真實需求
			if used >= e.est[i] {
				e.est[i] = used
			} else {
				e.est[i] = (1-e.p.Decay)*e.est[i] + e.p.Decay*used
			}
		}
	}
	for _, g := range e.groups {
		if bad[g] {
			e.stutter[g]++
			tick.BadGroups = append(tick.BadGroups, g)
		}
	}

	// 4) 決定下一秒的保證值（高優先的設備在組內先拿到交換器埠的頻寬）
	var deferredGroups []string
	if e.adaptive {
		split := func(v []float64) []float64 {
			a, b := make([]float64, n), make([]float64, n)
			for i := range v {
				if e.prio[i] {
					a[i] = v[i]
				} else {
					b[i] = v[i]
				}
			}
			a, b = GroupClip(a, b, e.groupOf, e.p.GroupCap)
			out := make([]float64, n)
			for i := range out {
				out[i] = a[i] + b[i]
			}
			return out
		}
		need, req := make([]float64, n), make([]float64, n)
		for i := 0; i < n; i++ {
			need[i] = max(e.p.Floor, e.seen[i])
			req[i] = max(e.p.Floor, e.est[i], e.seen[i]) * (1 + e.p.Head)
		}
		need, req = split(need), split(req)
		rank := e.rank
		if e.p.Order == "rotate" { // 輪流降級：每 RotateEvery 秒把登記順序轉一格
			G := len(e.groups)
			shift := (t / max(1, int(e.p.RotateEvery))) % G
			rank = make([]int, n)
			for i, r := range e.rank {
				rank[i] = (r - shift + G) % G
			}
		}
		e.alloc = PriorityFill(req, e.prio, e.p.VenueCap, FillOpts{
			Admission: e.useMem && e.pol.Admission, Rank: rank, Need: need, NoSpread: e.hardCap,
			Floor: e.p.Floor, Light: e.p.LightGroup})
		if e.useMem {
			needHi := 0.0
			for i := 0; i < n; i++ {
				if e.prio[i] {
					needHi += need[i]
				}
			}
			if needHi > e.p.VenueCap {
				e.shortageS++
				e.maxDeficit = max(e.maxDeficit, needHi-e.p.VenueCap)
				tick.Shortage = true
			}
			if e.pol.Admission {
				dg := map[string]bool{}
				for i := 0; i < n; i++ {
					if e.prio[i] && e.alloc[i] < need[i]-1e-6 {
						tick.Dev[i].Deferred = true
						dg[e.groupOf[i]] = true
					}
				}
				for _, g := range e.groups {
					if dg[g] {
						deferredGroups = append(deferredGroups, g)
					}
				}
			}
			if tick.Shortage != e.prevShort {
				if tick.Shortage {
					tick.Events = append(tick.Events, ev("short", "不能等的流量需要 %.0fM，超過全場 %.0fM：只能取捨", needHi, e.p.VenueCap))
				} else {
					tick.Events = append(tick.Events, ev("ok", "不能等的流量回到 %.0fM 以內，不用再取捨", e.p.VenueCap))
				}
				e.prevShort = tick.Shortage
			}
		}
	}
	e.events(&tick, want, served, prevAlloc, deferredGroups)
	e.prevWant = want
	e.t++
	tick.Cumulative = e.stats()
	return tick
}

const maxEvents = 6

func (e *Engine) events(tick *Tick, want []bool, served, prevAlloc []float64, deferred []string) {
	if e.pol.Admission && e.useMem {
		key := strings.Join(deferred, "、")
		if key != e.prevDeferredGroups {
			if key == "" {
				tick.Events = append(tick.Events, ev("ok", "頻寬夠了：所有組都恢復正常"))
			} else {
				tick.Events = append(tick.Events, ev("defer", "頻寬真的不夠：先把其他組完整顧好，%s 暫時降級", key))
			}
			e.prevDeferredGroups = key
		}
	}
	for i, d := range e.sc.Devices {
		if len(tick.Events) >= maxEvents {
			break
		}
		bad := tick.Dev[i].Stutter
		if bad && !e.prevBad[i] {
			tick.Events = append(tick.Events, ev("bad", "%s 的%s卡住了：需要 %.0fM，只拿到 %.0fM", d.Name, Types[d.Type].Short, tick.Dev[i].Inel, tick.Dev[i].ServedIn))
		}
		e.prevBad[i] = bad
		if !e.adaptive {
			continue
		}
		if want[i] && !e.prevWant[i] && e.alloc[i] > prevAlloc[i]+1 {
			tick.Events = append(tick.Events, ev("raise", "%s 的%s不夠用（%.0fM）→ 調高到 %.0fM", d.Name, Types[d.Type].Short, served[i], e.alloc[i]))
		} else if !want[i] && e.prevWant[i] && prevAlloc[i]-e.alloc[i] > 10 {
			tick.Events = append(tick.Events, ev("release", "%s 的%s用量降到 %.0fM → 把多的頻寬還給大家", d.Name, Types[d.Type].Short, served[i]))
		}
	}
	if len(tick.Events) > maxEvents {
		tick.Events = tick.Events[:maxEvents]
	}
}

func (e *Engine) stats() Stats {
	T := float64(max(e.t, 1))
	s := Stats{Groups: len(e.groups), JobsDone: len(e.doneTimes), JobsTotal: e.jobsTotal,
		DLMbps: e.elGot / T, VenueMbps: e.totalUsed / T, Util: 100 * e.totalUsed / T / e.p.VenueCap,
		StreamOK: 100, JobMedianS: -1}
	for _, g := range e.groups {
		s.StutterS += e.stutter[g]
		if float64(e.stutter[g]) > Severe*float64(e.sc.T) {
			s.SevereGroups++
		}
	}
	if e.inelNeed > 0 {
		s.StreamOK = 100 * e.inelGot / e.inelNeed
	}
	if k := len(e.doneTimes); k > 0 {
		d := append([]int{}, e.doneTimes...)
		sort.Ints(d)
		if k%2 == 1 {
			s.JobMedianS = float64(d[k/2])
		} else {
			s.JobMedianS = float64(d[k/2-1]+d[k/2]) / 2
		}
	}
	return s
}

// Result 回傳目前為止的結果與學習資料。
func (e *Engine) Result() Result {
	return Result{Stats: e.stats(), Learn: Learn{Starved: e.starved, Complain: e.complain, Peak: e.peak,
		ShortageS: e.shortageS, MaxDeficit: e.maxDeficit}}
}

// Simulate 跑完整個情境。
func Simulate(sc *Scenario, pol Policy, mem *Memory) Result {
	e := NewEngine(sc, pol, mem)
	for !e.Done() {
		e.Step()
	}
	return e.Result()
}

// Round1 四捨五入到小數 1 位（給 JSON 輸出用）。
func Round1(x float64) float64 { return math.Round(x*10) / 10 }
