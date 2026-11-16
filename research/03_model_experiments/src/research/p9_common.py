"""
Phase 9 (模型實驗 v1) 共用: 路徑、雜湊 (LF 正規化)、因子清單、試驗紀錄。
計畫: reports/MODEL_EXPERIMENT_PLAN_v1.md (凍結 sha256 見 outputs/p9/PLAN_SHA256.txt)
"""
from __future__ import annotations
import csv, datetime, hashlib, json, os

RV = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ROOT = os.path.abspath(os.path.join(RV, "..", ".."))                       # = src/engine/data.py 的 ROOT
OUT = os.path.join(RV, "outputs", "p9")
PLAN = os.path.join(RV, "reports", "MODEL_EXPERIMENT_PLAN_v1.md")
REPRO_REL = os.path.join("examination", "audit_inlcude_bloombreg", "repro", "factor_research")
V3_REL = os.path.join(REPRO_REL, "inlcude_bloombreg", "v3_比賽回測")
YUSHAN = os.path.join(ROOT, "Yushan_Project_1017")                          # 補件來源 (唯讀)
TEXT_EXT = (".py", ".md", ".csv", ".json", ".txt", ".yaml")

IN_ = ["BP_IN", "CNTD60_IN", "DY_IN", "EP_IN", "EREV13_IN", "F_HOLD_IN", "MOM_12_1_IN", "MOM_6_1_IN", "REV_3_12_IN",
       "REV_VS_HIGH_IN", "REV_YOY_Z_IN", "SKEW60_IN", "SP_IN", "SUE_BBG_IN"]
BBG = ["COVER", "COVER_CHG13", "EREV4", "EREV13", "SREV4", "SREV13", "TGT_REV4", "TGT_REV13", "RATING", "REC_CHG4",
       "NET_UPGR4", "BUY_SHARE", "FSP", "SUE_BBG", "USX_F3_5", "USX_F3_10", "USX_F3_20"]
NEWS = ["NEWS_HEAT_AB", "NEWS_SENT7", "NEWS_SENT28"]
TRUNC_DIFF = ["A101_055", "A101_028"]                                      # 截斷差異比例 > 0.5% (§1.3)
COMPOSITION = ["A101_002", "A101_003", "A101_013", "A101_019", "A101_032", "A101_033", "A101_039", "A101_044",
               "A101_050", "A101_052", "A101_056", "F_DIVERGE20", "T_DIVERGE20", "BETA_MKT60", "IVOL60", "RET_REL_MKT20"]
FEATURE_LISTS = {"tej237": "p9_features_tej237.txt", "model235": "p9_features_model235.txt", "nocs219": "p9_features_nocs219.txt"}


def sha256_file(path):
    """文字檔先把 CRLF 正規化為 LF 再算 (計畫 §7); 二進位檔直接算"""
    h = hashlib.sha256()
    if path.lower().endswith(TEXT_EXT):
        h.update(open(path, "rb").read().replace(b"\r\n", b"\n"))
    else:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def sha256_raw(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def feature_list(name):
    with open(os.path.join(RV, "configs", FEATURE_LISTS[name]), encoding="utf-8") as f:
        return [x.strip() for x in f if x.strip()]


def verify_plan():
    want = open(os.path.join(OUT, "PLAN_SHA256.txt"), encoding="utf-8").read().split()[0]
    got = sha256_file(PLAN)
    if got != want:
        raise RuntimeError(f"計畫雜湊不符: {got} != {want} (計畫凍結後不得修改)")
    return got


def now_tw():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(timespec="seconds")


def trial_log(step, result, *, trial="", voided=False, reason="", code_sha="", input_sha=""):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, "trial_log.csv"); new = not os.path.exists(p)
    with open(p, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "step", "trial", "result", "voided", "reason", "code_sha256", "input_sha256"])
        w.writerow([now_tw(), step, trial, result, voided, reason, code_sha, input_sha])


def write_json(name, obj):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
