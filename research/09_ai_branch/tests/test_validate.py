"""引用檢查與組合修正（§3 權限限制、§6 引用）"""
import pandas as pd
import common as C
import validate as V

LOOK = {"N1": "台積電法說上修全年營收成長\n公司表示第三季營收將季增一成，毛利率維持高檔。", "N2": "聯發科新晶片\n天璣晶片出貨優於預期。"}


def _mt(untradable=()):
    u = C.universe().set_index("code")
    return pd.DataFrame({"name": u.name, "industry": u.industry, "r20": 0.0, "tradable": [c not in untradable for c in u.index]}, index=u.index)


def _out(**kw):
    o = {"scores": {c: 0 for c in C.codes150()}, "strong_calls": [], "avoid": [], "themes": [], "notes": "",
         "market_risk": {"level": "中", "reason": ""}, "portfolio": {"cash": 0.05, "holdings": []}}
    o.update(kw)
    return o


F4 = C.codes150()


def test_quote_exact_and_normalized():
    assert V.quote_ok({"id": "N1", "quote": "公司表示第三季營收將季增一成"}, LOOK)
    assert V.quote_ok({"id": "N1", "quote": "公司表示 第三季營收將季增一成，"}, LOOK)          # 空白、全形標點正規化
    assert not V.quote_ok({"id": "N1", "quote": "公司表示第三季營收將季增兩成"}, LOOK)        # 改字
    assert not V.quote_ok({"id": "N9", "quote": "公司表示第三季營收將季增一成"}, LOOK)        # 不存在的 id
    assert not V.quote_ok({"id": "N2", "quote": "公司表示第三季營收將季增一成"}, LOOK)        # 引到別則
    assert not V.quote_ok({"id": "N1", "quote": "台積電"}, LOOK)                             # < 10 字


def test_strong_without_valid_quote_voided():
    sc = {c: 0 for c in C.codes150()}; sc["2330"] = 2; sc["2454"] = -2
    o = _out(scores=sc, strong_calls=[{"code": "2330", "score": 2, "reason": "", "quotes": [{"id": "N1", "quote": "公司表示第三季營收將季增一成"}]},
                                      {"code": "2454", "score": -2, "reason": "", "quotes": [{"id": "N2", "quote": "完全捏造的引用內容超過十個字"}]}])
    fx = V.fix(o, LOOK, _mt(), F4, set())
    assert fx["scores"]["2330"] == 2 and fx["scores"]["2454"] == 0
    assert fx["stats"]["void_strong"] == 1 and fx["stats"]["quotes"] == 2 and fx["stats"]["quotes_ok"] == 1


def test_avoid_theme_voided():
    q = [{"id": "N1", "quote": "公司表示第三季營收將季增一成"}]
    o = _out(avoid=[{"code": "2330", "reason": "", "quotes": q}, {"code": "2454", "reason": "", "quotes": []}],
             themes=[{"name": "a", "direction": "看多", "industry": "半導體", "codes": ["2330", "2454", "2303"], "horizon_days": 40, "reason": "", "quotes": q},
                     {"name": "b", "direction": "看多", "industry": "半導體", "codes": ["2330", "2454"], "horizon_days": 5, "reason": "", "quotes": q}])
    fx = V.fix(o, LOOK, _mt(), F4, set())
    assert fx["avoid"] == ["2330"] and fx["stats"]["void_avoid"] == 1
    assert len(fx["themes"]) == 1 and fx["themes"][0]["horizon_days"] == 20 and fx["stats"]["void_theme"] == 1


def test_portfolio_fill_caps_cash():
    o = _out(portfolio={"cash": 0.5, "holdings": [{"code": "2330", "weight": 0.6, "reason": ""}, {"code": "2454", "weight": 0.3, "reason": ""},
                                                  {"code": "9999", "weight": 0.1, "reason": ""}]})
    fx = V.fix(o, LOOK, _mt(), F4, set())
    w = fx["weights"]
    assert "9999" not in w and len(w) == V.N_MIN_TARGET
    assert fx["cash"] == V.CASH_MAX
    assert w["2330"] <= 0.235 + 1e-9 and max(v for c, v in w.items() if c != "2330") <= 0.09 + 1e-9
    assert min(w.values()) >= 0.01 * (1 - fx["cash"]) - 1e-9
    assert abs(sum(w.values()) + fx["cash"] - 1) < 1e-9


def test_portfolio_too_many_and_untradable():
    hs = [{"code": c, "weight": 0.03, "reason": ""} for c in C.codes150()[:35]]
    bad = C.codes150()[0]
    fx = V.fix(_out(portfolio={"cash": 0.05, "holdings": hs}), LOOK, _mt(untradable=(bad,)), F4, set())
    assert len(fx["weights"]) == V.N_MAX and bad not in fx["weights"]
    fx2 = V.fix(_out(portfolio={"cash": 0.05, "holdings": hs}), LOOK, _mt(untradable=(bad,)), F4, {bad})   # 既有持股可續抱
    assert bad in fx2["weights"]
