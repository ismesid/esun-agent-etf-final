"""Generate markdown tables for the AI-hardware theme (tiers A+B+C) from the theme pool + TWSE/TPEx open data."""
import csv, json, sys, pathlib, collections

sys.stdout.reconfigure(encoding="utf-8")
data = pathlib.Path(sys.argv[1]); pool = list(csv.DictReader(open(sys.argv[2], encoding="utf-8-sig")))
out = open(sys.argv[3], "w", encoding="utf-8")


def load(n):
    p = data / f"{n}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def num(s):
    try:
        return float(str(s).replace(",", ""))
    except Exception:
        return None


ind, yoy, ym = {}, {}, {}
for n in ("rev_L", "rev_O"):
    for r in load(n):
        c = r["公司代號"].strip()
        ind[c] = r["產業別"].strip()
        yoy[c] = num(r["累計營業收入-前期比較增減(%)"])
        ym[c] = r["資料年月"]
ni = {}
for n in ("is_L_ci", "is_O_ci", "is_L_fh", "is_L_bd", "is_L_basi"):
    for r in load(n):
        c = (r.get("公司代號") or r.get("SecuritiesCompanyCode") or "").strip()
        ni[c] = num(r.get("淨利（淨損）歸屬於母公司業主") or r.get("淨利（損）歸屬於母公司業主"))

codes150 = {p["code"] for p in pool}
ranked = sorted([(v, c) for c, v in ni.items() if c in codes150 and v is not None], reverse=True)
rank = {c: i for i, (v, c) in enumerate(ranked, 1)}


def fmt_ni(c):
    v = ni.get(c)
    return "缺" if v is None else f"{v/1e5:,.1f}"


def fmt_yoy(c):
    v = yoy.get(c)
    return "缺" if v is None else f"{v:+.1f}%"


ORDER = [  # (tier, layer) display order and group title
    ("A", "L1 先進製程錨"), ("A", "L2 廠務與無塵室"), ("A", "L3 封測"), ("A", "L4 先進封裝設備與載具"),
    ("A", "L5 測試設備與介面"), ("A", "L6 機櫃組裝"), ("A", "L7 網通交換"),
    ("B", "L6 機櫃組裝（AI 比重低）"), ("B", "L8 載板／CCL／PCB／玻纖"), ("B", "L9 製程材料"), ("B", "L10 光互連"),
    ("B", "L11 機櫃零組件（連接與管理）"), ("B", "L11 機櫃零組件（電源／散熱／機構）"), ("B", "L12 電力與資料中心基建"),
    ("C", "N1 AI 晶片設計（需求端）"), ("C", "N2 成熟製程與記憶體代工"), ("C", "N3 記憶體（需求端／價格循環）"),
    ("C", "N4 矽晶圓"), ("C", "N5 其他封裝／封測"), ("C", "N6 半導體通路"),
]
groups = collections.defaultdict(list)
for p in pool:
    if p["tier"] in ("A", "B", "C"):
        groups[(p["tier"], p["layer"])].append(p)
assert sum(len(v) for v in groups.values()) == 89, sum(len(v) for v in groups.values())
assert set(groups) == set(ORDER), set(groups) ^ set(ORDER)

# summary table
print("| 原分類 | 層 | 家數 | 上半年淨利合計（億元） |", file=out)
print("|---|---|---|---|", file=out)
for k in ORDER:
    ps = groups[k]
    s = sum(max(ni.get(p["code"]) or 0, 0) for p in ps) / 1e5
    print(f"| {k[0]} | {k[1]} | {len(ps)} | {s:,.0f} |", file=out)
print("\n<!-- DETAIL -->\n", file=out)
for k in ORDER:
    ps = sorted(groups[k], key=lambda p: -(ni.get(p["code"]) or -1e18))
    print(f"#### {k[0]}｜{k[1]}（{len(ps)} 家）\n", file=out)
    print("| 代號 | 名稱 | 官方產業別 | 今年累計營收年增 | 上半年淨利（億元） | 150 檔獲利排名 | 風險標註（主題候選池.csv） |", file=out)
    print("|---|---|---|---|---|---|---|", file=out)
    for p in ps:
        c = p["code"]
        print(f"| {c} | {p['name']} | {ind.get(c, '缺')} | {fmt_yoy(c)} | {fmt_ni(c)} | {rank.get(c, '—')} | {p['risk_flag'] or '—'} |", file=out)
    print("", file=out)

# boundary: D/T stocks that are electronics by official industry
ELEC = {"半導體業", "電腦及週邊設備業", "光電業", "通信網路業", "電子零組件業", "電子通路業", "資訊服務業", "其他電子業"}
print("<!-- BOUNDARY -->\n", file=out)
print("| 代號 | 名稱 | 原分類 | 原層 | 官方產業別 | 上半年淨利（億元） |", file=out)
print("|---|---|---|---|---|---|", file=out)
for p in pool:
    if p["tier"] in ("D", "T") and (ind.get(p["code"]) in ELEC or p["tier"] == "T"):
        print(f"| {p['code']} | {p['name']} | {p['tier']} | {p['layer']} | {ind.get(p['code'], '缺')} | {fmt_ni(p['code'])} |", file=out)

months = collections.Counter(ym.get(p["code"]) for p in pool if p["tier"] in ("A", "B", "C"))
print("\n<!-- META -->", dict(months), file=out)
out.close()
print("ok")
