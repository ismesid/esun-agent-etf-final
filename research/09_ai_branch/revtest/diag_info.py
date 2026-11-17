"""探索（事後、不是判定）：延續上月猜錯（反轉）的股票，輸入裡有沒有相關新聞；AI 在有／沒新聞時的表現"""
import sys, json, os, importlib.util as IU
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pandas as pd
import build as B
_sp = IU.spec_from_file_location("rev_eval", os.path.join(os.path.dirname(os.path.abspath(__file__)), "evaluate.py"))
E = IU.module_from_spec(_sp); _sp.loader.exec_module(E)
HERE = os.path.dirname(os.path.abspath(__file__))
B.ASOFS = B.ASOFS[:3]
rev = B.rev_all("2026-11-06")
for tag in ("sonnet",):
    df = E.table(tag, rev)
    df = df[df.ok].copy(); df["ai"] = df.ai.astype(bool)
    cnt, kw = {}, {}
    for a in B.ASOFS:
        text = open(os.path.join(HERE, "runs", tag, a, "input.txt"), encoding="utf-8").read()
        body = text.split("<news>\n", 1)[1].split("\n</news>", 1)[0]
        for line in body.splitlines():
            x = json.loads(line)
            for c in x["codes"]:
                cnt[(a, c)] = cnt.get((a, c), 0) + 1
                if "營收" in x["title"] or "營收" in x["excerpt"]:
                    kw[(a, c)] = kw.get((a, c), 0) + 1
    df["n_news"] = [cnt.get((a, c), 0) for a, c in zip(df["asof"], df["code"])]
    df["n_rev_news"] = [kw.get((a, c), 0) for a, c in zip(df["asof"], df["code"])]
    df["rev_flip"] = df.b1 != df.y
    df["ai_hit"] = df.ai == df.y
    print(f"樣本 {len(df)}；每檔每月新聞則數：中位 {df.n_news.median():.0f}，0 則的比例 {(df.n_news == 0).mean():.0%}；"
          f"提到營收的 ≥1 則：{(df.n_rev_news > 0).mean():.0%}")
    f = df[df.rev_flip]
    print(f"反轉（延續猜錯）{len(f)} 檔次：AI 抓到 {f.ai_hit.sum()}（{f.ai_hit.mean():.0%}）")
    for lab, g in (("新聞 0 則", f[f.n_news == 0]), ("新聞 1–4 則", f[(f.n_news > 0) & (f.n_news < 5)]), ("新聞 ≥5 則", f[f.n_news >= 5])):
        print(f"   {lab}: {len(g)} 檔次，AI 抓到 {g.ai_hit.sum()}")
    nf = df[~df.rev_flip]
    print(f"沒反轉 {len(nf)} 檔次：AI 跟著對 {nf.ai_hit.sum()}，AI 自己改錯 {(~nf.ai_hit).sum()}")
    print("反轉幅度 |z_t − z_{t-1}| 中位：", round((f.z_t - f.z_1).abs().median(), 2), "；反轉時 |z_{t-1}| 中位：", round(f.z_1.abs().median(), 2),
          "；全體 |z_{t-1}| 中位：", round(df.z_1.abs().median(), 2))
