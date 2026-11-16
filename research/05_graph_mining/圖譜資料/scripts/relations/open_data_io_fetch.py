"""Download DGBAS (主計總處) input-output tables and their documentation into raw/open_data/io_table/.

Sources (robots.txt checked 2026-10-16: www.stat.gov.tw allows all except *Create=1* / *state=...*
URLs; ws.dgbas.gov.tw has no robots.txt; data.gov.tw metadata API used only to find file URLs):
- basic tables (基本表, every 5 years): data.gov.tw resources hosted on ws.dgbas.gov.tw
- annual tables (年表): listing page https://www.stat.gov.tw/News_Content.aspx?n=2781&s=232821
- compilation reports / sector classification PDFs (for release dates and sector contents)

Everything is cached (re-running does not re-download). Every download is logged with its HTTP
Last-Modified header in raw/open_data/manifest.csv; open_data_io_dates.py uses those headers.

Usage:  python -I scripts/relations/open_data_io_fetch.py
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from open_data_common import RAW, fetch, log  # noqa: E402

WS = "https://ws.dgbas.gov.tw"
REL = WS + "/001/Upload/461/relfile/11525"

BASIC = {
    # local name: url   (dom = 國產品交易表, prod = 生產者價格交易表(進口品按CIF))
    "basic/b095_52_dom.xls": WS + "/public/attachment/012716215571.xls",
    "basic/b095_52_prod.xls": WS + "/public/attachment/0127162102.xls",
    "basic/b100_166_dom.xml": REL + "/231136/f10016607.xml",
    "basic/b100_166_prod.xml": REL + "/231136/f10016601.xml",
    "basic/b100_52_dom.xls": WS + "/public/data/dgbas03/bs6/book100/f1005207.xls",
    "basic/b105_164_dom.xml": REL + "/231128/f105c09.xml",
    "basic/b105_164_prod.xml": REL + "/231128/f105c04.xml",
    "basic/b105_63_dom.xml": REL + "/231128/f105c21.xml",
    "basic/b110_163_dom.xml": REL + "/234912/f110c09.xml",
    "basic/b110_163_prod.xml": REL + "/234912/f110c04.xml",
    "basic/b110_63_dom.xml": REL + "/234912/f110c21.xml",
    # the same tables as first posted on the DGBAS file server; their HTTP Last-Modified is the
    # evidence for valid_from (open_data_io_build.py checks they equal the XML versions)
    "basic/b100_166_dom_dgbas.xls": WS + "/public/data/dgbas03/bs6/iotable/100/f10016607.xls",
    "basic/b105_164_dom_dgbas.xlsx": WS + "/public/data/dgbas03/bs6/iotable/105/f105c09.xlsx",
}

DOCS = {
    "docs/report095_full.pdf": WS + "/public/attachment/031114504471.pdf",
    "docs/report100_full.pdf": WS + "/public/data/dgbas03/bs6/book100/100年編製報告.pdf",
    "docs/report100_ps2_sectors.pdf": WS + "/public/data/dgbas03/bs6/book100/附錄二.pdf",
    "docs/report105_ch1.pdf": WS + "/public/data/dgbas03/bs6/book105/ch1編製概要.pdf",
    "docs/report105_app3_products.pdf": WS + "/public/data/dgbas03/bs6/book105/附錄三 63及164部門產品分類對照表.pdf",
    "docs/report110_ch1.pdf": WS + "/001/Upload/463/relfile/11078/234646/第一篇 編製概要.pdf",
    "docs/report110_app3_products.pdf": WS + "/001/Upload/463/relfile/11078/234646/附錄三 63及163部門產品分類對照表.pdf",
    "docs/report110_app5_105vs110.pdf": WS + "/001/Upload/463/relfile/11078/234646/附錄五 105及110年產業部門分類對照表.pdf",
    "docs/result110_summary.pdf": WS + "/001/Upload/463/relfile/11078/234212/110年產業關聯表編製結果_final(上網版).pdf",
    "docs/sectors110.pdf": WS + "/001/Upload/463/relfile/11078/234446/110產業關聯表部門分類.pdf",
    "docs/sectors105.pdf": WS + "/001/Upload/463/relfile/11078/88224/bb4fdebf-111e-4eaa-8fcd-61767976f174.pdf",
    "docs/sectors100.pdf": WS + "/001/Upload/463/relfile/11078/88221/cecdb599-6773-494d-aa79-461f53a3e85d.pdf",
    "docs/background_annual.pdf": WS + "/001/Upload/463/relfile/11076/88195/供給使用表(年表)_114.3.24.pdf",
    "docs/background_basic.pdf": WS + "/001/Upload/463/relfile/11076/88196/統計資料背景說明(基本表)_114.3.24.pdf",
}

ANNUAL_PAGE = "https://www.stat.gov.tw/News_Content.aspx?n=2781&s=232821"


def annual_links():
    page = fetch(ANNUAL_PAGE, "io_table/meta/stat_tables_232821.html")
    html = page.read_text(encoding="utf-8")
    out = {}
    # 95-104: "<yy>年購買者交易表" attachments (xls/xlsx); 106+: f<yyy>ia / f<yyy>ib (supply / use)
    for m in re.finditer(r'href="([^"]+?\.(?:xlsx?|ods))"[^>]*>([^<]*)<', html):
        url, text = m.group(1), m.group(2).strip()
        if url.endswith(".ods"):
            continue
        fm = re.search(r"/f(\d{3})(ia|ib)\.xlsx$", url)
        if fm:
            kind = "supply" if fm.group(2) == "ia" else "use_purchaser"
            out[f"annual/a{fm.group(1)}_{kind}.xlsx"] = url
            continue
        tm = re.match(r"(\d{2,3})年購買者交易表", text)
        if tm:
            ext = url.rsplit(".", 1)[1]
            out[f"annual/a{int(tm.group(1)):03d}_trans_purchaser.{ext}"] = url
    return out


def main():
    todo = {}
    todo.update({f"io_table/{k}": v for k, v in BASIC.items()})
    todo.update({f"io_table/{k}": v for k, v in DOCS.items()})
    todo.update({f"io_table/{k}": v for k, v in annual_links().items()})
    ok = bad = 0
    for local, url in sorted(todo.items()):
        p = fetch(url, local, gap=1.0)
        if p is None:
            bad += 1
            log(f"FAILED {local} <- {url}")
        else:
            ok += 1
    log(f"done: {ok} ok, {bad} failed, cache in {RAW / 'io_table'}")


if __name__ == "__main__":
    main()
