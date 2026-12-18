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

const (
	Severe = 0.05 // 卡頓超過 5% 時間的組別算「嚴重卡頓」
	beta   = 0.5  // 頂到上限時估計值放大倍數
	head   = 0.2  // 保證值預留的緩衝
)

// Policy 是一種分配做法。
type Policy struct {
	Key       string `json:"key"`
	Label     string `json:"label"`
	Desc      string `json:"desc"`
	Kind      string `json:"-"` // static / htb / dyncap / adaptive / evolve
	Admission bool   `json:"-"`
}

var Policies = []Policy{
	{"static", "A 靜態硬切", "每組固定 500/組數，組內設備平分，用不完也不能借", "static", false},
	{"htb", "B HTB 借用（現成技術）", "固定保證值，閒置的頻寬即時借給別人；大家同優先", "htb", false},
	{"dyncap", "純動態上限", "一直頂到上限就調高、用得少就調降；上限是硬限制，不能借", "dyncap", false},
	{"adaptive", "C 自適應", "B + 依觀察每秒調整每台設備的保證值", "adaptive", false},
	{"evolve", "D 演化-平分", "C + 經驗庫學到的優先權：被壓會卡的先保，下載讓路", "evolve", false},
	{"evolve_adm", "E 演化-保住部分", "D + 真的不夠時整組完整保住一部分組別，不讓大家一起卡", "evolve", true},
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
	Events     []string  `json:"events"`
	Cumulative Stats     `json:"stats"`
}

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
	n := len(sc.Devices)
	e := &Engine{sc: sc, pol: pol, mem: mem, n: n,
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
		e.prio[i] = !e.useMem || mem.IsSensitive(e.types[i])
	}
	share := VenueCap / float64(len(e.groups))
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
func (e *Engine) PrioEvents() []string {
	if !e.useMem {
		return nil
	}
	var out []string
	seen := map[string]bool{}
	for i, ty := range e.types {
		if seen[ty] {
			continue
		}
		seen[ty] = true
		s, known := e.mem.Sens[ty]
		switch {
		case !known:
			out = append(out, fmt.Sprintf("經驗庫：沒見過「%s」，先當作重要 → 高優先", Types[ty].Label))
		case e.prio[i]:
			out = append(out, fmt.Sprintf("經驗庫：「%s」被壓縮時 %.0f%% 會卡頓 → 高優先", Types[ty].Label, s*100))
		default:
			out = append(out, fmt.Sprintf("經驗庫：「%s」被壓縮時 %.0f%% 會卡頓 → 低優先，壅塞時讓路", Types[ty].Label, s*100))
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
	inel, el = GroupClip(inel, el, e.groupOf, GroupCap)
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
		badIn := inel[i] > 1.0 && sIn < 0.9*inel[i]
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
		e.seen[i] = used
		if wantMore {
			est := max(e.alloc[i], used) * (1 + beta)
			if e.useMem {
				if pk, ok := e.mem.Peak[ty]; ok {
					est = max(est, pk)
				}
			}
			e.est[i] = min(est, GroupCap)
			e.seen[i] = min(GroupCap, max(e.seen[i], used*1.1)) // 只稍微往上修，不跟著估計值暴衝
		} else if used >= e.est[i] {
			e.est[i] = used
		} else {
			e.est[i] = 0.7*e.est[i] + 0.3*used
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
			a, b = GroupClip(a, b, e.groupOf, GroupCap)
			out := make([]float64, n)
			for i := range out {
				out[i] = a[i] + b[i]
			}
			return out
		}
		need, req := make([]float64, n), make([]float64, n)
		for i := 0; i < n; i++ {
			need[i] = max(Floor, e.seen[i])
			req[i] = max(Floor, e.est[i], e.seen[i]) * (1 + head)
		}
		need, req = split(need), split(req)
		e.alloc = PriorityFill(req, e.prio, VenueCap, FillOpts{
			Admission: e.useMem && e.pol.Admission, Rank: e.rank, Need: need, NoSpread: e.hardCap})
		if e.useMem {
			needHi := 0.0
			for i := 0; i < n; i++ {
				if e.prio[i] {
					needHi += need[i]
				}
			}
			if needHi > VenueCap {
				e.shortageS++
				e.maxDeficit = max(e.maxDeficit, needHi-VenueCap)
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
					tick.Events = append(tick.Events, fmt.Sprintf("不可延遲需求 %.0fM 超過 %.0fM：開始取捨", needHi, VenueCap))
				} else {
					tick.Events = append(tick.Events, "不可延遲需求回到總頻寬以內，取捨結束")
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
				tick.Events = append(tick.Events, "頻寬夠了：所有組別恢復完整服務")
			} else {
				tick.Events = append(tick.Events, fmt.Sprintf("頻寬不夠全部保：整組保住其他組，%s 降級", key))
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
			tick.Events = append(tick.Events, fmt.Sprintf("%s 卡頓：需要 %.0fM，只拿到 %.0fM", d.Name, tick.Dev[i].Inel, tick.Dev[i].ServedIn))
		}
		e.prevBad[i] = bad
		if !e.adaptive {
			continue
		}
		if want[i] && !e.prevWant[i] && e.alloc[i] > prevAlloc[i]+1 {
			tick.Events = append(tick.Events, fmt.Sprintf("%s 頂到上限（用了 %.0fM）→ 保證值調高到 %.0fM", d.Name, served[i], e.alloc[i]))
		} else if !want[i] && e.prevWant[i] && prevAlloc[i]-e.alloc[i] > 10 {
			tick.Events = append(tick.Events, fmt.Sprintf("%s 用量下降到 %.0fM → 保證值調降，釋出頻寬", d.Name, served[i]))
		}
	}
	if len(tick.Events) > maxEvents {
		tick.Events = tick.Events[:maxEvents]
	}
}

func (e *Engine) stats() Stats {
	T := float64(max(e.t, 1))
	s := Stats{Groups: len(e.groups), JobsDone: len(e.doneTimes), JobsTotal: e.jobsTotal,
		DLMbps: e.elGot / T, VenueMbps: e.totalUsed / T, Util: 100 * e.totalUsed / T / VenueCap,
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
