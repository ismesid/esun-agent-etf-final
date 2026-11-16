"""核對總覽與個人圖：工作橫條涵蓋日、交接里程碑日期、交出與收件同一天。"""
import re
import specs

DAYS = ["10/12", "10/13", "10/14", "10/15", "10/16", "10/17", "10/18", "10/19",
        "10/20", "10/21", "10/22", "10/23", "10/24", "10/25", "10/26", "10/27"]
CK = {"A": "因子篩選", "B": "模型擬合", "C": "圖探勘", "D": "文字探勘"}
ov = {CK[s["c"]]: s for s in specs.OVERVIEW["sections"] if s["c"] in CK}
bad = 0

for name, sp in specs.PEOPLE.items():
    tasks = sp["sections"][1]["rows"]
    dd = {d for r in tasks for (s, e, *_) in r["bars"] for d in range(s, e + 1)}
    od = {d for r in ov[name]["rows"] for (s, e, *_) in r["bars"] for d in range(s, e + 1)}
    print(f"{name}: 細圖有、總覽沒有 {[DAYS[d] for d in sorted(dd - od)]}；總覽有、細圖沒有 {[DAYS[d] for d in sorted(od - dd)]}")
    if dd != od:
        bad += 1
    outs = {d for d, *_ in sp["sections"][2]["ms"]}
    for d, lab, *_ in ov[name].get("ms", []):
        ok = d in outs
        bad += not ok
        print(f"  總覽里程碑 {DAYS[d]} {lab}：細圖交出列{'有' if ok else '【沒有】'}")

arrow = re.compile("→ ?(因子篩選|模型擬合|圖探勘|文字探勘)")
back = re.compile("← ?(因子篩選|模型擬合|圖探勘|文字探勘)")
for name, sp in specs.PEOPLE.items():
    for d, lab, *_ in sp["sections"][2]["ms"]:
        m = arrow.search(lab)
        if m:
            tgt = specs.PEOPLE[m.group(1)]
            ok = any(dd == d and (bm := back.search(l)) and bm.group(1) == name for dd, l, *_ in tgt["sections"][0]["ms"])
            bad += not ok
            print(f"{name} 交出 {DAYS[d]}「{lab}」→ {m.group(1)} 的輸入同一天{'有' if ok else '【沒有】'}")
    for d, lab, *_ in sp["sections"][0]["ms"]:
        m = back.search(lab)
        if m:
            src = specs.PEOPLE[m.group(1)]
            ok = any(dd == d and name in l for dd, l, *_ in src["sections"][2]["ms"])
            bad += not ok
            print(f"{name} 輸入 {DAYS[d]}「{lab}」← {m.group(1)} 的交出同一天{'有' if ok else '【沒有】'}")
print("問題數：", bad)
