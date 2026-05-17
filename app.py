"""
一番賞期望值 LINE Bot — Phase 1 MVP
"""

import os
import re
from flask import Flask, request, abort

from calculator import calculate_ev, format_result, format_help

# ── Flask app ──────────────────────────────────────────────
app = Flask(__name__)

CHANNEL_ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "")
CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET", "")

# 啟動時檢查環境變數
print(f"[啟動檢查] CHANNEL_SECRET 長度: {len(CHANNEL_SECRET)}", flush=True)
print(f"[啟動檢查] CHANNEL_ACCESS_TOKEN 長度: {len(CHANNEL_ACCESS_TOKEN)}", flush=True)

if not CHANNEL_SECRET or not CHANNEL_ACCESS_TOKEN:
    print("[警告] LINE 環境變數未設定！", flush=True)

# 載入 LINE SDK
try:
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

    configuration = Configuration(access_token=CHANNEL_ACCESS_TOKEN)
    handler = WebhookHandler(CHANNEL_SECRET)
    LINE_SDK_OK = True
    print("[啟動檢查] LINE SDK 載入成功", flush=True)
except Exception as e:
    LINE_SDK_OK = False
    handler = None
    print(f"[錯誤] LINE SDK 載入失敗: {e}", flush=True)

# ── 使用者對話狀態 ────────────────────────────────────────
sessions = {}


def get_session(user_id):
    if user_id not in sessions:
        sessions[user_id] = {"state": "IDLE", "prizes": [], "price": 0}
    return sessions[user_id]


def reset_session(user_id):
    sessions[user_id] = {"state": "IDLE", "prizes": [], "price": 0}


# ── 健康檢查 ──────────────────────────────────────────────
@app.route("/", methods=["GET"])
def health_check():
    return "ichiban kuji bot is running"


# ── Webhook endpoint ──────────────────────────────────────
@app.route("/callback", methods=["POST"])
def callback():
    if not LINE_SDK_OK:
        print("[錯誤] LINE SDK 未載入", flush=True)
        abort(500)

    signature = request.headers.get("X-Line-Signature", "")
    body = request.get_data(as_text=True)
    print(f"[Webhook] 收到請求", flush=True)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        print("[錯誤] 簽名驗證失敗", flush=True)
        abort(400)
    except Exception as e:
        print(f"[錯誤] webhook 處理出錯: {e}", flush=True)
        abort(500)

    return "OK"


# ── 訊息處理 ──────────────────────────────────────────────
if LINE_SDK_OK:
    @handler.add(MessageEvent, message=TextMessageContent)
    def handle_message(event):
        user_id = event.source.user_id
        text = event.message.text.strip()
        session = get_session(user_id)

        print(f"[訊息] 使用者說: {text}", flush=True)
        reply = route_message(user_id, text, session)

        try:
            with ApiClient(configuration) as api_client:
                api = MessagingApi(api_client)
                api.reply_message(
                    ReplyMessageRequest(
                        reply_token=event.reply_token,
                        messages=[TextMessage(text=reply)],
                    )
                )
            print("[回覆] 成功", flush=True)
        except Exception as e:
            print(f"[錯誤] 回覆失敗: {e}", flush=True)


def route_message(user_id, text, session):
    if text in ("說明", "help", "幫助", "?", "？"):
        reset_session(user_id)
        return format_help()

    if text in ("取消", "重來"):
        reset_session(user_id)
        return "已清除，輸入「新計算」重新開始 👍"

    if session["state"] == "IDLE" and "\n" in text:
        result = try_quick_parse(text)
        if result:
            reset_session(user_id)
            return result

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


def handle_idle(user_id, text, session):
    if text in ("新計算", "開始", "start", "新", "計算"):
        session["state"] = "WAIT_PRICE"
        return "👋 開始新的一番賞計算！\n\n請輸入「單抽價格」（純數字）\n例如：680"
    return format_help()


def handle_wait_price(user_id, text, session):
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


def handle_wait_prizes(user_id, text, session):
    if text in ("完成", "done", "ok", "好了", "結束"):
        if not session["prizes"]:
            return "⚠️ 還沒有輸入任何獎品喔！請先輸入至少一個獎品。"
        result = calculate_ev(session["prizes"], session["price"])
        reset_session(user_id)
        return format_result(result)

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


def try_quick_parse(text):
    lines = [l.strip() for l in text.strip().split("\n") if l.strip()]
    if len(lines) < 2:
        return None
    price = parse_number(lines[0])
    if price is None or price <= 0:
        return None
    prizes = []
    for line in lines[1:]:
        prize = parse_prize_line(line)
        if prize is None:
            return None
        prizes.append(prize)
    if not prizes:
        return None
    result = calculate_ev(prizes, price)
    return format_result(result)


def parse_number(text):
    cleaned = text.replace(",", "").replace("¥", "").replace("￥", "").replace("元", "").strip()
    try:
        return int(float(cleaned))
    except (ValueError, TypeError):
        return None


def parse_prize_line(text):
    parts = re.split(r"[,，]", text)
    if len(parts) == 3:
        name = parts[0].strip()
        remaining = parse_number(parts[1])
        value = parse_number(parts[2])
        if name and remaining is not None and value is not None and remaining >= 0 and value >= 0:
            return {"name": name, "remaining": remaining, "value": value}

    tokens = text.strip().split()
    if len(tokens) >= 3:
        value = parse_number(tokens[-1])
        remaining = parse_number(tokens[-2])
        name = " ".join(tokens[:-2])
        if name and remaining is not None and value is not None and remaining >= 0 and value >= 0:
            return {"name": name, "remaining": remaining, "value": value}

    return None


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8000))
    print(f"[啟動] port {port}", flush=True)
    app.run(host="0.0.0.0", port=port, debug=False)
