package sim

import "testing"

func TestWaterfill(t *testing.T) {
	a := Waterfill([]float64{10, 50, 80}, 100)
	if a[0] != 10 || a[1] != 45 || a[2] != 45 {
		t.Fatal(a)
	}
}

func TestAdmitWholeGroupAndLightFirst(t *testing.T) {
	a := Admit([]float64{90, 90, 5}, 100, []int{0, 1, 2}, nil, LightGroup)
	if a[2] != 5 || a[0] != 90 {
		t.Fatal("輕量組要先保，再依順序整組保住", a)
	}
	a = Admit([]float64{60, 60}, 100, []int{0, 0}, nil, LightGroup)
	if a[0] != 50 || a[1] != 50 {
		t.Fatal("同組要整組判斷", a)
	}
}

// Go 自己產生的假資料與訓練，結論要和 Python 版一樣：
// 情境 3 演化版遠少於 HTB 的卡頓；情境 4 保住部分的嚴重卡頓組數少於平分。
func TestConclusionsHold(t *testing.T) {
	mem := Train(15, 600).Frozen()
	if mem.IsSensitive("pc_heavy") || !mem.IsSensitive("pc_hd") {
		t.Fatalf("應該學到下載可讓、串流不能壓：%v", mem.Sens)
	}
	run := func(key, pol string) Stats {
		spec, k, _ := FindScenario(key)
		sc := Generate(spec.Groups, 600, uint64(1000+k), spec.Desc)
		return Simulate(sc, PolicyByKey(pol), mem).Stats
	}
	b, d := run("3_all_100", "htb"), run("3_all_100", "evolve")
	t.Logf("情境 3：B %d 組秒，D %d 組秒", b.StutterS, d.StutterS)
	if d.StutterS*10 > b.StutterS {
		t.Errorf("情境 3：D 應遠少於 B")
	}
	d4, e4 := run("4_overload", "evolve"), run("4_overload", "evolve_adm")
	t.Logf("情境 4：D 嚴重卡頓 %d 組，E %d 組", d4.SevereGroups, e4.SevereGroups)
	if e4.SevereGroups >= d4.SevereGroups {
		t.Errorf("情境 4：E 應少於 D")
	}
}

// 輪流降級：情境 4 裡被降級的組會換，不會永遠是同幾組
func TestRotateSpreadsDowngrade(t *testing.T) {
	mem := Train(15, 600).Frozen()
	spec, k, _ := FindScenario("4_overload")
	sc := Generate(spec.Groups, 600, uint64(1000+k), spec.Desc)
	count := func(order string) map[string]int {
		p := DefaultParams()
		p.Order = order
		e := NewEngineWith(sc, PolicyByKey("evolve_adm"), mem, p)
		bad := map[string]int{}
		for !e.Done() {
			for _, g := range e.Step().BadGroups {
				bad[g]++
			}
		}
		return bad
	}
	rank, rot := count("rank"), count("rotate")
	t.Logf("登記順序：%v", rank)
	t.Logf("輪流降級：%v", rot)
	worst := func(m map[string]int) int {
		w := 0
		for _, v := range m {
			w = max(w, v)
		}
		return w
	}
	if worst(rot)*3 > worst(rank)*2 {
		t.Errorf("輪流降級應該讓卡最久的組少很多：%d vs %d", worst(rot), worst(rank))
	}
}

func TestParseParamsClamps(t *testing.T) {
	q := map[string]string{"head": "500", "floor": "abc", "order": "rotate", "venue_cap": "800"}
	p := ParseParams(func(k string) string { return q[k] })
	if p.Head != 1 || p.Floor != Floor || p.Order != "rotate" || p.VenueCap != 800 {
		t.Fatalf("%+v", p)
	}
	if ParseParams(func(string) string { return "" }) != DefaultParams() {
		t.Fatal("沒給參數時要等於預設值")
	}
}
