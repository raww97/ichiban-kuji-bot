"""
一番賞期望值計算器
"""


def calculate_ev(prizes: list[dict], price_per_draw: int) -> dict:
    """
    計算一番賞的期望值

    Args:
        prizes: 獎品列表，每個獎品包含：
            - name: 賞名 (str)
            - remaining: 剩餘數量 (int)
            - value: 估價 (int)
        price_per_draw: 單抽價格

    Returns:
        計算結果 dict
    """
    total_remaining = sum(p["remaining"] for p in prizes)

    if total_remaining == 0:
        return {"error": "沒有剩餘獎品可以計算"}

    # 計算各賞的機率與加權價值
    details = []
    expected_value = 0

    for p in prizes:
        if p["remaining"] <= 0:
            prob = 0.0
        else:
            prob = p["remaining"] / total_remaining

        weighted = prob * p["value"]
        expected_value += weighted

        details.append({
            "name": p["name"],
            "remaining": p["remaining"],
            "probability": prob,
            "probability_pct": round(prob * 100, 1),
            "value": p["value"],
            "weighted_value": round(weighted),
        })

    # 排序：期望貢獻度高的排前面
    details.sort(key=lambda x: x["weighted_value"], reverse=True)

    ev_rounded = round(expected_value)
    roi = round((expected_value / price_per_draw - 1) * 100, 1) if price_per_draw > 0 else 0

    return {
        "total_remaining": total_remaining,
        "price_per_draw": price_per_draw,
        "expected_value": ev_rounded,
        "roi": roi,
        "is_worth": expected_value >= price_per_draw,
        "details": details,
    }


def format_result(result: dict) -> str:
    """
    把計算結果格式化成 LINE 訊息文字
    """
    if "error" in result:
        return f"⚠️ {result['error']}"

    lines = []
    lines.append("🎯 一番賞期望值分析")
    lines.append(f"━━━━━━━━━━━━━━━")
    lines.append(f"📦 剩餘抽數：{result['total_remaining']} 抽")
    lines.append(f"💴 單抽價格：¥{result['price_per_draw']:,}")
    lines.append(f"📊 期望值：¥{result['expected_value']:,}")

    if result["is_worth"]:
        lines.append(f"✅ 期望值 ≥ 單抽價，統計上划算！(ROI {result['roi']:+}%)")
    else:
        lines.append(f"⚠️ 期望值 < 單抽價，統計上偏貴 (ROI {result['roi']:+}%)")

    lines.append("")
    lines.append("📋 各賞明細：")

    for d in result["details"]:
        if d["remaining"] == 0:
            lines.append(f"  ❌ {d['name']}：已抽走")
        else:
            lines.append(
                f"  🎁 {d['name']}：剩 {d['remaining']} 個"
                f"（{d['probability_pct']}%）"
                f"估價 ¥{d['value']:,}"
            )

    lines.append("")
    lines.append("━━━━━━━━━━━━━━━")

    # 找出最「值得賭」的單一賞品
    top = next((d for d in result["details"] if d["remaining"] > 0), None)
    if top:
        cost_to_win = round(result["price_per_draw"] / top["probability"]) if top["probability"] > 0 else 0
        lines.append(
            f"💡 最有價值目標：{top['name']}"
            f"\n   中獎率 {top['probability_pct']}%"
            f"，期望花費 ¥{cost_to_win:,} 才抽到"
            f"\n   市價 ¥{top['value']:,}"
            f" → {'直接抽比買二手便宜' if cost_to_win <= top['value'] else '買二手可能更划算'}"
        )

    return "\n".join(lines)


def format_help() -> str:
    """使用說明"""
    return """🎰 一番賞期望值計算器

幫你算出「現在這一抽到底划不划算」！

📝 使用方式：

1️⃣ 輸入「新計算」開始
2️⃣ 依照提示輸入單抽價格
3️⃣ 逐一輸入獎品資訊
4️⃣ 輸入「完成」取得分析結果

💡 快速模式（一次輸入全部）：
直接傳送以下格式的訊息——

單抽價格
賞名,剩餘數,估價
賞名,剩餘數,估價
...

範例：
680
A賞 五條悟,0,8000
B賞 虎杖悠仁,1,6000
C賞 伏黑惠,1,5000
D賞 小碟子,5,800
E賞 資料夾,7,300
Last One賞,1,10000

輸入「說明」可以再看一次本訊息。"""
