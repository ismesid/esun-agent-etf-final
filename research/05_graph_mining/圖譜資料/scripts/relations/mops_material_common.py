"""Shared helpers for the mops_material relation source (MOPS 重大訊息 → 具名交易相對人).

Network: only the new MOPS site (https://mops.twse.com.tw/mops/api/...), JSON POST.
Every response is cached under raw/mops_material/http/; re-runs never re-fetch.
Requests from all processes are spaced >= MIN_INTERVAL seconds apart (file-based gate),
so a list fetcher and a detail fetcher can run side by side without exceeding the rate.
"""
from __future__ import annotations

import hashlib
import json
import logging
import msvcrt
import random
import re
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]          # TZZ/圖譜資料/
RAW = ROOT / "raw" / "mops_material"
OUT = ROOT / "relations" / "mops_material"
API = "https://mops.twse.com.tw/mops/api/"
MIN_INTERVAL = 3.2                                   # task rule: >= 3 s between MOPS requests
YEARS = range(2013, 2025)                            # 民國 102–113

# Predecessor filing codes whose history belongs to a T0 node (holding-company conversions).
# 3718 中光電投控 took over 5371 中強光電, 3711 日月光投控 took over 2311 日月光 (2018), 3715 定穎投控 took over
# 6251 定穎, each by share swap; the predecessor keeps its own filing history under its old code.
PREDECESSORS = {"3718": ["5371"], "3711": ["2311"], "3715": ["6251"]}

LOG = logging.getLogger("mops_material")
SESSION = requests.Session()
SESSION.headers.update({"User-Agent": "Mozilla/5.0", "Content-Type": "application/json",
                        "Origin": "https://mops.twse.com.tw", "Referer": "https://mops.twse.com.tw/mops/"})

# A cacheable answer is HTTP 200 JSON whose code is 200 (data) or 406 (查無相符資料),
# or a code-500 refusal that will never change (PERMANENT).
CACHEABLE = {200, 406}
PERMANENT = re.compile(r"不繼續公開發行|已下市|終止上市|終止上櫃")


class RateGate:
    """Cross-process spacing: lock a file, wait until last+interval, stamp, unlock."""

    def __init__(self, stamp: Path, interval: float) -> None:
        self.stamp, self.lock, self.interval = stamp, stamp.with_suffix(".lock"), interval
        stamp.parent.mkdir(parents=True, exist_ok=True)

    def wait(self) -> None:
        with open(self.lock, "a+b") as f:
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.1)
            try:
                try:
                    last = float(self.stamp.read_text())
                except (FileNotFoundError, ValueError):
                    last = 0.0
                delay = last + self.interval - time.time()
                if delay > 0:
                    time.sleep(delay)
                self.stamp.write_text(repr(time.time()))
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


GATE = RateGate(RAW / "http" / ".last_request", MIN_INTERVAL)


def cache_path(api: str, body: dict) -> Path:
    key = hashlib.sha256(json.dumps([api, body], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return RAW / "http" / api / key[:2] / f"{key}.json"


def cached(api: str, body: dict) -> dict | None:
    p = cache_path(api, body)
    return json.loads(p.read_text(encoding="utf-8"))["payload"] if p.exists() else None


def post(api: str, body: dict, offline: bool = False) -> dict | None:
    """Cached POST to the new MOPS JSON API. Returns payload, or None if offline and not cached."""
    p = cache_path(api, body)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))["payload"]
    if offline:
        return None
    last_err = ""
    for attempt in range(6):
        GATE.wait()
        try:
            r = SESSION.post(API + api, json=body, timeout=60)
            if r.status_code != 200:
                raise requests.HTTPError(f"status={r.status_code}")
            payload = r.json()
            # Deterministic refusals are cached so they are never retried, e.g. details of a company
            # that has left public status (2311 日月光 after the 2018 holding conversion):
            # {"code":500,"message":"該 2311 公開發行公司不繼續公開發行！"}
            permanent = isinstance(payload, dict) and payload.get("code") == 500 and bool(
                PERMANENT.search(str(payload.get("message", ""))))
            if not permanent and (not isinstance(payload, dict) or payload.get("code") not in CACHEABLE):
                raise ValueError(f"code={payload.get('code') if isinstance(payload, dict) else '?'} "
                                 f"msg={payload.get('message') if isinstance(payload, dict) else ''}")
        except (requests.RequestException, ValueError) as e:
            last_err = f"{type(e).__name__}: {e}"
            LOG.warning("mops %s %s attempt %d failed: %s", api, body, attempt + 1, last_err)
            time.sleep(min(120, 5 * 2 ** attempt) * random.uniform(0.8, 1.2))
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        env = {"url": API + api, "body": body, "fetched_at": datetime.now(timezone.utc).isoformat(),
               "payload": payload}
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
        return payload
    with open(RAW / "failures.log", "a", encoding="utf-8") as f:
        f.write(json.dumps({"api": api, "body": body, "err": last_err,
                            "at": datetime.now(timezone.utc).isoformat()}, ensure_ascii=False) + "\n")
    return None


def list_body(code: str, year: int) -> dict:
    return {"companyId": code, "year": str(year - 1911), "month": "all", "firstDay": "", "lastDay": ""}


def roc_to_iso(s: str) -> str:
    """'102/06/20' or '1020620' -> '2013-06-20'."""
    s = s.strip()
    m = re.fullmatch(r"(\d{2,3})/(\d{1,2})/(\d{1,2})", s) or re.fullmatch(r"(\d{2,3})(\d{2})(\d{2})", s)
    if not m:
        return ""
    y, mo, d = (int(x) for x in m.groups())
    return f"{y + 1911:04d}-{mo:02d}-{d:02d}"


def load_nodes() -> pd.DataFrame:
    return pd.read_csv(ROOT / "nodes.csv", dtype=str, keep_default_na=False)


def target_companies(tier: str) -> list[tuple[str, str]]:
    """(filing code, node_id) pairs to query. T0 = 150; T1 = Taiwan listed/public nodes with a code."""
    n = load_nodes()
    if tier == "T0":
        ids = n.loc[n.graph_tier == "T0", "node_id"].tolist()
    else:
        src = pd.read_csv(ROOT / "ref" / "node_sources.csv", dtype=str, keep_default_na=False)
        t1 = set(n.loc[n.graph_tier == "T1", "node_id"])
        ids = src.loc[src.category.isin(["tw_listed", "tw_public", "tw_emerging"])
                      & src.node_id.str.fullmatch(r"\d{4,6}") & src.node_id.isin(t1), "node_id"].tolist()
    pairs = []
    for nid in ids:
        pairs.append((nid, nid))
        pairs += [(old, nid) for old in PREDECESSORS.get(nid, [])]
    return pairs


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
