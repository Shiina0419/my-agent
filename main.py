from fastapi import FastAPI
from pydantic import BaseModel
import requests
import json
import re
import sqlite3
import os
from datetime import datetime

app = FastAPI()

API_KEY = "sk-69ba0f8de03f4b7496068374a3c393da"  
URL = "https://api.deepseek.com/v1/chat/completions"  



DB_PATH = "schedules.db"

def init_db():
    """创建日程表"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS schedules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            schedule_time TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT DEFAULT 'pending'
        )
    ''')
    conn.commit()
    conn.close()

# 启动时初始化数据库
init_db()

SYSTEM_PROMPT = """
你是一个个人工作助理。你的任务是分析用户输入，决定是否需要调用工具。

可用工具列表：
1. get_weather - 查询天气，参数: city (城市名)
2. add_schedule - 添加日程，参数: content (日程内容), time (时间)
3. query_schedules - 查询日程，参数: date (日期，格式YYYY-MM-DD，可选)
4. delete_schedule - 删除日程，参数: schedule_id (日程ID)

**输出规则（极其重要）**：
- 如果用户需要查询天气，输出：{"tool": "get_weather", "params": {"city": "城市名"}}
- 如果用户需要添加日程，输出：{"tool": "add_schedule", "params": {"content": "日程内容", "time": "时间"}}
- 如果用户需要查询日程（如"今天有什么安排"），输出：{"tool": "query_schedules", "params": {"date": "2026-08-18"}}
- 如果用户需要删除日程，输出：{"tool": "delete_schedule", "params": {"schedule_id": 1}}
- 如果用户只是闲聊，直接回复自然语言，不要输出JSON。

**严格要求**：输出JSON时，不要有任何额外文字、注释或Markdown标记。
"""

class ChatRequest(BaseModel):
    text: str

# ===== 工具函数1：查天气 =====
def get_weather(city: str) -> str:
    try:
        resp = requests.get(f"https://wttr.in/{city}?format=%C+%t&lang=zh", timeout=5)
        if resp.status_code == 200:
            return f"{city}天气：{resp.text.strip()}"
        return f"暂时查不到{city}的天气"
    except Exception as e:
        return f"查询{city}天气失败：{str(e)}"

# ===== 工具函数2：添加日程（SQLite） =====
def add_schedule(content: str, time: str) -> str:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO schedules (content, schedule_time, created_at) VALUES (?, ?, ?)",
        (content, time, datetime.now().isoformat())
    )
    conn.commit()
    schedule_id = cursor.lastrowid
    conn.close()
    return f"✅ 已添加日程：{content}，时间：{time}（ID: {schedule_id}）"

# ===== 工具函数3：查询日程 =====
def query_schedules(date: str = None) -> str:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    if date:
        cursor.execute(
            "SELECT id, content, schedule_time, status FROM schedules WHERE date(schedule_time) = ? ORDER BY schedule_time",
            (date,)
        )
    else:
        cursor.execute(
            "SELECT id, content, schedule_time, status FROM schedules ORDER BY schedule_time LIMIT 10"
        )
    
    results = cursor.fetchall()
    conn.close()
    
    if not results:
        return "📭 当前没有日程安排"
    
    schedule_list = []
    for row in results:
        status_emoji = "✅" if row[3] == "done" else "⏳"
        schedule_list.append(f"{status_emoji} ID:{row[0]} {row[1]} @ {row[2]}")
    
    return "📋 日程列表：\n" + "\n".join(schedule_list)

# ===== 工具函数4：删除日程 =====
def delete_schedule(schedule_id: int) -> str:
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM schedules WHERE id = ?", (schedule_id,))
    affected = cursor.rowcount
    conn.commit()
    conn.close()
    
    if affected > 0:
        return f"🗑️ 已删除日程 ID:{schedule_id}"
    return f"❌ 未找到 ID:{schedule_id} 的日程"

# ===== 工具调度器 =====
def execute_tool(tool_name: str, params: dict) -> str:
    if tool_name == "get_weather":
        return get_weather(params.get("city", "武汉"))
    elif tool_name == "add_schedule":
        return add_schedule(params.get("content", ""), params.get("time", ""))
    elif tool_name == "query_schedules":
        return query_schedules(params.get("date", None))
    elif tool_name == "delete_schedule":
        return delete_schedule(params.get("schedule_id", 0))
    else:
        return f"未知工具：{tool_name}"

# ===== 主接口 =====
@app.post("/chat")
def chat(req: ChatRequest):
    resp = requests.post(
        URL,
        headers={"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"},
        json={
            "model": "deepseek-chat",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": req.text}
            ],
            "temperature": 0.1
        },
        timeout=30
    )
    
    if resp.status_code != 200:
        return {"error": "模型调用失败", "detail": resp.text}
    
    reply = resp.json()["choices"][0]["message"]["content"]
    
    try:
        clean = re.sub(r'```json\s*|\s*```', '', reply).strip()
        data = json.loads(clean)
        if "tool" in data and "params" in data:
            tool_result = execute_tool(data["tool"], data["params"])
            return {"reply": tool_result, "type": "tool"}
    except (json.JSONDecodeError, KeyError):
        pass
    
    return {"reply": reply, "type": "chat"}

@app.get("/")
def root():
    return {"message": "Agent服务已启动！支持天气查询、日程增删查"}

@app.get("/schedules")
def list_all_schedules():
    """查看所有日程（调试用）"""
    return {"schedules": query_schedules()}