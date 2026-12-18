"""假資料產生器：場域、組別類型、測試情境，以及 CSV 讀寫。

之後要換成真實資料，只要產生相同欄位的 CSV 即可：
    t, site, node, type, inelastic_mbps, job_mb
  - inelastic_mbps：這一秒「不可延遲」流量的需求（串流、互動）
  - job_mb：這一秒新到達的「可延遲」下載工作大小（MB），0 表示沒有
"""
import csv
import math
import random
from dataclasses import dataclass
from pathlib import Path

CAMPUS_CAP = 1000.0   # 學網對外 1G
NIC_CAP = 100.0       # 每組設備的上限（網卡/交換器埠）


@dataclass(frozen=True)
class Site:
    name: str
    guarantee: float   # 保證頻寬（一定拿得到）
    ceil: float        # 最多可借到多少


SITES = {
    "expo":    Site("expo", 500, 1000),     # 展覽館
    "library": Site("library", 200, 1000),  # 圖書館
    "dorm":    Site("dorm", 200, 1000),     # 宿舍
    "office":  Site("office", 100, 1000),   # 行政
}

# 類型：base/peak = 不可延遲流量的平時/高峰 Mbps；job_* = 可延遲下載
TYPES = {
    "web":      dict(base=2.0,  peak=8.0,  dur=(10, 30),   p=0.010),
    "video":    dict(base=3.0,  peak=25.0, dur=(40, 120),  p=0.006),
    "video_hd": dict(base=5.0,  peak=80.0, dur=(120, 300), p=0.020),   # 8K / 多機位串流
    "live":     dict(base=90.0, peak=90.0, dur=(1, 1),     p=0.0),     # 全程 90M 直播
    "iot":      dict(base=0.5,  peak=1.5,  dur=(5, 10),    p=0.010),
    "ml_dl":    dict(base=0.5,  peak=0.5,  dur=(1, 1),     p=0.0, job_p=0.004, job_mb=(300, 1500)),
    "ml_heavy": dict(base=0.5,  peak=0.5,  dur=(1, 1),     p=0.0, job_p=0.030, job_mb=(1000, 4000)),
}

SCENARIOS = {
    "1_normal": dict(
        desc="平日一般展覽，校園中度使用",
        expo=["web", "web", "web", "video", "video", "ml_dl", "ml_dl", "iot"], load=0.6),
    "2_one_needs_more": dict(
        desc="G1 需要 80M 的 8K 串流，校園忙碌",
        expo=["video_hd", "web", "web", "video", "video", "ml_dl", "ml_dl", "iot"], load=0.9),
    "3_all_100_idle": dict(
        desc="8 組都要 100M（4 串流 + 4 大量下載），假日校園空閒",
        expo=["video_hd"] * 4 + ["ml_heavy"] * 4, load=0.1),
    "4_all_100_busy": dict(
        desc="8 組都要 100M（4 串流 + 4 大量下載），平日校園滿載",
        expo=["video_hd"] * 4 + ["ml_heavy"] * 4, load=1.0),
    "5_overload": dict(
        desc="8 組都是 90M 直播（全部不可延遲），校園滿載：真的不夠",
        expo=["live"] * 8, load=1.0),
}

TRAIN_TYPES = ["web", "web", "video", "video_hd", "ml_dl", "ml_heavy", "iot"]  # 訓練沒有 live


@dataclass(frozen=True)
class Node:
    site: str
    name: str
    type: str


@dataclass
class Scenario:
    nodes: list          # [Node]
    inel: list           # inel[i][t]
    jobs: list           # jobs[i][t]
    T: int
    desc: str = ""


def _gen_node(rng, ty, T):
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


def _gen_background(rng, site, load, T):
    g = SITES[site].guarantee
    phase = rng.uniform(0, 2 * math.pi)
    inel = [max(0.0, load * g * rng.uniform(0.9, 1.1) * (1 + 0.15 * math.sin(2 * math.pi * t / 300 + phase)))
            for t in range(T)]
    return inel, [0.0] * T


def generate(expo_types, load, T, seed, desc=""):
    rng = random.Random(seed)
    nodes, inel, jobs = [], [], []
    for i, ty in enumerate(expo_types):
        nodes.append(Node("expo", f"G{i + 1}", ty))
        a, b = _gen_node(rng, ty, T)
        inel.append(a); jobs.append(b)
    for s in SITES:
        if s == "expo":
            continue
        nodes.append(Node(s, s, "background"))
        a, b = _gen_background(rng, s, load, T)
        inel.append(a); jobs.append(b)
    return Scenario(nodes, inel, jobs, T, desc)


def random_day(rng, T, seed):
    """訓練用：隨機組別組合與校園負載。約一半的日子是重度使用，
    系統要「遇過」壅塞，才學得到壅塞時該保誰。"""
    pool = TRAIN_TYPES + (["video_hd", "ml_heavy"] * 2 if rng.random() < 0.5 else [])
    types = [rng.choice(pool) for _ in range(8)]
    return generate(types, rng.uniform(0.3, 1.1), T, seed, "train")


def save_csv(sc, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["t", "site", "node", "type", "inelastic_mbps", "job_mb"])
        for t in range(sc.T):
            for i, nd in enumerate(sc.nodes):
                w.writerow([t, nd.site, nd.name, nd.type, f"{sc.inel[i][t]:.3f}", f"{sc.jobs[i][t]:.1f}"])


def load_csv(path, desc=""):
    nodes, index, inel, jobs = [], {}, [], []
    T = 0
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row["site"], row["node"])
            if key not in index:
                index[key] = len(nodes)
                nodes.append(Node(row["site"], row["node"], row["type"]))
                inel.append([]); jobs.append([])
            i = index[key]
            inel[i].append(float(row["inelastic_mbps"]))
            jobs[i].append(float(row["job_mb"]))
            T = max(T, int(row["t"]) + 1)
    return Scenario(nodes, inel, jobs, T, desc)
