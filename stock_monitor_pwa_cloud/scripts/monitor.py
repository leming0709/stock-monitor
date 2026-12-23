import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta
import yfinance as yf


def calc_rsi(closes, period=14):
    if len(closes) < 2:
        return 50.0
    n = min(period, len(closes) - 1)
    gains = 0.0
    losses = 0.0
    for i in range(len(closes) - n, len(closes)):
        diff = closes[i] - closes[i - 1]
        if diff > 0:
            gains += diff
        else:
            losses += abs(diff)
    avg_g = gains / n
    avg_l = losses / n
    if avg_l == 0:
        return 50.0 if avg_g == 0 else 100.0
    rs = avg_g / avg_l
    return 100.0 - (100.0 / (1.0 + rs))


def score_stock(item, price, hist, low52, high52, rules):
    ma20 = sum(hist[-20:]) / len(hist[-20:]) if hist else price
    rsi = calc_rsi(hist, 14)
    span = max(high52 - low52, 0.01)
    pos52 = max(0.0, min(1.0, (price - low52) / span))

    score = 50
    reasons = []
    buy_t = float(item["buy_target"])
    sell_t = float(item["sell_target"])
    rsi_b = float(item.get("rsi_buy", 35))
    rsi_s = float(item.get("rsi_sell", 70))

    if rules.get("target", True):
        if price <= buy_t:
            score += 28
            reasons.append("触及目标买价")
        elif price <= buy_t * 1.03:
            score += 14
            reasons.append("接近买价区间")
        elif price >= sell_t:
            score -= 28
            reasons.append("触及目标卖价")
        elif price >= sell_t * 0.97:
            score -= 14
            reasons.append("接近止盈区间")

    if rules.get("ma20", True) and ma20 > 0:
        dev = (price - ma20) / ma20
        if dev <= -0.04:
            score += 15
            reasons.append("深度低于MA20")
        elif dev <= -0.015:
            score += 7
            reasons.append("回踩MA20下方")
        elif dev >= 0.05:
            score -= 15
            reasons.append("显著高于MA20")
        elif dev >= 0.025:
            score -= 7
            reasons.append("短线偏离均线")

    if rules.get("rsi", True):
        if rsi <= rsi_b:
            score += 18
            reasons.append(f"RSI超卖({rsi:.0f})")
        elif rsi <= rsi_b + 8:
            score += 8
            reasons.append(f"RSI偏低({rsi:.0f})")
        elif rsi >= rsi_s:
            score -= 18
            reasons.append(f"RSI超买({rsi:.0f})")
        elif rsi >= rsi_s - 8:
            score -= 8
            reasons.append(f"RSI偏热({rsi:.0f})")

    if rules.get("range52", True):
        if pos52 <= 0.25:
            score += 10
            reasons.append("52周低位区间")
        elif pos52 >= 0.85:
            score -= 10
            reasons.append("52周高位区间")

    score = max(0, min(100, round(score)))
    if score >= 75:
        label, cat = "强买入", "buy"
    elif score >= 60:
        label, cat = "关注买入", "buy"
    elif score <= 25:
        label, cat = "强卖出", "sell"
    elif score <= 40:
        label, cat = "关注卖出", "sell"
    else:
        label, cat = "观望", "hold"

    return score, label, cat, ma20, rsi, reasons


def post_json(url, payload):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def send_notifications(title, body):
    pushplus = os.getenv("PUSHPLUS_TOKEN", "").strip()
    feishu = os.getenv("FEISHU_WEBHOOK", "").strip()
    dingtalk = os.getenv("DINGTALK_WEBHOOK", "").strip()
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    tg_chat = os.getenv("TELEGRAM_CHAT_ID", "").strip()

    if pushplus:
        post_json("https://www.pushplus.plus/send", {"token": pushplus, "title": title, "content": body.replace("\n", "<br/>"), "template": "html"})
    if feishu:
        post_json(feishu, {"msg_type": "text", "content": {"text": f"{title}\n\n{body}"}})
    if dingtalk:
        post_json(dingtalk, {"msgtype": "text", "text": {"content": f"{title}\n\n{body}"}})
    if tg_token and tg_chat:
        post_json(f"https://api.telegram.org/bot{tg_token}/sendMessage", {"chat_id": tg_chat, "text": f"{title}\n\n{body}"})


def main():
    with open("config/watchlist.json", "r", encoding="utf-8") as f:
        cfg = json.load(f)

    rules = cfg.get("rules", {})
    stocks_out = []
    alerts = []

    for item in cfg.get("watchlist", []):
        sym = item["symbol"]
        yf_sym = sym.replace(".", "-") if sym == "BRK.B" else sym
        tk = yf.Ticker(yf_sym)
        df = tk.history(period="1y")
        if df.empty:
            continue
        closes = [round(float(x), 2) for x in df["Close"].dropna().tolist()]
        price = closes[-1]
        prev_close = closes[-2] if len(closes) >= 2 else price
        low52 = round(float(df["Low"].min()), 2)
        high52 = round(float(df["High"].max()), 2)
        hist30 = closes[-30:]

        score, label, cat, ma20, rsi, reasons = score_stock(item, price, hist30, low52, high52, rules)
        currency = "¥" if sym.endswith((".SS", ".SZ")) else ("HK$" if sym.endswith(".HK") else "$")

        stocks_out.append({
            "symbol": sym,
            "name": item["name"],
            "currency": currency,
            "price": price,
            "prevClose": prev_close,
            "low52": low52,
            "high52": high52,
            "buyTarget": float(item["buy_target"]),
            "sellTarget": float(item["sell_target"]),
            "rsiBuy": float(item.get("rsi_buy", 35)),
            "rsiSell": float(item.get("rsi_sell", 70)),
            "history": hist30
        })

        if cat in ("buy", "sell"):
            icon = "🟢" if cat == "buy" else "🔴"
            alerts.append(f"{icon} {sym} [{label} · {score}分]\n现价: {currency}{price:.2f} | MA20: {ma20:.2f} | RSI: {rsi:.1f}\n依据: {'、'.join(reasons)}")

    tz_cn = timezone(timedelta(hours=8))
    now_str = datetime.now(tz_cn).strftime("%Y-%m-%d %H:%M (UTC+8)")
    os.makedirs("data", exist_ok=True)
    with open("data/signals.json", "w", encoding="utf-8") as f:
        json.dump({"updated_at": now_str, "stocks": stocks_out}, f, ensure_ascii=False, indent=2)

    if alerts:
        send_notifications("【智信号】股票买卖机会提醒", f"检测时间：{now_str}\n\n" + "\n\n".join(alerts))
    print(f"Done. Updated {len(stocks_out)} stocks, {len(alerts)} alerts triggered.")


if __name__ == "__main__":
    main()
