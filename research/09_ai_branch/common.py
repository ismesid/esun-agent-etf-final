r"""
AI 全權支線（組 B）共用：路徑、交易日、官方 150 檔、名稱、產業。
只用 import 讀 remediation_v1 的解析器與因子程式（同 tools/weekly_review.py 的做法）；本支線只寫 D:\esun-agent-fund\ai_branch\。
"""
from __future__ import annotations
import datetime as dt, hashlib, json, os, sys
import pandas as pd

ROOT = r"D:\esun-agent-fund"
AI = os.path.join(ROOT, "ai_branch")
RV = os.path.join(ROOT, "examination", "remediation_v1")
CACHE = os.path.join(AI, "cache")
RUNS = os.path.join(AI, "runs")
REPORTS = os.path.join(AI, "reports")
TZ = dt.timezone(dt.timedelta(hours=8))

BACKTEST_FIRST_ASOF, BACKTEST_LAST_ASOF = "2026-07-31", "2026-10-21"     # 交易日 8/3–10/22
CONTEST_FIRST_ASOF = "2026-10-22"                                        # 交易日 10/27 起（10/23 颱風休市、10/26 光復節補假）
DECISION_HOUR = 22                                                       # 新聞截止：決定日 22:00

if RV not in sys.path:
    sys.path.insert(0, RV)
from src.live import daily as D, factors as FX          # noqa: E402

# 證交所／櫃買中心產業別代碼（公司基本資料 t187ap03_L、mopsfin_t187ap03_O 的「產業別」）
INDUSTRY = {"01": "水泥", "02": "食品", "03": "塑膠", "04": "紡織纖維", "05": "電機機械", "06": "電器電纜", "08": "玻璃陶瓷",
            "09": "造紙", "10": "鋼鐵", "11": "橡膠", "12": "汽車", "14": "建材營造", "15": "航運", "16": "觀光餐旅", "17": "金融保險",
            "18": "貿易百貨", "19": "綜合", "20": "其他", "21": "化學", "22": "生技醫療", "23": "油電燃氣", "24": "半導體",
            "25": "電腦及週邊設備", "26": "光電", "27": "通信網路", "28": "電子零組件", "29": "電子通路", "30": "資訊服務",
            "31": "其他電子", "32": "文化創意", "33": "農業科技", "35": "綠能環保", "36": "數位雲端", "37": "運動休閒", "38": "居家生活"}


def jload(p, default=None):
    if not os.path.exists(p):
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def jdump(obj, p):
    """原子寫入（tmp + replace），中斷不留半個檔"""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, default=str)
    os.replace(tmp, p)


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_file(p) -> str:
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


_TD = None
def trading_days() -> pd.DatetimeIndex:
    """與正式系統同口徑（TEJ 交易日 + 證交所休市表 + configs/calendar_closures.json）"""
    global _TD
    if _TD is None:
        _TD = D.trading_days()
    return _TD


def td_list(start: str, end: str) -> list[str]:
    TD = trading_days()
    return [d.strftime("%Y-%m-%d") for d in TD[(TD >= pd.Timestamp(start)) & (TD <= pd.Timestamp(end))]]


def td_shift(d: str, k: int) -> str:
    """d 往後（k>0）或往前（k<0）第 k 個交易日；d 必須是交易日"""
    TD = trading_days()
    i = TD.get_loc(pd.Timestamp(d))
    return TD[i + k].strftime("%Y-%m-%d")


def next_td(d: str) -> str:
    TD = trading_days()
    return TD[TD > pd.Timestamp(d)][0].strftime("%Y-%m-%d")


def cutoff_ts(asof: str) -> int:
    """決定日 asof 的新聞截止（22:00 台灣時間）→ unix 秒"""
    return int(dt.datetime.fromisoformat(f"{asof}T{DECISION_HOUR:02d}:00:00+08:00").timestamp())


_U = None
def universe() -> pd.DataFrame:
    """官方 150 檔：code, name, market, industry"""
    global _U
    if _U is None:
        u = pd.read_csv(os.path.join(ROOT, "factor_research", "official_universe_2026.csv"), dtype=str, encoding="utf-8-sig")
        ind = {}
        for f, kc, ki in (("twse_company.json", "公司代號", "產業別"), ("tpex_company.json", "SecuritiesCompanyCode", "SecuritiesIndustryCode")):
            for r in jload(os.path.join(CACHE, "static", f), []):
                ind[str(r[kc]).strip()] = INDUSTRY.get(str(r[ki]).strip().zfill(2), "其他")
        u = u.rename(columns={"ticker": "code"})
        u["industry"] = u.code.map(ind).fillna("其他")
        _U = u.reset_index(drop=True)
    return _U


def codes150() -> list[str]:
    return list(universe().code)
