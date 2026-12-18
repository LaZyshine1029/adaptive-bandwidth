package sim

import "strconv"

// Params 是可以調整的規則。預設值和 Python 版相同（一致性測試用預設值比對）。
// 每條規則的意義與影響見 docs/rules.md。
type Params struct {
	VenueCap      float64 `json:"venue_cap"`      // 全場總頻寬（M）
	GroupCap      float64 `json:"group_cap"`      // 每組上限（M），展覽假設的網路孔
	StutterRatio  float64 `json:"stutter_ratio"`  // 不能等的流量拿到需求的這個比例以下 = 卡住
	Floor         float64 `json:"floor"`          // 可以等的設備保底（M）
	Head          float64 `json:"head"`           // 保證值多給的緩衝比例
	Beta          float64 `json:"beta"`           // 頂到上限時，估計值放大 (1+Beta) 倍
	Decay         float64 `json:"decay"`          // 用量變少時，每秒往實際用量靠近的比例
	SensThreshold float64 `json:"sens_threshold"` // 被壓縮時卡住的比例超過這個值 = 優先照顧
	LightGroup    float64 `json:"light_group"`    // 頻寬不夠時，總需求在這以下的組先保（M）
	Order         string  `json:"order"`          // 頻寬不夠時保誰：rank 登記順序 / rotate 輪流降級
	RotateEvery   float64 `json:"rotate_every"`   // 輪流降級時，每幾秒換一批
}

func DefaultParams() Params {
	return Params{VenueCap: VenueCap, GroupCap: GroupCap, StutterRatio: 0.9, Floor: Floor, Head: 0.2,
		Beta: 0.5, Decay: 0.3, SensThreshold: 0.5, LightGroup: LightGroup, Order: "rank", RotateEvery: 60}
}

// ParamSpec 描述一條規則（給前端產生設定介面）。
type ParamSpec struct {
	Key     string   `json:"key"`
	Section string   `json:"section"`
	Label   string   `json:"label"`
	Desc    string   `json:"desc"`
	Unit    string   `json:"unit"`
	Min     float64  `json:"min"`
	Max     float64  `json:"max"`
	Step    float64  `json:"step"`
	Options []Option `json:"options,omitempty"` // 有的話是選單
}

type Option struct {
	Value string `json:"value"`
	Label string `json:"label"`
}

var ParamSpecs = []ParamSpec{
	{Key: "venue_cap", Section: "頻寬", Label: "全場總頻寬", Unit: "M", Min: 200, Max: 1000, Step: 50,
		Desc: "展覽館對外的總頻寬。調高可以看到「真的不夠」的情境怎麼消失。"},
	{Key: "group_cap", Section: "頻寬", Label: "每組上限", Unit: "M", Min: 50, Max: 500, Step: 10,
		Desc: "每組網路孔的上限（展覽假設）。放大到校園時會拿掉。"},
	{Key: "order", Section: "頻寬不夠時保誰", Label: "保住的順序",
		Desc:    "連不能等的流量都不夠時，先完整顧好哪些組（只影響「我們的系統」）。",
		Options: []Option{{"rank", "登記順序（排後面的總是被犧牲）"}, {"rotate", "輪流降級（每隔一段時間換一批）"}}},
	{Key: "rotate_every", Section: "頻寬不夠時保誰", Label: "輪流的間隔", Unit: "秒", Min: 10, Max: 300, Step: 10,
		Desc: "輪流降級時，每隔幾秒換一批組。太短會頻繁換手、換手時短暫卡住。"},
	{Key: "light_group", Section: "頻寬不夠時保誰", Label: "小組優先的門檻", Unit: "M", Min: 0, Max: 50, Step: 5,
		Desc: "總需求在這以下的組不論順序先保：花很少頻寬就能保住一整組。0 = 不特別照顧。"},
	{Key: "floor", Section: "分配", Label: "下載的保底", Unit: "M", Min: 0, Max: 10, Step: 0.5,
		Desc: "可以等的設備至少分到多少。調高下載不會幾乎停住，但能給直播的變少。"},
	{Key: "head", Section: "分配", Label: "緩衝", Unit: "%", Min: 0, Max: 100, Step: 5,
		Desc: "每台設備多給的比例，吸收突然增加的需求。調高比較不會卡，但比較浪費。"},
	{Key: "beta", Section: "分配", Label: "頂到上限時加多少", Unit: "%", Min: 10, Max: 200, Step: 10,
		Desc: "設備把分到的用光時，下一秒先多給這麼多。調高跟上得快，但容易多給。"},
	{Key: "decay", Section: "分配", Label: "用量變少時調降的速度", Unit: "%", Min: 5, Max: 100, Step: 5,
		Desc: "每秒往實際用量靠近多少。調高回收閒置頻寬比較快，但需求回升時容易不夠。"},
	{Key: "stutter_ratio", Section: "判斷", Label: "卡住的標準", Unit: "%", Min: 50, Max: 100, Step: 5,
		Desc: "不能等的流量拿到需求的這個比例以下，就算卡住。調高標準更嚴格。"},
	{Key: "sens_threshold", Section: "判斷", Label: "優先照顧的門檻", Unit: "%", Min: 10, Max: 90, Step: 5,
		Desc: "經驗庫裡，被壓縮時卡住的比例超過這個值，就列為優先照顧。"},
}

// 百分比類的參數：介面上用 %，內部用比例
var percentKeys = map[string]bool{"head": true, "beta": true, "decay": true, "stutter_ratio": true, "sens_threshold": true}

func (p *Params) ptr(key string) *float64 {
	switch key {
	case "venue_cap":
		return &p.VenueCap
	case "group_cap":
		return &p.GroupCap
	case "stutter_ratio":
		return &p.StutterRatio
	case "floor":
		return &p.Floor
	case "head":
		return &p.Head
	case "beta":
		return &p.Beta
	case "decay":
		return &p.Decay
	case "sens_threshold":
		return &p.SensThreshold
	case "light_group":
		return &p.LightGroup
	case "rotate_every":
		return &p.RotateEvery
	}
	return nil
}

// ParseParams 從查詢參數讀規則（介面上的單位），超出範圍的值會被夾到範圍內，沒給的用預設值。
func ParseParams(get func(string) string) Params {
	p := DefaultParams()
	for _, s := range ParamSpecs {
		raw := get(s.Key)
		if raw == "" {
			continue
		}
		if s.Options != nil {
			for _, o := range s.Options {
				if o.Value == raw {
					p.Order = raw
				}
			}
			continue
		}
		v, err := strconv.ParseFloat(raw, 64)
		if err != nil {
			continue
		}
		v = min(max(v, s.Min), s.Max)
		if percentKeys[s.Key] {
			v /= 100
		}
		*p.ptr(s.Key) = v
	}
	return p
}

// UIValues 把規則轉成介面上的單位（百分比 x100），給前端顯示預設值。
func (p Params) UIValues() map[string]any {
	out := map[string]any{"order": p.Order}
	for _, s := range ParamSpecs {
		if s.Options != nil {
			continue
		}
		v := *p.ptr(s.Key)
		if percentKeys[s.Key] {
			v *= 100
		}
		out[s.Key] = v
	}
	return out
}
