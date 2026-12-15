"""步驟 1：重現實盤（PLAN_live_cf 修訂一 #4、#8）。python s2_replay.py
1A 決策重現：每個交易日用實盤送件 run 的 state.json（官方前日帳本），重算純 F4，與 orders_F4.json 逐筆比較；
   另核對 result.json.inputs.feeds 的 SHA-256（行情／估值／外資／除權息／營收）是否與本次讀到的存檔相同。
1B 路徑重現：10 億現金起，自己的 settle 接續（不經 DataPack），得到 F4_sim。
門檻（事前寫死）：A 決策 15/15 逐筆相同；B 每日持股股數一致、現金差可解釋；C 每日淨值最大絕對差 ≤ 1,000,000（0.10pp）。
另：賽季 E0（official、10/27 建倉）與 01 的 ret_e0 對照。
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import livewire as L, simlive as S
import paths as PT

TAG = "pack"
L.wire(PT.RAW)
A0 = pd.read_csv(os.path.join(PT.OUT, "s0_audit.csv"), dtype=str)
A0 = A0[A0.in_window == "True"]
runs = dict(zip(A0.trade_date, A0.run_id))
nxt_run = dict(zip(pd.read_csv(os.path.join(PT.OUT, "s0_audit.csv"), dtype=str).trade_date, pd.read_csv(os.path.join(PT.OUT, "s0_audit.csv"), dtype=str).run_id))
tds = sorted(runs)
alltd = sorted(nxt_run)

# ---------------- 1A
rowsA, feedrows = [], []
for td in tds:
    rdir = os.path.join(PT.RUNS, td, runs[td]); res = json.load(open(os.path.join(rdir, "result.json"), encoding="utf-8"))
    st = L.LedgerState(**json.load(open(os.path.join(rdir, "state.json"), encoding="utf-8")))
    fo, inp = S.decide_day(res["asof"], td, st, TAG)
    real = json.load(open(os.path.join(rdir, "event_overlay", "orders_F4.json"), encoding="utf-8"))["orders"]
    same = L.orders_ms(fo.orders) == L.orders_ms(real)
    have = {(m["source"], m["key"]): m["sha256"] for m in inp["provs"]}
    used = {(m["source"], m["key"]): m["sha256"] for m in res["inputs"]["feeds"] if (m["source"], m["key"]) in have or not m["source"].endswith(("notice", "disposal"))}
    mism = [k for k in used if have.get(k) != used[k]]
    extra = [k for k in have if k not in used]
    for k in mism + extra:
        feedrows.append(dict(trade_date=td, source=k[0], key=k[1], run_sha=used.get(k), now_sha=have.get(k)))
    rowsA.append(dict(trade_date=td, asof=res["asof"], same_orders=same, n_real=len(real), n_sim=len(fo.orders), sha_equal=fo.sha256 == res.get("orders_sha256"),
                      feeds_run=len(used), feeds_mismatch=len(mism), feeds_extra=len(extra), missing=fo.evidence["_missing"],
                      as_level=fo.evidence["_as_level"]))
    print("1A", td, same, len(real), len(fo.orders), "feeds mism", len(mism), "extra", len(extra), flush=True)
RA = pd.DataFrame(rowsA); RA.to_csv(os.path.join(PT.OUT, "s2_1A.csv"), index=False, encoding="utf-8-sig")
pd.DataFrame(feedrows).to_csv(os.path.join(PT.OUT, "s2_1A_feed_diffs.csv"), index=False, encoding="utf-8-sig")

# ---------------- 1B
md, ex = L.live_md("2026-10-22", "2026-11-16")
assert [str(d.date()) for d in md.dates[1:]] == tds, "md 交易日與送件日不符"
o, st, fos = S.run_path(md, 1e9, TAG)
o.to_csv(os.path.join(PT.OUT, "F4_sim_1116.csv"), encoding="utf-8-sig")

bm = pd.read_csv(PT.BENCH, parse_dates=["date"], index_col="date")
# B 帳本：T 日結算後持股＝下一個交易日送件 run 的 state.json
rowsB = []
for k, td in enumerate(tds):
    nt = alltd[alltd.index(td) + 1]
    real = json.load(open(os.path.join(PT.RUNS, nt, nxt_run[nt], "state.json"), encoding="utf-8"))
    rs = {c: int(q) for c, q in real["shares"].items() if q > 0}
    ss = json.loads(o.loc[pd.Timestamp(td), "shares"])
    dif = {c: (ss.get(c, 0), rs.get(c, 0)) for c in set(rs) | set(ss) if ss.get(c, 0) != rs.get(c, 0)}
    rowsB.append(dict(trade_date=td, shares_equal=not dif, share_diffs=json.dumps(dif), cash_sim=float(o.loc[pd.Timestamp(td), "cash"]) if "cash" in o else np.nan,
                      cash_real=real["cash"], pot_real=real.get("pot_dividend"), nav_sim=float(o.loc[pd.Timestamp(td), "nav_plus_pot"]),
                      nav_real=float(bm.loc[pd.Timestamp(td), "nav_ours"]), unfilled=int(o.loc[pd.Timestamp(td), "unfilled"]),
                      valid=bool(o.loc[pd.Timestamp(td), "valid"]), warns=int(o.loc[pd.Timestamp(td), "warns"])))
RB = pd.DataFrame(rowsB)
RB["nav_diff"] = RB.nav_sim - RB.nav_real
RB["ret_sim"] = o["ret"].to_numpy(); RB["ret_real"] = bm["ret_ours"].reindex(pd.to_datetime(RB.trade_date)).to_numpy()
RB.to_csv(os.path.join(PT.OUT, "s2_1B.csv"), index=False, encoding="utf-8-sig")

# 賽季 E0 對照（同引擎、λ=0）
z = np.where(md.eligible, 0.0, np.nan); cfg0 = L.B.cfg(lam=0.0)
oe, _, _ = L.run_from(md, L.LedgerState(cash=1e9), 0, md.T - 1,
                      lambda i, s: L.decide(L.build_asof_snapshot(md, i, z, trade_date=str(md.dates[i + 1].date())), s, cfg0), cfg=cfg0, nav0=1e9)
e0_diff = float(np.abs(oe["ret"].to_numpy() - bm["ret_e0"].to_numpy()).max())

cum = lambda r: float(np.prod(1 + np.asarray(r)) - 1)
gA = bool(RA.same_orders.all()); gB = bool(RB.shares_equal.all()); maxd = float(RB.nav_diff.abs().max())
gC = maxd <= 1e6
level = "高度重現" if (gA and gB and gC) else ("決策重現，結算採模擬" if gA else "實盤期間資料下的策略模擬")
summ = dict(A_days_same=int(RA.same_orders.sum()), A_days=len(RA), A_feed_mismatch_days=int((RA.feeds_mismatch > 0).sum()),
            B_days_shares_equal=int(RB.shares_equal.sum()), C_max_abs_nav_diff=maxd, C_max_diff_day=RB.loc[RB.nav_diff.abs().idxmax(), "trade_date"],
            C_end_diff=float(RB.nav_diff.iloc[-1]), C_max_abs_ret_diff=float((RB.ret_sim - RB.ret_real).abs().max()),
            cum_sim=cum(o["ret"]), cum_real=cum(bm["ret_ours"]), cum_gap_pp=100 * (cum(o["ret"]) - cum(bm["ret_ours"])),
            gates=dict(A=gA, B=gB, C=gC), level=level, e0_season_max_abs_ret_diff_vs_01=e0_diff,
            sim_all_valid=bool(o.valid.all()), sim_warns_max=int(o.warns.max()), sim_unfilled=int(o.unfilled.sum()),
            as_levels=o.as_level.value_counts().to_dict())
json.dump(summ, open(os.path.join(PT.OUT, "s2_summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(RA.to_string(index=False)); print(RB.drop(columns=["share_diffs"]).to_string(index=False))
print(json.dumps(summ, ensure_ascii=False, indent=1, default=str))
