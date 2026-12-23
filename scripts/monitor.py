import json
import os
import urllib.request
from datetime import datetime, timezone, timedelta, date
import yfinance as yf


def calc_ema_series(values, period):
    if not values:
        return []
    k = 2.0 / (period + 1.0)
    out = [values[0]]
    for v in values[1:]:
        out.append(v * k + out[-1] * (1.0 - k))
    return out


def calc_macd(closes):
    if len(closes) < 15:
        return 0.0, 0.0, "平稳"
    ema12 = calc_ema_series(closes, 12)
    ema26 = calc_ema_series(closes, 26)
    dif = [a - b for a, b in zip(ema12, ema26)]
    dea = calc_ema_series(dif, 9)
    hist = [a - b for a, b in zip(dif, dea)]
    h, ph = hist[-1], hist[-2]
    if h > 0 and ph <= 0:
        lbl = "MACD金叉"
    elif h < 0 and h > ph:
        lbl = "绿柱缩短"
    elif h < 0 and ph >= 0:
        lbl = "MACD死叉"
    elif h > 0 and h < ph:
        lbl = "红柱缩短"
    else:
        lbl = "多头柱" if h > 0 else "空头柱"
    return h, ph, lbl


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
    return 100.0 - (100.0 / (1.0 + avg_g / avg_l))


def fetch_vix():
    try:
        df = yf.Ticker("^VIX").history(period="5d")
        closes = [round(float(x), 2) for x in df["Close"].dropna().tolist()]
        if closes:
            return {"vix": closes[-1], "vixPrev": closes[-2] if len(closes) >= 2 else closes[-1]}
    except Exception:
        pass
    return {"vix": None, "vixPrev": None}


def fetch_pe_and_earnings(tk):
    pe = None
    earnings_days = None
    try:
        info = tk.info or {}
        val = info.get("forwardPE") or info.get("trailingPE")
        if isinstance(val, (int, float)) and 0 < val < 500:
            pe = round(float(val), 2)
    except Exception:
        pass
    try:
        cal = tk.calendar
        if isinstance(cal, dict) and "Earnings Date" in cal and cal["Earnings Date"]:
            ed = cal["Earnings Date"][0]
            if hasattr(ed, "date"):
                ed = ed.date()
            if isinstance(ed, date):
                delta = (ed - datetime.now(timezone.utc).date()).days
                if 0 <= delta <= 30:
                    earnings_days = int(delta)
    except Exception:
        pass
    return pe, earnings_days


def score_stock_v2(item, price, prev_close, hist30, ma60, ma200, low52, high52, vol_ratio, earnings_days, rules):
    ma20 = sum(hist30[-20:]) / len(hist30[-20:]) if hist30 else price
    rsi = calc_rsi(hist30, 14)
    macd_h, macd_ph, macd_lbl = calc_macd(hist30)
    daily_pct = ((price - prev_close) / prev_close * 100.0) if prev_close > 0 else 0.0
    span = max(high52 - low52, 0.01)
    pos52 = max(0.0, min(1.0, (price - low52) / span))

    if price >= ma200 and price >= ma60:
        trend_type, trend_lbl = "bull", "多头趋势"
    elif price < ma200 and price < ma60:
        trend_type, trend_lbl = "bear", "空头警示"
    else:
        trend_type, trend_lbl = "hold", "震荡整理"

    score = 50
    reasons = []
    buy_t = float(item["buy_target"])
    sell_t = float(item["sell_target"])
    rsi_b = float(item.get("rsi_buy", 35))
    rsi_s = float(item.get("rsi_sell", 70))

    if rules.get("trend", True):
        if trend_type == "bull":
            score += 8
            reasons.append("MA60/200多头趋势")
        elif trend_type == "bear":
            score -= 14
            reasons.append("跌破MA200防接飞刀")

    if rules.get("target", True):
        if price <= buy_t:
            score += 26
            reasons.append("触及目标买价")
        elif price <= buy_t * 1.03:
            score += 13
            reasons.append("接近买价区间")
        elif price >= sell_t:
            score -= 26
            reasons.append("触及目标卖价")
        elif price >= sell_t * 0.97:
            score -= 13
            reasons.append("接近止盈区间")

    if rules.get("ma20", True) and ma20 > 0:
        dev = (price - ma20) / ma20
        if dev <= -0.04:
            score += 12
            reasons.append("深度低于MA20")
        elif dev <= -0.015:
            score += 6
            reasons.append("回踩MA20下方")
        elif dev >= 0.05:
            score -= 12
            reasons.append("显著高于MA20")
        elif dev >= 0.025:
            score -= 6
            reasons.append("短线偏离均线")

    if rules.get("rsi", True):
        if rsi <= rsi_b:
            score += 14
            reasons.append(f"RSI超卖({rsi:.0f})")
        elif rsi <= rsi_b + 8:
            score += 7
            reasons.append(f"RSI偏低({rsi:.0f})")
        elif rsi >= rsi_s:
            score -= 14
            reasons.append(f"RSI超买({rsi:.0f})")
        elif rsi >= rsi_s - 8:
            score -= 7
            reasons.append(f"RSI偏热({rsi:.0f})")

    if rules.get("macd", True):
        if macd_h > 0 and macd_ph <= 0:
            score += 10
            reasons.append("MACD金叉确认")
        elif macd_h < 0 and macd_h > macd_ph:
            score += 5
            reasons.append("MACD绿柱缩短")
        elif macd_h < 0 and macd_ph >= 0:
            score -= 10
            reasons.append("MACD死叉转弱")
        elif macd_h > 0 and macd_h < macd_ph:
            score -= 5
            reasons.append("MACD红柱缩短")

    if rules.get("volume", True) and vol_ratio is not None:
        if daily_pct <= -1.5 and vol_ratio >= 1.5:
            score -= 8
            reasons.append(f"放量下跌({vol_ratio:.1f}x)")
        elif daily_pct < 0 and vol_ratio <= 0.8:
            score += 6
            reasons.append(f"缩量回踩({vol_ratio:.1f}x)")
        elif daily_pct >= 1.5 and vol_ratio >= 1.5:
            score += 5
            reasons.append(f"放量上攻({vol_ratio:.1f}x)")

    if rules.get("range52", True):
        if pos52 <= 0.25:
            score += 8
            reasons.append("52周低位区间")
        elif pos52 >= 0.85:
            score -= 8
            reasons.append("52周高位区间")

    if rules.get("trend", True) and trend_type == "bear" and score > 68:
        score = 68

    if earnings_days is not None and 0 <= earnings_days <= 7:
        reasons.insert(0, f"⚠️距财报{earnings_days}天")

    score = max(0, min(100, round(score)))
    if score >= 75:
        label, cat = "强买入", "buy"
    elif score >= 60:
        label = "左侧关注" if (rules.get("trend", True) and trend_type == "bear") else "关注买入"
        cat = "buy"
    elif score <= 25:
        label, cat = "强卖出", "sell"
    elif score <= 40:
        label, cat = "关注卖出", "sell"
    else:
        label, cat = "观望", "hold"

    return score, label, cat, trend_lbl, ma20, rsi, macd_lbl, reasons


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
    market = fetch_vix()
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
        vols = [float(x) for x in df["Volume"].dropna().tolist()]
        price = closes[-1]
        prev_close = closes[-2] if len(closes) >= 2 else price
        low52 = round(float(df["Low"].min()), 2)
        high52 = round(float(df["High"].max()), 2)
        hist30 = closes[-30:]
        ma60 = round(sum(closes[-60:]) / len(closes[-60:]), 2)
        ma200 = round(sum(closes[-200:]) / len(closes[-200:]), 2)

        vol_ratio = None
        if len(vols) >= 20:
            avg_vol20 = sum(vols[-21:-1]) / 20.0 if len(vols) >= 21 else sum(vols[-20:]) / 20.0
            if avg_vol20 > 0:
                vol_ratio = round(vols[-1] / avg_vol20, 2)

        pe, earnings_days = fetch_pe_and_earnings(tk)
        score, label, cat, trend_lbl, ma20, rsi, macd_lbl, reasons = score_stock_v2(
            item, price, prev_close, hist30, ma60, ma200, low52, high52, vol_ratio, earnings_days, rules
        )
        currency = "¥" if sym.endswith((".SS", ".SZ")) else ("HK$" if sym.endswith(".HK") else "$")

        stocks_out.append({
            "symbol": sym,
            "name": item["name"],
            "currency": currency,
            "price": price,
            "prevClose": prev_close,
            "ma60": ma60,
            "ma200": ma200,
            "low52": low52,
            "high52": high52,
            "pe": pe,
            "volRatio": vol_ratio,
            "earningsDays": earnings_days,
            "buyTarget": float(item["buy_target"]),
            "sellTarget": float(item["sell_target"]),
            "rsiBuy": float(item.get("rsi_buy", 35)),
            "rsiSell": float(item.get("rsi_sell", 70)),
            "history": hist30
        })

        if cat in ("buy", "sell"):
            icon = "🟢" if cat == "buy" and trend_lbl != "空头警示" else ("🟡" if cat == "buy" else "🔴")
            vol_s = f"{vol_ratio:.1f}x" if vol_ratio is not None else "--"
            alerts.append(
                f"{icon} {sym} [{label} · {score}分 · {trend_lbl}]\n"
                f"现价: {currency}{price:.2f} | MA20: {ma20:.2f} | RSI: {rsi:.1f} | MACD: {macd_lbl} | 量比: {vol_s}\n"
                f"依据: {'、'.join(reasons)}"
            )

    tz_cn = timezone(timedelta(hours=8))
    now_str = datetime.now(tz_cn).strftime("%Y-%m-%d %H:%M (UTC+8)")
    os.makedirs("data", exist_ok=True)
    with open("data/signals.json", "w", encoding="utf-8") as f:
        json.dump({"updated_at": now_str, "market": market, "stocks": stocks_out}, f, ensure_ascii=False, indent=2)

    if alerts:
        vix_str = f"{market['vix']:.2f}" if market.get("vix") is not None else "--"
        send_notifications("【智信号 V2】多维度股票买卖提醒", f"检测时间：{now_str}\n大盘恐慌指数 VIX：{vix_str}\n\n" + "\n\n".join(alerts))
    print(f"V2 Done. Updated {len(stocks_out)} stocks, {len(alerts)} alerts triggered.")


if __name__ == "__main__":
    main()
