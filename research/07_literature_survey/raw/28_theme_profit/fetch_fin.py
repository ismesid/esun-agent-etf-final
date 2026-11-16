"""Fetch TWSE / TPEx open-data summaries (monthly revenue, income statement) into a data dir."""
import json, ssl, sys, urllib.request, pathlib

sys.stdout.reconfigure(encoding="utf-8")
out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)

ctx = ssl.create_default_context()
ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT   # TWSE cert lacks SKI; keep verification on

URLS = {
    "rev_L": "https://openapi.twse.com.tw/v1/opendata/t187ap05_L",
    "rev_O": "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap05_O",
    "is_L_ci": "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_ci",
    "is_O_ci": "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap06_O_ci",
    "is_L_fh": "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_fh",
    "is_L_bd": "https://openapi.twse.com.tw/v1/opendata/t187ap06_L_bd",
}
for k, u in URLS.items():
    try:
        req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, context=ctx, timeout=60) as r:
            data = r.read()
        (out / f"{k}.json").write_bytes(data)
        j = json.loads(data)
        print(k, "rows", len(j), "keys", list(j[0].keys())[:30] if j else None)
    except Exception as e:
        print(k, "FAIL", repr(e)[:200])
