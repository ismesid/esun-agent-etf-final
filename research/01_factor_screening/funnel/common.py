"""共用: 載入所有因子檔 (factors.pkl + factors_*.pkl) 與分組表"""
import glob, numpy as np, pandas as pd

def load_factors():
    F = {}
    for f in ["factors.pkl"] + sorted(glob.glob("factors_*.pkl")):
        F.update(pd.read_pickle(f))
    return F

def load_meta():
    return pd.concat([pd.read_csv(f) for f in ["factor_meta.csv"] + sorted(glob.glob("factor_meta_*.csv"))],
                     ignore_index=True).drop_duplicates("factor")


def membership(P, pit_path="pit_universe.csv", official_path="official_universe_2026.csv"):
    """時點正確股票池: Y 年 8/1 ~ Y+1 年 7/31 用 Y 年 7 月底的上市前100+上櫃前50。
    2018 年 1~7 月沿用 2018 名單; 2026 年 8 月起用主辦單位正式名單。"""
    import numpy as np
    dates, cols = P["close"].index, P["close"].columns
    pit = pd.read_csv(pit_path, dtype={"code": str})
    off = pd.read_csv(official_path, dtype={"ticker": str}, encoding="utf-8-sig")
    lists = {y: set(g.code) for y, g in pit.groupby("year")}
    lists[2026] = set(off.ticker)
    mem = pd.DataFrame(False, index=dates, columns=cols)
    for y, codes in lists.items():
        start = pd.Timestamp(f"{y}-08-01") if y > 2018 else dates[0]
        end = pd.Timestamp(f"{y + 1}-07-31")
        c = [x for x in cols if x in codes]
        mem.loc[(dates >= start) & (dates <= end), c] = True
    return mem


def official_codes(path="official_universe_2026.csv"):
    return set(pd.read_csv(path, dtype={"ticker": str}, encoding="utf-8-sig").ticker)


def eligible(P, next_day=True, pit=True, universe=None):
    """d 日可評估 / 可選的股票: 上市滿 120 交易日、d 日沒停牌 (next_day: d+1 也沒停牌, 才能成交)。
    universe: None / "pit" = 當時的前 150 大 (時點正確); "official" = 比賽的 150 檔 (固定名單);
              "theme" = 比賽 150 檔 ∩ AI 硬體主題池 (theme_pool.csv)
    pit=False 且 universe=None: 不限股票池 (面板內全部)"""
    halt = P["halt"].fillna(1) > 0
    e = (P["listed"].cumsum() >= 120) & ~halt
    if next_day:
        e &= ~halt.shift(-1, fill_value=True)
    if universe is None and pit:
        universe = "pit"
    if universe == "pit":
        e &= membership(P)
    elif universe in ("official", "theme"):
        codes = official_codes()
        if universe == "theme":
            codes &= set(pd.read_csv("theme_pool.csv", dtype={"code": str}).code)
        e &= pd.DataFrame(np.broadcast_to([c in codes for c in e.columns], e.shape), index=e.index, columns=e.columns)
    return e


# 第五輪核心: 四支柱 (時點正確股票池, 2018-24 挑選; 見 08_pillars.py)
PILLARS = {
    "趨勢": ["CNTD60", "MOM_12_1", "MOM_6_1", "SUMP60", "RSQR60"],
    "營收": ["REV_3_12", "REV_ACCEL3", "REV_YOY_Z"],
    "價值": ["DY", "EP", "SP", "BP"],
    "外資持股": ["F_HOLD"],
}
PILLAR_COL = {"趨勢": "PILLAR_TREND", "營收": "PILLAR_REV", "價值": "PILLAR_VALUE", "外資持股": "PILLAR_FHOLD"}


def pillar_scores(F, R, elig, pillars=PILLARS):
    """每個支柱 = 支柱內因子 (乘上方向) 的截面排名平均, 再排名成 0~1; 缺一半以上因子 = 缺值"""
    out = {}
    for k, names in pillars.items():
        s = None
        for n in names:
            r = (F[n].astype(float) * R.loc[n, "sign"]).where(elig).rank(axis=1, pct=True)
            s = r if s is None else s.add(r, fill_value=0)
        cnt = sum(F[n].where(elig).notna().astype(int) for n in names)
        out[k] = (s / cnt).where(cnt >= len(names) * 0.5).rank(axis=1, pct=True)
    return out


def combined_score(PS, elig, use=tuple(PILLARS)):
    """支柱等權; 某支柱缺值時用 0.5 (中位) 代替"""
    return (sum(PS[p].fillna(0.5).where(elig) for p in use) / len(use)).where(elig)
