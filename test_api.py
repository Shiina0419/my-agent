import requests

API_KEY = "sk-69ba0f8de03f4b7496068374a3c393da"  
URL = "https://api.deepseek.com/v1/chat/completions"  

resp = requests.post(
    URL,
    headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
    json={
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": "你好，请用一句话介绍你自己"}],
        "temperature": 0.7
    }
)
print(resp.json()["choices"][0]["message"]["content"])