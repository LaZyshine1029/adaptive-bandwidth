package sim

import "sort"

// 分配演算法（單位：設備；同組的設備共用一個交換器埠）：
//   Waterfill    - max-min 公平：小需求先滿足，剩下的平分給大需求者
//   GroupClip    - 每組總和不超過交換器埠上限：不可延遲的先，可延遲的拿剩下的
//   Admit        - 真的不夠時：依登記順序「整組」完整服務，裝不下的組再分剩下的
//   PriorityFill - 全場：不可延遲（高優先）的設備先分，可延遲的拿剩下的（但有保底）
//   WorkConserve - 即時借用（模擬 HTB）：先借給同組，再借給全場

// 預設值（可用 Params 調整）
const (
	Floor      = 2.0  // 每台設備保底，不會被完全餓死
	LightGroup = 20.0 // admission 時，總需求在這以下的「輕量組」先保
)

// Waterfill 是 max-min 公平分配。
func Waterfill(req []float64, cap float64) []float64 {
	n := len(req)
	alloc := make([]float64, n)
	left := max(cap, 0)
	order := make([]int, n)
	for i := range order {
		order[i] = i
	}
	sort.SliceStable(order, func(a, b int) bool { return req[order[a]] < req[order[b]] })
	for k, i := range order {
		give := min(req[i], left/float64(n-k))
		alloc[i] = give
		left -= give
	}
	return alloc
}

// groupIDs 依組別出現順序回傳每組的設備索引。
func groupIDs(groupOf []string) [][]int {
	pos := map[string]int{}
	var out [][]int
	for i, g := range groupOf {
		k, ok := pos[g]
		if !ok {
			k = len(out)
			pos[g] = k
			out = append(out, nil)
		}
		out[k] = append(out[k], i)
	}
	return out
}

func pick(v []float64, ids []int) []float64 {
	out := make([]float64, len(ids))
	for k, i := range ids {
		out[k] = v[i]
	}
	return out
}

// GroupClip 讓每組 inel + el 的總和不超過 cap：不可延遲的先拿，可延遲的拿剩下的。
func GroupClip(inel, el []float64, groupOf []string, cap float64) ([]float64, []float64) {
	inel = append([]float64{}, inel...)
	el = append([]float64{}, el...)
	for _, ids := range groupIDs(groupOf) {
		for k, x := range Waterfill(pick(inel, ids), cap) {
			inel[ids[k]] = x
		}
		used := 0.0 // 和 Python 相同的運算順序（先加總再相減），結果才會一致
		for _, i := range ids {
			used += inel[i]
		}
		room := cap - used
		for k, x := range Waterfill(pick(el, ids), room) {
			el[ids[k]] = x
		}
	}
	return inel, el
}

// Admit：容量真的不夠時，依登記順序（rank）把人「完整」服務，裝不下的再分剩下的。
// rank 相同的設備（同一組）一起判斷：要嘛整組保住，要嘛整組降級。輕量組不論順序都先保。
// 用 need（不含緩衝）判斷裝不裝得下；保住的組再從剩餘頻寬補到 want（含緩衝），最後剩的才給降級組。
func Admit(need []float64, cap float64, rank []int, want []float64, light float64) []float64 {
	n := len(need)
	if want == nil {
		want = need
	}
	alloc := make([]float64, n)
	left := cap
	var ranks []int
	groups := map[int][]int{}
	for i := 0; i < n; i++ {
		if _, ok := groups[rank[i]]; !ok {
			ranks = append(ranks, rank[i])
		}
		groups[rank[i]] = append(groups[rank[i]], i)
	}
	total := func(r int) float64 {
		s := 0.0
		for _, i := range groups[r] {
			s += need[i]
		}
		return s
	}
	sort.SliceStable(ranks, func(a, b int) bool {
		ha, hb := total(ranks[a]) > light, total(ranks[b]) > light
		if ha != hb {
			return !ha
		}
		return ranks[a] < ranks[b]
	})
	var admitted, deferred []int
	for _, r := range ranks {
		ids := groups[r]
		t := total(r)
		if t <= left {
			for _, i := range ids {
				alloc[i] = need[i]
			}
			left -= t
			admitted = append(admitted, ids...)
		} else {
			deferred = append(deferred, ids...)
		}
	}
	if len(admitted) > 0 && left > 1e-9 {
		extra := make([]float64, len(admitted))
		for k, i := range admitted {
			extra[k] = max(0, want[i]-need[i])
		}
		for k, x := range Waterfill(extra, left) {
			alloc[admitted[k]] += x
			left -= x
		}
	}
	if len(deferred) > 0 {
		for k, x := range Waterfill(pick(need, deferred), left) {
			alloc[deferred[k]] = x
		}
	}
	return alloc
}

// WorkConserve 模擬 HTB 的即時借用：分到但沒用完的頻寬，先借給同組還不夠的設備，
// 再借給全場；不可延遲（高優先）的先借。
func WorkConserve(alloc, demand []float64, prio []bool, groupOf []string) []float64 {
	n := len(alloc)
	served := make([]float64, n)
	for i := range served {
		served[i] = min(demand[i], alloc[i])
	}
	lend := func(pool float64, ids []int) float64 {
		var hi, lo []int
		for _, i := range ids {
			if prio[i] {
				hi = append(hi, i)
			} else {
				lo = append(lo, i)
			}
		}
		for _, sub := range [][]int{hi, lo} {
			want := make([]float64, len(sub))
			sum := 0.0
			for k, i := range sub {
				want[k] = demand[i] - served[i]
				sum += want[k]
			}
			if pool <= 1e-9 || sum <= 1e-9 {
				continue
			}
			for k, x := range Waterfill(want, pool) {
				served[sub[k]] += x
				pool -= x
			}
		}
		return pool
	}
	poolAll := 0.0
	for _, ids := range groupIDs(groupOf) {
		idle := 0.0
		for _, i := range ids {
			idle += alloc[i] - served[i]
		}
		poolAll += lend(idle, ids)
	}
	all := make([]int, n)
	for i := range all {
		all[i] = i
	}
	lend(poolAll, all)
	return served
}

// FillOpts 是 PriorityFill 的選項。
type FillOpts struct {
	Admission bool      // 不夠分時整組保住（否則平分）
	Rank      []int     // 登記順序；nil = 設備順序
	Need      []float64 // 不含緩衝的需求（admission 判斷用）；nil = req
	NoSpread  bool      // 不把剩餘頻寬平均分出去當緩衝
	Floor     float64   // 低優先設備的保底
	Light     float64   // admission 時小組優先的門檻
}

// PriorityFill：不可延遲（高優先）的設備先分，可延遲的拿剩下的，低優先也有保底。
func PriorityFill(req []float64, prio []bool, cap float64, o FillOpts) []float64 {
	n := len(req)
	rank, need := o.Rank, o.Need
	if rank == nil {
		rank = make([]int, n)
		for i := range rank {
			rank[i] = i
		}
	}
	if need == nil {
		need = req
	}
	var hi, lo []int
	for i := 0; i < n; i++ {
		if prio[i] {
			hi = append(hi, i)
		} else {
			lo = append(lo, i)
		}
	}
	alloc := make([]float64, n)
	reserve := 0.0 // 低優先的保底
	for _, i := range lo {
		reserve += min(o.Floor, req[i])
	}
	reserve = min(reserve, cap)
	if len(hi) > 0 {
		var part []float64
		if o.Admission {
			r := make([]int, len(hi))
			for k, i := range hi {
				r[k] = rank[i]
			}
			part = Admit(pick(need, hi), cap-reserve, r, pick(req, hi), o.Light)
		} else {
			part = Waterfill(pick(req, hi), cap-reserve)
		}
		for k, x := range part {
			alloc[hi[k]] = x
		}
	}
	if len(lo) > 0 {
		used := 0.0
		for _, x := range alloc {
			used += x
		}
		for k, x := range Waterfill(pick(req, lo), cap-used) {
			alloc[lo[k]] = x
		}
	}
	sum := 0.0
	for _, x := range alloc {
		sum += x
	}
	left := cap - sum
	if !o.NoSpread && left > 1e-9 && n > 0 {
		for i := range alloc { // 剩下的平均當緩衝，吸收突發
			alloc[i] += left / float64(n)
		}
	}
	return alloc
}
