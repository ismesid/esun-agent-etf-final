#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""每天早上（前測 10/21 起、初賽 10/27 起）產生當天的文字因子檔。

流程：抓新聞 → 補股價 → MOPS 當日重大訊息 → 風險旗標 → clean → extract → score → build_event_signal --as-of 今天。
風險旗標 risk_flags_<日期>.csv（處置／注意，trial 6）與因子互不影響：旗標失敗只警告，檔案標 flag_status=unavailable。
G 用凍結的 trial 2b G 表（data/processed/trial2b/G_by_type.csv），不重新估計。

保證有檔案可交：一開始就先寫「全部為 0 的因子檔」，全部成功且通過檢查才換成真正的因子。
任何一步失敗 → 保留全 0 檔、印出大警告、結束代碼 2。
抓新聞或補股價失敗只警告不中止（因子仍可用已有的新聞算，只是可能漏掉最新消息）。

新聞要抓哪幾天：FinMind 時間是 UTC，台北 08:30 = UTC 00:30。
  抓「上次成功抓到的 UTC 日」到「UTC 今天」，至少 UTC 昨天＋今天兩天（104 檔 ≈ 208 次請求）。
  週一會自動往回補到上週五（週末新聞不會漏），最多 --max-days 天。
  每次寫到 data/live/<日期>/news_fetch_<時分>.csv（不跟歷史 news.csv 共用斷點檔，否則「UTC 今天」抓一半就被當成已完成），
  再合併進累積檔 data/live/news_live.csv。
因子輸入 = 歷史 news.csv 的副本 + news_live.csv，只取最近 --history-days 天（讓追蹤報導能併回原事件，又不會太慢）。

執行
  python daily_run.py                          # 今天（台北日期），會呼叫 FinMind
  python daily_run.py --dry-run --as-of 2026-10-14   # 不呼叫 API，用現有資料跑完全程（測試、演練用）
輸出
  data/live/daily_text_signal_<日期>.csv、data/live/event_impacts_for_graph_<日期>.csv
  data/live/<日期>/  中間檔與 run_log.txt
注意：歷史新聞 collect_news.py 還在跑時，兩者共用 FinMind 額度，早上執行前要先停掉它。
"""
import argparse
import hashlib
import os
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

import text_time as TT
from universe import load_stock_list

ROOT = Path(__file__).resolve().parent
TW = timezone(timedelta(hours=8))
SIGNAL_COLS = ["date", "stock_id", "text_event_alpha", "n_active_events", "top_headline", "g_in_sample", "signal_source"]
IMPACT_COLS = ["date", "stock_id", "event_id", "event_type", "tradable_date", "age", "e_rule", "G", "weight", "impact", "headline"]


class Log:
    def __init__(self, path):
        self.path, self.t0 = path, time.time()

    def __call__(self, msg=""):
        line = f"[{datetime.now(TW):%H:%M:%S} +{time.time() - self.t0:5.0f}s] {msg}"
        print(line, flush=True)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def rows(path):
    try:
        return len(pd.read_csv(path, usecols=[0], encoding="utf-8-sig"))
    except Exception:
        return 0


def run(log, name, args, timeout=None, out=None):
    """跑一個子程式；回傳是否成功。timeout 到了送 SIGINT（collect_news / fetch_prices 會先存檔）。"""
    t = time.time()
    log(f"▶ {name}")
    p = subprocess.Popen([sys.executable, *map(str, args)], cwd=ROOT, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True)
    try:
        output, _ = p.communicate(timeout=timeout)
        timed_out = False
    except subprocess.TimeoutExpired:
        p.send_signal(signal.SIGINT)
        try:
            output, _ = p.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
            output, _ = p.communicate()
        timed_out = True
    with open(log.path, "a", encoding="utf-8") as f:
        f.write(output or "")
    tail = [l for l in (output or "").splitlines() if l.strip()][-3:]
    for l in tail:
        log(f"    {l[:150]}")
    ok = p.returncode == 0 and not timed_out
    n = f"，{rows(out)} 列" if out else ""
    log(f"{'✔' if ok else '✘'} {name}：{time.time() - t:.1f} 秒{n}" + ("（逾時，已中斷）" if timed_out else ""))
    return ok


def write_fallback(out_dir, as_of, universe, reason):
    uni = load_stock_list(universe)
    pd.DataFrame({"date": as_of, "stock_id": uni, "text_event_alpha": 0.0, "n_active_events": 0, "top_headline": "",
                  "g_in_sample": False, "signal_source": f"FALLBACK_ZERO|{reason}"})[SIGNAL_COLS] \
        .to_csv(out_dir / f"daily_text_signal_{as_of}.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(columns=IMPACT_COLS).to_csv(out_dir / f"event_impacts_for_graph_{as_of}.csv", index=False,
                                             encoding="utf-8-sig")


def fetch_days(state_path, now_utc, max_days):
    """要抓的 UTC 日期區間 (start, end)。"""
    today = now_utc.date()
    start = today - timedelta(days=1)
    if state_path.exists():
        try:
            last = datetime.strptime(state_path.read_text().strip(), "%Y-%m-%d").date()
            start = min(start, last)
        except ValueError:
            pass
    start = max(start, today - timedelta(days=max_days - 1))
    return start.isoformat(), today.isoformat()


def read_news(path, log):
    """讀新聞檔；歷史 news.csv 可能正被寫入，先複製、壞行跳過。"""
    try:
        return pd.read_csv(path, dtype=str, encoding="utf-8-sig", keep_default_na=False, on_bad_lines="skip")
    except Exception as e:
        log(f"⚠ 讀不到 {path}：{e}")
        return pd.DataFrame()


def validate(sig_path, as_of, universe):
    s = pd.read_csv(sig_path, dtype={"stock_id": str}, encoding="utf-8-sig")
    uni = set(load_stock_list(universe))
    problems = []
    if set(s["stock_id"]) != uni or len(s) != len(uni):
        problems.append(f"股票數 {len(s)} ≠ 名單 {len(uni)}")
    if (s["date"].astype(str) != as_of).any():
        problems.append("日期不符")
    if s["text_event_alpha"].isna().any():
        problems.append("有 NaN")
    if s["text_event_alpha"].abs().max() > 0.5:
        problems.append(f"數值異常大（max |alpha| = {s['text_event_alpha'].abs().max():.3f}）")
    return problems


def main():
    ap = argparse.ArgumentParser(description="每日文字因子（前測 / 初賽）")
    ap.add_argument("--as-of", help="因子日期（台北），預設今天")
    ap.add_argument("--dry-run", action="store_true", help="不呼叫 FinMind，用現有資料跑完全程")
    ap.add_argument("--universe", default="universe/ai_candidates_104.csv")
    ap.add_argument("--aliases", default="universe/aliases.csv")
    ap.add_argument("--news-history", default="data/raw/news.csv", help="歷史新聞（會先複製再讀）")
    ap.add_argument("--prices", default="data/raw/prices.csv")
    ap.add_argument("--g-table", default="data/processed/trial2b/G_by_type.csv",
                    help="凍結的 G（不重新估計）；預設 trial 2b（10/17 結論：不顯著，G≈0）")
    ap.add_argument("--out-dir", default="data/live")
    ap.add_argument("--history-days", type=int, default=120, help="因子輸入只取最近幾天的新聞")
    ap.add_argument("--max-days", type=int, default=7, help="最多往回抓幾個 UTC 日")
    ap.add_argument("--mops-raw-dir", default="data/raw", help="MOPS 清單（mops_list.csv）所在資料夾")
    ap.add_argument("--skip-mops", action="store_true", help="不做 MOPS 與風險旗標")
    ap.add_argument("--deadline", default="08:30", help="台北時間；抓資料的步驟會在此之前留時間給後續處理")
    ap.add_argument("--reserve-min", type=float, default=5, help="抓完資料後至少留給處理的分鐘數")
    args = ap.parse_args()
    for k in ("universe", "aliases", "news_history", "prices", "g_table", "out_dir", "mops_raw_dir"):   # 相對路徑一律以本資料夾為準
        setattr(args, k, str(ROOT / getattr(args, k)))

    now = datetime.now(TW)
    as_of = args.as_of or now.strftime("%Y-%m-%d")
    out_dir = Path(args.out_dir)
    work = out_dir / as_of
    work.mkdir(parents=True, exist_ok=True)
    log = Log(work / "run_log.txt")
    log(f"===== daily_run {as_of}{'（dry-run，不呼叫 API）' if args.dry_run else ''} =====")

    # 0. 先寫全 0 檔：之後任何狀況（含被強制結束）都有檔案可交
    write_fallback(out_dir, as_of, args.universe, "not_finished")
    import risk_flags as RF
    risk_path = out_dir / f"risk_flags_{as_of}.csv"
    RF.unavailable(as_of, load_stock_list(args.universe), "not_finished").to_csv(risk_path, index=False, encoding="utf-8-sig")
    final_sig = out_dir / f"daily_text_signal_{as_of}.csv"
    final_imp = out_dir / f"event_impacts_for_graph_{as_of}.csv"

    def fail(reason):
        write_fallback(out_dir, as_of, args.universe, reason.split("：")[0][:60])
        bar = "!" * 70
        log(bar)
        log(f"!!! 失敗：{reason}")
        log(f"!!! 已輸出全部為 0 的因子檔：{final_sig}")
        log("!!! 這份檔案可以交（等於不靠文字因子），但請盡快查 run_log.txt 修正後重跑")
        log(bar)
        sys.exit(2)

    try:
        _pipeline(args, now, as_of, out_dir, work, log, fail, final_sig, final_imp)
    except SystemExit:
        raise
    except BaseException as e:                       # 含 Ctrl+C：照樣留下全 0 檔與警告
        import traceback
        with open(log.path, "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        fail(f"未預期的錯誤 {type(e).__name__}: {e}")


def mops_days(state_path, today, max_days):
    """要查的 MOPS 日（全市場 t05st02，一天一次）：上次成功的最後一天 ～ 今天，至少昨天＋今天，最多 max_days 天。"""
    start = today - timedelta(days=1)
    if state_path.exists():
        try:
            start = min(start, datetime.strptime(state_path.read_text().strip(), "%Y-%m-%d").date())
        except ValueError:
            pass
    start = max(start, today - timedelta(days=max_days - 1))
    return start.isoformat(), today.isoformat()


def risk_step(args, now, as_of, out_dir, work, log, budget, risk_path, RF):
    try:
        ann_out = work / "mops_announcements.csv"
        common = ["--stocks-file", args.universe, "--raw-dir", args.mops_raw_dir, "--prices", args.prices,
                  "--detail", "none", "--announcements-out", ann_out, "--events-out", work / "mops_events.csv"]
        if args.dry_run:
            log("dry-run：MOPS 不連網，用已抓的 mops_list.csv")
            ok = run(log, "fetch_mops --no-fetch", ["fetch_mops.py", "--no-fetch", *common], out=ann_out)
        else:
            state = out_dir / "last_mops_day.txt"
            d0, d1 = mops_days(state, now.date(), args.max_days)
            ok = run(log, f"fetch_mops --days {d0} {d1}", ["fetch_mops.py", "--days", d0, d1, "--state-out", state, *common],
                     timeout=budget(), out=ann_out)
            if not ok and ann_out.exists():
                log("⚠ MOPS 當日重大訊息沒有完整成功：用已有的公告算旗標（可能漏掉最新公告）")
                ok = True
        if not ok or not ann_out.exists():
            raise RuntimeError("沒有 MOPS 公告表")
        if rows(ann_out) == 0:
            raise RuntimeError("MOPS 公告表是空的（還沒抓過 MOPS？）")
        tmp = work / f"risk_flags_{as_of}.csv"
        if not run(log, "risk_flags", ["risk_flags.py", "--announcements", ann_out, "--prices", args.prices,
                                       "--universe", args.universe, "--as-of", as_of, "--out-dir", work], out=tmp):
            raise RuntimeError("risk_flags.py 失敗")
        f = pd.read_csv(tmp, dtype={"stock_id": str}, encoding="utf-8-sig")
        if set(f["stock_id"]) != set(load_stock_list(args.universe)) or (f["date"].astype(str) != as_of).any():
            raise RuntimeError("風險旗標檔檢查不通過（股票或日期不符）")
        os.replace(tmp, risk_path)
        on = f[f["disposition_attention_flag"] == 1]
        log(f"✔ 風險旗標：{risk_path}（處置／注意 {len(on)} 檔{'：' + ' '.join(on['stock_id']) if len(on) else ''}）")
    except Exception as e:
        RF.unavailable(as_of, load_stock_list(args.universe), str(e)[:60]).to_csv(risk_path, index=False, encoding="utf-8-sig")
        log(f"⚠ 風險旗標失敗（因子不受影響）：{e}；{risk_path} 已標 flag_status=unavailable（代表「不知道」，不是「安全」）")


def _pipeline(args, now, as_of, out_dir, work, log, fail, final_sig, final_imp):
    g_path = Path(args.g_table)
    if not g_path.exists():
        fail(f"找不到凍結的 G 表 {args.g_table}（先跑 event_study.py）")
    G = pd.read_csv(g_path, encoding="utf-8-sig")
    log(f"G 表：{args.g_table}（sha1 {hashlib.sha1(g_path.read_bytes()).hexdigest()[:10]}，"
        f"train_end {G['train_end'].iloc[0]}，score {G['score_col'].iloc[0]}，非 0 類型 {int((G['G'] != 0).sum())}）")

    price_path = Path(args.prices)
    cal = TT.build_calendar(pd.read_csv(price_path, usecols=["date"])["date"] if price_path.exists() else None,
                            extend_to=(pd.Timestamp(as_of) + pd.Timedelta(days=30)).strftime("%Y-%m-%d"))
    if TT.td_index([as_of], cal)[0] < 0:
        fail(f"{as_of} 不是交易日（依價格檔／text_config.HOLIDAYS）")

    hh, mm = map(int, args.deadline.split(":"))
    deadline = now.replace(hour=hh, minute=mm, second=0, microsecond=0)

    def budget():
        sec = (deadline - datetime.now(TW)).total_seconds() - args.reserve_min * 60
        return max(60.0, sec) if as_of == now.strftime("%Y-%m-%d") else None   # 補跑過去日期不設限

    # 1. 新聞
    live_news = out_dir / "news_live.csv"
    state = out_dir / "last_fetch_utc.txt"
    if args.dry_run:
        log("dry-run：略過抓新聞")
    else:
        start, end = fetch_days(state, datetime.now(timezone.utc), args.max_days)
        n_days = (pd.Timestamp(end) - pd.Timestamp(start)).days + 1
        log(f"抓新聞 UTC {start} ~ {end}（{n_days} 天 × {len(load_stock_list(args.universe))} 檔）")
        fetch_out = work / f"news_fetch_{datetime.now(TW):%H%M}.csv"
        ok = run(log, "collect_news", ["collect_news.py", "--start", start, "--end", end, "--stocks-file", args.universe,
                                       "--output", fetch_out, "--quota-wait", "0", "--sleep", "0.3"],
                 timeout=budget(), out=fetch_out)
        if fetch_out.exists():
            new = read_news(fetch_out, log)
            old = read_news(live_news, log) if live_news.exists() else pd.DataFrame()
            merged = pd.concat([old, new]).drop_duplicates(subset=["stock_id", "published_at_source", "url", "title"])
            merged.to_csv(live_news, index=False, encoding="utf-8-sig")
            log(f"news_live.csv：本次 {len(new)} 篇，累積 {len(merged)} 篇")
        if ok:
            state.write_text(end)
        else:
            log("⚠ 抓新聞沒有完整成功：繼續用已有的新聞算（可能漏掉最新消息）")

    # 2. 股價（只影響交易日曆；失敗不中止）
    if args.dry_run:
        log("dry-run：略過補股價")
    else:
        ok = run(log, "fetch_prices --update", ["fetch_prices.py", "--start", "2024-06-01", "--end", as_of,
                                                "--stocks-file", args.universe, "--update", "--output", args.prices,
                                                "--quota-wait", "0"], timeout=budget(), out=price_path)
        if not ok:
            log("⚠ 補股價失敗：交易日曆改用平日扣假日表，不影響今天的因子")

    # 2b. MOPS 當日重大訊息 → 風險旗標（失敗只警告，不影響因子）
    import risk_flags as RF
    risk_path = out_dir / f"risk_flags_{as_of}.csv"
    if args.skip_mops:
        log("--skip-mops：略過 MOPS 與風險旗標（風險旗標檔標 unavailable）")
        RF.unavailable(as_of, load_stock_list(args.universe), "skipped").to_csv(risk_path, index=False, encoding="utf-8-sig")
    else:
        risk_step(args, now, as_of, out_dir, work, log, budget, risk_path, RF)

    # 3. 組合輸入：歷史副本 + live，只取最近 history_days 天
    t = time.time()
    frames = []
    hist = Path(args.news_history)
    if hist.exists():
        snap = work / "news_history_snapshot.csv"
        shutil.copyfile(hist, snap)
        frames.append(read_news(snap, log))
    if live_news.exists():
        frames.append(read_news(live_news, log))
    frames = [f for f in frames if len(f)]
    if not frames:
        fail("沒有任何新聞可用（歷史 news.csv 與 news_live.csv 都沒有）")
    news = pd.concat(frames).drop_duplicates(subset=["stock_id", "published_at_source", "url", "title"])
    lo = (pd.Timestamp(as_of) - pd.Timedelta(days=args.history_days)).strftime("%Y-%m-%d")
    news = news[(news["published_at_source"] >= lo) & (news["published_at_source"] < as_of + " 23:59:59")]
    news_in = work / "news_input.csv"
    news.to_csv(news_in, index=False, encoding="utf-8-sig")
    log(f"✔ 組合新聞輸入：{time.time() - t:.1f} 秒，{len(news)} 篇（{lo} 起，{news['stock_id'].nunique()} 檔）")
    if news.empty:
        log("⚠ 這段期間沒有新聞：因子會全部為 0（這是正常結果，不是失敗）")

    # 4. clean → extract → score → build
    steps = [
        ("clean_news", ["clean_news.py", "--input", news_in, "--out-dir", work], work / "event_candidates.csv"),
        ("extract_numbers", ["extract_numbers.py", "--input", work / "event_candidates.csv", "--prices", args.prices,
                             "--universe", args.universe, "--aliases", args.aliases,
                             "--output", work / "extracted_events.csv"], work / "extracted_events.csv"),
        ("score_events", ["score_events.py", "--input", work / "extracted_events.csv", "--prices", args.prices,
                          "--output", work / "event_scores.csv", "--audit", work / "event_score_audit.csv"],
         work / "event_scores.csv"),
        ("build_event_signal", ["build_event_signal.py", "--events", work / "event_scores.csv", "--g-table", g_path,
                                "--prices", args.prices, "--as-of", as_of, "--universe", args.universe,
                                "--out-dir", work], work / f"daily_text_signal_{as_of}.csv"),
    ]
    if not news.empty:
        for name, cmd, out in steps:
            if not run(log, name, cmd, out=out):
                fail(f"{name} 失敗（詳見 {work / 'run_log.txt'}）")
        sig, imp = work / f"daily_text_signal_{as_of}.csv", work / f"event_impacts_for_graph_{as_of}.csv"
        problems = validate(sig, as_of, args.universe)
        if problems:
            fail("因子檔檢查不通過：" + "；".join(problems))
        os.replace(sig, final_sig)
        os.replace(imp, final_imp)
    else:
        write_fallback(out_dir, as_of, args.universe, "no_news_in_window")

    s = pd.read_csv(final_sig, dtype={"stock_id": str}, encoding="utf-8-sig")
    nz = s[s["text_event_alpha"] != 0].sort_values("text_event_alpha")
    log(f"===== 完成：{final_sig}（{len(s)} 檔，非 0 的 {len(nz)} 檔，總耗時 {time.time() - log.t0:.0f} 秒）=====")
    if len(nz):
        print(nz[["stock_id", "text_event_alpha", "n_active_events", "top_headline"]].to_string(index=False))
    if datetime.now(TW) > deadline and as_of == now.strftime("%Y-%m-%d"):
        log(f"⚠ 完成時間已超過 {args.deadline}")


if __name__ == "__main__":
    main()
