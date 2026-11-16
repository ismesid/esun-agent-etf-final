"""
模型交接的特徵契約 (RM-31..34)。
 - predictors: 只允許 allowlist 中的候選因子欄位 (+ date, code)
 - 永久禁止: 任何分數 (SCORE_*)、in_official150 / official 旗標、label* / fwd* / ret_fwd*、彭博目標價水準等已知前視欄位
 - 訓練資料: 每列 label_available_at ≤ training_cutoff 且 date ≤ training_cutoff; 2018-08-01 以前不得作正式評估
"""
from __future__ import annotations
import re
import pandas as pd

FORBIDDEN_PATTERNS = [r"^SCORE", r"official", r"^label", r"fwd", r"^ret_fwd", r"^target", r"^y_", r"^TGT_PX", r"^EST_PE"]
KEYS = {"date", "code"}
FORMAL_START = pd.Timestamp("2018-08-01")


class ContractViolation(ValueError):
    pass


def check_predictor_columns(columns, allowlist):
    cols = [c for c in columns if c not in KEYS]
    bad = [c for c in cols if any(re.search(p, c, re.I) for p in FORBIDDEN_PATTERNS)]
    if bad:
        raise ContractViolation(f"forbidden columns: {bad}")
    extra = [c for c in cols if c not in set(allowlist)]
    if extra:
        raise ContractViolation(f"columns not in allowlist: {extra}")
    return True


def training_rows(labels: pd.DataFrame, cutoff, horizon: int):
    """回傳可訓練的 label 列: 標籤已成熟 (label_available_at ≤ cutoff 當日收盤) 且 date ≥ 2018-08-01"""
    cut = pd.Timestamp(cutoff).tz_localize("Asia/Taipei") + pd.Timedelta(hours=23, minutes=59)
    x = labels[(labels.horizon == horizon)]
    avail = pd.to_datetime(x.label_available_at)
    ok = avail.notna() & (avail <= cut) & (pd.to_datetime(x.date) >= FORMAL_START)
    return x[ok]


def assert_training_frame(df: pd.DataFrame, cutoff, allowlist, label_col="label"):
    check_predictor_columns([c for c in df.columns if c not in (label_col, "label_available_at", "horizon",
                                                                  "label_start_date", "label_end_date")], allowlist)
    cut = pd.Timestamp(cutoff)
    if (pd.to_datetime(df.date) > cut).any():
        raise ContractViolation("feature rows after cutoff")
    if "label_available_at" in df:
        a = pd.to_datetime(df.label_available_at)
        if a.isna().any() or (a > cut.tz_localize("Asia/Taipei") + pd.Timedelta(hours=23, minutes=59)).any():
            raise ContractViolation("immature labels in training frame")
    return True
