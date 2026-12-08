"""
Market scanner: Buy (breakout) and Sell (breakdown) setups -> Telegram alert.

BUY  : Open == Low, RSI < 40, latest 5-min candle breaks previous 5-min HIGH,
       daily EMA5 crossed above EMA13 and EMA20.
SELL : Open == High, RSI > 65, latest 5-min candle breaks previous 5-min LOW,
       daily EMA5 crossed below EMA13 and EMA26.

Setup: pip install yfinance pandas requests
Env  : TG_TOKEN, TG_CHAT_ID
"""
import io
import json
import os

import pandas as pd
import requests
import yfinance as yf

# ---------------- Settings (badalayche asel tar ithe) ----------------
TOLERANCE = 0.0005      # Open == Low/High madhe 0.05% paryant farak chalto
RSI_PERIOD = 14
RSI_BUY_BELOW = 40
RSI_SELL_ABOVE = 65
CROSS_LOOKBACK = 3      # EMA cross gelya kiti daily candles madhe jhala asel
UNIVERSE_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
LOCAL_LIST = "nifty500.csv"   # fallback: 'Symbol' column asleli file
# ----------------------------------------------------------------------


def get_symbols():
    try:
        r = requests.get(UNIVERSE_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
    except Exception:
        df = pd.read_csv(LOCAL_LIST)
    return [s.strip() + ".NS" for s in df["Symbol"].dropna()]


def rsi(close, n=RSI_PERIOD):
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    return 100 - 100 / (1 + up / dn)


def ema(s, n):
    return s.ewm(span=n, adjust=False).mean()


def crossed_above(fast, *slows):
    """fast ne sarva slows chya var cross kela (gelya CROSS_LOOKBACK candles madhe)."""
    now_ok = all(fast.iloc[-1] > s.iloc[-1] for s in slows)
    was_below = any(
        fast.iloc[-i - 1] <= s.iloc[-i - 1]
        for s in slows
        for i in range(1, CROSS_LOOKBACK + 1)
    )
    return now_ok and was_below


def crossed_below(fast, *slows):
    now_ok = all(fast.iloc[-1] < s.iloc[-1] for s in slows)
    was_above = any(
        fast.iloc[-i - 1] >= s.iloc[-i - 1]
        for s in slows
        for i in range(1, CROSS_LOOKBACK + 1)
    )
    return now_ok and was_above


def check(sym, daily, intra):
    if len(daily) < 40 or len(intra) < 3:
        return None

    close = daily["Close"]
    e5, e13, e20, e26 = ema(close, 5), ema(close, 13), ema(close, 20), ema(close, 26)
    r = rsi(close).iloc[-1]

    today = daily.iloc[-1]
    o, h, l = today["Open"], today["High"], today["Low"]

    last, prev = intra.iloc[-1], intra.iloc[-2]

    # BUY
    if (
        abs(o - l) / o <= TOLERANCE
        and r < RSI_BUY_BELOW
        and last["Close"] > prev["High"]
        and crossed_above(e5, e13, e20)
    ):
        return "BUY", r, last["Close"]

    # SELL
    if (
        abs(o - h) / o <= TOLERANCE
        and r > RSI_SELL_ABOVE
        and last["Close"] < prev["Low"]
        and crossed_below(e5, e13, e26)
    ):
        return "SELL", r, last["Close"]

    return None


def send(msg):
    token, chat = os.environ.get("TG_TOKEN"), os.environ.get("TG_CHAT_ID")
    if not token or not chat:
        print(msg)
        return
    requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data={"chat_id": chat, "text": msg},
        timeout=20,
    )


SENT_FILE = "sent_today.json"   # same signal parat parat janar nahi


def load_sent():
    today = pd.Timestamp.now(tz="Asia/Kolkata").strftime("%Y-%m-%d")
    try:
        with open(SENT_FILE) as f:
            d = json.load(f)
        if d.get("date") == today:
            return today, set(d.get("keys", []))
    except Exception:
        pass
    return today, set()


def save_sent(today, keys):
    with open(SENT_FILE, "w") as f:
        json.dump({"date": today, "keys": sorted(keys)}, f)


def main():
    now = pd.Timestamp.now(tz="Asia/Kolkata")
    # fakt market vel (9:20 - 15:30) madhe chalva
    if now.hour * 60 + now.minute < 9 * 60 + 20 or now.hour * 60 + now.minute > 15 * 60 + 30:
        print("Market vel nahi, skip.")
        return

    today, sent = load_sent()
    symbols = get_symbols()
    daily_all = yf.download(symbols, period="6mo", interval="1d",
                            group_by="ticker", threads=True, progress=False)
    intra_all = yf.download(symbols, period="2d", interval="5m",
                            group_by="ticker", threads=True, progress=False)

    hits = []
    for sym in symbols:
        try:
            daily = daily_all[sym].dropna()
            intra = intra_all[sym].dropna()
            # fakt aajchya 5-min candles
            intra = intra[intra.index.date == intra.index[-1].date()]
            # ajun chalu asleli (purna na jhalelya) 5-min candle kaadhun taka
            last_start = intra.index[-1]
            if last_start + pd.Timedelta(minutes=5) > now:
                intra = intra.iloc[:-1]
            res = check(sym, daily, intra)
            if res:
                side, r, price = res
                key = f"{side}:{sym}"
                if key in sent:
                    continue
                sent.add(key)
                hits.append(f"{side}  {sym.replace('.NS', '')}  price {price:.2f}  RSI {r:.1f}")
        except Exception:
            continue

    save_sent(today, sent)
    if hits:
        send("Live signals (" + now.strftime("%H:%M") + "):\n" + "\n".join(hits))
    else:
        print("Navin signal nahi.")


if __name__ == "__main__":
    main()
        
