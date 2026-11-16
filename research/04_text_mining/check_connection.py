
import requests
import getpass

key = getpass.getpass("請輸入 API Key：").strip()

base = "https://generativelanguage.googleapis.com"

tests = [
    ("模型列表", base + "/v1beta/models"),
    ("指定模型", base + "/v1beta/models/gemini-3.8-flash")
]

for name, url in tests:
    try:
        r = requests.get(
            url,
            headers={"x-goog-api-key": key},
            timeout=30
        )
        print("\n測試：", name)
        print("HTTP：", r.status_code)
        print("Content-Type：", r.headers.get("Content-Type"))
        print("回應：", r.text[:250])
    except requests.RequestException as e:
        print("連線失敗：", type(e).__name__)
