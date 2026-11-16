# -*- coding: utf-8 -*-
"""端到端測試：python tests/test_pipeline.py（約 10 秒，不需網路與 API Key）。"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "tests" / "data"
sys.path.insert(0, str(ROOT))


def run(*args):
    r = subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout, r.stderr)
        raise SystemExit(f"失敗：{args[0]}")
    return r.stdout


def check(cond, msg):
    print(("通過 " if cond else "失敗 ") + msg)
    if not cond:
        raise SystemExit(1)


import text_time as TT
from extract_numbers import extract, infer_period

cal = TT.build_calendar(extend_to="2026-11-30")
# FinMind 時間是 UTC：00:29 UTC = 台北 08:29（可用當天）；00:31 UTC = 08:31（隔天）
pub, d_only = TT.parse_published(["2026-10-14 00:29:00", "2026-10-14 00:31:00", "2026-10-23 10:00:00",
                                  "2026-10-14 00:00:00", "2026-10-13 22:00:00"])
got = list(TT.tradable_date(pub, d_only, cal).dt.strftime("%Y-%m-%d"))
check(got == ["2026-10-14", "2026-10-15", "2026-10-27", "2026-10-15", "2026-10-14"], f"UTC→台北、08:30 截止、假日 {got}")
check(infer_period("鴻海12月營收年減5%", pd.Timestamp("2026-01-05")) == ("monthly", "2025-12"), "跨年月營收年份修正")
check(extract("台積電9月營收3,312億元 年增36.4%")["amount_yi"] == 3312, "千分位金額")
check(extract("營收年增逾三成")["yoy_pct"] == 30, "中文『三成』")
# (b) 正負號與指標：實際新聞標題（10/16 審查 deadline_rule_ct_late 時發現）
_yy = lambda t: extract(t)["yoy_pct"]
check(_yy("營收:順達(3211)9月營收7億7609萬元,月增率-53.71%,年增率-34.05% - ww2.money-link.com.tw") == -34.05
      and extract("營收:順達(3211)9月營收7億7609萬元,月增率-53.71%,年增率-34.05%")["mom_pct"] == -53.71
      and _yy("營收:譜瑞-KY(4966)9月營收15億313萬元,月增率13.28%,年增率-8.35% - ww2.money-link.com.tw") == -8.35
      and _yy("營收:新普(6121)9月營收60億4737萬元,月增率-10.44%,年增率-20.60% - ww2.money-link.com.tw") == -20.6
      and _yy("鴻海12月營收年減5%") == -5 and _yy("年減-5%") == -5 and _yy("營收年增12.3%") == 12.3,
      "年增率-34.05% → −34.05（保留負號）、年減5% → −5")
check(pd.isna(_yy("載板漲價超級補!南電:8月獲利年增732% - 自由財經"))
      and pd.isna(_yy("ABF載板南電創新天價! 8月獲利提前公布「年增逾664%」 - ETtoday財經雲"))
      and pd.isna(_yy("南電8月獲利年增664% 外資最新目標價曝 - 鏡週刊Mirror Media"))
      and pd.isna(_yy("南電9月營收轉雙增/前三季年增逾4成 Q4續看升- 股市爆料同學會 - cmoney.tw"))
      and _yy("南電9月營收搶先公告!年增高達57.82% - 自由財經") == 57.82
      and _yy("台積電營收／月減0.6%、年增54.6%，前九月營收3.90兆、年增41.1%") == 54.6
      and _yy("台積電 9 月營收年增逾 5 成！前三季逼近 3.9 兆元") == 50,
      "南電 664%：是「8月獲利」年增，不是營收；「前三季年增」是累計 → 都不算營收 YoY")
_p = pd.Timestamp("2026-10-08 14:00", tz="Asia/Taipei")
check(infer_period("台積電9月營收5,118億！年增54.6% 第三季破1.49兆優於財測預期", _p) == ("monthly", "2026-09")
      and infer_period("聯發科9月營收月減13%、年增1.97% Q4營運表現受關注", _p) == ("monthly", "2026-09")
      and infer_period("台積電Q3營收季增17.6% 再創新高", _p) == ("quarterly", "2026-Q3"), "月營收優先於季")
from extract_numbers import own_segment
_al = {"6187": ["6187", "萬潤"], "2330": ["2330", "台積電", "台積"]}
_t = "台積電9月營收年增54% 供應鏈萬潤受惠"
check(extract(own_segment(_t, "6187", _al) or "")["yoy_pct"] != extract(_t)["yoy_pct"]
      and extract(own_segment(_t, "2330", _al))["yoy_pct"] == 54
      and own_segment("大盤營收年增10%", "2330", _al) is None, "別家公司的 YoY 不算給本股")
from universe import load_aliases
_AL = load_aliases(ROOT / "universe/ai_candidates_104.csv", ROOT / "universe/aliases.csv")
_seg = lambda t, sid: own_segment(t, sid, _AL)
check(_seg("南亞科9月營收年增30%", "1303") is None and _seg("南亞科9月營收年增30%", "2408") is not None
      and _seg("南亞電路板營收年增5%", "1303") is None and _seg("南亞電路板營收年增5%", "8046") is not None
      and _seg("南亞科、南亞營收齊揚 年增3%", "1303") == "南亞營收齊揚 年增3%", "南亞 不被 南亞科／南亞電路板 誤認")
check(_seg("全世界都在搶AI晶片 營收年增50%", "5347") is None and _seg("世界先進9月營收年增8%", "5347") is not None,
      "世界(5347) 只認「世界先進」")
check(_seg("世界營收／8月36.5億元 年增12%", "5347") == "世界營收／8月36.5億元 年增12%"
      and _seg("世界9月營收年增8%", "5347") is not None
      and _seg("快訊：世界 9月營收年增8%", "5347") is None                      # 中間有空白、不在開頭 → 不算（保守）
      and _seg("晶圓代工三雄：世界8月營收年增5%", "5347") == "世界8月營收年增5%"
      and _seg("世界盃帶動 營收年增3%", "5347") is not None                     # 標題開頭一律算（使用者規則）
      and _seg("全世界營收最高的晶片公司", "5347") is None                     # 「全世界」不算
      and _seg("三雄齊揚 世界先進9月營收", "5347") is not None
      and _seg("AI需求席捲全世界 台積電營收年增40%", "5347") is None, "世界(5347)：標題開頭或後接 營收／N月營收／先進 也算")
check(_seg("日月光9月營收年增12%", "3711") == "日月光9月營收年增12%" and _seg("貿聯9月營收", "3665") is not None
      and _seg("股價12330元 營收年增5%", "2330") is None, "省略字、去 -KY、代號不在長數字裡")

run("tests/make_synthetic.py", D)
P = D / "processed"
run("extract_numbers.py", "--input", P / "classified_events.csv", "--prices", D / "raw/prices.csv", "--output", P / "extracted_events.csv")
run("score_events.py", "--input", P / "extracted_events.csv", "--prices", D / "raw/prices.csv",
    "--output", P / "event_scores.csv", "--audit", P / "event_score_audit.csv")
ev = pd.read_csv(P / "event_scores.csv", dtype={"stock_id": str})
check(ev["headline"].str.contains("轉載").sum() == 0, "隔天轉載沒有變成新事件")
check(not ev.duplicated(["stock_id", "event_type", "tradable_date"]).any(), "同股票同類型同一可交易日只有一個事件")
check(ev["event_id"].is_unique, "event_id 不重複")
# 刪掉所有追蹤報導（非事件日的文章）後重跑，event_id 不應改變
_ext = pd.read_csv(P / "extracted_events.csv", dtype=str, keep_default_na=False)
_aud = pd.read_csv(P / "event_score_audit.csv", dtype=str, keep_default_na=False)
_fu = set(_aud.merge(ev[["event_id", "tradable_date"]], on="event_id", suffixes=("", "_ev"))
          .query("tradable_date != tradable_date_ev")["article_id"])
_ext[~_ext["article_id"].isin(_fu)].to_csv(P / "extracted_no_followups.csv", index=False, encoding="utf-8-sig")
run("score_events.py", "--input", P / "extracted_no_followups.csv", "--prices", D / "raw/prices.csv",
    "--output", P / "event_scores_nofu.csv", "--audit", P / "event_score_audit_nofu.csv")
_ev2 = pd.read_csv(P / "event_scores_nofu.csv", dtype=str)
check(len(_fu) > 0 and set(_ev2["event_id"]) == set(ev["event_id"]), f"event_id 不因後續文章改變（移除 {len(_fu)} 篇追蹤報導）")

run("event_study.py", "--events", P / "event_scores.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_rule",
    "--train-end", "2025-12-31", "--out-dir", P)
G = pd.read_csv(P / "G_by_type.csv").set_index("event_type")
check(0.010 < G.loc["revenue", "G"] < 0.020, f"revenue G = {G.loc['revenue','G']:.4f}（理論約 0.015）")

run("event_study.py", "--events", P / "event_scores.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_llm",
    "--train-end", "2025-12-31", "--out-dir", P / "llm")
GL = pd.read_csv(P / "llm" / "G_by_type.csv").set_index("event_type")
for t in ("orders", "capacity"):
    check(abs(GL.loc[t, "g"]) < 2.5 * GL.loc[t, "se"], f"無效果類型 {t} 不顯著（g={GL.loc[t,'g']:.4f}, se={GL.loc[t,'se']:.4f}）")
check(GL.loc["policy_risk", "G"] < 0 and GL.loc["earnings", "G"] > 0, "有效果類型方向正確")

# 舊做法：用發布日期當事件日（盤中新聞算進當天）→ 應高估
leak = ev.copy()
ext = pd.read_csv(P / "event_score_audit.csv", dtype={"stock_id": str})
first_pub = ext[ext["event_id"].astype(str) != "nan"].groupby("event_id")["published_taipei"].min().str[:10]
leak["tradable_date"] = leak["event_id"].map(first_pub)
pd_dates = pd.to_datetime(pd.read_csv(D / "raw/prices.csv", usecols=["date"])["date"].unique())
leak = leak[pd.to_datetime(leak["tradable_date"]).isin(pd_dates)]
leak.to_csv(P / "leaky_events.csv", index=False)
run("event_study.py", "--events", P / "leaky_events.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_rule",
    "--train-end", "2025-12-31", "--out-dir", P / "leaky")
GK = pd.read_csv(P / "leaky" / "G_by_type.csv").set_index("event_type")
check(GK.loc["revenue", "g"] > G.loc["revenue", "g"] * 1.25,
      f"舊做法有前視偏誤：舊 g={GK.loc['revenue','g']:.4f} > 新 g={G.loc['revenue','g']:.4f}")

out = run("build_event_signal.py", "--events", P / "event_scores.csv", "--g-table", P / "G_by_type.csv",
          "--prices", D / "raw/prices.csv", "--as-of", "2026-10-14", "--universe", D / "universe.csv", "--out-dir", P)
sig = pd.read_csv(P / "daily_text_signal_2026-10-14.csv", dtype={"stock_id": str})
imp = pd.read_csv(P / "event_impacts_for_graph_2026-10-14.csv", dtype={"stock_id": str})
check(len(sig) == 40, "as-of 輸出完整 40 檔面板")
check(not sig["g_in_sample"].any(), "估計期之後的因子標記為樣本外")
check((pd.to_datetime(imp["tradable_date"]) <= "2026-10-14").all(), "因子只用 T 日以前可得的事件")

# fetch_prices：更新模式只補新日期；只有 402/429 算額度（假 session，不呼叫 FinMind）
import fetch_prices as FP
_old = pd.DataFrame({"stock_id": ["2330", "2330", "2454"], "date": ["2026-10-13", "2026-10-14", "2026-10-20"]})
check(FP.plan_jobs(_old, ["2330", "2454", "9999"], "2024-06-01", "2026-10-20", update=True)
      == [("2330", "2026-10-15"), ("9999", "2024-06-01")]
      and FP.plan_jobs(_old, ["2330", "9999"], "2024-06-01", "2026-10-20", update=False) == [("9999", "2024-06-01")],
      "fetch_prices 更新模式只補新日期")


class _Resp:
    def __init__(self, code, payload):
        self.status_code, self._p = code, payload
    def raise_for_status(self):
        if self.status_code >= 400:
            raise FP.requests.HTTPError(f"{self.status_code}")
    def json(self):
        return self._p


def _kind(code, payload):
    sess = type("S", (), {"get": lambda self, *a, **k: _Resp(code, payload)})()
    try:
        FP.fetch_one(sess, "2330", "2026-10-15", "2026-10-20", {})
        return "ok"
    except FP.QuotaError:
        return "quota"
    except Exception:
        return "error"


check([_kind(402, {}), _kind(429, {}), _kind(200, {"status": 402, "msg": "upper limit", "data": []}),
       _kind(400, {}), _kind(200, {"status": 400, "msg": "bad data_id", "data": []}), _kind(200, {"status": 200, "data": []})]
      == ["quota", "quota", "quota", "error", "error", "ok"], "fetch_prices 只有 402/429 算額度用完")

# daily_run：只用 dry-run 與假資料，不呼叫 FinMind
import daily_run as DR
from datetime import datetime as _dt, timezone as _tz
_st = D / "last_fetch_utc.txt"
if _st.exists():
    _st.unlink()
_now = _dt(2026, 10, 21, 0, 10, tzinfo=_tz.utc)                     # 台北 10/21 08:10
_a = DR.fetch_days(_st, _now, 7)
_st.write_text("2026-10-23")                                        # 上週五早上抓到 UTC 10/23
_b = DR.fetch_days(_st, _dt(2026, 10, 26, 23, 50, tzinfo=_tz.utc), 7)   # 台北 10/27(二) 07:50
_st.write_text("2026-09-01")
_c = DR.fetch_days(_st, _now, 7)
check(_a == ("2026-10-20", "2026-10-21") and _b == ("2026-10-23", "2026-10-26") and _c == ("2026-10-15", "2026-10-21"),
      f"daily_run 抓新聞日期：平日兩天、週末後補到上次、最多 7 天 {_a} {_b} {_c}")


_asof = ev.loc[ev["event_type"].eq("revenue") & ev["e_rule"].notna(), "tradable_date"].max()   # 有營收事件的最後一天


def _daily(*extra, out="live", as_of=None):
    args = ["daily_run.py", "--dry-run", "--as-of", as_of or "2026-10-14", "--news-history", P / "classified_events.csv",
            "--prices", D / "raw/prices.csv", "--g-table", P / "G_by_type.csv", "--universe", D / "universe.csv",
            "--out-dir", D / out, "--mops-raw-dir", D / "mops_none", *extra]
    return subprocess.run([sys.executable, *map(str, args)], cwd=ROOT, capture_output=True, text=True)


# 對照組：用完整歷史事件直接算同一天
run("build_event_signal.py", "--events", P / "event_scores.csv", "--g-table", P / "G_by_type.csv",
    "--prices", D / "raw/prices.csv", "--as-of", _asof, "--universe", D / "universe.csv", "--out-dir", P)
ref = pd.read_csv(P / f"daily_text_signal_{_asof}.csv", dtype={"stock_id": str}).set_index("stock_id")["text_event_alpha"]
r = _daily(as_of=_asof)
dsig = pd.read_csv(D / f"live/daily_text_signal_{_asof}.csv", dtype={"stock_id": str})
diff = (dsig.set_index("stock_id")["text_event_alpha"] - ref.reindex(dsig["stock_id"]).astype(float).values).abs().max()
check(r.returncode == 0 and len(dsig) == 40 and not dsig["signal_source"].str.contains("FALLBACK").any()
      and "略過抓新聞" in r.stdout and dsig["text_event_alpha"].ne(0).any() and diff < 1e-6,
      f"daily_run dry-run 跑完全程，與完整歷史算的一致（{_asof}，非 0 {int(dsig['text_event_alpha'].ne(0).sum())} 檔，最大差 {diff:.1e}）")
r = _daily("--g-table", D / "no_such_G.csv", out="live_fail1")
fz = pd.read_csv(D / "live_fail1/daily_text_signal_2026-10-14.csv", dtype={"stock_id": str})
check(r.returncode == 2 and len(fz) == 40 and (fz["text_event_alpha"] == 0).all()
      and fz["signal_source"].str.startswith("FALLBACK_ZERO").all() and "失敗" in r.stdout, "daily_run 缺 G 表 → 全 0 檔＋警告")
pd.read_csv(P / "classified_events.csv").drop(columns=["title"]).to_csv(D / "broken_news.csv", index=False)
r = _daily("--news-history", D / "broken_news.csv", out="live_fail2")
fz = pd.read_csv(D / "live_fail2/daily_text_signal_2026-10-14.csv", dtype={"stock_id": str})
check(r.returncode == 2 and len(fz) == 40 and (fz["text_event_alpha"] == 0).all() and "已輸出全部為 0" in r.stdout,
      "daily_run 輸入壞掉（未預期例外）→ 全 0 檔＋警告")
pd.read_csv(P / "G_by_type.csv").assign(score_col="e_bogus").to_csv(D / "bad_G.csv", index=False)
r = _daily("--g-table", D / "bad_G.csv", out="live_fail4", as_of=_asof)
fz = pd.read_csv(D / f"live_fail4/daily_text_signal_{_asof}.csv", dtype={"stock_id": str})
check(r.returncode == 2 and "build_event_signal 失敗" in r.stdout and (fz["text_event_alpha"] == 0).all(),
      "daily_run 子步驟（build_event_signal）失敗 → 全 0 檔＋警告")
r = _daily("--as-of", "2026-10-26", out="live_fail3")
check(r.returncode == 2 and "不是交易日" in r.stdout, "daily_run 休市日會警告")

# collect_news：網路中斷要等待重試同一組，不能跳過；只有 400/404 這類資料錯誤才跳過（假 session，不呼叫 FinMind）
import collect_news as CN
import requests as _rq
import urllib3 as _u3


class _NewsResp:
    def __init__(self, code=200, payload=None):
        self.status_code = code
        self._p = payload if payload is not None else {"status": 200, "data": []}
    def raise_for_status(self):
        if self.status_code >= 400:
            raise _rq.HTTPError(f"{self.status_code} Error", response=self)
    def json(self):
        return self._p


class _FlakySession:
    """第 fail_from ~ fail_to 次呼叫（含）模擬斷線，其他回傳一篇新聞。"""
    def __init__(self, fail_from=0, fail_to=-1, errors=None, special=None):
        self.n, self.fail_from, self.fail_to, self.special = 0, fail_from, fail_to, special or {}
        self.errors = errors or [_rq.ConnectionError("Max retries exceeded (NameResolutionError)")]
        self.calls = []
    def get(self, url, params=None, **kw):
        self.n += 1
        self.calls.append((params["data_id"], params["start_date"]))
        if params["data_id"] in self.special:
            return self.special[params["data_id"]]
        if self.fail_from <= self.n <= self.fail_to:
            raise self.errors[self.n % len(self.errors)]
        return _NewsResp(payload={"status": 200, "data": [
            {"date": params["start_date"] + " 01:00:00", "stock_id": params["data_id"], "title": f"t{self.n}",
             "description": "", "link": f"https://x/{self.n}", "source": "s"}]})
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False


_net = [_rq.ConnectionError("dns"), _rq.Timeout("t"), _u3.exceptions.NameResolutionError("h", None, "x"),
        _rq.HTTPError("503", response=_NewsResp(503)), _rq.JSONDecodeError("bad", "<html>", 0)]
check([CN.classify_error(e) for e in _net] == ["network"] * 5
      and [CN.classify_error(_rq.HTTPError(str(c), response=_NewsResp(c))) for c in (402, 429, 400, 404)]
      == ["quota", "quota", "data", "data"]
      and CN.classify_error(ValueError("FinMind API 狀態異常：Requests reach the upper limit")) == "quota"
      and CN.classify_error(_rq.ConnectionError("https://api/...data_id=2402&limit=1")) == "network"
      and CN.classify_error(AttributeError("x")) == "bug",
      "collect_news 錯誤分類：網路／額度／資料（不靠訊息字串）")

_waits = []
_fs = _FlakySession(fail_from=1, fail_to=12, errors=_net)
_got = CN.fetch_with_retry("2330", "2026-10-01", _fs, sleep=_waits.append)
check(len(_got) == 1 and _waits == [60] * 9 + [300] * 3 and set(_fs.calls) == {("2330", "2026-10-01")},
      f"collect_news 斷線 12 次後恢復：前 9 次等 60 秒、第 10 次起等 300 秒，重試同一組（{len(_waits)} 次等待）")
try:
    CN.fetch_with_retry("2330", "2026-10-01", _FlakySession(special={"2330": _NewsResp(404)}), sleep=_waits.append)
    _ok404 = False
except _rq.HTTPError:
    _ok404 = True
check(_ok404 and len(_waits) == 12, "collect_news 404 不重試，直接交給上層跳過")

# 整支跑一次：第 3–40 次呼叫斷線。第 3 次是 9999（回 404，跳過），第 4–40 次全落在 2330 10/02（從最新日期往回抓；重試 37 次後第 41 次成功）
# → 只有 9999 被跳過，其他 6 組全部完成
_out = D / "news_flaky.csv"
for f in (_out, _out.with_suffix(".done.csv")):
    if f.exists():
        f.unlink()
_fs = _FlakySession(fail_from=3, fail_to=40, special={"9999": _NewsResp(404)})
_orig = (CN.requests.Session, CN.time.sleep, sys.argv)
_slept = []
CN.requests.Session = lambda: _fs
CN.time.sleep = _slept.append
sys.argv = ["collect_news.py", "--start", "2026-10-01", "--end", "2026-10-03", "--stocks", "2330", "2454", "9999",
            "--output", str(_out), "--sleep", "0"]
try:
    import contextlib, io
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf), contextlib.redirect_stderr(_buf):
        CN.main()
finally:
    CN.requests.Session, CN.time.sleep, sys.argv = _orig
_done = pd.read_csv(_out.with_suffix(".done.csv"), dtype=str)
_news = pd.read_csv(_out, dtype={"stock_id": str}, encoding="utf-8-sig")
check(len(_done) == 6 and set(_done["stock_id"]) == {"2330", "2454"} and len(_news) == 6
      and _slept.count(60) == 9 and _slept.count(300) == 28 and "網路中斷，等待中" in _buf.getvalue()
      and _fs.calls.count(("2330", "2026-10-02")) == 38,
      f"collect_news 斷線 37 次後恢復：同一組重試到成功，沒有任何一組因斷線被跳過，只跳過 404")

# fetch_month_revenue：假資料與假 session，不呼叫 FinMind
import fetch_month_revenue as FMR
import numpy as np
_cal = TT.build_calendar(extend_to="2026-12-31")


def _mr_rows(sid, base, ct_from="2026-04", late=None):
    out = []
    for per in pd.period_range("2024-01", "2026-09", freq="M"):
        rev = base * (1.5 if per.year == 2026 else 1.2 if per.year == 2025 else 1.0)
        nxt = (per + 1).to_timestamp()
        row = {"date": nxt.strftime("%Y-%m-%d"), "stock_id": sid, "country": "Taiwan", "revenue": rev,
               "revenue_month": per.month, "revenue_year": per.year,
               "create_time": (nxt + pd.Timedelta(days=7)).strftime("%Y-%m-%d 13:30:00") if str(per) >= ct_from else ""}
        if late and str(per) == late:
            row["create_time"] = (nxt + pd.Timedelta(days=40)).strftime("%Y-%m-%d 09:00:00")
        out.append(row)
    return out


_raw = pd.DataFrame(_mr_rows("1100", 1e10, late="2026-05") + _mr_rows("1107", 2e9))
_mev, _skip = FMR.build_events(_raw, _cal, {"1100": "甲"}, "2025-01")
_g = _mev.set_index("event_id")
_old = pd.DataFrame(_mr_rows("1107", 2e9)).drop(columns=["revenue_month", "revenue_year", "create_time"])   # 舊格式只有 date
_mev_old, _ = FMR.build_events(_old, _cal, {}, "2025-01")
check(abs(_g.loc["1100_revenue_2026-09", "yoy_pct"] - 25.0) < 1e-9
      and abs(_g.loc["1100_revenue_2026-09", "e_rule"] - round(np.tanh(25 / 30), 4)) < 1e-9
      and abs(_g.loc["1100_revenue_2025-03", "yoy_pct"] - 20.0) < 1e-9
      and "1100_revenue_2024-12" not in _g.index and len(_mev) == 2 * 21
      and set(_mev["event_source"]) == {"month_revenue"} and list(_mev.columns) == FMR.EVENT_COLS
      and len(_mev_old) == 21, "月營收 YoY、e_rule = tanh(YoY/30)、event_id、舊格式（只有 date）")
check(_g.loc["1100_revenue_2025-12", "tradable_date"] == "2026-01-13"         # 1/10 週六 → 期限順延 1/12（一）→ 之後 1/13
      and _g.loc["1100_revenue_2025-10", "tradable_date"] == "2025-11-11"     # 11/10 週一 → 之後（不含 10 日）→ 11/11
      and _g.loc["1100_revenue_2026-03", "time_precision"] == "deadline_rule"
      and _g.loc["1100_revenue_2026-09", "tradable_date"] == "2026-10-12"     # create 10/8 → 下一交易日（10/9 休市）→ 10/12
      and _g.loc["1100_revenue_2026-09", "time_precision"] == "create_time"
      and _g.loc["1100_revenue_2026-05", "time_precision"] == "deadline_rule_ct_late"
      and _g.loc["1100_revenue_2026-05", "tradable_date"] == "2026-06-11",    # create 7/11 晚於期限 6/10 → 改用期限：6/11
      "月營收事件日：create_time 下一交易日與次月 10 日之後第一個交易日取較早")
# 2026-04-21 初始化：舊月份的 create_time 都是 4/21 → 一律改用期限規則；當月（3 月營收，期限 4/10）也一樣
_init = pd.DataFrame(_mr_rows("1114", 3e9))
_init.loc[_init["create_time"] == "", "create_time"] = "2026-04-21 00:00:00"
_gi = FMR.build_events(_init, _cal, {}, "2025-01")[0].set_index("event_id")
_c10 = pd.DataFrame(_mr_rows("1121", 3e9))
_c10.loc[_c10["revenue_month"].eq(9) & _c10["revenue_year"].eq(2026), "create_time"] = "2026-10-10 15:00:00"
_g10 = FMR.build_events(_c10, _cal, {}, "2026-09")[0].set_index("event_id")
check(_gi.loc["1114_revenue_2025-06", "tradable_date"] == "2025-07-11"
      and _gi.loc["1114_revenue_2026-03", "tradable_date"] == "2026-04-13"     # 期限 4/10(五) → 4/13，不等到 4/22
      and (_gi.loc[_gi["period_label"] < "2026-04", "time_precision"] == "deadline_rule_ct_late").all()
      and _gi.loc["1114_revenue_2026-04", "time_precision"] == "create_time"
      and _g10.loc["1121_revenue_2026-09", "tradable_date"] == "2026-10-12",   # create 10/10 與期限同日 → 10/12
      "月營收：2026-04-21 初始化的舊月份改用期限規則，不會晚到")
# fix 1：10 日遇假日 → 期限順延到下一個交易日，可交易日是順延後期限的「下一個」交易日
_hol = pd.DataFrame(_mr_rows("1128", 3e9, ct_from="9999"))                     # 全部沒有 create_time
_gh = FMR.build_events(_hol, _cal, {}, "2025-01")[0].set_index("period_label")
check(_gh.loc["2026-09", "legal_deadline"] == "2026-10-12" and _gh.loc["2026-09", "tradable_date"] == "2026-10-13"
      and _gh.loc["2026-04", "legal_deadline"] == "2026-05-11" and _gh.loc["2026-04", "tradable_date"] == "2026-05-12"
      and _gh.loc["2025-10", "legal_deadline"] == "2025-11-10" and _gh.loc["2025-10", "tradable_date"] == "2025-11-11",
      "月營收：10 日遇假日期限順延（10/10 六 → 期限 10/12 → 可交易 10/13；5/10 日 → 5/12）")
# fix 2：交易日曆開始之前的事件要丟掉，不能擠到日曆第一天
_cal24 = TT.build_calendar(pd.bdate_range("2024-06-03", "2026-10-14"), extend_to="2026-12-31")
_e24, _ = FMR.build_events(pd.DataFrame(_mr_rows("1135", 3e9)), _cal24, {}, "2025-01")
_wide = pd.DataFrame([dict(r, revenue_year=r["revenue_year"] - 2) | {"date": str(int(r["date"][:4]) - 2) + r["date"][4:]}
                      for r in _mr_rows("1142", 3e9, ct_from="9999")])         # 2022-01 ~ 2024-09 的營收
_e22, _ = FMR.build_events(_wide, _cal24, {}, "2023-01")
_pub, _don = TT.parse_published(["2024-05-01 02:00:00", "2024-06-02 23:00:00", "2024-06-03 00:10:00"])
_td = list(TT.tradable_date(_pub, _don, _cal24).astype(str))
check((_e22["tradable_date"] >= "2024-06-04").all() and _e22["tradable_date"].value_counts().max() == 1
      and _e22.attrs["n_before_calendar"] == 16 and _e22["period_label"].min() == "2024-05"
      and _td == ["NaT", "2024-06-03", "2024-06-03"],
      f"日曆開始前的事件丟掉（{_e22.attrs['n_before_calendar']} 個），不再擠到第一天；新聞也一樣 {_td}")

_news = pd.DataFrame([
    dict(event_id="1100_revenue_2026-09", stock_id="1100", event_type="revenue", tradable_date="2026-10-12", e_rule=0.5),
    dict(event_id="1107_revenue_2026-09", stock_id="1107", event_type="revenue", tradable_date="2026-10-08", e_rule=0.4),
    dict(event_id="1100_revenue_2026-08-11", stock_id="1100", event_type="revenue", tradable_date="2026-08-11", e_rule=0.3),
    dict(event_id="1100_orders_2026-10-12", stock_id="1100", event_type="orders", tradable_date="2026-10-12", e_rule=np.nan),
])
_mev.loc[_mev["event_id"] == "1100_revenue_2026-07", "tradable_date"] = "2026-08-11"
_m = FMR.merge_events(_news, _mev).set_index("event_id")
check(_m.loc["1100_revenue_2026-09", "event_source"] == "month_revenue"                     # 同日 → 月營收
      and _m.loc["1107_revenue_2026-09", "event_source"] == "news"                          # 新聞較早 → 新聞
      and _m.loc["1107_revenue_2026-09", "tradable_date"] == "2026-10-08"
      and "1100_revenue_2026-08-11" not in _m.index                                         # 無期間新聞與月營收同日 → 只留月營收
      and "1100_orders_2026-10-12" in _m.index and _m.index.is_unique
      and not _m.reset_index().duplicated(["stock_id", "event_type", "tradable_date"]).any(),
      "合併：同 event_id 取較早可交易日、同日取月營收、同股同日不重複")

# 整支跑：假 session（1100 斷線 12 次後恢復、9999 回 404），之後合併新聞事件並能直接跑事件研究
_mr_out = D / "month_revenue.csv"
if _mr_out.exists():
    _mr_out.unlink()


class _MRSession(_FlakySession):
    def get(self, url, params=None, **kw):
        self.n += 1
        sid = params["data_id"]
        self.calls.append((sid, params["dataset"]))
        if sid == "9999":
            return _NewsResp(404)
        if sid == "1100" and self.n <= 12:
            raise _rq.ConnectionError("NameResolutionError")
        return _NewsResp(payload={"status": 200, "data": _mr_rows(sid, 1e9 + int(sid))})


_ms = _MRSession()
_orig = (FMR.requests.Session, FMR.time.sleep, sys.argv)
_slept = []
FMR.requests.Session = lambda: _ms
FMR.time.sleep = _slept.append
sys.argv = ["fetch_month_revenue.py", "--stocks", "1100", "1107", "1114", "9999", "--raw", str(_mr_out),
            "--prices", str(D / "raw/prices.csv"), "--events-out", str(P / "mr_events.csv"),
            "--merge-with", str(P / "event_scores.csv"), "--merged-out", str(P / "event_scores_merged.csv")]
_buf = io.StringIO()
try:
    with contextlib.redirect_stdout(_buf), contextlib.redirect_stderr(_buf):
        FMR.main()
finally:
    FMR.requests.Session, FMR.time.sleep, sys.argv = _orig
_rawo = pd.read_csv(_mr_out, dtype={"stock_id": str})
_mg = pd.read_csv(P / "event_scores_merged.csv", dtype={"stock_id": str})
check(set(_rawo["stock_id"]) == {"1100", "1107", "1114"} and _slept.count(60) == 9 and _slept.count(300) == 3
      and all(d == "TaiwanStockMonthRevenue" for _, d in _ms.calls) and len(_ms.calls) == 16
      and set(_mg["event_source"]) == {"news", "month_revenue"} and _mg["event_id"].is_unique
      and "網路中斷，等待中" in _buf.getvalue() and "9999: 資料錯誤，跳過" in _buf.getvalue(),
      f"fetch_month_revenue 每檔一次請求、斷線重試、404 跳過、輸出合併檔（{len(_ms.calls)} 次呼叫）")
run("event_study.py", "--events", P / "event_scores_merged.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_rule",
    "--train-end", "2025-12-31", "--out-dir", P / "merged")
check((P / "merged/G_by_type.csv").exists(), "合併後的事件檔可以直接跑事件研究")

# e_surprise：只用 t 以前 3 個月；不足 3 個月或中間缺月 → NaN
_srows = [{"date": (p + 1).to_timestamp().strftime("%Y-%m-%d"), "stock_id": "1100", "revenue": 100.0,
           "revenue_month": p.month, "revenue_year": p.year, "create_time": ""} for p in pd.period_range("2024-01", "2024-12", freq="M")]
_srows += [{"date": (p + 1).to_timestamp().strftime("%Y-%m-%d"), "stock_id": "1100", "revenue": 100.0 + 10 * p.month,
            "revenue_month": p.month, "revenue_year": p.year, "create_time": ""}
           for p in pd.period_range("2025-01", "2025-09", freq="M") if p.month != 5]          # 2025-05 缺
_sev = FMR.build_events(pd.DataFrame(_srows), _cal, {}, "2025-01")[0].set_index("period_label")
_srows2 = [dict(r, revenue=r["revenue"] * 3) if (r["revenue_year"], r["revenue_month"]) == (2025, 7) else r for r in _srows]
_sev2 = FMR.build_events(pd.DataFrame(_srows2), _cal, {}, "2025-01")[0].set_index("period_label")
check(_sev.loc[["2025-01", "2025-02", "2025-03"], "e_surprise"].isna().all()              # 前 3 個月 YoY 不足
      and abs(_sev.loc["2025-04", "e_surprise"] - round(np.tanh((40 - 20) / 30), 4)) < 1e-9   # 40 − mean(30,20,10)
      and _sev.loc[["2025-06", "2025-07", "2025-08"], "e_surprise"].isna().all()          # 5 月缺 → 往後 3 個月 NaN
      and abs(_sev.loc["2025-09", "e_surprise"] - round(np.tanh((90 - (80 + 70 + 60) / 3) / 30), 4)) < 1e-9
      and _sev2.loc["2025-04", "e_surprise"] == _sev.loc["2025-04", "e_surprise"]          # 改未來月份不影響過去
      and _sev2.loc["2025-09", "e_surprise"] != _sev.loc["2025-09", "e_surprise"],
      "e_surprise = tanh((YoY_t − 前 3 個月 YoY 平均)/30)，只用 t 以前、缺月為 NaN")
_mev_s = FMR.build_events(_raw, _cal, {}, "2025-01")[0]
_n2 = pd.DataFrame([dict(event_id="1107_revenue_2026-09", stock_id="1107", event_type="revenue",
                         tradable_date="2026-10-08", e_rule=0.4, event_source="news")])
_ms2 = FMR.merge_events(_n2, _mev_s).set_index("event_id")
check(_ms2.loc["1107_revenue_2026-09", "event_source"] == "news"
      and _ms2.loc["1107_revenue_2026-09", "e_surprise"] == _mev_s.set_index("event_id").loc["1107_revenue_2026-09", "e_surprise"],
      "新聞較早而保留新聞列時，e_surprise 沿用同一 event_id 的月營收值")

# event_study：--score-col e_surprise、--source news（假資料）
_mg = pd.read_csv(P / "event_scores_merged.csv", dtype={"stock_id": str})
run("event_study.py", "--events", P / "event_scores_merged.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_surprise",
    "--train-end", "2025-12-31", "--out-dir", P / "t3")
_o4 = run("event_study.py", "--events", P / "event_scores_merged.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_rule",
          "--source", "news", "--train-end", "2025-12-31", "--out-dir", P / "t4", "--note", "trial 4")
_n_news = int((_mg["event_source"].eq("news") & _mg["e_rule"].notna()).sum())
_g3 = pd.read_csv(P / "t3/G_by_type.csv")
_log4 = pd.read_csv(P / "t4/trials_log.csv")
check("e_surprise" in _mg and _mg.loc[_mg["event_source"].eq("month_revenue"), "e_surprise"].notna().any()
      and (_g3["score_col"] == "e_surprise").all() and f"事件 {_n_news}（" in _o4
      and _log4["note"].iloc[-1] == "trial 4 [source=news]" and (pd.read_csv(P / "t4/G_by_type.csv")["source"] == "news").all(),
      f"event_study 支援 --score-col e_surprise 與 --source news（news 事件 {_n_news}）")
run("build_event_signal.py", "--events", P / "event_scores_merged.csv", "--g-table", P / "t4/G_by_type.csv",
    "--prices", D / "raw/prices.csv", "--as-of", _asof, "--universe", D / "universe.csv", "--out-dir", P / "t4")
_imp4 = pd.read_csv(P / f"t4/event_impacts_for_graph_{_asof}.csv", dtype={"stock_id": str})
_src4 = _mg.set_index("event_id")["event_source"]
check(len(_imp4) == 0 or (_imp4["event_id"].map(_src4) == "news").all(), "G 只用 news 估 → 每日因子也只套用 news 事件")

# fetch_mops：假 session（格式照 10/17 實測的 MOPS 回應），不連網
import fetch_mops as FM
check(FM.roc_to_iso("115/09/01") == "2026-09-01" and FM.roc_to_iso("1121231") == "2023-12-31"
      and [FM.classify(t) for t in ["本公司買回本公司股份", "澄清媒體報導", "本公司股票交易異常說明",
                                    "本公司背書保證金額達公告標準", "本公司遭起訴之訴訟案", "本公司代子公司TSMC Arizona 公告取得不動產",
                                    "本公司代子公司 TSMC Global Ltd. 公告取得固定收益證券", "本公司代子公司TSMC Global Ltd.公告\n董事會決議增資",
                                    "台積公司2026年8月營收報告", "公告本公司董事會決議買回庫藏股", "本公司受邀參加機構投資人說明會",
                                    "Sony與台積公司初步達成下一世代影像感測器策略合作協議"]]
      == ["buyback", "clarify_media", "disposition_attention", "guarantee_loan", "litigation", "asset_transaction",
          "securities_trading", "board_resolution", "monthly_revenue", "buyback", "investor_conference", "other"],
      "MOPS 主旨分類（含換行、子公司證券買賣與實體資產分開）")


def _mops_row(sid, date, tm, subj, serial="1"):
    return [sid, "公司" + sid, date, tm, subj, {"apiName": "t05st01_detail", "parameters": {
        "marketKind": "sii", "companyId": sid, "serialNumber": serial, "enterDate": FM.re.sub(r"\D", "", date)}}]


_MOPS_DATA = {
    ("1100", "114"): [_mops_row("1100", "114/12/29", "07:59:00", "本公司董事會決議買回庫藏股"),
                      _mops_row("1100", "114/12/29", "16:00:00", "本公司董事會決議買回庫藏股(補充)", "2")],
    ("1100", "115"): [_mops_row("1100", "115/01/02", "08:31:00", "澄清媒體報導"),
                      _mops_row("1100", "115/01/03", "10:00:00", "本公司代子公司公告取得固定收益證券"),     # 週六
                      _mops_row("1100", "115/01/09", "13:00:00", "本公司受邀參加機構投資人說明會")],
    ("1107", "114"): None,                                                                             # 查無資料
    ("1107", "115"): [_mops_row("1107", "115/01/05", "14:00:00", "本公司背書保證金額達公告標準")],
}


class _MopsSession(_FlakySession):
    def post(self, url, data=None, **kw):
        self.n += 1
        body = json.loads(data)
        self.calls.append((url.rsplit("/", 1)[-1], body.get("companyId"), body.get("year") or body.get("enterDate")))
        if self.n == 2:                                                       # 被擋：回 HTML → 等待重試
            return _HtmlResp()
        if url.endswith("t05st01"):
            rows = _MOPS_DATA.get((body["companyId"], body["year"]))
            if rows is None:
                return _NewsResp(payload={"code": 500, "message": "查無資料"})
            return _NewsResp(payload={"code": 200, "message": "查詢成功", "result": {"titles": [], "data": rows}})
        return _NewsResp(payload={"code": 200, "message": "查詢成功", "result": {
            "titles": [{"main": m} for m in ["序號", "發言日期", "發言時間", "主旨", "符合條款", "事實發生日", "說明"]],
            "data": [[body["serialNumber"], "x", "x", "x", "第8款", "115/01/02", "1.說明內容 " + body["companyId"]]]}})


class _HtmlResp(_NewsResp):
    """MOPS 擋爬蟲時回 200 + HTML（FOR SECURITY REASONS…），json() 失敗。"""
    def json(self):
        raise _rq.JSONDecodeError("Expecting value", "<html>FOR SECURITY REASONS</html>", 0)


import json
_mraw = D / "mops_raw"
if _mraw.exists():
    import shutil
    shutil.rmtree(_mraw)
_msess = _MopsSession()
_orig = (FM.requests.Session, FM.time.sleep, sys.argv)
_slept = []
FM.requests.Session = lambda: _msess
FM.time.sleep = _slept.append
sys.argv = ["fetch_mops.py", "--stocks", "1100", "1107", "--start", "2025-12", "--end", "2026-01", "--raw-dir", str(_mraw),
            "--prices", str(D / "raw/prices.csv"), "--announcements-out", str(P / "mops_ann.csv"),
            "--events-out", str(P / "mops_events.csv")]
_buf = io.StringIO()
try:
    with contextlib.redirect_stdout(_buf), contextlib.redirect_stderr(_buf):
        FM.main()
finally:
    FM.requests.Session, FM.time.sleep, sys.argv = _orig
_ann = pd.read_csv(P / "mops_ann.csv", dtype=str, keep_default_na=False).set_index("subject")
_mev = pd.read_csv(P / "mops_events.csv", dtype={"stock_id": str})
_lists = [c for c in _msess.calls if c[0] == "t05st01"]
_dets = [c for c in _msess.calls if c[0] == "t05st01_detail"]
_done = pd.read_csv(_mraw / "mops_list.done.csv", dtype=str)
check(len(set(_lists)) == 4 and _slept.count(60) == 1 and all(x >= 3 for x in _slept if x != 60)
      and len([x for x in _slept if x != 60]) == len(_msess.calls) - 1 - 1
      and set(_done["year"]) == ({"2025", "2026"} - {str(_dt.now(DR.TW).year)}),
      f"MOPS 清單一檔一年一次、被擋時等待重試、每次間隔 ≥3 秒、今年不標完成（{len(_msess.calls)} 次呼叫）")
check(len(_dets) == 4 and {c[1] for c in _dets} == {"1100", "1107"}
      and _ann.loc["本公司背書保證金額達公告標準", "description"] == "1.說明內容 1107"
      and _ann.loc["本公司背書保證金額達公告標準", "clause"] == "第8款"
      and _ann.loc["本公司受邀參加機構投資人說明會", "description"] == "",
      "MOPS 說明只抓預先登記的類型（--detail selected）")
check(_ann.loc["本公司董事會決議買回庫藏股", "tradable_date"] == "2025-12-29"          # 07:59 → 當天
      and _ann.loc["本公司董事會決議買回庫藏股(補充)", "tradable_date"] == "2025-12-30"  # 16:00 → 隔天
      and _ann.loc["澄清媒體報導", "tradable_date"] == "2026-01-05"                    # 1/2(五) 08:31 → 1/5(一)
      and _ann.loc["本公司代子公司公告取得固定收益證券", "tradable_date"] == "2026-01-05",  # 週六 → 週一
      "MOPS 可交易日：台北時間 08:30 前才算當天，週末順延")
_mg = _mev.set_index("event_id")
check(set(_mev["event_source"]) == {"mops"} and (_mev["e_one"] == 1).all()
      and _mg.loc["1100_mops_buyback_2025-12-29", "n_announcements"] == 1
      and _mg.loc["1100_mops_buyback_2025-12-30", "n_announcements"] == 1
      and not _mev.duplicated(["stock_id", "event_type", "tradable_date"]).any(),
      "MOPS 事件：同股票同類型同一可交易日一個事件、e_one = 1")
run("event_study.py", "--events", P / "mops_events.csv", "--prices", D / "raw/prices.csv", "--score-col", "e_one",
    "--train-end", "2025-12-31", "--out-dir", P / "mops_es")
check(pd.read_csv(P / "mops_es/G_by_type.csv")["score_col"].eq("e_one").all(), "event_study --score-col e_one 可跑 MOPS 事件")

# eval：標註表（分層抽樣）與評測（假新聞、假 Gemini，不連網）
sys.path.insert(0, str(ROOT / "eval"))
import make_label_sheet as MLS
import run_eval as RE
_kw = {"revenue": ("公司{s} 9月營收年增{k}%", 300), "earnings": ("公司{s} 財報 EPS {k} 元", 40),
       "orders": ("公司{s} 接獲大單 {k}", 10), "capacity": ("公司{s} 擴產 新廠 {k}", 20),
       "corporate_action": ("公司{s} 配息 {k} 元", 16), "policy_risk": ("公司{s} 關稅衝擊 {k}", 5),
       "market_price": ("公司{s} 股價漲停 {k}", 100), "other": ("公司{s} 舉辦活動 {k}", 50)}
_fn = []
for _t, (_tpl, _cnt) in _kw.items():
    for _k in range(_cnt):
        _sid = str(1100 + 7 * (_k % 40))
        _fn.append({"article_id": f"{_t}{_k}", "stock_id": _sid, "published_at_source": f"2026-09-{1 + _k % 28:02d} 05:00:00",
                    "title": _tpl.format(s=_sid, k=_k), "description": "", "url": f"https://x/{_t}{_k}", "source": "s"})
pd.DataFrame(_fn + _fn[:5]).to_csv(D / "eval_news.csv", index=False, encoding="utf-8-sig")       # 含 5 則重複
_ev = D / "eval"
if _ev.exists():
    shutil.rmtree(_ev)
_mk = lambda *a: subprocess.run([sys.executable, str(ROOT / "eval/make_label_sheet.py"), "--news", str(D / "eval_news.csv"),
                                 "--universe", str(D / "universe.csv"), "--out-dir", str(_ev), *a],
                                cwd=ROOT, capture_output=True, text=True)
_r1 = _mk()
_sh = pd.read_csv(_ev / "label_sheet.csv", dtype=str, keep_default_na=False)
_ds = pd.read_csv(_ev / "sample_design.csv", dtype={"row_id": str})
_cnt = _ds["stratum"].value_counts()
_r2 = _mk()
_first = _sh.copy()
_r3 = _mk("--force")
_sh3 = pd.read_csv(_ev / "label_sheet.csv", dtype=str, keep_default_na=False)
check(_r1.returncode == 0 and list(_sh.columns) == MLS.SHEET_COLS and len(_sh) == 200
      and all(_cnt.get(t, 0) >= min(n, 15) for t, (_, n) in _kw.items()) and _cnt["orders"] == 10 and _cnt["policy_risk"] == 5
      and (_sh[["gold_company_specific", "gold_event_type", "gold_sentiment", "note"]] == "").all().all()
      and not any(c in _sh.columns for c in ("stratum", "event_type", "sentiment", "weight"))
      and abs(_ds["weight"].sum() - 541) < 1e-6 and _sh["row_id"].is_unique
      and _sh["title"].str.contains("營收").iloc[:15].nunique() == 2,                                  # 順序已打散
      f"標註表：分層抽 200、每類 ≥15（不足全取）、gold 留空、不含任何預測、權重加總 = 母體 {dict(_cnt)}")
check(_r2.returncode != 0 and "不覆蓋" in (_r2.stdout + _r2.stderr) and _r3.returncode == 0
      and _sh3["title"].tolist() == _first["title"].tolist(), "標註表已存在不覆蓋；固定種子重抽結果相同")

# 假標註：事件類型照模板（真實答案），公司相關全 True，情緒 營收→positive 其他→neutral
_truth = {r["title"]: t for t, (tpl, n) in _kw.items() for r in [{"title": tpl.format(s=str(1100 + 7 * (k % 40)), k=k)} for k in range(n)]}
_lab = _sh.copy()
_lab["gold_event_type"] = _lab["title"].map(_truth)
_lab["gold_company_specific"] = "true"
_lab["gold_sentiment"] = np.where(_lab["gold_event_type"] == "revenue", "positive", "neutral")
_lab.loc[_lab.index[:3], "gold_event_type"] = "orders"                                         # 3 列故意讓規則錯
_lab.to_csv(_ev / "label_sheet.csv", index=False, encoding="utf-8-sig")
_gem_calls = []


def _fake_gemini(key, model, prompt):
    title = json.loads(prompt.split("新聞資料：\n", 1)[1])["title"]
    _gem_calls.append(title)
    t = _truth[title]
    return {"is_company_specific": True, "event_type": "other" if t == "capacity" else t,        # Gemini 把 capacity 全判成 other
            "sentiment": "positive" if t == "revenue" else "neutral", "sentiment_score": 0.5, "confidence": 0.9, "evidence": "x"}


import batch_classify as BC
_orig = (BC.request_analysis, sys.argv, os.environ.get("GEMINI_API_KEY"))
BC.request_analysis = _fake_gemini
os.environ["GEMINI_API_KEY"] = "fake-key-for-test"
_rargs = ["run_eval.py", "--sheet", str(_ev / "label_sheet.csv"), "--design", str(_ev / "sample_design.csv"),
          "--universe", str(D / "universe.csv"), "--out-dir", str(_ev / "results"), "--sleep", "0"]
try:
    sys.argv = _rargs
    with contextlib.redirect_stdout(io.StringIO()):
        RE.main()
    _n1 = len(_gem_calls)
    sys.argv = _rargs
    with contextlib.redirect_stdout(io.StringIO()):
        RE.main()
finally:
    BC.request_analysis, sys.argv = _orig[0], _orig[1]
    if _orig[2] is None:
        os.environ.pop("GEMINI_API_KEY", None)
    else:
        os.environ["GEMINI_API_KEY"] = _orig[2]
_mk_ = pd.read_csv(_ev / "results/metrics_keyword.csv").set_index("label")
_mg_ = pd.read_csv(_ev / "results/metrics_gemini.csv").set_index("label")
_cg = pd.read_csv(_ev / "results/confusion_gemini.csv", index_col=0)
_sm = pd.read_csv(_ev / "results/summary.csv").set_index("method")
_n_orders_gold = int((_lab["gold_event_type"] == "orders").sum())
check(_n1 == 200 and len(_gem_calls) == 200                                                   # 第二次全用快取
      and _cg.to_numpy().sum() == 200 and _cg.loc["capacity", "other"] == _cnt["capacity"] and _cg.loc["capacity", "capacity"] == 0
      and _mg_.loc["capacity", "recall"] == 0 and np.isnan(_mg_.loc["capacity", "precision"])
      and abs(_mk_.loc["orders", "recall"] - _cnt["orders"] / _n_orders_gold) < 1e-4 and _mk_.loc["orders", "precision"] == 1
      and _sm.loc["keyword", "company_specific_accuracy"] == 1 and _sm.loc["gemini", "sentiment_accuracy"] > 0.95,
      "run_eval：各類型 P/R/F1、混淆矩陣、Gemini 結果快取不重複呼叫")
_m, _acc, _ = RE.class_metrics(["a", "a", "b", "b"], ["a", "b", "b", "b"], ["a", "b"], w=[1, 1, 1, 3])
check(abs(_m.set_index("label").loc["b", "precision"] - 4 / 5) < 1e-9 and abs(_m.set_index("label").loc["a", "recall"] - 0.5) < 1e-9
      and abs(_acc - 5 / 6) < 1e-9, "加權 precision／recall／accuracy 算法正確")

# 風險旗標（處置／注意，trial 6）：只用 T 日 08:30 前可得的公告、過去 5 個交易日
import risk_flags as RFL
_rc = TT.build_calendar(extend_to="2026-12-31")
_ra = pd.DataFrame([
    dict(stock_id="1100", announce_date="2026-10-14", announce_time="14:00:00", subject="本公司股票交易異常說明", mops_type="disposition_attention"),
    dict(stock_id="1107", announce_date="2026-10-15", announce_time="08:29:00", subject="公布注意交易資訊 A", mops_type="disposition_attention"),
    dict(stock_id="1107", announce_date="2026-10-15", announce_time="08:31:00", subject="公布處置有價證券 B", mops_type="disposition_attention"),
    dict(stock_id="1114", announce_date="2026-10-15", announce_time="07:00:00", subject="澄清媒體報導", mops_type="clarify_media"),
])
_rpub = pd.to_datetime(_ra["announce_date"] + " " + _ra["announce_time"]).dt.tz_localize("Asia/Taipei")
_ra["tradable_date"] = TT.tradable_date(_rpub, pd.Series(False, index=_ra.index), _rc).dt.strftime("%Y-%m-%d")
_rdays = pd.DatetimeIndex(pd.bdate_range("2026-10-14", "2026-10-23"))
_rf = RFL.build_flags(_ra, _rc, _rdays, ["1100", "1107", "1114", "1121"])
_on = lambda sid: _rf[(_rf.stock_id == sid) & (_rf.disposition_attention_flag == 1)]["date"].tolist()
_r1107 = _rf[_rf.stock_id == "1107"].set_index("date")
check(_on("1100") == ["2026-10-15", "2026-10-16", "2026-10-19", "2026-10-20", "2026-10-21"]   # 10/14 14:00 → 10/15 起 5 個交易日
      and _on("1107")[0] == "2026-10-15" and _on("1114") == [] and _on("1121") == []
      and _r1107.loc["2026-10-15", "last_subject"] == "公布注意交易資訊 A" and _r1107.loc["2026-10-15", "n_announcements"] == 1
      and _r1107.loc["2026-10-16", "last_subject"] == "公布處置有價證券 B" and _r1107.loc["2026-10-16", "n_announcements"] == 2
      and _r1107.loc["2026-10-16", "last_announce_time"] == "2026-10-15 08:31:00"
      and len(_rf) == len(_rdays) * 4 and (_rf["flag_status"] == "ok").all(),
      "風險旗標：T 日 08:30 前公告、過去 5 個交易日（含 T）、最近一則主旨與時間、只看處置／注意")

# fetch_mops --days：全市場當日重大訊息（t05st02），重疊日去重、\r\n 與 \n 視為同一則、只留名單內
_day_rows = {
    "15": [["115/10/14", "17:40:00", "1100", "甲", "本公司股票交易異常\r\n說明", {"parameters": {"marketKind": "sii", "enterDate": "1151014", "serialNumber": 1}}],
           ["115/10/15", "09:00:00", "9999", "乙", "名單外公司公告", {"parameters": {}}]],
    "16": [["115/10/15", "17:35:00", "1107", "丙", "公告本公司董事會決議買回庫藏股", {"parameters": {"marketKind": "sii", "enterDate": "1151015", "serialNumber": 1}}],
           ["115/10/16", "10:00:00", "1100", "甲", "公布注意交易資訊", {"parameters": {"marketKind": "sii", "enterDate": "1151016", "serialNumber": 1}}]],
}


class _DaySession(_FlakySession):
    def post(self, url, data=None, **kw):
        body = json.loads(data)
        self.calls.append((url.rsplit("/", 1)[-1], body.get("day")))
        return _NewsResp(payload={"code": 200, "message": "查詢成功", "result": {"titles": [], "data": _day_rows.get(body["day"], [])}})


_draw = D / "mops_daily_raw"
if _draw.exists():
    shutil.rmtree(_draw)
_draw.mkdir()
pd.DataFrame([dict(stock_id="1100", company="甲", announce_date="2026-10-14", announce_time="17:40:00",
                   subject="本公司股票交易異常\n說明", market_kind="sii", serial="1", enter_date="1151014")]) \
    .to_csv(_draw / "mops_list.csv", index=False, encoding="utf-8-sig")                      # 已有（per-company 清單格式）
_ds_ = _DaySession()
_orig = (FM.requests.Session, FM.time.sleep, sys.argv)
FM.requests.Session = lambda: _ds_
FM.time.sleep = lambda s: None
sys.argv = ["fetch_mops.py", "--days", "2026-10-15", "2026-10-16", "--stocks", "1100", "1107", "--detail", "none",
            "--raw-dir", str(_draw), "--prices", str(D / "raw/prices.csv"), "--state-out", str(_draw / "state.txt"),
            "--announcements-out", str(_draw / "ann.csv"), "--events-out", str(_draw / "ev.csv"), "--start", "2026-10"]
try:
    with contextlib.redirect_stdout(io.StringIO()):
        FM.main()
finally:
    FM.requests.Session, FM.time.sleep, sys.argv = _orig
_dl = pd.read_csv(_draw / "mops_list.csv", dtype=str, keep_default_na=False)
check([c[1] for c in _ds_.calls] == ["15", "16"] and len(_dl) == 3 and "9999" not in set(_dl["stock_id"])
      and (_draw / "state.txt").read_text() == "2026-10-16",
      "fetch_mops --days：全市場一天一次、重疊與換行差異去重、只留名單內、記錄最後一天")
check(DR.mops_days(D / "no_state.txt", pd.Timestamp("2026-10-27").date(), 7) == ("2026-10-26", "2026-10-27")
      and (_draw.joinpath("st2.txt").write_text("2026-10-23") or True)
      and DR.mops_days(_draw / "st2.txt", pd.Timestamp("2026-10-27").date(), 7) == ("2026-10-23", "2026-10-27"),
      "daily_run 的 MOPS 查詢日：至少昨天＋今天，休市後從上次查到的那天補起")

# daily_run 接風險旗標（dry-run）：有旗標、因子不受影響；MOPS 資料缺 → 旗標 unavailable、因子照常、結束代碼 0
_mr2 = D / "mops_daily_for_run"
if _mr2.exists():
    shutil.rmtree(_mr2)
_mr2.mkdir()
_prev = TT.build_calendar(pd.read_csv(D / "raw/prices.csv", usecols=["date"])["date"], extend_to="2026-12-31")
_pd = _prev[_prev.searchsorted(pd.Timestamp(_asof)) - 1].strftime("%Y-%m-%d")
pd.DataFrame([dict(stock_id="1100", company="甲", announce_date=_pd, announce_time="14:00:00", subject="本公司股票交易異常說明",
                   market_kind="sii", serial="1", enter_date="x")]).to_csv(_mr2 / "mops_list.csv", index=False, encoding="utf-8-sig")
r = _daily("--mops-raw-dir", _mr2, out="live_risk", as_of=_asof)
_rk = pd.read_csv(D / f"live_risk/risk_flags_{_asof}.csv", dtype={"stock_id": str}).set_index("stock_id")
_sg = pd.read_csv(D / f"live_risk/daily_text_signal_{_asof}.csv", dtype={"stock_id": str}).set_index("stock_id")
check(r.returncode == 0 and _rk.loc["1100", "disposition_attention_flag"] == 1 and _rk["disposition_attention_flag"].sum() == 1
      and (_rk["flag_status"] == "ok").all() and len(_rk) == 40
      and np.allclose(_sg["text_event_alpha"], dsig.set_index("stock_id")["text_event_alpha"].reindex(_sg.index)),
      "daily_run 輸出風險旗標（前一交易日 14:00 公告 → 今天有旗標），因子結果不變")
r = _daily(out="live_risk_fail", as_of=_asof)                                                # mops_none 不存在
_rk = pd.read_csv(D / f"live_risk_fail/risk_flags_{_asof}.csv", dtype={"stock_id": str})
_sg = pd.read_csv(D / f"live_risk_fail/daily_text_signal_{_asof}.csv", dtype={"stock_id": str})
check(r.returncode == 0 and _rk["flag_status"].str.startswith("unavailable").all() and len(_rk) == 40
      and not _sg["signal_source"].str.contains("FALLBACK").any() and "風險旗標失敗（因子不受影響）" in r.stdout,
      "MOPS 資料缺 → 風險旗標 unavailable，因子照常、結束代碼 0")
print("\n全部通過")
