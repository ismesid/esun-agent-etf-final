"""
事件層網域白名單測試 (離線): 設定檔與 src/events 程式碼中的 URL 不得含禁用網域 (條款禁止 AI 用途或不採用的來源)。
"""
import glob, json, os, re, sys
from urllib.parse import urlsplit
RV = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, RV)

BANNED = ("moneydj.com", "udn.com", "ctee.com.tw", "technews.tw", "reuters.com",
          "mopsov.twse.com.tw", "doc.twse.com.tw", "finance.yahoo.com", "tw.stock.yahoo.com")
URL_RE = re.compile(r"""https?://[^\s"'<>)\]\\]+""")


def _is_banned(host):
    host = (host or "").lower().rstrip(".")
    return any(host == b or host.endswith("." + b) for b in BANNED)


def test_event_config_has_no_banned_hosts():
    cfg = json.load(open(os.path.join(RV, "configs", "event_overlay.json"), encoding="utf-8"))
    hosts = [h for h in cfg["news_hosts"] if not h.startswith("_")]
    hosts += cfg["list_hosts"]
    hosts += list(cfg["primary_hosts"])
    hosts += [urlsplit(x["url"]).hostname for x in cfg["news_lists"]]
    assert hosts, "設定檔沒有任何 hostname, 測試無意義"
    bad = sorted({h for h in hosts if _is_banned(h)})
    assert not bad, f"event_overlay.json 含禁用網域: {bad}"


def test_event_code_has_no_banned_urls():
    files = sorted(glob.glob(os.path.join(RV, "src", "events", "*.py")))
    assert files, "找不到 src/events/*.py"
    bad = []
    for f in files:
        for m in URL_RE.finditer(open(f, encoding="utf-8").read()):
            host = urlsplit(m.group(0)).hostname
            if _is_banned(host):
                bad.append((os.path.basename(f), m.group(0)))
    assert not bad, f"src/events 含禁用網域的 URL: {bad}"
