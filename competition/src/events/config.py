"""事件層設定 (configs/event_overlay.json)。只讀; 模型與程式都不寫回。"""
from __future__ import annotations
import datetime as dt, json, os

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PATH = os.path.join(RV, "configs", "event_overlay.json")
EV_ROOT = os.path.join(RV, "data_live", "events")
TZ = dt.timezone(dt.timedelta(hours=8))
MODES = ("off", "shadow", "enabled")
LAYERS = ("A", "B")                                    # C (換股) 已關閉 (使用者 10/22)


def load():
    c = json.load(open(PATH, encoding="utf-8"))
    c["news_hosts"] = {k: v for k, v in c["news_hosts"].items() if not k.startswith("_")}
    return c


def now():
    return dt.datetime.now(TZ).replace(microsecond=0)


def resolve_mode(requested: str | None, layers):
    """回傳 (mode, layers, note)。enabled 需要設定檔 allow_enabled=true (使用者手動) 且命令列明確指定層級; 否則降為 shadow"""
    c = load()
    mode = requested or c["default_mode"]
    if mode not in MODES: raise ValueError(f"mode {mode} not in {MODES}")
    layers = tuple(sorted(set(layers or ()))) if layers else ()
    bad = [x for x in layers if x not in LAYERS]
    if bad: raise ValueError(f"unknown layers {bad}")
    if layers and layers not in (("A",), ("A", "B")):
        raise ValueError(f"layers 必須是 A 或 A,B (C 已關閉), 收到 {layers}")
    if mode == "enabled":
        if not c.get("allow_enabled"):
            return "shadow", layers, "enabled 被拒: configs/event_overlay.json allow_enabled=false (需使用者手動開啟) → 以 shadow 執行"
        if not layers:
            return "shadow", layers, "enabled 被拒: 未指定 --layers → 以 shadow 執行"
    return mode, layers, ""


def restrict_cfg(c=None):
    """restrict.plan_day / new_restriction 用的參數 (持久限制 + 第二層上限)"""
    c = c or load()
    return dict(c["restrictions"], **c["layer_B"])
