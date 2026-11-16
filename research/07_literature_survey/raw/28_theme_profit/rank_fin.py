"""Join 150-stock theme pool with TWSE/TPEx revenue & income data; rank by revenue and net income."""
import csv, json, ssl, sys, urllib.request, pathlib

sys.stdout.reconfigure(encoding="utf-8")
data = pathlib.Path(sys.argv[1])
pool_csv = sys.argv[2]
out_path = sys.argv[3]

# also fetch banks (basi) if missing
if not (data / "is_L_basi.json").exists():
    ctx = ssl.create_default_context(); ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
    req = urllib.request.Request("https://openapi.twse.com.tw/v1/opendata/t187ap06_L_basi",
                                 headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, context=ctx, timeout=60) as r:
        (data / "is_L_basi.json").write_bytes(r.read())


def load(name):
    p = data / f"{name}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def num(s):
    try:
        return float(str(s).replace(",", ""))
    except Exception:
        return None


pool = list(csv.DictReader(open(pool_csv, encoding="utf-8-sig")))
rev, ym = {}, set()
for name in ("rev_L", "rev_O"):
    for row in load(name):
        rev[row["公司代號"].strip()] = num(row["累計營業收入-當月累計營收"])
        ym.add(row["資料年月"])

ni, period = {}, set()
for name in ("is_L_ci", "is_O_ci", "is_L_fh", "is_L_bd", "is_L_basi"):
    for row in load(name):
        code = (row.get("公司代號") or row.get("SecuritiesCompanyCode") or "").strip()
        v = row.get("淨利（淨損）歸屬於母公司業主") or row.get("淨利（損）歸屬於母公司業主")
        ni[code] = num(v)
        period.add((row.get("年度") or row.get("Year"), row.get("季別") or row.get("Season")))

recs = []
for p in pool:
    c = p["code"]
    recs.append(dict(code=c, name=p["name"], tier=p["tier"], layer=p["layer"],
                     rev=rev.get(c), ni=ni.get(c)))

o = open(out_path, "w", encoding="utf-8")
print("revenue period (ROC y/m):", sorted(ym), " income period:", sorted(period), file=o)
print("missing revenue:", [r["code"] + r["name"] for r in recs if r["rev"] is None], file=o)
print("missing NI:", [r["code"] + r["name"] for r in recs if r["ni"] is None], file=o)


def table(key, label, n=30):
    rs = sorted([r for r in recs if r[key] is not None], key=lambda r: -r[key])
    for i, r in enumerate(rs, 1):
        r[key + "_rank"] = i
    print(f"\n== Top {n} by {label} (億元) ==", file=o)
    for r in rs[:n]:
        inab = "AB" if r["tier"] in ("A", "B") else "--"
        print(f"{r[key+'_rank']:>3} {inab} {r['tier']} {r['code']} {r['name']:<8} {r[key]/1e5:>10.0f}  {r['layer']}", file=o)
    for k in (10, 20, 30):
        cnt = sum(1 for r in rs[:k] if r["tier"] in ("A", "B"))
        print(f"  top{k}: in A/B = {cnt}", file=o)
    return rs


rs_rev = table("rev", "YTD revenue")
rs_ni = table("ni", "net income to parent (latest cumulative)")

ab = [r for r in recs if r["tier"] in ("A", "B")]
import statistics
print("\nmedian revenue rank of A/B:", statistics.median(r["rev_rank"] for r in ab if "rev_rank" in r),
      " of others:", statistics.median(r["rev_rank"] for r in recs if r["tier"] not in ("A", "B") and "rev_rank" in r), file=o)
print("median NI rank of A/B:", statistics.median(r["ni_rank"] for r in ab if "ni_rank" in r),
      " of others:", statistics.median(r["ni_rank"] for r in recs if r["tier"] not in ("A", "B") and "ni_rank" in r), file=o)

print("\n== Not in A/B but NI rank <= 40 ==", file=o)
for r in sorted([r for r in recs if r["tier"] not in ("A", "B") and r.get("ni_rank", 999) <= 40], key=lambda r: r["ni_rank"]):
    print(f"  NI#{r['ni_rank']:>3} rev#{r.get('rev_rank','-'):>3} {r['tier']} {r['code']} {r['name']} {r['ni']/1e5:.0f}億 {r['layer']}", file=o)

print("\n== A/B with NI rank > 100 (small earners) ==", file=o)
for r in sorted([r for r in ab if r.get("ni_rank", 0) > 100], key=lambda r: r["ni_rank"]):
    print(f"  NI#{r['ni_rank']:>3} rev#{r.get('rev_rank','-'):>3} {r['tier']} {r['code']} {r['name']} {r['ni']/1e5:.1f}億 {r['layer']}", file=o)
o.close()
print("ok")
