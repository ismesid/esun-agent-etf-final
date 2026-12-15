"""連續 E0 延伸（PLAN_live_cf 修訂一 #5）。python s1_e0_ext.py [END=2026-11-16] [raw_root]
1) 以 TEJ 面板（到 10/14）重建連續 E0（λ=0、n=22、research_total_return、DQ 後續跑；同 common.e0_continuous），
   ≤10/13 必須和凍結快取 e0_continuous_v3_2026-10-13 逐值完全一致（不一致 → P1 改稱「近似實作」）。
2) 10/14 決策用 TEJ 列，10/15 起接官方存檔（live_md），同一個帳本續跑到 END。
不覆寫凍結快取、不動 FREEZE.txt；輸出 data/derived/final_report/live_cf/e0_cont_{END}.parquet、s1_e0_ext.json
"""
import json, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(__file__))
import livewire as L
import paths as PT
B = L.B

END = sys.argv[1] if len(sys.argv) > 1 else "2026-11-16"
RAWROOT = sys.argv[2] if len(sys.argv) > 2 else PT.RAW
t0 = time.time()
# 研究資料截到 TEJ 最後一日 10/14（非 test 階段；不跑任何 E2／E3／E4 test）
B.STAGE_END["livecf"] = pd.Timestamp("2026-10-14"); B._STAGE["name"] = "livecf"
md14, P14 = B.load_market("pit")
assert md14.dates[-1] == pd.Timestamp("2026-10-14")
zero = np.where(md14.eligible, 0.0, np.nan)
start = md14.dates[md14.dates <= pd.Timestamp("2018-08-01")][-1]
o, st = B.simulate(md14, zero, start, md14.dates[-1], B.cfg(lam=0.0), dividend_mode="research_total_return", stop_on_dq=False)
cache = pd.read_parquet(os.path.join(B.OUT, "e0_continuous_v3_2026-10-13.parquet"))["m"]
mine = o["ret"].loc[:cache.index[-1]]
same_index = mine.index.equals(cache.index)
exact = bool(same_index and np.array_equal(mine.to_numpy(), cache.to_numpy()))
maxdiff = float(np.nanmax(np.abs(mine.to_numpy() - cache.reindex(mine.index).to_numpy())))
print(f"重建 ≤10/13：{len(mine)} 天，索引相同 {same_index}，逐值完全一致 {exact}，最大差 {maxdiff:.3e}（{time.time() - t0:.0f}s）", flush=True)

L.wire(RAWROOT)
mdh, ex = L.live_md("2026-10-15", END, tej_first=(md14, "2026-10-14"))
extra = sorted(set(st.shares) - set(L.CODES))
assert not [c for c in extra if st.shares[c] > 0], f"10/14 持股不在 150 檔內：{extra}"
zh = np.where(mdh.eligible, 0.0, np.nan)
cfg0 = B.cfg(lam=0.0)
dec = lambda i, s: L.decide(L.build_asof_snapshot(mdh, i, zh, trade_date=str(mdh.dates[i + 1].date())), s, cfg0)
ol, st2, _ = L.run_from(mdh, st, 0, mdh.T - 1, dec, cfg=cfg0, dividend_mode="research_total_return", stop_on_dq=False,
                        nav0=float(o["nav"].iloc[-1]))
m_ext = pd.concat([o["ret"], ol["ret"]]).rename("m")
assert m_ext.index.is_unique
os.makedirs(PT.OUT, exist_ok=True)
m_ext.to_frame().to_parquet(os.path.join(PT.OUT, f"e0_cont_{END}.parquet"))
ol[["ret", "nav", "n", "cash_ratio", "warns", "valid", "unfilled", "held"]].to_csv(os.path.join(PT.OUT, f"e0_cont_live_{END}_log.csv"), encoding="utf-8-sig")
summ = dict(end=END, rebuilt_days=len(mine), same_index=same_index, exact_match_cache=exact, max_abs_diff=maxdiff,
            label="P1（與 E3 同定義）" if exact else "P1 近似實作（連續 E0 重建與凍結快取不一致）",
            tej_last=str(md14.dates[-1].date()), r_1014=float(o["ret"].iloc[-1]),
            live_days=[str(d.date()) for d in ol.index], live_ret=[float(x) for x in ol["ret"]],
            live_valid_all=bool(ol.valid.all()), live_warns_max=int(ol.warns.max()), live_cash_ratio_max=float(ol.cash_ratio.max()),
            post_dq_any=bool(o.post_dq.any() or ol.post_dq.any()), seconds=round(time.time() - t0))
json.dump(summ, open(os.path.join(PT.OUT, f"s1_e0_ext_{END}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({k: v for k, v in summ.items() if k not in ("live_days", "live_ret")}, ensure_ascii=False, indent=1))
print(ol[["ret", "n", "cash_ratio", "valid"]].to_string())
