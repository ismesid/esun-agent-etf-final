"""提前計算 7–9 月（偏離 PREREG 的順序；10 月預測已鎖住）"""
import sys, importlib.util as IU
sys.path.insert(0, r"D:\esun-agent-fund\ai_branch\revtest")
import build as B
_sp = IU.spec_from_file_location("rev_eval", r"D:\esun-agent-fund\ai_branch\revtest\evaluate.py")
E = IU.module_from_spec(_sp); _sp.loader.exec_module(E)
B.ASOFS = B.ASOFS[:3]
rev = B.rev_all("2026-11-06")
for tag in ("sonnet", "opus"):
    df = E.table(tag, rev)
    R = E.summarize(df)
    print(f"== {tag}: n={R['n']} 排除={R['excluded']}  AI {R['hit_ai']:.3f}  B1 {R['hit_b1']:.3f}  B2 {R['hit_b2']:.3f}  全猜up {R['hit_all_up']:.3f}  與B1同向 {R['agree_b1']:.2f}")
    print(f"   vs B1 {R['vs_b1']}   vs B2 {R['vs_b2']}")
    for m, x in R["by_month"].items():
        print(f"   {m} n={x['n']} AI {x['ai']:.3f} B1 {x['b1']:.3f} B2 {x['b2']:.3f} up率 {x['up_rate']:.2f}")
    for k, x in R["by_conf"].items():
        print(f"   conf{k} n={x['n']} AI {x['ai']:.3f} B1 {x['b1']:.3f}")
