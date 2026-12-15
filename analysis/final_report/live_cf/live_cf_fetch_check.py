"""補抓資料的檢查與合併（PLAN_live_cf 修訂二 #1～#3）。
  python live_cf_fetch_check.py check       # #1 格式一致（重疊 5 天）＋ #2 交易日曆、可得時點、ETF 快照 → 建合併目錄＋manifest
  python live_cf_fetch_check.py lookahead   # #3 防前視（需先有 s1_e0_ext 2026-11-27 的連續 E0）
合併目錄＝第一次交付存檔（全部，≤11/16 一律以存檔為準）＋補抓的 11/17～11/27；月營收不加（固定 11/16 已知）。
輸出：live_cf/fetch_check/（format_overlap.csv、pit_manifest.csv、exright_events.csv、summary.json），合併目錄 live_cf/raw_merged/。
"""
import glob, hashlib, json, os, shutil, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import livewire as L
import paths as PT

F = L.F
OUTD = os.path.join(PT.OUT, "fetch_check"); os.makedirs(OUTD, exist_ok=True)
MERGED = os.path.join(PT.OUT, "raw_merged")
SOURCES = ["twse_quotes", "tpex_quotes", "twse_bwibbu", "tpex_pe", "twse_qfiis", "tpex_qfii", "twse_exright", "tpex_exright",
           "twse_notice", "twse_disposal", "tpex_notice", "tpex_disposal"]
USED_BY_ENGINE = {"twse_quotes", "tpex_quotes", "twse_bwibbu", "tpex_pe", "twse_qfiis", "tpex_qfii", "twse_exright", "tpex_exright"}
OVERLAP = ["2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16"]
EXT = [str(d.date()) for d in pd.bdate_range("2026-11-17", "2026-11-27")]
sha = lambda b: hashlib.sha256(b).hexdigest()


def raw(root, src, key):
    p = os.path.join(root, src, f"{key}.raw")
    return open(p, "rb").read() if os.path.exists(p) else None


def tables(b):
    """原始 JSON → [(fields, rows)]，每格轉成字串（數字以字串比對）。"""
    j = json.loads(b.decode("utf-8"))
    ts = [(t.get("fields") or [], t.get("data") or []) for t in j.get("tables", [])]
    if j.get("fields") is not None:
        ts.append((j["fields"], j.get("data") or []))
    return [([str(x) for x in f], [[str(x) for x in r] for r in rows]) for f, rows in ts], str(j.get("stat", ""))


def relevant(src, key, f, rows, nxt):
    """查詢時點會影響的來源：只留下 d＝key 當晚會用到的列。
    除權息：引擎在 d 晚上只用「除權息日＝下一交易日」的事件（twse_next_limits；結算用的當日事件已在前一日的檔裡）；
    注意／處置：公告日 ≤ key，去掉「編號」欄（依查詢結果重新編號）與日期前的 * 標記。"""
    if src.endswith("exright"):
        k = next(i for i, x in enumerate(f) if "除權" in x and "日期" in x)
        return [r for r in rows if F._roc_to_date(r[k]) == pd.Timestamp(nxt)]
    if src.endswith(("notice", "disposal")):
        k = next((i for i, x in enumerate(f) if x in ("日期", "公布日期")), None)
        keep = [i for i, x in enumerate(f) if x != "編號"]
        rows = rows if k is None else [r for r in rows if F._roc_to_date(r[k]) <= pd.Timestamp(key)]
        return [[r[i].lstrip("*") for i in keep] for r in rows]
    return rows


def check():
    # ---------- #2 交易日曆：證交所 115 年休市表
    hol = json.loads(raw(PT.REFETCH, "twse_holiday", "115").decode("utf-8"))
    hdays = {r[0] for r in hol["data"]}
    assert hol["date"].startswith("2026") or any(x.startswith("2026") for x in hdays), f"休市表不是 115 年：{hol.get('date')}"
    ext_closed = [d for d in EXT if d in hdays]
    assert not ext_closed, f"11/17～11/27 有休市日 {ext_closed}"
    # ---------- #1 格式一致（重疊 5 天）
    rows_out, verdict = [], {}
    allk = sorted(set(L.raw_days(PT.RAW)) | set(OVERLAP + EXT))
    nxt_of = lambda k: allk[allk.index(k) + 1]
    for src in SOURCES:
        ok_src = True
        for key in OVERLAP:
            a, b = raw(PT.RAW, src, key), raw(PT.REFETCH, src, key)
            r = dict(source=src, key=key, archive=a is not None, refetch=b is not None)
            if a is None or b is None:
                r.update(result="缺檔"); ok_src = False; rows_out.append(r); continue
            ta, sa = tables(a); tb, sb = tables(b)
            r.update(bytes_equal=a == b, stat_equal=sa == sb, n_tables=f"{len(ta)}/{len(tb)}")
            same_struct = len(ta) == len(tb) and all(fa == fb for (fa, _), (fb, _) in zip(ta, tb))
            n_rows = [(len(x), len(y)) for (_, x), (_, y) in zip(ta, tb)]
            diff_cells = sum(sum(c1 != c2 for c1, c2 in zip(r1, r2)) + abs(len(r1) - len(r2))
                             for (_, x), (_, y) in zip(ta, tb) for r1, r2 in zip(x, y))
            full_equal = same_struct and all(p == q for p, q in n_rows) and diff_cells == 0
            namecol = lambda f: {i for i, x in enumerate(f) if "名稱" in x}          # 證券名稱改字（如 6949 沛爾生醫→沛爾）不影響數值
            diff_nonname = sum(sum(c1 != c2 for i, (c1, c2) in enumerate(zip(r1, r2)) if i not in namecol(fa)) + abs(len(r1) - len(r2))
                               for (fa, x), (_, y) in zip(ta, tb) for r1, r2 in zip(x, y))
            name_only = same_struct and all(p == q for p, q in n_rows) and diff_cells > 0 and diff_nonname == 0
            # 解析後（比賽版 parser）逐格比對
            try:
                pa, pb = F.PARSERS[src](a), F.PARSERS[src](b)
                parsed_equal = pa.astype(str).equals(pb.astype(str))
            except F.FeedMissing as e:
                pa = pb = None; parsed_equal = None; r.update(parse_note=str(e)[:80])
            rel_equal = None
            if same_struct and not full_equal and src.endswith(("exright", "notice", "disposal")):
                rel_equal = all(sorted(relevant(src, key, fa, x, nxt_of(key))) == sorted(relevant(src, key, fb, y, nxt_of(key)))
                                for (fa, x), (fb, y) in zip(ta, tb))
            res = ("完全一致" if full_equal else "結構一致；只有證券名稱欄改字" if name_only else
                   "結構一致；差異只在 d 當晚用不到的列（查詢時點不同）" if rel_equal else "不一致")
            r.update(fields_equal=same_struct, rows=str(n_rows), diff_cells=diff_cells, diff_nonname=diff_nonname, parsed_equal=parsed_equal, relevant_equal=rel_equal, result=res)
            ok_src &= res != "不一致"
            rows_out.append(r)
        verdict[src] = ok_src
    FO = pd.DataFrame(rows_out); FO.to_csv(os.path.join(OUTD, "format_overlap.csv"), index=False, encoding="utf-8-sig")
    print(FO[["source", "key", "bytes_equal", "fields_equal", "rows", "diff_cells", "diff_nonname", "parsed_equal", "relevant_equal", "result"]].to_string())
    bad = [s for s, v in verdict.items() if not v]
    # 證交所 TWT48U 不能查歷史（重抓一律回「今天」起的預告，11/17～11/27 的事件全缺）→ 補抓版本不用；
    # 後 9 天改用第一次交付 11/16 存檔（11/16 晚上已知的預告，可得日 11/16），並以事後的 TWT49U 計算結果表核對 150 檔完整性。
    FALLBACK = {"twse_exright": "2026-11-16"}
    fb_check = {}
    if "twse_exright" in bad:
        known = F.PARSERS["twse_exright"](raw(PT.RAW, "twse_exright", FALLBACK["twse_exright"]))
        known = known[known.code.isin(L.CODES) & (known.ex_date >= pd.Timestamp(EXT[0])) & (known.ex_date <= pd.Timestamp(EXT[-1]))]
        j = json.loads(raw(PT.REFETCH, "twse_exright_results", "2026-11-17_2026-11-27_rwd").decode("utf-8"))
        assert str(j["stat"]).upper() == "OK"
        done = {(r[1].strip(), str(F._roc_to_date(r[0]).date())) for r in j["data"] if r[1].strip() in L.CODES}
        plan = {(r.code, str(r.ex_date.date())) for r in known.itertuples()}
        fb_check = dict(twt49u_150=sorted(done), archive1116_150=sorted(plan), complete=done == plan)
        assert done == plan, fb_check
    bad_engine = [s for s in bad if s in USED_BY_ENGINE and s not in FALLBACK]
    # ---------- #2 補抓日每個來源都要有、行情要有資料
    miss_ext = [(s, k) for s in SOURCES for k in EXT if raw(PT.REFETCH, s, k) is None]
    empty_quotes = [(s, k) for s in ("twse_quotes", "tpex_quotes") for k in EXT
                    if raw(PT.REFETCH, s, k) is not None and len(F.PARSERS[s](raw(PT.REFETCH, s, k))) < 100]
    # ---------- 合併目錄：存檔全部＋補抓 EXT（不用於格式不一致的來源）；月營收不加
    if os.path.exists(MERGED): shutil.rmtree(MERGED)
    shutil.copytree(PT.RAW, MERGED)
    for s in ("twse_rev", "tpex_rev"):                                    # 固定 11/16 已知：拿掉 key > 11/16 的快照
        for p in glob.glob(os.path.join(MERGED, s, "*.raw")):
            if os.path.basename(p)[:10] > "2026-11-16":
                os.remove(p); os.remove(p.replace(".raw", ".meta.json"))
    for s, k0 in FALLBACK.items():
        if verdict[s]: continue
        b0 = raw(PT.RAW, s, k0); m0 = json.load(open(os.path.join(PT.RAW, s, k0 + ".meta.json"), encoding="utf-8"))
        for k in EXT:
            open(os.path.join(MERGED, s, k + ".raw"), "wb").write(b0)
            json.dump(dict(m0, key=k, copied_from=f"archive {k0}", content_known_at=k0), open(os.path.join(MERGED, s, k + ".meta.json"), "w", encoding="utf-8"),
                      ensure_ascii=False, indent=1)
    for s in SOURCES:
        if not verdict[s]: continue
        for k in EXT:
            for ext in (".raw", ".meta.json"):
                p = os.path.join(PT.REFETCH, s, k + ext)
                if os.path.exists(p): shutil.copy2(p, os.path.join(MERGED, s, k + ext))
    # ---------- #2 可得時點 manifest：決策日 d（11/16～11/26）→ build_inputs 會讀的每個檔，斷言 key ≤ d
    days = L.raw_days(MERGED); assert days[-len(EXT):] == EXT, "合併目錄交易日不連續"
    man = []
    for d in days[days.index("2026-11-16"):-1]:
        for k in [x for x in days if "2026-10-15" <= x <= d]:
            for s in sorted(USED_BY_ENGINE):
                b = raw(MERGED, s, k); meta = json.load(open(os.path.join(MERGED, s, k + ".meta.json"), encoding="utf-8"))
                man.append(dict(decision_d=d, source=s, key=k, avail=meta.get("content_known_at", k),
                                origin="refetch" if meta.get("refetch") else ("archive_copy_" + meta["content_known_at"]) if meta.get("copied_from") else "archive",
                                sha256=sha(b), meta_sha_ok=meta["sha256"] == sha(b)))
        for s in ("twse_rev", "tpex_rev"):
            for p in sorted(glob.glob(os.path.join(MERGED, s, "*.raw"))):
                k = os.path.basename(p)[:10]
                if k <= d: man.append(dict(decision_d=d, source=s, key=k, avail=k, origin="archive", sha256=sha(open(p, "rb").read()), meta_sha_ok=True))
    M = pd.DataFrame(man); M.to_csv(os.path.join(OUTD, "pit_manifest.csv"), index=False, encoding="utf-8-sig")
    assert (M.avail <= M.decision_d).all() and M.meta_sha_ok.all()
    # 除權息：事件 (代號, 除權息日) 的可得日＝第一次出現在存檔或補抓結果的查詢日，且不早於除權息日前一交易日（d−1 規則）；
    # 引擎只在除權息日前一交易日 d 使用（twse_next_limits 取 ex_date＝下一交易日；s3_p1 要求 first_seen ≤ d）→ 斷言可得日 ≤ d。
    ev = []
    for k in days:
        for s in ("twse_exright", "tpex_exright"):
            b = raw(MERGED, s, k)
            try: E = F.PARSERS[s](b)
            except F.FeedMissing: continue
            for r in E.itertuples():
                if r.code in L.CODES: ev.append(dict(code=r.code, ex_date=str(r.ex_date.date()), seen=k, source=s, cash=r.cash, stock_ratio=r.stock_ratio))
    EV = pd.DataFrame(ev)
    EV = EV[EV.ex_date >= "2026-11-17"].sort_values("seen").drop_duplicates(["code", "ex_date"], keep="first")
    EV["d_use"] = [days[days.index(x) - 1] if x in days else None for x in EV.ex_date]
    EV["avail"] = EV[["seen", "d_use"]].max(axis=1)
    EV["in_window"] = EV.ex_date <= EXT[-1]
    EV.to_csv(os.path.join(OUTD, "exright_events.csv"), index=False, encoding="utf-8-sig")
    used = EV[EV.in_window]
    assert (used.avail <= used.d_use).all(), used[used.avail > used.d_use]
    # ETF 持股快照：每個 T 用的版本＝11/16 那次決策用的版本
    from src.compliance.etf_snapshot import latest_snapshot
    v1116 = latest_snapshot("2026-11-16")[1]
    etf_same = all(latest_snapshot(T)[1] == v1116 for T in EXT)
    summ = dict(holiday_year=hol.get("date"), ext_days=EXT, ext_closed=ext_closed, format_verdict=verdict, sources_excluded=bad,
                engine_sources_excluded=bad_engine, fallback=FALLBACK if 'twse_exright' in bad else {}, fallback_completeness=fb_check, missing_refetch=miss_ext, empty_quotes=empty_quotes,
                manifest_rows=len(M), manifest_assert="avail ≤ d 全部通過", exright_events_in_window=used[["code", "ex_date", "seen", "avail", "source"]].to_dict("records"),
                etf_snapshot=os.path.relpath(v1116, PT.ROOT) if v1116 else None, etf_same_all_T=etf_same,
                revenue="固定用 ≤11/16 的快照（合併目錄移除 key>11/16 的營收檔）",
                go=not bad_engine and not miss_ext and not empty_quotes and etf_same)
    json.dump(summ, open(os.path.join(OUTD, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))


def lookahead(T="2026-11-24"):
    """#3：T 之後（key > d）的補抓檔全部刪除 → d 的 U、安全分數、no_add、F4／P1 委託都不變。"""
    import simlive as S
    import common as C
    days = L.raw_days(MERGED); d = days[days.index(T) - 1]
    TR = os.path.join(PT.OUT, "raw_trunc");
    if os.path.exists(TR): shutil.rmtree(TR)
    shutil.copytree(MERGED, TR)
    for p in glob.glob(os.path.join(TR, "*", "*.raw")) + glob.glob(os.path.join(TR, "*", "*.meta.json")):
        if os.path.basename(p)[:10] > d and os.path.basename(p)[:4] == "2026": os.remove(p)
    m = pd.read_parquet(os.path.join(PT.OUT, "e0_cont_2026-11-27.parquet"))["m"]

    def gate_and_orders(root, tag, m_):
        L.wire(root, extra_days=EXT); S._INP.clear()                     # 交易日曆取自休市表（事前已知），不取自檔案
        P = L.panel(); codes = L.CODES
        md, _ = L.live_md("2026-10-22", d)
        dl = [x for x in L.raw_days() if x <= d]; qd, fs = {}, {}
        for x in dl:
            df, ex, _, _ = L.FX.live_day(x, offline=True); qd[x] = df.reindex(codes)
            for r in ex.itertuples(): fs.setdefault((r.code, pd.Timestamp(r.ex_date)), (pd.Timestamp(x), r.cash, r.stock_ratio))
        off = pd.DataFrame(np.nan, index=pd.to_datetime(dl), columns=codes)
        for a, b in zip(dl[:-1], dl[1:]):
            cash = pd.Series(0.0, index=codes); ratio = pd.Series(1.0, index=codes)
            for c in codes:
                e = fs.get((c, pd.Timestamp(b)))
                if e is None or e[0] > pd.Timestamp(a): continue
                cash[c] = e[1] if np.isfinite(e[1] or np.nan) else 0.0
                if e[2] and e[2] > 0: ratio[c] = 1 + e[2]
            off.loc[pd.Timestamp(b)] = ((qd[b].close * ratio + cash) / qd[a].close - 1).where(qd[b].volume > 0)
        R = pd.concat([P["ret_adj"].reindex(columns=codes).loc[:L.FX.TEJ_END], off.loc[off.index > L.FX.TEJ_END]])
        rk = C.own_risk(dict(ret_adj=R, aclose=(1 + R.fillna(0)).cumprod()), m_)
        k = md.T - 1; dd = md.dates[k]
        U = md.eligible[k] & np.isfinite(md.mcap[k]) & (md.mcap[k] > 0) & np.isfinite(md.close[k])
        V, DB = rk["VOL60"].loc[dd].reindex(codes), rk["DBETA120"].loc[dd].reindex(codes)
        Us = pd.Series(U, index=codes)
        rv = (-V).where(Us).rank(pct=True); rd = (-DB).where(Us & V.notna()).rank(pct=True)
        sf = (0.5 * rv + 0.5 * rd).where(rd.notna(), rv)
        ok = Us & sf.notna(); kk = int(np.floor(0.2 * ok.sum()))
        worst = sorted(sf[ok].index, key=lambda c: (sf[c], c))[:kk]
        blk = frozenset(worst + list(sf[Us & sf.isna()].index))
        st = L.LedgerState(cash=1e9)
        f4, _ = S.decide_day(pd.Timestamp(d).date(), pd.Timestamp(T).date(), st, tag)
        p1, _ = S.decide_day(pd.Timestamp(d).date(), pd.Timestamp(T).date(), st, tag, L.Overlay(no_add=blk))
        return dict(U=Us, safety=sf, blocked=blk, f4=L.orders_ms(f4.orders), p1=L.orders_ms(p1.orders))

    rng = np.random.default_rng(7); m2 = m.copy(); m2.loc[m2.index > d] = rng.normal(0, 0.02, int((m2.index > d).sum()))
    full = gate_and_orders(MERGED, "la_full", m)
    trunc = gate_and_orders(TR, "la_trunc", m2)
    res = dict(T=T, d=d, U_same=bool(full["U"].equals(trunc["U"])),
               safety_same=bool(np.allclose(full["safety"].to_numpy(float), trunc["safety"].to_numpy(float), equal_nan=True)),
               blocked_same=full["blocked"] == trunc["blocked"], n_blocked=len(full["blocked"]),
               f4_orders_same=full["f4"] == trunc["f4"], p1_orders_same=full["p1"] == trunc["p1"], n_f4_orders=sum(full["f4"].values()))
    res["pass"] = all(v for k, v in res.items() if k.endswith("_same"))
    for f in glob.glob(os.path.join(PT.OUT, "cache", "inp_la_*")): os.remove(f)
    shutil.rmtree(TR)
    json.dump(res, open(os.path.join(OUTD, "lookahead.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    {"check": check, "lookahead": lookahead}[sys.argv[1]]()
