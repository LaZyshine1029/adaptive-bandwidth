package sim

import (
	"encoding/json"
	"fmt"
	"math"
	"math/rand/v2"
	"os"
)

// Memory 是經驗庫：每次運作完，從觀察資料學到
//
//	Sens      - 各類型「被壓縮時會不會卡頓」的機率（QoE 回饋）→ 決定壅塞時的優先權
//	Peak      - 各類型的典型高峰 → 被卡住時直接給到位，不用慢慢爬
//	Shortages - 容量缺口紀錄 → 給管理者的擴充 / 錯峰建議
type Memory struct {
	Days      int                `json:"days"`
	Sens      map[string]float64 `json:"sens"`
	Peak      map[string]float64 `json:"peak"`
	Shortages []Shortage         `json:"shortages"`
}

// Shortage 是一次「不可延遲流量 > 可用頻寬」的紀錄。
type Shortage struct {
	Label      string  `json:"label"`
	Seconds    int     `json:"seconds"`
	MaxDeficit float64 `json:"max_deficit"`
}

// Learn 是一次運作中觀察到的資料。
type Learn struct {
	Starved    map[string]int     `json:"starved"`
	Complain   map[string]int     `json:"complain"`
	Peak       map[string]float64 `json:"peak"`
	ShortageS  int                `json:"shortage_s"`
	MaxDeficit float64            `json:"max_deficit"`
}

func NewMemory() *Memory {
	return &Memory{Sens: map[string]float64{}, Peak: map[string]float64{}}
}

// IsSensitive：被壓縮時卡住的比例 > 0.5 就優先；沒見過的類型先當作重要（寧可誤保，不要誤砍）。
func (m *Memory) IsSensitive(ty string) bool { return m.SensitiveAt(ty, 0.5) }

// SensitiveAt 同 IsSensitive，但門檻可調。
func (m *Memory) SensitiveAt(ty string, threshold float64) bool {
	s, ok := m.Sens[ty]
	return !ok || s > threshold
}

// Update 用一次運作的觀察更新經驗庫（指數移動平均，rate = 0.3）。
func (m *Memory) Update(l Learn, label string) {
	const rate = 0.3
	for ty, s := range l.Starved {
		r := float64(l.Complain[ty]) / float64(s)
		if old, ok := m.Sens[ty]; ok {
			m.Sens[ty] = (1-rate)*old + rate*r
		} else {
			m.Sens[ty] = r
		}
	}
	for ty, pk := range l.Peak {
		if old, ok := m.Peak[ty]; ok {
			m.Peak[ty] = (1-rate)*old + rate*pk
		} else {
			m.Peak[ty] = pk
		}
	}
	if l.ShortageS > 0 {
		m.Shortages = append(m.Shortages, Shortage{label, l.ShortageS, math.Round(l.MaxDeficit*10) / 10})
	}
	m.Days++
}

// Advice 是給管理者的建議。
func (m *Memory) Advice() []string {
	if len(m.Shortages) == 0 {
		return []string{"目前沒有偵測到容量缺口。"}
	}
	w := m.Shortages[0]
	for _, s := range m.Shortages {
		if s.MaxDeficit > w.MaxDeficit {
			w = s
		}
	}
	return []string{
		fmt.Sprintf("共 %d 次運作出現「不可延遲流量 > 可用頻寬」。", len(m.Shortages)),
		fmt.Sprintf("最嚴重：%s，持續 %d 秒，最大缺口約 %.1f Mbps。", w.Label, w.Seconds, w.MaxDeficit),
		"建議：提高展覽館總頻寬、錯開各組的展示時段，或請組別事先登記優先順序/改用較低畫質。",
	}
}

// Frozen 回傳只含學習結果的複本（評估時不再學習）。
func (m *Memory) Frozen() *Memory {
	c := NewMemory()
	c.Days = m.Days
	for k, v := range m.Sens {
		c.Sens[k] = v
	}
	for k, v := range m.Peak {
		c.Peak[k] = v
	}
	return c
}

func LoadMemory(path string) (*Memory, error) {
	b, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	m := NewMemory()
	return m, json.Unmarshal(b, m)
}

func (m *Memory) Save(path string) error {
	b, err := json.MarshalIndent(m, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(path, b, 0o644)
}

// Train 用隨機的展覽日訓練經驗庫（每天 T 秒，用「D 演化-平分」運作並學習）。
func Train(days, T int) *Memory {
	mem := NewMemory()
	rng := rand.New(rand.NewPCG(42, 1))
	for d := 0; d < days; d++ {
		sc := RandomDay(rng, T, uint64(5000+d))
		r := Simulate(sc, PolicyByKey("evolve"), mem)
		mem.Update(r.Learn, fmt.Sprintf("train-%d", d+1))
	}
	return mem
}
