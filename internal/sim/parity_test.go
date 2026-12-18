package sim

import (
	"encoding/json"
	"math"
	"os"
	"path/filepath"
	"testing"
)

// 和 Python 版比對：同樣的 CSV 情境與經驗庫，結果必須一致。
// 預期值由 tools/parity_expected.py 產生。
func TestParityWithPython(t *testing.T) {
	b, err := os.ReadFile("testdata/parity.json")
	if err != nil {
		t.Skip("沒有 testdata/parity.json")
	}
	var want struct {
		Memory  Memory                                   `json:"memory"`
		Results map[string]map[string]map[string]float64 `json:"results"`
	}
	if err := json.Unmarshal(b, &want); err != nil {
		t.Fatal(err)
	}
	for name, byPol := range want.Results {
		sc, err := LoadCSV(filepath.Join("..", "..", "data", "scenarios", name+".csv"))
		if err != nil {
			t.Skipf("沒有情境 CSV：%v", err)
		}
		for key, exp := range byPol {
			got := Simulate(sc, PolicyByKey(key), &want.Memory).Stats
			check := func(field string, g float64) {
				if math.Abs(g-exp[field]) > 1e-6*math.Max(1, math.Abs(exp[field])) {
					t.Errorf("%s / %s：%s = %v，Python = %v", name, key, field, g, exp[field])
				}
			}
			check("stutter_s", float64(got.StutterS))
			check("severe_groups", float64(got.SevereGroups))
			check("stream_ok", got.StreamOK)
			check("jobs_done", float64(got.JobsDone))
			check("jobs_total", float64(got.JobsTotal))
			check("job_median_s", got.JobMedianS)
			check("dl_mbps", got.DLMbps)
			check("venue_mbps", got.VenueMbps)
		}
	}
}
