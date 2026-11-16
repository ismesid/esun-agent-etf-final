"""relations/overseas: public supplier lists (Apple, and others that publish one).

Run from TZZ/圖譜資料 with  python -I -X utf8 scripts/relations/overseas_lists.py <cmd>

  robots <url> ...   check robots.txt of each URL's host for '*', 'ClaudeBot', 'Claude-User'
                     (cached in raw/overseas/robots/, decisions logged to raw/overseas/robots/log.csv)
  fetch              download every edition in relations/overseas/list_editions.csv (official URL if it still
                     resolves, else the Wayback 'id_' raw copy) -> raw/overseas/lists/<owner>/<edition>.<ext>
  text               PDF/HTML -> plain text per page          -> raw/overseas/lists/<owner>/<edition>.txt
  names              cut the supplier-name column out of each edition -> raw/overseas/lists/supplier_names.csv
                     (one row per edition x printed supplier name, with the address/country text seen next to it)

Non-SEC hosts get a generic User-Agent without any personal contact data.  >= 2 s between requests per host.
"""
import argparse
import csv
import hashlib
import json
import re
import sys
import time
import urllib.robotparser
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[2]  # TZZ/圖譜資料
RAW = ROOT / "raw" / "overseas"
LISTS = RAW / "lists"
ROBOTS = RAW / "robots"
EDITIONS = ROOT / "relations" / "overseas" / "list_editions.csv"
NAMES_CSV = LISTS / "supplier_names.csv"
UA = "Mozilla/5.0 (compatible; TZZ-academic-research/1.0; supply-chain study)"
AGENTS = ("*", "ClaudeBot", "Claude-User")
MIN_INTERVAL = 2.0

_last = defaultdict(float)


def polite_get(url, timeout=120):
    host = urlparse(url).netloc
    wait = MIN_INTERVAL - (time.monotonic() - _last[host])
    if wait > 0:
        time.sleep(wait)
    _last[host] = time.monotonic()
    r = requests.get(url, headers={"User-Agent": UA}, timeout=timeout, allow_redirects=True)
    with open(RAW / "lists_fetch_log.csv", "a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([datetime.now().isoformat(timespec="seconds"), r.status_code, len(r.content), url, r.url])
    return r


def robots_ok(url):
    """True only if robots.txt allows the URL for '*', ClaudeBot and Claude-User.  A robots.txt that cannot be
    read (403/5xx) counts as not allowed; 404 counts as allowed (no robots file)."""
    p = urlparse(url)
    host = p.netloc
    if host == "web.archive.org":
        host_file = ROBOTS / "web.archive.org.txt"
    else:
        host_file = ROBOTS / f"{host}.txt"
    status_file = host_file.with_suffix(".status")
    ROBOTS.mkdir(parents=True, exist_ok=True)
    manual = ROBOTS / f"{host}.manual"   # robots.txt read by hand (host returns 403 to scripts); first word allow/deny
    if manual.exists():
        ok = manual.read_text(encoding="utf-8").strip().lower().startswith("allow")
        return ok, "manual", {a: ok for a in AGENTS}
    if not status_file.exists():
        try:
            r = polite_get(f"{p.scheme}://{host}/robots.txt", timeout=30)
            status, body = r.status_code, r.text
        except requests.RequestException as e:
            status, body = -1, str(e)
        host_file.write_text(body, encoding="utf-8")
        status_file.write_text(str(status))
    status = int(status_file.read_text())
    if status == 404 or (400 <= status < 500 and status not in (401, 403)):
        verdict = {a: True for a in AGENTS}
    elif status != 200:
        verdict = {a: False for a in AGENTS}
    else:
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(host_file.read_text(encoding="utf-8").splitlines())
        verdict = {a: rp.can_fetch(a, url) for a in AGENTS}
    ok = all(verdict.values())
    log = ROBOTS / "log.csv"
    new = not log.exists()
    with open(log, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["time", "url", "robots_status", "star", "ClaudeBot", "Claude-User", "ok"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), url, status] + [verdict[a] for a in AGENTS] + [ok])
    return ok, status, verdict


def cmd_robots(args):
    for u in args.urls:
        print(u, robots_ok(u))


def load_editions():
    return list(csv.DictReader(open(EDITIONS, encoding="utf-8", newline="")))


def edition_path(e):
    ext = e.get("ext") or "pdf"
    return LISTS / e["owner"] / f"{e['edition']}.{ext}"


def cmd_fetch(args):
    for e in load_editions():
        if args.owner and e["owner"] not in args.owner:
            continue
        path = edition_path(e)
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        got = None
        for kind, url in (("official", e["official_url"]), ("wayback", e["wayback_url"])):
            if not url or (kind == "official" and e.get("prefer") == "wayback"):
                continue
            target = url if kind == "official" else url
            ok, status, verdict = robots_ok(target if kind == "official" else url)
            # Wayback copy is only used when the original host's robots also allow it
            if kind == "wayback":
                orig = e["official_url"] or re.sub(r"^https://web\.archive\.org/web/\d+(id_)?/", "", url)
                ok2, _, _ = robots_ok(orig)
                ok = ok and ok2
            if not ok:
                print(f"robots disallow {kind} {url} {verdict}")
                continue
            try:
                r = polite_get(target)
            except requests.RequestException as ex:
                print("network error", url, ex)
                continue
            ctype = r.headers.get("content-type", "")
            if r.status_code == 200 and (len(r.content) > 2000):
                got = (kind, url, r.content, ctype)
                break
            print(f"{kind} {r.status_code} {ctype} {len(r.content)} {url}")
        if got is None:
            print("FAILED", e["owner"], e["edition"])
            continue
        path.write_bytes(got[2])
        meta = {"owner": e["owner"], "edition": e["edition"], "source": got[0], "url": got[1],
                "content_type": got[3], "sha256": hashlib.sha256(got[2]).hexdigest(), "bytes": len(got[2]),
                "fetched": datetime.now().isoformat(timespec="seconds")}
        path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        print("saved", path.relative_to(ROOT), got[0], len(got[2]))


def cmd_text(args):
    import fitz
    for e in load_editions():
        path = edition_path(e)
        if not path.exists():
            continue
        out = path.with_suffix(".txt")
        if out.exists() and not args.force:
            continue
        if path.suffix == ".pdf":
            doc = fitz.open(path)
            pages = [f"=== page {i + 1}\n" + doc[i].get_text("text", sort=True) for i in range(doc.page_count)]
            out.write_text("\n".join(pages), encoding="utf-8")
        else:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(path.read_bytes(), "lxml")
            for t in soup.find_all(["script", "style"]):
                t.decompose()
            out.write_text(soup.get_text("\n"), encoding="utf-8")
        print("text", out.relative_to(ROOT), out.stat().st_size)


COMPANY_WORD = re.compile(
    r"\b(Co\b|Co\.|Corp|Corporation|Inc\b|Inc\.|Ltd|Limited|Company|Technolog|Electronic|Industr|Group|Holding|"
    r"Precision|Semiconductor|Optoelectronic|Optical|Photonic|Materials?|Computer|Communications?|Systems?|"
    r"International|Manufactur|Plastics?|Chemical|Energy|Power|Display|Circuit|Electric|Enterprise|Machinery|"
    r"Networks?|Telecom|Devices?|Digital|Micro|Tech\b|GmbH|S\.A\.|AG\b|plc|LLC|Pte|Sdn|Bhd|Kabushiki|K\.K\.)", re.I)
ADDRESS_ONLY = re.compile(r"^\W*(No\.|\d)|\b(Road|Rd\.|Street|St\.|Avenue|Ave\.|District|Zone|Province|Village|Town|"
                          r"Township|County|Building|Floor|Highway|Boulevard|Blvd)\b", re.I)


def cmd_lines(args):
    """per owner: unique candidate lines across its editions (lines that look like they carry a company name),
    truncated to 160 chars -> raw/overseas/lists/<owner>/unique_lines.tsv (line_id, editions, first_page, text)"""
    for owner in args.owner:
        eds = [e for e in load_editions() if e["owner"] == owner and e.get("use") == "Y"]
        seen = {}
        for e in eds:
            p = edition_path(e).with_suffix(".txt")
            if not p.exists():
                continue
            page = 0
            for line in p.read_text(encoding="utf-8").splitlines():
                m = re.match(r"=== page (\d+)", line)
                if m:
                    page = int(m.group(1))
                    continue
                t = re.sub(r"\s+", " ", line).strip(" ●•|\t")
                if len(t) < 3:
                    continue
                if not args.all_lines:
                    if not COMPANY_WORD.search(t[:160]):
                        continue
                    if ADDRESS_ONLY.search(t[:40]) and not COMPANY_WORD.search(t[:40]):
                        continue
                t = t[:args.width] if args.width else (t[:90] if args.all_lines else t[:160])
                k = t.lower()
                if k not in seen:
                    seen[k] = {"text": t, "editions": [], "page": page, "first": e["edition"]}
                if e["edition"] not in seen[k]["editions"]:
                    seen[k]["editions"].append(e["edition"])
        out = LISTS / owner / "unique_lines.tsv"
        with open(out, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, delimiter="\t", lineterminator="\n")
            w.writerow(["line_id", "editions", "first_edition", "first_page", "text"])
            for i, v in enumerate(seen.values(), 1):
                w.writerow([f"L{i:05d}", ";".join(v["editions"]), v["first"], v["page"], v["text"]])
        print(owner, len(eds), "editions ->", len(seen), "unique candidate lines", out.stat().st_size, "bytes")


def cmd_expand(args):
    """agent output llm_lines.csv (line_id, printed_name, tw_code, tw_name_zh, relation, mapping_basis, confidence)
    -> one llm_<edition>.csv per edition, same format as the Apple files"""
    for owner in args.owner:
        lines = {r["line_id"]: r for r in csv.DictReader(open(LISTS / owner / "unique_lines.tsv", encoding="utf-8"),
                                                          delimiter="\t")}
        res = list(csv.DictReader(open(LISTS / owner / "llm_lines.csv", encoding="utf-8", newline="")))
        per = defaultdict(dict)
        for r in res:
            ln = lines.get(r["line_id"])
            if not ln:
                print("unknown line_id", r["line_id"])
                continue
            for ed in ln["editions"].split(";"):
                key = (r["printed_name"].strip().lower(), r.get("tw_code", ""))
                if key not in per[ed]:
                    per[ed][key] = {"edition": ed, "printed_name": r["printed_name"].strip(),
                                    "page": ln["first_page"] if ed == ln["first_edition"] else "",
                                    "location_text": ln["text"][:120], "tw_code": r.get("tw_code", "").strip(),
                                    "tw_name_zh": r.get("tw_name_zh", ""), "relation": r.get("relation", ""),
                                    "mapping_basis": r.get("mapping_basis", ""), "confidence": r.get("confidence", "")}
        fields = ["edition", "printed_name", "page", "location_text", "tw_code", "tw_name_zh", "relation",
                  "mapping_basis", "confidence"]
        for ed, d in per.items():
            with open(LISTS / owner / f"llm_{ed}.csv", "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
                w.writeheader()
                w.writerows(d.values())
            print(owner, ed, len(d))
        for e in load_editions():   # editions with no Taiwanese supplier still get an (empty) file
            if e["owner"] == owner and e.get("use") == "Y" and e["edition"] not in per and edition_path(e).exists():
                with open(LISTS / owner / f"llm_{e['edition']}.csv", "w", encoding="utf-8", newline="") as f:
                    csv.DictWriter(f, fieldnames=fields, lineterminator="\n").writeheader()
                print(owner, e["edition"], 0)


def cmd_tier(args):
    """Lenovo tables have a 'Supplier' column and a 'Company / Manufactory name' column.  A company that appears
    only under another supplier's label is that supplier's subcontractor (sub-tier), not a direct Lenovo supplier.
    -> raw/overseas/lists/lenovo/tier.csv (edition, page, supplier_label, company_text)"""
    import fitz
    out = []
    for e in load_editions():
        if e["owner"] != "lenovo" or e.get("use") != "Y" or not edition_path(e).exists():
            continue
        doc = fitz.open(edition_path(e))
        for pno in range(doc.page_count):
            ws = doc[pno].get_text("words")
            hdr = {}
            for w in sorted(ws, key=lambda w: w[1]):   # first (top-most) occurrence = table header
                if w[4] in ("Supplier", "Company", "Address") and w[4] not in hdr and w[1] < 200:
                    hdr[w[4]] = w
            if not {"Supplier", "Company", "Address"} <= set(hdr):
                continue
            cx, ax = hdr["Company"][0] - 3, hdr["Address"][0] - 3
            top = hdr["Address"][3]

            def lines(sel):
                rows = defaultdict(list)
                for w in ws:
                    if w[1] > top and sel(w[0]):
                        rows[round((w[1] + w[3]) / 2 / 3)].append(w)
                return [(k * 3, " ".join(x[4] for x in sorted(v, key=lambda x: x[0]))) for k, v in sorted(rows.items())]
            sup = lines(lambda x: x < cx)
            com = lines(lambda x: cx <= x < ax)
            for y, text in com:
                near = min(sup, key=lambda s: abs(s[0] - y)) if sup else None
                label = near[1] if near and abs(near[0] - y) <= 30 else ""
                out.append({"edition": e["edition"], "page": pno + 1, "supplier_label": label, "company_text": text})
    p = LISTS / "lenovo" / "tier.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["edition", "page", "supplier_label", "company_text"], lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    print("lenovo tier rows", len(out), "->", p)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("robots")
    r.add_argument("urls", nargs="+")
    r.set_defaults(fn=cmd_robots)
    f = sub.add_parser("fetch")
    f.add_argument("--owner", nargs="*")
    f.set_defaults(fn=cmd_fetch)
    t = sub.add_parser("text")
    t.add_argument("--force", action="store_true")
    t.set_defaults(fn=cmd_text)
    ln = sub.add_parser("lines")
    ln.add_argument("owner", nargs="+")
    ln.add_argument("--all-lines", action="store_true")
    ln.add_argument("--width", type=int, default=0)
    ln.set_defaults(fn=cmd_lines)
    ex = sub.add_parser("expand")
    ex.add_argument("owner", nargs="+")
    ex.set_defaults(fn=cmd_expand)
    sub.add_parser("tier").set_defaults(fn=cmd_tier)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
