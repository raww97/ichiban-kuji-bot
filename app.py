"""
一番賞期望值 LINE Bot — Phase 1 MVP
"""

import os
import re
from flask import Flask, request, abort
from linebot.v3 import WebhookHandler
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
)
from linebot.v3.webhooks import MessageEvent, TextMessageContent
from linebot.v3.exceptions import InvalidSignatureError

from calculator import calculate_ev, format_result, format_help

# ── Flask app ──────────────────────────────────────────────
app = Flask(__name__)

CHANNEL_ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")
CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "")

configuration = Configuration(access_token=CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(CHANNEL_SECRET)

# ── 使用者對話狀態（MVP 用 in-memory，正式版換 Redis）────
sessions = {}


def get_session(user_id: str) -> dict:
    if user_id not in sessions:
        sessions[user_id] = {"state": "IDLE", "prizes": [], "price": 0}
    return sessions[user_id]


def reset_session(user_id: str):
    sessions[user_id] = {"state": "IDLE", "prizes": [], "price": 0}


# ── Webhook endpoint ──────────────────────────────────────
@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        abort(400)

    return "OK"


# ── 訊息處理 ──────────────────────────────────────────────
@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event: MessageEvent):
    user_id = event.source.user_id
    text = event.message.text.strip()
    session = get_session(user_id)

    reply = route_message(user_id, text, session)

    with ApiClient(configuration) as api_client:
        api = MessagingApi(api_client)
        api.reply_message(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[TextMessage(text=reply)],
            )
        )


def route_message(user_id: str, text: str, session: dict) -> str:
    """根據狀態和輸入內容分派處理"""

    # ── 全域指令（任何狀態都能觸發）──
    if text in ("說明", "help", "幫助", "?", "？"):
        reset_session(user_id)
        return format_help()

    if text in ("取消", "重來"):
        reset_session(user_id)
        return "已清除，輸入「新計算」重新開始 👍"

    # ── 嘗試快速模式（一次貼完所有資料）──
    if session["state"] == "IDLE" and "\n" in text:
        result = try_quick_parse(text)
        if result:
            reset_session(user_id)
            return result

    # ── 狀態機 ──
    state = session["state"]

    if state == "IDLE":
        return handle_idle(user_id, text, session)
    elif state == "WAIT_PRICE":
        return handle_wait_price(user_id, text, session)
    elif state == "WAIT_PRIZES":
        return handle_wait_prizes(user_id, text, session)
    else:
        reset_session(user_id)
        return format_help()


# ── 各狀態處理 ──────────────────────────────────────────────

def handle_idle(user_id: str, text: str, session: dict) -> str:
    if text in ("新計算", "開始", "start", "新", "計算"):
        session["state"] = "WAIT_PRICE"
        return "👋 開始新的一番賞計算！\n\n請輸入「單抽價格」（純數字）\n例如：680"

    # 不認識的訊息，給說明
    return format_help()


def handle_wait_price(user_id: str, text: str, session: dict) -> str:
    price = parse_number(text)
    if price is None or price <= 0:
        return "⚠️ 請輸入有效的數字金額，例如：680"

    session["price"] = price
    session["state"] = "WAIT_PRIZES"
    session["prizes"] = []

    return (
        f"✅ 單抽價格：¥{price:,}\n\n"
        f"接下來請逐一輸入獎品，格式：\n"
        f"「賞名,剩餘數量,估價」\n\n"
        f"範例：\n"
        f"  A賞 五條悟,1,8000\n"
        f"  B賞 虎杖,0,6000（0 代表已被抽走）\n\n"
        f"全部輸入完畢後，傳送「完成」取得結果。"
    )


def handle_wait_prizes(user_id: str, text: str, session: dict) -> str:
    # 使用者說「完成」→ 計算結果
    if text in ("完成", "done", "ok", "好了", "結束"):
        if not session["prizes"]:
            return "⚠️ 還沒有輸入任何獎品喔！請先輸入至少一個獎品。"

        result = calculate_ev(session["prizes"], session["price"])
        reset_session(user_id)
        return format_result(result)

    # 嘗試解析獎品
    prize = parse_prize_line(text)
    if prize:
        session["prizes"].append(prize)
        count = len(session["prizes"])

        if prize["remaining"] == 0:
            return f"📝 #{count} {prize['name']}：已抽走 ❌\n繼續輸入下一個，或傳「完成」計算。"
        else:
            return (
                f"📝 #{count} {prize['name']}："
                f"剩 {prize['remaining']} 個，估價 ¥{prize['value']:,} ✅"
                f"\n繼續輸入下一個，或傳「完成」計算。"
            )

    return (
        "⚠️ 格式有誤，請用：\n"
        "「賞名,剩餘數量,估價」\n"
        "例如：A賞 五條悟,1,8000\n\n"
        "或輸入「完成」結束輸入。"
    )


# ── 快速模式解析 ──────────────────────────────────────────

def try_quick_parse(text: str) -> str | None:
    """
    嘗試一次解析完整輸入：
    第一行：單抽價格
    後續行：賞名,剩餘數,估價
    """
    lines = [l.strip() for l in text.strip().split("\n") if l.strip()]

    if len(lines) < 2:
        return None

    # 第一行必須是純數字（單抽價格）
    price = parse_number(lines[0])
    if price is None or price <= 0:
        return None

    prizes = []
    for line in lines[1:]:
        prize = parse_prize_line(line)
        if prize is None:
            return None  # 有任何一行解析失敗就放棄快速模式
        prizes.append(prize)

    if not prizes:
        return None

    result = calculate_ev(prizes, price)
    return format_result(result)


# ── 解析工具 ──────────────────────────────────────────────

def parse_number(text: str) -> int | None:
    """從文字中提取數字"""
    cleaned = text.replace(",", "").replace("¥", "").replace("￥", "").replace("元", "").strip()
    try:
        return int(float(cleaned))
    except (ValueError, TypeError):
        return None


def parse_prize_line(text: str) -> dict | None:
    """
    解析獎品行，支援多種格式：
    - 'A賞 五條悟,1,8000'
    - 'A賞,1,8000'
    - 'A賞 1 8000'
    """
    # 先嘗試逗號分隔
    parts = re.split(r"[,，]", text)

    if len(parts) == 3:
        name = parts[0].strip()
        remaining = parse_number(parts[1])
        value = parse_number(parts[2])

        if name and remaining is not None and value is not None and remaining >= 0 and value >= 0:
            return {"name": name, "remaining": remaining, "value": value}

    # 嘗試空白分隔（取最後兩個數字）
    tokens = text.strip().split()
    if len(tokens) >= 3:
        value = parse_number(tokens[-1])
        remaining = parse_number(tokens[-2])
        name = " ".join(tokens[:-2])

        if name and remaining is not None and value is not None and remaining >= 0 and value >= 0:
            return {"name": name, "remaining": remaining, "value": value}

    return None


# ── 啟動 ──────────────────────────────────────────────────

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    app.run(host="0.0.0.0", port=port, debug=False)
