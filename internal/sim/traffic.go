// Package sim 是自適應頻寬分配的模擬核心（從 Python 版 abw/ 移植）。
//
// 情境：一個展覽館共用 500M，約 12 組，每組 1～多台設備（電腦或機器），
// 每組接一個交換器埠（上限 100M）。頻寬依「設備」分配，報表依「組別」統計。
package sim

import (
	"encoding/csv"
	"fmt"
	"math/rand/v2"
	"os"
	"strconv"
)

const (
	VenueCap = 500.0 // 展覽館共用 500M
	GroupCap = 100.0 // 每組上限（交換器埠）
)

// TypeSpec 是一種設備的流量特性。
// Base/Peak：不可延遲流量（串流、即時控制）的平時/高峰 Mbps，高峰以機率 P 出現、持續 DurMin～DurMax 秒。
// JobP/JobMin/JobMax：可延遲下載每秒出現的機率與大小（MB）。
type TypeSpec struct {
	Key            string  `json:"key"`
	Label          string  `json:"label"`
	Short          string  `json:"short"` // 給一般觀眾看的短名稱
	Icon           string  `json:"icon"`  // pc / cam / robot / sensor / chip
	Machine        bool    `json:"machine"`
	Base, Peak     float64 `json:"-"`
	DurMin, DurMax int     `json:"-"`
	P              float64 `json:"-"`
	JobP           float64 `json:"-"`
	JobMin, JobMax float64 `json:"-"`
}

// Elastic 表示這類設備主要是可延遲的下載流量。
func (t TypeSpec) Elastic() bool { return t.JobP > 0 }

var typeList = []TypeSpec{
	// 電腦
	{Key: "pc_web", Short: "上網簡報", Icon: "pc", Label: "電腦-簡報/上網", Base: 2, Peak: 8, DurMin: 10, DurMax: 30, P: 0.010},
	{Key: "pc_video", Short: "看線上影片", Icon: "pc", Label: "電腦-播放線上影片", Base: 3, Peak: 25, DurMin: 40, DurMax: 120, P: 0.006},
	{Key: "pc_hd", Short: "8K 串流", Icon: "pc", Label: "電腦-8K/多機位串流", Base: 5, Peak: 80, DurMin: 120, DurMax: 300, P: 0.020},
	{Key: "pc_live", Short: "90M 直播", Icon: "pc", Label: "電腦-90M 直播", Base: 90, Peak: 90, DurMin: 1, DurMax: 1},
	{Key: "pc_dl", Short: "偶爾下載", Icon: "pc", Label: "電腦-偶爾下載模型", Base: 0.5, Peak: 0.5, DurMin: 1, DurMax: 1, JobP: 0.004, JobMin: 300, JobMax: 1500},
	{Key: "pc_heavy", Short: "大量下載", Icon: "pc", Label: "電腦-大量下載/同步資料", Base: 0.5, Peak: 0.5, DurMin: 1, DurMax: 1, JobP: 0.030, JobMin: 1000, JobMax: 4000},
	// 機器
	{Key: "cam", Short: "攝影機", Icon: "cam", Label: "機器-攝影機影像上傳", Machine: true, Base: 4, Peak: 12, DurMin: 20, DurMax: 60, P: 0.020},
	{Key: "robot", Short: "遠端機器人", Icon: "robot", Label: "機器-機器人遠端控制", Machine: true, Base: 1, Peak: 3, DurMin: 5, DurMax: 20, P: 0.020},
	{Key: "iot", Short: "感測器", Icon: "sensor", Label: "機器-感測器", Machine: true, Base: 0.5, Peak: 1.5, DurMin: 5, DurMax: 10, P: 0.010},
	{Key: "ota", Short: "韌體更新", Icon: "chip", Label: "機器-韌體/地圖更新", Machine: true, Base: 0.2, Peak: 0.2, DurMin: 1, DurMax: 1, JobP: 0.003, JobMin: 100, JobMax: 500},
}

// Types 依 key 查設備類型；TypeList 保持固定順序（給前端顯示）。
var (
	Types    = map[string]TypeSpec{}
	TypeList = typeList
)

func init() {
	for _, t := range typeList {
		Types[t.Key] = t
	}
}

// ScenarioSpec 是一個情境：12 組，每組一串設備類型。
type ScenarioSpec struct {
	Key    string     `json:"key"`
	Short  string     `json:"short"` // 分頁按鈕上的短名稱
	Desc   string     `json:"desc"`
	Groups [][]string `json:"groups"`
}

var normal = [][]string{
	{"pc_web", "robot"}, {"pc_video"}, {"pc_web", "cam"}, {"pc_dl", "pc_web"},
	{"robot", "robot", "iot"}, {"pc_video", "iot"}, {"pc_dl"}, {"cam", "cam"},
	{"pc_web"}, {"pc_video", "robot"}, {"iot", "iot", "iot"}, {"pc_web", "ota"},
}

func repeat(g []string, n int) [][]string {
	out := make([][]string, n)
	for i := range out {
		out[i] = g
	}
	return out
}

// Scenarios 和 Python 版 traffic.SCENARIOS 相同。
var Scenarios = []ScenarioSpec{
	{"1_normal", "平常的展覽", "一般展覽：12 組各自使用電腦與機器", normal},
	{"2_one_needs_more", "一組要 8K 串流", "G1 需要 80M 的 8K 串流，其他組照常",
		append([][]string{{"pc_hd", "robot"}}, normal[1:]...)},
	{"3_all_100", "大家都要 100M", "12 組都要約 100M：4 組串流+攝影機、8 組大量下載+機器人",
		append(repeat([]string{"pc_hd", "cam"}, 4), repeat([]string{"pc_heavy", "robot"}, 8)...)},
	{"4_overload", "直播太多，真的不夠", "8 組 90M 直播（全部不可延遲）+ 4 組一般：真的不夠",
		append(repeat([]string{"pc_live"}, 8), repeat([]string{"pc_web", "robot"}, 4)...)},
}

// FindScenario 依 key 找情境。
func FindScenario(key string) (ScenarioSpec, int, bool) {
	for i, s := range Scenarios {
		if s.Key == key {
			return s, i, true
		}
	}
	return ScenarioSpec{}, -1, false
}

var trainTypes = []string{"pc_web", "pc_web", "pc_video", "pc_hd", "pc_dl", "pc_heavy",
	"cam", "robot", "iot", "ota"} // 訓練沒有 pc_live

// Device 是一台設備。
type Device struct {
	Group string `json:"group"`
	Name  string `json:"name"`
	Type  string `json:"type"`
}

// Scenario 是一份逐秒的需求資料：Inel[i][t] 不可延遲 Mbps，Jobs[i][t] 新到的下載 MB。
type Scenario struct {
	Devices []Device
	Inel    [][]float64
	Jobs    [][]float64
	T       int
	Desc    string
}

func uniform(rng *rand.Rand, a, b float64) float64 { return a + (b-a)*rng.Float64() }

func genDevice(rng *rand.Rand, ty string, T int) ([]float64, []float64) {
	c := Types[ty]
	inel, jobs := make([]float64, T), make([]float64, T)
	for t := 0; t < T; {
		if rng.Float64() < c.P {
			d := c.DurMin + rng.IntN(c.DurMax-c.DurMin+1)
			for k := t; k < min(T, t+d); k++ {
				inel[k] = c.Peak * uniform(rng, 0.9, 1.05)
			}
			t += d
		} else {
			inel[t] = c.Base * uniform(rng, 0.9, 1.05)
			t++
		}
	}
	if c.JobP > 0 {
		for t := 0; t < T; t++ {
			if rng.Float64() < c.JobP {
				jobs[t] = uniform(rng, c.JobMin, c.JobMax)
			}
		}
	}
	return inel, jobs
}

// Generate 依各組的設備類型產生 T 秒的假資料。
func Generate(groups [][]string, T int, seed uint64, desc string) *Scenario {
	rng := rand.New(rand.NewPCG(seed, 0x9e3779b97f4a7c15))
	sc := &Scenario{T: T, Desc: desc}
	for g, types := range groups {
		for k, ty := range types {
			sc.Devices = append(sc.Devices, Device{fmt.Sprintf("G%d", g+1), fmt.Sprintf("G%d-%d", g+1, k+1), ty})
			a, b := genDevice(rng, ty, T)
			sc.Inel = append(sc.Inel, a)
			sc.Jobs = append(sc.Jobs, b)
		}
	}
	return sc
}

// RandomDay 產生訓練用的一天：隨機組別組成，約一半的日子是重度使用
// （系統要「遇過」壅塞，才學得到壅塞時該保誰）。
func RandomDay(rng *rand.Rand, T int, seed uint64) *Scenario {
	pool := append([]string{}, trainTypes...)
	if rng.Float64() < 0.5 {
		for i := 0; i < 3; i++ {
			pool = append(pool, "pc_hd", "pc_heavy")
		}
	}
	groups := make([][]string, 12)
	for g := range groups {
		n := 1 + rng.IntN(3)
		for k := 0; k < n; k++ {
			groups[g] = append(groups[g], pool[rng.IntN(len(pool))])
		}
	}
	return Generate(groups, T, seed, "train")
}

// LoadCSV 讀 Python 版產生的情境 CSV（t, group, device, type, inelastic_mbps, job_mb）。
func LoadCSV(path string) (*Scenario, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, err
	}
	defer f.Close()
	rows, err := csv.NewReader(f).ReadAll()
	if err != nil {
		return nil, err
	}
	sc := &Scenario{}
	index := map[string]int{}
	for _, r := range rows[1:] {
		i, ok := index[r[2]]
		if !ok {
			i = len(sc.Devices)
			index[r[2]] = i
			sc.Devices = append(sc.Devices, Device{r[1], r[2], r[3]})
			sc.Inel = append(sc.Inel, nil)
			sc.Jobs = append(sc.Jobs, nil)
		}
		a, _ := strconv.ParseFloat(r[4], 64)
		b, _ := strconv.ParseFloat(r[5], 64)
		sc.Inel[i] = append(sc.Inel[i], a)
		sc.Jobs[i] = append(sc.Jobs[i], b)
		t, _ := strconv.Atoi(r[0])
		sc.T = max(sc.T, t+1)
	}
	return sc, nil
}
