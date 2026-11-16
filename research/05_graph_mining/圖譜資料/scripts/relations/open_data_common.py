"""Shared helpers for the open_data relation source (io_link, tech_peer, snapshots).

Paths, a polite cached HTTP fetcher that records every download in raw/open_data/manifest.csv,
and the node/name lookups used by all open_data_* scripts. Read-only on everything outside
relations/open_data/, raw/open_data/ and scripts/relations/open_data_*.py.
"""
import csv
import hashlib
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

import requests

try:  # scripts run with python -I (PYTHONIOENCODING ignored); keep Chinese log lines readable
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

ROOT = Path(__file__).resolve().parents[2]          # .../圖譜資料
RAW = ROOT / "raw" / "open_data"
OUT = ROOT / "relations" / "open_data"
NODES = ROOT / "nodes.csv"
NAME_DICT = ROOT / "ref" / "name_dict.csv"
REF_SRC = ROOT / "raw" / "ref_src"
MANIFEST = RAW / "manifest.csv"

UA = "Mozilla/5.0 (research; TZZ data-mining course project)"
MIN_GAP = {"default": 1.0}
_last = {}

EDGE_FIELDS = ["rel_id", "src", "dst", "src_raw", "dst_raw", "relation", "directed", "weight",
               "weight_type", "confidence", "period", "valid_from", "valid_to", "source_type",
               "source_ref", "source_page", "snippet", "extracted_by", "verified", "notes"]
MANIFEST_FIELDS = ["url", "local", "status", "bytes", "sha256", "last_modified", "fetched_at"]


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def _manifest_rows():
    if not MANIFEST.exists():
        return {}
    with MANIFEST.open(encoding="utf-8", newline="") as f:
        return {r["local"]: r for r in csv.DictReader(f)}


def _manifest_write(rows):
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        for k in sorted(rows):
            w.writerow(rows[k])


class _Resp:
    def __init__(self, status_code, content, headers):
        self.status_code, self.content, self.headers = status_code, content, headers


def _curl(url, timeout, method, data, headers):
    """Taiwan government sites (ws.dgbas.gov.tw, *.gov.tw) send a chain that Python's ssl rejects
    (missing GRCA intermediate); curl on Windows uses schannel with verification still ON."""
    hdr_file = tempfile.NamedTemporaryFile(delete=False, suffix=".hdr")
    hdr_file.close()
    cmd = ["curl", "-s", "-L", "-m", str(timeout), "-D", hdr_file.name, "-X", method]
    for k, v in headers.items():
        cmd += ["-H", f"{k}: {v}"]
    if data is not None:
        cmd += ["--data-binary", "@-"]
    cmd.append(urllib.parse.quote(url, safe=":/?&=%#+@,;~"))  # curl rejects raw non-ASCII/spaces
    p = subprocess.run(cmd, input=(data.encode() if isinstance(data, str) else data),
                       capture_output=True, timeout=timeout + 30)
    raw_hdr = Path(hdr_file.name).read_text(encoding="latin-1", errors="replace")
    os.unlink(hdr_file.name)
    if p.returncode != 0:
        raise requests.RequestException(f"curl exit {p.returncode}")
    # keep only the last response block (after redirects)
    blocks = [b for b in raw_hdr.split("\r\n\r\n") if b.strip()]
    last = blocks[-1].splitlines() if blocks else ["HTTP/1.1 0"]
    status = int(last[0].split()[1]) if len(last[0].split()) > 1 else 0
    hd = {}
    for line in last[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            hd[k.strip().title()] = v.strip()
    return _Resp(status, p.stdout, hd)


def fetch(url, local, gap=1.0, refresh=False, timeout=180, method="GET", data=None, headers=None,
          use_curl=None):
    """Download url to RAW/local once (cache). Returns the local Path, or None on HTTP error."""
    path = RAW / local
    if path.exists() and path.stat().st_size > 0 and not refresh:
        return path
    host = urllib.parse.urlparse(url).netloc
    if use_curl is None:
        use_curl = host.endswith(".gov.tw")
    wait = gap - (time.time() - _last.get(host, 0))
    if wait > 0:
        time.sleep(wait)
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    for attempt in range(4):
        try:
            if use_curl:
                r = _curl(url, timeout, method, data, h)
            else:
                r = requests.request(method, url, headers=h, data=data, timeout=timeout)
            break
        except (requests.RequestException, subprocess.TimeoutExpired) as e:  # back off, retry
            log(f"retry {attempt + 1} {url}: {e}")
            time.sleep(5 * (attempt + 1))
    else:
        return None
    _last[host] = time.time()
    rows = _manifest_rows()
    rec = {"url": url, "local": local, "status": r.status_code, "bytes": len(r.content),
           "sha256": hashlib.sha256(r.content).hexdigest(),
           "last_modified": r.headers.get("Last-Modified", ""),
           "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    if r.status_code != 200:
        log(f"HTTP {r.status_code} {url}")
        rows[local] = rec
        _manifest_write(rows)
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    rows[local] = rec
    _manifest_write(rows)
    return path


def manifest_lookup(local):
    return _manifest_rows().get(local, {})


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path, rows, fields):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def load_nodes():
    return read_csv(NODES)


def target_companies():
    """T0 (150) + T1 Taiwan listed companies (4-digit codes on TWSE/TPEx)."""
    out = []
    for r in load_nodes():
        if r["graph_tier"] == "T0":
            out.append(r)
        elif (r["graph_tier"] == "T1" and r["country"] == "TW" and r["listed"] == "Y"
              and r["market"] in ("TWSE", "TPEx") and r["node_id"].isdigit()):
            out.append(r)
    return out
