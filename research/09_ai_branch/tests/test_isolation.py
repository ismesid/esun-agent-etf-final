r"""§6 隔離：支線程式只寫 D:\esun-agent-fund\ai_branch\。跑一輪組裝、修正、模擬，前後比對正式系統與送件資料夾的每個檔（路徑、大小、修改時間）"""
import os
import common as C
import build_inputs as B
import market as M
import simulate as S
import validate as V

WATCH = [C.RV, os.path.join(C.ROOT, "送件")]


def _snap():
    out = {}
    for root in WATCH:
        for dp, dn, fn in os.walk(root):
            dn[:] = [d for d in dn if d not in ("__pycache__", ".pytest_cache")]
            for f in fn:
                p = os.path.join(dp, f)
                try:
                    s = os.stat(p)
                except FileNotFoundError:
                    continue
                out[p] = (s.st_size, s.st_mtime_ns)
    return out


def test_branch_writes_only_ai_branch(tmp_path, monkeypatch):
    before = _snap()
    asof = "2026-08-04"
    text, _ = B.build(asof, None)
    lookup = B.news_lookup(text)
    out = {"scores": {c: 0 for c in C.codes150()}, "strong_calls": [], "avoid": [], "themes": [], "notes": "",
           "market_risk": {"level": "中", "reason": ""}, "portfolio": {"cash": 0.05, "holdings": [{"code": "2330", "weight": 0.2, "reason": ""}]}}
    import run_cli
    V.fix(out, lookup, M.market_table(asof), run_cli.f4_order(asof), set())
    days = C.td_list("2026-07-31", "2026-08-05")
    S.run_line("F4", days)
    S.run_line("CAPW", days)
    if all(os.path.exists(os.path.join(C.RUNS, "sonnet", d, "fixed.json")) for d in days):
        S.run_line("B", days, tag="sonnet")
    S.run_line("F4", C.td_list("2026-10-27", "2026-10-29"))           # 盤後行情快取路徑
    after = _snap()
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    # 正式排程可能在測試期間寫自己的紀錄；這裡只容許正式系統的排程日誌類檔案變動
    allowed = ("sched_logs",)
    bad = [p for p in changed if not any(a in p for a in allowed)]
    assert not bad, bad[:20]
