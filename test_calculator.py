"""
本地測試腳本 — 不需要 LINE 就能驗證計算邏輯
執行方式：python test_calculator.py
"""

from calculator import calculate_ev, format_result

# ── 測試情境：呪術廻戦一番賞，已經被抽了一部分 ──────────

print("=" * 50)
print("測試情境：呪術廻戦一番賞")
print("原本 80 抽，已被抽了一部分")
print("=" * 50)

prizes = [
    {"name": "A賞 五條悟 figure",     "remaining": 0,  "value": 8000},
    {"name": "B賞 虎杖悠仁 figure",   "remaining": 1,  "value": 6000},
    {"name": "C賞 伏黑惠 figure",     "remaining": 1,  "value": 5000},
    {"name": "D賞 小碟子",            "remaining": 5,  "value": 800},
    {"name": "E賞 透明資料夾",        "remaining": 7,  "value": 300},
    {"name": "F賞 橡皮吊飾",         "remaining": 8,  "value": 200},
    {"name": "Last One賞",           "remaining": 1,  "value": 10000},
]

price_per_draw = 680
result = calculate_ev(prizes, price_per_draw)

print()
print(format_result(result))

# ── 測試情境 2：剩餘抽數少，大獎還在 ────────────────────

print()
print("=" * 50)
print("測試情境 2：只剩 5 抽，大獎還在（應該很划算）")
print("=" * 50)

prizes_2 = [
    {"name": "A賞 限定款",   "remaining": 1,  "value": 12000},
    {"name": "C賞 馬克杯",   "remaining": 2,  "value": 600},
    {"name": "E賞 貼紙",     "remaining": 2,  "value": 150},
]

result_2 = calculate_ev(prizes_2, 680)
print()
print(format_result(result_2))

# ── 測試情境 3：大獎都抽走了，只剩小獎 ──────────────────

print()
print("=" * 50)
print("測試情境 3：大獎都沒了，只剩小獎（應該不划算）")
print("=" * 50)

prizes_3 = [
    {"name": "A賞 限定款",   "remaining": 0,  "value": 12000},
    {"name": "B賞 figure",   "remaining": 0,  "value": 8000},
    {"name": "D賞 小碟子",   "remaining": 10, "value": 500},
    {"name": "E賞 資料夾",   "remaining": 15, "value": 200},
]

result_3 = calculate_ev(prizes_3, 680)
print()
print(format_result(result_3))

# ── 測試快速模式解析 ────────────────────────────────────

print()
print("=" * 50)
print("測試快速模式文字解析")
print("=" * 50)

from app import try_quick_parse

quick_input = """680
A賞 五條悟,0,8000
B賞 虎杖悠仁,1,6000
C賞 伏黑惠,1,5000
D賞 小碟子,5,800
E賞 資料夾,7,300
Last One賞,1,10000"""

result_quick = try_quick_parse(quick_input)
print()
if result_quick:
    print("✅ 快速模式解析成功：")
    print(result_quick)
else:
    print("❌ 快速模式解析失敗")
