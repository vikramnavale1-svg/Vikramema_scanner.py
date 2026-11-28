import datetime
import io
import json
import os

import pandas as pd
import requests
import yfinance as yf

TG_TOKEN = os.environ.get("TG_TOKEN", "")
TG_CHAT_ID = os.environ.get("TG_CHAT_ID", "")
LIST_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"

MIN_PCT = 2.0
MAX_PCT = 3.0
VOL_MULT = 1.5
RSI_MIN = 40
NAMES = {}
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


def get_symbols():
    r = requests.get(LIST_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
    r.raise_for_status()
    df = pd.read_csv(io.StringIO(r.text))
    global NAMES
    NAMES = {str(a).strip(): str(b).strip() for a, b in zip(df["Symbol"], df["Company Name"])}
    return [s.strip() + ".NS" for s in df["Symbol"]]


def check(df):
    df = df.dropna()
    if len(df) < 60:
        return None
    c = df["Close"]
    v = df["Volume"]

    e5 = c.ewm(span=5, adjust=False).mean()
    e13 = c.ewm(span=13, adjust=False).mean()
    e26 = c.ewm(span=26, adjust=False).mean()

    macd = c.ewm(span=12, adjust=False).mean() - e26

    d = c.diff()
    gain = d.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-d.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 - 100 / (1 + gain / loss)

    pct = (c.iloc[-1] / c.iloc[-2] - 1) * 100
    green = c.iloc[-1] > df["Open"].iloc[-1]
    above_now = e5.iloc[-1] > e13.iloc[-1] and e5.iloc[-1] > e26.iloc[-1]
    above_prev = e5.iloc[-2] > e13.iloc[-2] and e5.iloc[-2] > e26.iloc[-2]
    avg_vol = v.iloc[-21:-1].mean()
    vol_ratio = v.iloc[-1] / avg_vol if avg_vol > 0 else 0

    if (
        MIN_PCT <= pct <= MAX_PCT
        and green
        and above_now
        and not above_prev
        and macd.iloc[-1] > 0
        and rsi.iloc[-1] > RSI_MIN
        and vol_ratio >= VOL_MULT
    ):
        return (
            round(float(c.iloc[-1]), 2), round(float(pct), 2), round(float(vol_ratio), 1),
            round(float(rsi.iloc[-1]), 1), round(float(macd.iloc[-1]), 2),
        )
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
    stocks = []
    for s in symbols:
        try:
            res = check(data[s])
            if res:
                price, pct, vr, rsi_v, macd_v = res
                sym = s.replace(".NS", "")
                stocks.append({
                    "symbol": sym, "name": NAMES.get(sym, sym),
                    "price": price, "pct": pct, "vol": vr,
                    "rsi": rsi_v, "macd": macd_v,
                })
        except Exception:
            continue

    now = datetime.datetime.now(IST)
    record = {"date": now.strftime("%Y-%m-%d"), "time": now.strftime("%H:%M"), "stocks": stocks}
    try:
        with open("signals.json", encoding="utf-8") as f:
            history = json.load(f)
    except Exception:
        history = []
    history = [h for h in history if h.get("date") != record["date"]]
    history.append(record)
    history = history[-60:]
    with open("signals.json", "w", encoding="utf-8") as f:
        json.dump(history, f, ensure_ascii=False, indent=1)

    if stocks:
        lines = [f"{x['symbol']}  ₹{x['price']}  (+{x['pct']}%, vol {x['vol']}x)" for x in stocks]
        msg = "Signal (Nifty 500):\n\n" + "\n".join(lines)
    else:
        msg = "आज एकही स्टॉकमध्ये सिग्नल नाही."
    send_telegram(msg)


if __name__ == "__main__":
    main()
    
