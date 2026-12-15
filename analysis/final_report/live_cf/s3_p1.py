"""步驟 2：P1 反事實（PLAN_live_cf 修訂一 #3、#7、#9）。python s3_p1.py [END=2026-11-16] [raw_root] [tag=pack]
F4_sim＝純 F4；P1_sim＝純 F4＋Overlay(no_add=blocked(d))（接在 decide() 之前），兩組事件層關閉、同引擎、同樣從 10 億現金起。
安全分數逐字照 E3（e3e4_strategies.py）：U＝eligible、市值>0、收盤有效；VOL60（60 筆）；DBETA120（E0 下跌配對 ≥20、含截距、變異>1e-12，
只在 VOL 有效者中排名；不可估只用 VOL）；VOL 缺 → no_add；平均名次；最差 floor(0.2×N)，同分代號升冪。X＝20% 固定。只跑一次。
報酬序列：TEJ ret_adj（≤10/14）＋官方存檔（10/15 起，(收盤×配股倍數＋現金股利)/前收−1，除權息只用 d 日以前已出現的預告）。
連續 E0：s1_e0_ext 輸出（≤10/13 與凍結快取逐值一致）。C⁺／C⁻ 用賽季 E0（official，10/27 建倉）。
"""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import livewire as L, simlive as S
import paths as PT
import common as C

END = sys.argv[1] if len(sys.argv) > 1 else "2026-11-16"
RAWROOT = sys.argv[2] if len(sys.argv) > 2 else PT.RAW
TAG = sys.argv[3] if len(sys.argv) > 3 else "pack"
X = 0.20
OUT = os.path.join(PT.OUT, f"p1_{END}"); os.makedirs(OUT, exist_ok=True)
L.wire(RAWROOT)
P = L.panel(); codes = L.CODES
m = pd.read_parquet(os.path.join(PT.OUT, f"e0_cont_{END}.parquet"))["m"]
assert json.load(open(os.path.join(PT.OUT, f"s1_e0_ext_{END}.json"), encoding="utf-8"))["exact_match_cache"]

# ---------- 官方報酬（PIT 除權息）＋與 TEJ 重疊期口徑核對
days_all = [d for d in L.raw_days() if d <= END]
qd, first_seen = {}, {}
for d in days_all:
    df, ex, _, miss = L.FX.live_day(d, offline=True)
    qd[d] = df.reindex(codes)
    for r in ex.itertuples():
        k = (r.code, pd.Timestamp(r.ex_date))
        first_seen.setdefault(k, (pd.Timestamp(d), r.cash, r.stock_ratio))
off = pd.DataFrame(np.nan, index=pd.to_datetime(days_all), columns=codes)
late_events = []
for a, b in zip(days_all[:-1], days_all[1:]):
    c0, c1 = qd[a].close, qd[b].close
    cash = pd.Series(0.0, index=codes); ratio = pd.Series(1.0, index=codes)
    for c in codes:
        e = first_seen.get((c, pd.Timestamp(b)))
        if e is None: continue
        if e[0] > pd.Timestamp(a):                                   # 決策日 a 晚上還看不到 → 不用，記錄
            late_events.append(dict(code=c, ex_date=b, first_seen=str(e[0].date()))); continue
        cash[c] = e[1] if np.isfinite(e[1] or np.nan) else 0.0
        if e[2] and e[2] > 0: ratio[c] = 1 + e[2]
    off.loc[pd.Timestamp(b)] = ((c1 * ratio + cash) / c0 - 1).where(qd[b].volume > 0)
tej = P["ret_adj"].reindex(columns=codes)
ov = [d for d in off.index if d <= L.FX.TEJ_END and d in tej.index and d > off.index[0]]
dif = (off.loc[ov] - tej.loc[ov]).abs()
overlap = dict(days=len(ov), first=str(ov[0].date()), last=str(ov[-1].date()), cells=int(dif.notna().sum().sum()),
               max_abs=float(dif.max().max()), p99=float(np.nanpercentile(dif.to_numpy(), 99)),
               share_gt_1e4=float((dif > 1e-4).sum().sum() / max(1, dif.notna().sum().sum())),
               tej_nan_off_ok=int((tej.loc[ov].isna() & off.loc[ov].notna()).sum().sum()),
               off_nan_tej_ok=int((off.loc[ov].isna() & tej.loc[ov].notna()).sum().sum()))
R = pd.concat([tej.loc[:L.FX.TEJ_END], off.loc[off.index > L.FX.TEJ_END]])
assert R.index.is_unique and set(m.index) <= set(R.index) | {m.index[0]}

# ---------- 安全分數（照 E3）
md, ex = L.live_md("2026-10-22", END)
risk = C.own_risk(dict(ret_adj=R, aclose=(1 + R.fillna(0)).cumprod()), m)
Ul = pd.DataFrame(md.eligible & np.isfinite(md.mcap) & (md.mcap > 0) & np.isfinite(md.close), index=md.dates, columns=codes)
U = Ul.reindex(index=md.dates)
V, DB = risk["VOL60"].reindex(md.dates), risk["DBETA120"].reindex(md.dates)
r_vol = (-V).where(U).rank(axis=1, pct=True)
r_db = (-DB).where(U & V.notna()).rank(axis=1, pct=True)
safety = (0.5 * r_vol + 0.5 * r_db).where(r_db.notna(), r_vol)
cd = np.array(codes); blocked, diag = {}, []
for d in md.dates[:-1]:
    Sv = safety.loc[d].to_numpy(); Uv = U.loc[d].to_numpy()
    ok = Uv & np.isfinite(Sv); idx = np.where(ok)[0]; k = int(np.floor(X * len(idx)))
    worst = sorted(idx, key=lambda j: (Sv[j], cd[j]))[:k]
    miss = np.where(Uv & ~np.isfinite(Sv))[0]
    blocked[d] = frozenset(cd[list(worst) + list(miss)])
    diag.append(dict(d=str(d.date()), U=int(Uv.sum()), valid=int(len(idx)), only_vol=int((r_db.loc[d].isna() & r_vol.loc[d].notna()).sum()),
                     missing=int(len(miss)), k=k, threshold=float(Sv[worst[-1]]) if k else np.nan, blocked=";".join(sorted(blocked[d]))))
pd.DataFrame(diag).to_csv(os.path.join(OUT, "gate_daily.csv"), index=False, encoding="utf-8-sig")
safety.to_csv(os.path.join(OUT, "safety.csv"), encoding="utf-8-sig")

# ---------- 防前視：d 之後的報酬與 E0 換成亂數 → d 的名單不變
d_t = md.dates[len(md.dates) // 2]; rng = np.random.default_rng(1)
R2 = R.copy(); R2.loc[R2.index > d_t] = rng.normal(0, 0.05, R2.loc[R2.index > d_t].shape)
m2 = m.copy(); m2.loc[m2.index > d_t] = rng.normal(0, 0.02, int((m2.index > d_t).sum()))
rk2 = C.own_risk(dict(ret_adj=R2, aclose=(1 + R2.fillna(0)).cumprod()), m2)
same_lookahead = bool(np.allclose(rk2["VOL60"].loc[d_t].reindex(codes), V.loc[d_t], equal_nan=True)
                      and np.allclose(rk2["DBETA120"].loc[d_t].reindex(codes), DB.loc[d_t], equal_nan=True))

# ---------- 模擬：F4_sim、P1_sim（P1 另算影子委託＝同一 state 不加 P1，只用於歸因）
shadow = []
def ov_p1(asof):
    return L.Overlay(no_add=blocked[asof])
f4, st_f4, fos_f4 = S.run_path(md, 1e9, TAG)
_orig = S.decide_day
def _decide_with_shadow(asof, td, st, tag, overlay=None):
    fo, inp = _orig(asof, td, st, tag, overlay)
    if overlay is not None:
        fs, _ = _orig(asof, td, st, tag, None)
        a, b = L.orders_ms(fs.orders), L.orders_ms(fo.orders)
        for key in set(a) | set(b):
            if a[key] != b[key]:
                shadow.append(dict(trade_date=str(td), ticker=key[0], side=key[1], shares=key[2], n_shadow=a[key], n_p1=b[key],
                                   in_no_add=key[0] in overlay.no_add))
    return fo, inp
S.decide_day = _decide_with_shadow
p1, st_p1, fos_p1 = S.run_path(md, 1e9, TAG, overlay_fn=ov_p1)
S.decide_day = _orig
f4.to_csv(os.path.join(OUT, "F4_sim.csv"), encoding="utf-8-sig"); p1.to_csv(os.path.join(OUT, "P1_sim.csv"), encoding="utf-8-sig")
SH = pd.DataFrame(shadow); SH.to_csv(os.path.join(OUT, "shadow_orders.csv"), index=False, encoding="utf-8-sig")

# ---------- 賽季 E0（official、10/27 建倉，同引擎）
z = np.where(md.eligible, 0.0, np.nan); cfg0 = L.B.cfg(lam=0.0)
e0, _, _ = L.run_from(md, L.LedgerState(cash=1e9), 0, md.T - 1,
                      lambda i, s: L.decide(L.build_asof_snapshot(md, i, z, trade_date=str(md.dates[i + 1].date())), s, cfg0), cfg=cfg0, nav0=1e9)
bm = pd.read_csv(PT.BENCH, parse_dates=["date"], index_col="date")
e0_chk = float(np.abs(e0["ret"].reindex(bm.index) - bm.ret_e0).max())

T = pd.DataFrame(dict(E0=e0["ret"], F4=f4["ret"], P1=p1["ret"])); T["real"] = bm.ret_ours.reindex(T.index)
T.to_csv(os.path.join(OUT, "daily_returns.csv"), encoding="utf-8-sig")


def stats(r, e):
    up, dn = e > 0, e < 0
    cp, cm = r[up].sum() / e[up].sum(), r[dn].sum() / e[dn].sum()
    return dict(cum=float(np.prod(1 + r) - 1), C_plus=float(cp), C_minus=float(cm), spread=float(cp - cm))


def dCm(a, b, e):
    dn = e < 0
    return float((a[dn] - b[dn]).sum() / (-e[dn].sum()))


e = T.E0
res = {k: stats(T[k], e) for k in ("E0", "F4", "P1")}
for k, o in (("F4", f4), ("P1", p1)):
    res[k].update(turnover=float(o.turnover.sum()), cost=float(o.cost.sum()), mean_cash=float(o.cash_ratio.mean()),
                  valid_all=bool(o.valid.all()), warns=int(o.warns.max()), unfilled=int(o.unfilled.sum()), as_levels=o.as_level.value_counts().to_dict(),
                  as_min=float(o.as_min.min()))
dcm = dCm(T.P1, T.F4, e)
dret = res["P1"]["cum"] - res["F4"]["cum"]
quad = ("跟跌減少" if dcm > 0 else "跟跌未減少") + "／" + ("報酬較高" if dret > 0 else "報酬較低")
real_part = None
if T.real.notna().all():
    real_part = dict(cum_real=float(np.prod(1 + T.real) - 1), P1_minus_real=float(res["P1"]["cum"] - np.prod(1 + T.real) + 1),
                     of_which_gate=dret, of_which_replay_error=float(res["F4"]["cum"] - np.prod(1 + T.real) + 1),
                     dCminus_vs_real=dCm(T.P1, T.real, e))
summ = dict(end=END, tag=TAG, days=len(T), overlap_check=overlap, late_exright_events=late_events, lookahead_test=dict(d=str(d_t.date()), unchanged=same_lookahead),
            e0_season_max_abs_diff_vs_01=e0_chk, results=res, P1_minus_F4=dict(cum=dret, dC_minus=dcm, dC_plus=res["P1"]["C_plus"] - res["F4"]["C_plus"],
            dspread=res["P1"]["spread"] - res["F4"]["spread"]), quadrant=quad, vs_real=real_part,
            gate_summary=dict(mean_U=float(pd.DataFrame(diag).U.mean()), mean_k=float(pd.DataFrame(diag).k.mean()),
                              only_vol_max=int(pd.DataFrame(diag).only_vol.max()), missing_max=int(pd.DataFrame(diag).missing.max())),
            shadow_blocked_buys=int(len(SH[(SH.side == "BUY") & SH.in_no_add & (SH.n_shadow > SH.n_p1)])) if len(SH) else 0)
json.dump(summ, open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: v for k, v in summ.items() if k != "late_exright_events"}, ensure_ascii=False, indent=1, default=str))
