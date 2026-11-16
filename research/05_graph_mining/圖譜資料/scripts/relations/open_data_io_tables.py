"""Parse the DGBAS domestic-product transaction tables (國產品交易表) into a common long format and
build the official 110/105/100 sector concordance.

Inputs (from open_data_io_fetch.py, raw/open_data/io_table/):
  basic/b095_52_dom.xls          民國95年 52 部門 (the 166-sector 95 table is not on any reachable page)
  basic/b100_166_dom.xml         民國100年 166 部門   (checked equal to basic/b100_166_dom_dgbas.xls)
  basic/b105_164_dom.xml         民國105年 164 部門   (checked equal to basic/b105_164_dom_dgbas.xlsx)
  basic/b110_163_dom.xml         民國110年 163 部門
  docs/sectors110.pdf            表一 110/105/100 年產業部門分類對照表 (product-level, pp.87-107)

Outputs (raw/open_data/io_table/derived/):
  io_<vintage>_Z.csv        supplier, buyer, value (NT$ million; domestic products only, rows = supplying
                            sector, columns = purchasing sector)
  io_<vintage>_sectors.csv  sector (NNN_name), output (國內生產總額, NT$ million)
  concordance_110_105_100.csv  s110, s105, s100, n_products  (share of 110-sector products mapped)
Usage:  python -I scripts/relations/open_data_io_tables.py
"""
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import RAW, log  # noqa: E402

IO = RAW / "io_table"
DER = IO / "derived"
SEC = re.compile(r"^(\d{3})_(.+)$")
VINTAGES = {"IO2011": "b100_166_dom.xml", "IO2016": "b105_164_dom.xml", "IO2021": "b110_163_dom.xml"}


def clean(s):
    return re.sub(r"\s+", "", s or "")


def parse_xml(fname):
    root = ET.parse(IO / "basic" / fname).getroot()
    z, out = {}, {}
    for o in root.findall("OBS"):
        buyer = clean(o.find("OUTPUT_IO").text)
        supplier = clean(o.find("INPUT_IO").text)
        v = float(o.find("ItemValue").text or 0)
        if SEC.match(supplier) and SEC.match(buyer):
            z[(supplier, buyer)] = v
        elif SEC.match(supplier) and ("國內生產總額" in buyer):
            out[supplier] = v
    return z, out


def parse_xls_95():
    df = pd.read_excel(IO / "basic" / "b095_52_dom.xls", header=None)
    codes = [str(c).strip() for c in df.iloc[0]]
    names = [str(c).strip() for c in df.iloc[1]]
    cols = {}
    for j, (c, n) in enumerate(zip(codes, names)):
        if re.fullmatch(r"\d{2}", c) and int(c) <= 52:   # 53-57 are final-demand columns
            cols[j] = f"{c}_{n}"
        elif "國內生產總額" in n:
            cols[j] = "OUTPUT"
    z, out = {}, {}
    for i in range(2, len(df)):
        c = str(df.iat[i, 0]).strip()
        if not re.fullmatch(r"\d{2}", c):
            continue
        sup = f"{c}_{str(df.iat[i, 1]).strip()}"
        for j, buyer in cols.items():
            v = float(df.iat[i, j] or 0)
            if buyer == "OUTPUT":
                out[sup] = v
            else:
                z[(sup, buyer)] = v
    return z, out


def check_against_dgbas(z, fname, header_row):
    """The dated DGBAS spreadsheet must equal the XML version cell by cell (by sector code)."""
    df = pd.read_excel(IO / "basic" / fname, header=None)
    codes = [str(c).strip() for c in df.iloc[header_row]]
    bycode = {(s.split("_")[0], b.split("_")[0]): v for (s, b), v in z.items()}
    diff = n = 0
    for i in range(header_row + 2, len(df)):
        rc = str(df.iat[i, 0]).strip()
        if not re.fullmatch(r"\d{3}", rc):
            continue
        for j, cc in enumerate(codes):
            if re.fullmatch(r"\d{3}", cc):
                n += 1
                if abs(float(df.iat[i, j] or 0) - bycode.get((rc, cc), 0.0)) > 0.5:
                    diff += 1
    log(f"check {fname}: {n} cells compared, {diff} differ")
    return diff == 0 and n > 1000


def concordance():
    import fitz  # PyMuPDF
    doc = fitz.open(IO / "docs" / "sectors110.pdf")
    pairs = Counter()
    for pno in range(94, 115):
        words = doc[pno].get_text("words")
        cells = [(round(w[1]), w[0], w[4]) for w in words if re.fullmatch(r"\d{5}", w[4])]
        rows = defaultdict(dict)
        for y, x, code in cells:
            col = 0 if x < 150 else (1 if x < 320 else 2)
            # merge rows whose y differ by <= 3 pt
            key = next((k for k in rows if abs(k - y) <= 3), y)
            rows[key][col] = code
        last = [None, None, None]
        for y in sorted(rows):
            r = rows[y]
            for c in range(3):
                if c in r:
                    last[c] = r[c]
            if all(last):
                pairs[(last[0][:3], last[1][:3], last[2][:3])] += 1
    return pairs


def main():
    DER.mkdir(parents=True, exist_ok=True)
    tables = {"IO2006": parse_xls_95()}
    for v, f in VINTAGES.items():
        tables[v] = parse_xml(f)
    ok100 = check_against_dgbas(tables["IO2011"][0], "b100_166_dom_dgbas.xls", 0)
    ok105 = check_against_dgbas(tables["IO2016"][0], "b105_164_dom_dgbas.xlsx", 2)
    if not (ok100 and ok105):
        raise SystemExit("XML and dated DGBAS spreadsheet differ; valid_from evidence would not apply")
    for v, (z, out) in tables.items():
        pd.DataFrame([(s, b, val) for (s, b), val in z.items()],
                     columns=["supplier", "buyer", "value"]).to_csv(DER / f"io_{v}_Z.csv", index=False)
        pd.DataFrame(sorted(out.items()), columns=["sector", "output"]).to_csv(
            DER / f"io_{v}_sectors.csv", index=False)
        log(f"{v}: {len(out)} sectors, {len(z)} cells, total output {sum(out.values()):,.0f}")
    names = {v: {s.split("_")[0]: s for s in tables[v][1]} for v in VINTAGES}
    rows = []
    for (a, b, c), n in sorted(concordance().items()):
        rows.append({"s110": names["IO2021"].get(a, a), "s105": names["IO2016"].get(b, b),
                     "s100": names["IO2011"].get(c, c), "n_products": n})
    cdf = pd.DataFrame(rows)
    cdf.to_csv(DER / "concordance_110_105_100.csv", index=False)
    log(f"concordance: {len(cdf)} sector triples, {cdf['s110'].nunique()} distinct 110 sectors")


if __name__ == "__main__":
    main()
