
import requests
import getpass

api_key = getpass.getpass("請輸入 Gemini API Key：").strip()

model = "gemini-3.8-flash"
url = (
    "https://generativelanguage.googleapis.com/"
    f"v1beta/models/{model}:generateContent"
)

response = requests.post(
    url,
    headers={
        "x-goog-api-key": api_key,
        "Content-Type": "application/json",
    },
    json={
        "contents": [
            {
                "parts": [
                    {"text": "請用繁體中文回答：測試成功"}
                ]
            }
        ]
    },
    timeout=60,
)

print("HTTP 狀態：", response.status_code)
print("Content-Type：", response.headers.get("Content-Type"))

if response.ok:
    print("成功！")
    data = response.json()
    print(data["candidates"][0]["content"]["parts"][0]["text"])
else:
    print("錯誤內容：", response.text[:1200])
