"""Shared helpers for the group / ownership layer (relations/group/).

MopsClient posts JSON to the new MOPS API (https://mops.twse.com.tw/mops/api/<name>) and keeps every
response under raw/group/mops/ keyed by sha256(api, body). A cached key is never re-requested, so re-runs
are offline. joyce's HttpClient only does GET, and the new MOPS API is POST-only, hence this small client.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]          # 圖譜資料/
RAW = ROOT / "raw" / "group"
OUT = ROOT / "relations" / "group"
MOPS_API = "https://mops.twse.com.tw/mops/api/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0 Safari/537.36")


# "no data" answers that will not change on retry; anything else that is not code 200 is not cached
PERMANENT_MESSAGES = ("查無", "無資料", "不存在", "僅提供", "格式有誤", "尚未", "非本公司", "免申報")


class TransientError(RuntimeError):
    pass


class MopsClient:
    def __init__(self, interval: float = 3.5, offline: bool = False):
        self.dir = RAW / "mops"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.interval, self.offline, self.last = interval, offline, 0.0
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": UA, "Content-Type": "application/json",
                                     "Origin": "https://mops.twse.com.tw",
                                     "Referer": "https://mops.twse.com.tw/mops/"})
        self.hits = self.misses = 0

    def path(self, api: str, body: dict) -> Path:
        key = hashlib.sha256(json.dumps([api, body], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        return self.dir / f"{api}_{key[:24]}.json"

    def cached(self, api: str, body: dict) -> dict | None:
        p = self.path(api, body)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))["payload"]
        return None

    def post(self, api: str, body: dict) -> dict:
        p = self.path(api, body)
        if p.exists():
            self.hits += 1
            return json.loads(p.read_text(encoding="utf-8"))["payload"]
        if self.offline:
            raise LookupError(f"cache miss in offline mode: {api} {body}")
        self.misses += 1
        for attempt in range(4):
            time.sleep(max(0.0, self.interval - (time.monotonic() - self.last)))
            self.last = time.monotonic()
            try:
                r = self.session.post(MOPS_API + api, data=json.dumps(body), timeout=30)
                r.raise_for_status()
                payload = r.json()
                break
            except (requests.RequestException, ValueError):
                if attempt == 3:
                    raise
                time.sleep(10 * (attempt + 1))
        if not isinstance(payload, dict) or (payload.get("code") != 200 and not any(
                k in str(payload.get("message", "")) for k in PERMANENT_MESSAGES)):
            # unknown error body: do not cache, so a re-run retries it
            raise TransientError(f"{api} {body}: {str(payload)[:200]}")
        env = dict(api=api, body=body, fetched_at=time.strftime("%Y-%m-%dT%H:%M:%S"), payload=payload)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(env, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
        return payload


def read_csv(path, **kw):
    import pandas as pd
    return pd.read_csv(path, dtype=str, keep_default_na=False, **kw)
