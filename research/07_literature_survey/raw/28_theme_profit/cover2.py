import csv, json, sys, pathlib
sys.stdout.reconfigure(encoding="utf-8")
data = pathlib.Path(sys.argv[1]); pool = list(csv.DictReader(open(sys.argv[2], encoding="utf-8-sig")))
def load(n):
    p = data / f"{n}.json"; return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
def num(s):
    try: return float(str(s).replace(",", ""))
    except Exception: return None
ind, ni = {}, {}
for n in ("rev_L", "rev_O"):
    for r in load(n): ind[r["公司代號"].strip()] = r["產業別"].strip()
for n in ("is_L_ci", "is_O_ci", "is_L_fh", "is_L_bd", "is_L_basi"):
    for r in load(n):
        c = (r.get("公司代號") or r.get("SecuritiesCompanyCode") or "").strip()
        ni[c] = num(r.get("淨利（淨損）歸屬於母公司業主") or r.get("淨利（損）歸屬於母公司業主"))
rows = [dict(code=p["code"], tier=p["tier"], ind=ind.get(p["code"], "?"), ni=ni.get(p["code"])) for p in pool if ni.get(p["code"]) is not None]
tot = sum(max(r["ni"], 0) for r in rows); tsmc = ni["2330"]
print(f"total positive H1 NI = {tot/1e5:.0f}億; TSMC = {tsmc/1e5:.0f}億 = {tsmc/tot*100:.1f}%")
ELEC = {"半導體業","電腦及週邊設備業","光電業","通信網路業","電子零組件業","電子通路業","資訊服務業","其他電子業"}
tests = {"窄AI A+B": lambda r: r["tier"] in "AB", "AI硬體 A+B+C": lambda r: r["tier"] in ("A","B","C"),
         "官方半導體業": lambda r: r["ind"] == "半導體業", "官方電子工業": lambda r: r["ind"] in ELEC}
ex = [r for r in rows if r["code"] != "2330"]; tot_ex = sum(max(r["ni"], 0) for r in ex)
for k, f in tests.items():
    s = sum(max(r["ni"], 0) for r in ex if f(r))
    print(f"{k}: excl. TSMC share = {s/tot_ex*100:.1f}%  (n={sum(1 for r in rows if f(r))})")
fin = sum(max(r["ni"], 0) for r in ex if r["ind"] in ("金融保險業", "金融業"))
print(f"金融 excl.TSMC share = {fin/tot_ex*100:.1f}%")
