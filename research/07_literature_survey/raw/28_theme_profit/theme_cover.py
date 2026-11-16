"""Profit coverage of candidate themes, using official industry (產業別) from TWSE/TPEx revenue data."""
import csv, json, sys, pathlib, collections

sys.stdout.reconfigure(encoding="utf-8")
data = pathlib.Path(sys.argv[1]); pool_csv = sys.argv[2]; out_path = sys.argv[3]


def load(n):
    p = data / f"{n}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def num(s):
    try:
        return float(str(s).replace(",", ""))
    except Exception:
        return None


ind = {}
for n in ("rev_L", "rev_O"):
    for r in load(n):
        ind[r["公司代號"].strip()] = r["產業別"].strip()
ni = {}
for n in ("is_L_ci", "is_O_ci", "is_L_fh", "is_L_bd", "is_L_basi"):
    for r in load(n):
        c = (r.get("公司代號") or r.get("SecuritiesCompanyCode") or "").strip()
        ni[c] = num(r.get("淨利（淨損）歸屬於母公司業主") or r.get("淨利（損）歸屬於母公司業主"))

pool = list(csv.DictReader(open(pool_csv, encoding="utf-8-sig")))
rows = [dict(code=p["code"], name=p["name"], tier=p["tier"], ind=ind.get(p["code"], "?"),
             ni=ni.get(p["code"])) for p in pool]
o = open(out_path, "w", encoding="utf-8")
print("industry codes seen:", sorted(collections.Counter(r["ind"] for r in rows).items()), file=o)

ELEC = {"半導體業", "電腦及週邊設備業", "光電業", "通信網路業", "電子零組件業", "電子通路業", "資訊服務業", "其他電子業"}
# industry field may be a code or a name; print mapping sample
for r in rows[:5]:
    print("sample", r, file=o)

valid = [r for r in rows if r["ni"] is not None]
tot = sum(max(r["ni"], 0) for r in valid)
top30 = sorted(valid, key=lambda r: -r["ni"])[:30]


def cover(pred, label):
    s = sum(max(r["ni"], 0) for r in valid if pred(r))
    n = sum(1 for r in rows if pred(r))
    t30 = [r for r in top30 if pred(r)]
    print(f"\n[{label}] stocks={n}  share of total positive H1 NI={s/tot*100:.1f}%  top30 earners covered={len(t30)}", file=o)
    print("   top30 covered:", "、".join(f"{r['code']}{r['name']}" for r in t30), file=o)
    miss = [r for r in top30 if not pred(r)]
    print("   top30 missed :", "、".join(f"{r['code']}{r['name']}({r['ind']})" for r in miss), file=o)


cover(lambda r: r["tier"] in ("A", "B"), "窄AI落地鏈 A+B")
cover(lambda r: r["tier"] in ("A", "B", "C"), "AI硬體 A+B+C")
cover(lambda r: r["ind"] in ("半導體業", "24"), "半導體業(官方)")
cover(lambda r: r["ind"] in ELEC or r["ind"] in {"24", "25", "26", "27", "28", "29", "30", "31"}, "電子工業(官方)")
cover(lambda r: r["ind"] in ("半導體業", "24") or r["tier"] in ("A", "B", "C"), "半導體業 ∪ A+B+C")

print("\n== top30 earners with industry ==", file=o)
for i, r in enumerate(top30, 1):
    print(f"{i:>2} {r['code']} {r['name']} {r['tier']} {r['ind']} {r['ni']/1e5:.0f}億", file=o)
o.close(); print("ok")
