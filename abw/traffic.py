"""假資料產生器：設備類型、組別組成、測試情境，以及 CSV 讀寫。

情境：一個展覽館，所有組別共用 500M。每組有 1～多台設備（電腦或機器），
每台設備的流量特性不同。頻寬依「設備」分配（實際上可用 IP 分類），報表再依「組別」統計。

之後要換成真實資料，只要產生相同欄位的 CSV 即可：
    t, group, device, type, inelastic_mbps, job_mb
  - inelastic_mbps：這一秒「不可延遲」流量的需求（串流、即時控制）
  - job_mb：這一秒新到達的「可延遲」下載工作大小（MB），0 表示沒有
"""
import csv
import random
from dataclasses import dataclass
from pathlib import Path

VENUE_CAP = 500.0    # 展覽館共用 500M
GROUP_CAP = 100.0    # 每組上限（交換器埠）

# 類型：base/peak = 不可延遲流量的平時/高峰 Mbps，高峰以機率 p 出現、持續 dur 秒
#       job_p/job_mb = 可延遲下載：每秒出現的機率、大小（MB）
TYPES = {
    # 電腦
    "pc_web":   dict(label="電腦-簡報/上網",       base=2.0,  peak=8.0,  dur=(10, 30),   p=0.010),
    "pc_video": dict(label="電腦-播放線上影片",     base=3.0,  peak=25.0, dur=(40, 120),  p=0.006),
    "pc_hd":    dict(label="電腦-8K/多機位串流",    base=5.0,  peak=80.0, dur=(120, 300), p=0.020),
    "pc_live":  dict(label="電腦-90M 直播",        base=90.0, peak=90.0, dur=(1, 1),     p=0.0),
    "pc_dl":    dict(label="電腦-偶爾下載模型",     base=0.5,  peak=0.5,  dur=(1, 1),     p=0.0,
                     job_p=0.004, job_mb=(300, 1500)),
    "pc_heavy": dict(label="電腦-大量下載/同步資料", base=0.5,  peak=0.5,  dur=(1, 1),     p=0.0,
                     job_p=0.030, job_mb=(1000, 4000)),
    # 機器
    "cam":      dict(label="機器-攝影機影像上傳",   base=4.0,  peak=12.0, dur=(20, 60),   p=0.020),
    "robot":    dict(label="機器-機器人遠端控制",   base=1.0,  peak=3.0,  dur=(5, 20),    p=0.020),
    "iot":      dict(label="機器-感測器",          base=0.5,  peak=1.5,  dur=(5, 10),    p=0.010),
    "ota":      dict(label="機器-韌體/地圖更新",    base=0.2,  peak=0.2,  dur=(1, 1),     p=0.0,
                     job_p=0.003, job_mb=(100, 500)),
}

_NORMAL = [
    ["pc_web", "robot"], ["pc_video"], ["pc_web", "cam"], ["pc_dl", "pc_web"],
    ["robot", "robot", "iot"], ["pc_video", "iot"], ["pc_dl"], ["cam", "cam"],
    ["pc_web"], ["pc_video", "robot"], ["iot", "iot", "iot"], ["pc_web", "ota"],
]

# 每個情境：12 組，每組是一串設備類型
SCENARIOS = {
    "1_normal": dict(
        desc="一般展覽：12 組各自使用電腦與機器",
        groups=_NORMAL),
    "2_one_needs_more": dict(
        desc="G1 需要 80M 的 8K 串流，其他組照常",
        groups=[["pc_hd", "robot"]] + _NORMAL[1:]),
    "3_all_100": dict(
        desc="12 組都要約 100M：4 組串流+攝影機、8 組大量下載+機器人",
        groups=[["pc_hd", "cam"]] * 4 + [["pc_heavy", "robot"]] * 8),
    "4_overload": dict(
        desc="8 組 90M 直播（全部不可延遲）+ 4 組一般：真的不夠",
        groups=[["pc_live"]] * 8 + [["pc_web", "robot"]] * 4),
}

TRAIN_TYPES = ["pc_web", "pc_web", "pc_video", "pc_hd", "pc_dl", "pc_heavy",
               "cam", "robot", "iot", "ota"]   # 訓練沒有 pc_live


@dataclass(frozen=True)
class Device:
    group: str
    name: str
    type: str


@dataclass
class Scenario:
    devices: list        # [Device]
    inel: list           # inel[i][t]
    jobs: list           # jobs[i][t]
    T: int
    desc: str = ""


def _gen_device(rng, ty, T):
    cfg = TYPES[ty]
    inel, jobs = [0.0] * T, [0.0] * T
    t = 0
    while t < T:
        if rng.random() < cfg["p"]:
            d = rng.randint(*cfg["dur"])
            for k in range(t, min(T, t + d)):
                inel[k] = cfg["peak"] * rng.uniform(0.9, 1.05)
            t += d
        else:
            inel[t] = cfg["base"] * rng.uniform(0.9, 1.05)
            t += 1
    if "job_p" in cfg:
        for t in range(T):
            if rng.random() < cfg["job_p"]:
                jobs[t] = rng.uniform(*cfg["job_mb"])
    return inel, jobs


def generate(groups, T, seed, desc=""):
    """groups：每組的設備類型清單，例如 [["pc_web", "robot"], ["cam"]]"""
    rng = random.Random(seed)
    devices, inel, jobs = [], [], []
    for g, types in enumerate(groups):
        for k, ty in enumerate(types):
            devices.append(Device(f"G{g + 1}", f"G{g + 1}-{k + 1}", ty))
            a, b = _gen_device(rng, ty, T)
            inel.append(a); jobs.append(b)
    return Scenario(devices, inel, jobs, T, desc)


def random_day(rng, T, seed, n_groups=12):
    """訓練用：隨機的組別組成。約一半的日子是重度使用，
    系統要「遇過」壅塞，才學得到壅塞時該保誰。"""
    pool = TRAIN_TYPES + (["pc_hd", "pc_heavy"] * 3 if rng.random() < 0.5 else [])
    groups = [[rng.choice(pool) for _ in range(rng.randint(1, 3))] for _ in range(n_groups)]
    return generate(groups, T, seed, "train")


def save_csv(sc, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["t", "group", "device", "type", "inelastic_mbps", "job_mb"])
        for t in range(sc.T):
            for i, dv in enumerate(sc.devices):
                w.writerow([t, dv.group, dv.name, dv.type, f"{sc.inel[i][t]:.3f}", f"{sc.jobs[i][t]:.1f}"])


def load_csv(path, desc=""):
    devices, index, inel, jobs = [], {}, [], []
    T = 0
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = row["device"]
            if key not in index:
                index[key] = len(devices)
                devices.append(Device(row["group"], row["device"], row["type"]))
                inel.append([]); jobs.append([])
            i = index[key]
            inel[i].append(float(row["inelastic_mbps"]))
            jobs[i].append(float(row["job_mb"]))
            T = max(T, int(row["t"]) + 1)
    return Scenario(devices, inel, jobs, T, desc)
