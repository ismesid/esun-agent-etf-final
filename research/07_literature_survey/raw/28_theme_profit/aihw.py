import csv, json, sys, pathlib, collections
data = pathlib.Path(sys.argv[1]); pool = list(csv.DictReader(open(sys.argv[2], encoding="utf-8-sig")))
o = open(sys.argv[3], "w", encoding="utf-8")
def load(n):
    p = data / f"{n}.json"; return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
def num(s):
    try: return float(str(s).replace(",", ""))
    except Exception: return None
ni = {}
for n in ("is_L_ci", "is_O_ci", "is_L_fh", "is_L_bd", "is_L_basi"):
    for r in load(n):
        c = (r.get("公司代號") or r.get("SecuritiesCompanyCode") or "").strip()
        ni[c] = num(r.get("淨利（淨損）歸屬於母公司業主") or r.get("淨利（損）歸屬於母公司業主"))
allv = sorted([(v, c) for c, v in ni.items() if c in {p["code"] for p in pool} and v is not None], reverse=True)
rank = {c: i for i, (v, c) in enumerate(allv, 1)}
sel = [p for p in pool if p["tier"] in ("A", "B", "C")]
pos = [p for p in sel if (ni.get(p["code"]) or 0) > 0]
neg = [p for p in sel if ni.get(p["code"]) is not None and ni[p["code"]] <= 0]
mis = [p for p in sel if ni.get(p["code"]) is None]
print(f"AI硬體 n={len(sel)} profitable={len(pos)} loss={len(neg)} missing={len(mis)}", file=o)
print("loss:", [p["code"] + p["name"] for p in neg], " missing:", [p["code"] + p["name"] for p in mis], file=o)
for k in (10, 30, 50):
    top = [c for v, c in allv[:k]]
    print(f"top{k} earners of 150 in AI硬體: {sum(1 for p in sel if p['code'] in top)}", file=o)
groups = collections.OrderedDict()
for p in sel:
    groups.setdefault((p["tier"], p["layer"]), []).append(p)
for (t, lay), ps in groups.items():
    s = sum(max(ni.get(p["code"]) or 0, 0) for p in ps) / 1e5
    items = "、".join(f"{p['name']}({(ni.get(p['code']) or 0)/1e5:.0f})" if ni.get(p["code"]) is not None else f"{p['name']}(缺)" for p in ps)
    print(f"{t}|{lay}|{len(ps)}|{s:.0f}|{items}", file=o)
o.close()
