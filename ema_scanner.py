"""
EMA 5 / 13 / 20 cross scanner (Nifty 200, which already includes Nifty 100)
Signal (daily candle):
  - Today's candle is GREEN (close > open)
  - EMA5 is above BOTH EMA13 and EMA20 today
  - Yesterday EMA5 was NOT above both (so the cross happened today)
Run at 3:00 PM IST on market days; sends the list to Telegram.

Install:  pip install yfinance pandas requests
Set env:  TG_TOKEN (from @BotFather), TG_CHAT_ID (your chat id)
Cron:     0 15 * * 1-5  python3 /path/to/ema_scanner.py
"""
import io
import os

import pandas as pd
import requests
import yfinance as yf

TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
LIST_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty200list.csv"


def get_symbols():
    r = requests.get(LIST_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    return [s.strip() + ".NS" for s in df["Symbol"]]


def check(df):
    df = df.dropna()
    if len(df) < 40:
        return None
    c = df["Close"]
    e5 = c.ewm(span=5, adjust=False).mean()
    e13 = c.ewm(span=13, adjust=False).mean()
    e20 = c.ewm(span=20, adjust=False).mean()

    green = df["Close"].iloc[-1] > df["Open"].iloc[-1]
    above_now = e5.iloc[-1] > e13.iloc[-1] and e5.iloc[-1] > e20.iloc[-1]
    above_prev = e5.iloc[-2] > e13.iloc[-2] and e5.iloc[-2] > e20.iloc[-2]

    if green and above_now and not above_prev:
        return round(float(c.iloc[-1]), 2)
    return None


def send_telegram(text):
    if not TG_TOKEN or not TG_CHAT_ID:
        print(text)
        return
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    requests.post(url, data={"chat_id": TG_CHAT_ID, "text": text}, timeout=30)


def main():
    symbols = get_symbols()
    data = yf.download(
        symbols, period="6mo", interval="1d",
        group_by="ticker", auto_adjust=False,
        progress=False, threads=True,
    )
    hits = []
    for s in symbols:
        try:
            price = check(data[s])
            if price:
                hits.append(f"{s.replace('.NS', '')}  ₹{price}")
        except Exception:
            continue

    if hits:
        msg = "EMA 5 cross (13 & 20) + green candle:\n\n" + "\n".join(hits)
    else:
        msg = "Aaj ek pan stock madhe signal nahi."
    send_telegram(msg)


if __name__ == "__main__":
    main()
