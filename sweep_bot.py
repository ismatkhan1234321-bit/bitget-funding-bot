# sweep_bot.py - FINAL PROPER CODE - RULE 26 STRONG
# FUNDING + LIQUIDITY SWEEP + BREAKOUT + VOLUME RANKING
# 400+ COINS SCAN -> TOP 3 TRADE ONLY
# GITHUB ACTIONS HAR 5 MINUTE ME CHALAYEGA

import os
import json
import time
import requests
from datetime import date

BINANCE_BASE = "https://fapi.binance.com"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# GitHub Secrets se aayega
TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# --- SETTINGS - ISKO MAT CHERNA ---
TIMEFRAME = "15m"
MIN_24H_VOLUME = 20000000  # 2 Crore Dollar
VOLUME_MULTIPLIER = 5.0     # Volume 5x
FUNDING_LONG_MIN = -0.002
FUNDING_LONG_MAX = -0.0003
FUNDING_SHORT_MIN = 0.0003
FUNDING_SHORT_MAX = 0.002
MAX_TRADES_PER_DAY = 3
STATE_FILE = "sweep_state.json"

# --- STATE ---
def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            s = json.load(f)
        if s.get("date") != str(date.today()):
            return {"date": str(date.today()), "trades_today": 0, "traded_coins": []}
        if "traded_coins" not in s:
            s["traded_coins"] = []
        return s
    except:
        return {"date": str(date.today()), "trades_today": 0, "traded_coins": []}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

# --- TELEGRAM ---
def send_telegram(msg):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("TELEGRAM TOKEN NAHI MILA")
        print(msg)
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        r = requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}, timeout=15)
        print(f"Telegram Status: {r.status_code}")
    except Exception as e:
        print(f"Telegram Error: {e}")

# --- 1. 400+ COINS LENA - FIXED WALA ---
def get_all_coins():
    urls = [
        "https://fapi.binance.com/fapi/v1/ticker/24hr",
        "https://fapi.binance.us/fapi/v1/ticker/24hr",
        "https://api.binance.com/api/v3/ticker/24hr"
    ]
    for url in urls:
        try:
            res = requests.get(url, headers=HEADERS, timeout=30)
            data = res.json()
            # Agar Binance ne error bheja (dict aaya) to agla URL try karo
            if isinstance(data, dict):
                print(f"Binance Error is URL pe: {url} -> {data}")
                continue
            if not isinstance(data, list):
                print(f"Galat data aaya is URL se: {url}")
                continue
            coins = []
            for d in data:
                sym = d.get('symbol', '')
                if not sym.endswith('USDT'):
                    continue
                if sym in ['USDCUSDT', 'FDUSDUSDT', 'USDPUSDT', 'TUSDUSDT', 'EURUSDT']:
                    continue
                try:
                    vol_24h = float(d.get('quoteVolume', 0))
                except:
                    continue
                if vol_24h < MIN_24H_VOLUME:
                    continue
                coins.append({"symbol": sym, "vol_24h": vol_24h})
            coins.sort(key=lambda x: x['vol_24h'], reverse=True)
            print(f"TOTAL COINS CHECK KIYE: {len(data)} | VOLUME FILTER KE BAAD BACHE: {len(coins)}")
            return coins
        except Exception as e:
            print(f"URL Fail: {url} -> {e}")
            continue
    print("Teeno URL fail ho gaye")
    return []

# --- 2. FUNDING RATE ---
def get_funding(symbol):
    try:
        res = requests.get(f"{BINANCE_BASE}/fapi/v1/premiumIndex", params={"symbol": symbol}, headers=HEADERS, timeout=10)
        j = res.json()
        if isinstance(j, dict):
            return float(j.get('lastFundingRate', 0))
        return 0
    except:
        return 0

# --- 3. KLINES ---
def get_klines(symbol):
    try:
        res = requests.get(f"{BINANCE_BASE}/fapi/v1/klines", params={"symbol": symbol, "interval": TIMEFRAME, "limit": 50}, headers=HEADERS, timeout=10)
        k = res.json()
        if not isinstance(k, list):
            return []
        candles = []
        for c in k:
            candles.append({"open": float(c[1]), "high": float(c[2]), "low": float(c[3]), "close": float(c[4]), "volume": float(c[5])})
        return candles
    except:
        return []

# --- 4. SIGNAL CHECK ---
def check_signal(symbol, vol_24h):
    candles = get_klines(symbol)
    if len(candles) < 25:
        return None
    last = candles[-1]
    prev = candles[-2]
    avg_vol = sum(c['volume'] for c in candles[-21:-1]) / 20
    if avg_vol == 0:
        return None
    vol_x = last['volume'] / avg_vol
    if vol_x < VOLUME_MULTIPLIER:
        return None
    funding = get_funding(symbol)

    # LONG - Sweep Low + Breakout High + Funding Negative
    if last['low'] < prev['low'] and last['close'] > prev['high'] and FUNDING_LONG_MIN < funding < FUNDING_LONG_MAX:
        risk = last['close'] - last['low']
        if risk <= 0:
            return None
        return {"symbol": symbol, "side": "LONG", "entry": last['close'], "sl": last['low'] * 0.999, "tp1": last['close'] + risk * 1.5, "tp2": last['close'] + risk * 3, "funding": funding, "vol_x": round(vol_x, 2), "vol_24h": vol_24h, "score": vol_x * abs(funding) * 10000}

    # SHORT - Sweep High + Breakdown Low + Funding Positive
    if last['high'] > prev['high'] and last['close'] < prev['low'] and FUNDING_SHORT_MIN < funding < FUNDING_SHORT_MAX:
        risk = last['high'] - last['close']
        if risk <= 0:
            return None
        return {"symbol": symbol, "side": "SHORT", "entry": last['close'], "sl": last['high'] * 1.001, "tp1": last['close'] - risk * 1.5, "tp2": last['close'] - risk * 3, "funding": funding, "vol_x": round(vol_x, 2), "vol_24h": vol_24h, "score": vol_x * abs(funding) * 10000}
    return None

# --- MAIN ---
def main():
    print("=== BOT START - RULE 26 STRONG ===")
    state = load_state()
    print(f"Aaj ki date: {state['date']} | Ab tak trade: {state['trades_today']}")
    if state["trades_today"] >= MAX_TRADES_PER_DAY:
        print("Aaj ki 3 trade poori ho gayi. Bot so raha hai.")
        return
    coins = get_all_coins()
    signals = []
    for c in coins:
        if c['symbol'] in state.get("traded_coins", []):
            continue
        sig = check_signal(c['symbol'], c['vol_24h'])
        if sig:
            signals.append(sig)
            print(f"SIGNAL MILA: {sig['symbol']} {sig['side']} Vol {sig['vol_x']}x Funding {sig['funding']}")
        time.sleep(0.05)
    signals.sort(key=lambda x: x['score'], reverse=True)
    top_signals = signals[:3]
    print(f"Total Signals: {len(signals)} | Top 3 bhej raha hun: {len(top_signals)}")
    for sig in top_signals:
        if state["trades_today"] >= MAX_TRADES_PER_DAY:
            break
        msg = (
            f"🔥 <b>#26 ALERT - TOP TRADE</b>\n\n"
            f"Coin: <b>{sig['symbol']}</b>\n"
            f"Side: <b>{sig['side']}</b>\n"
            f"Entry: <b>{sig['entry']}</b>\n"
            f"Stop Loss: <b>{sig['sl']:.5f}</b>\n"
            f"TP1 (1.5x): <b>{sig['tp1']:.5f}</b>\n"
            f"TP2 (3x): <b>{sig['tp2']:.5f}</b>\n\n"
            f"Funding: {sig['funding']}\n"
            f"Volume: {sig['vol_x']}x Spike\n"
            f"24h Volume: ${sig['vol_24h']/1000000:.1f}M\n\n"
            f"Risk: Capital ka 2% se zyada mat lagana!"
        )
        send_telegram(msg)
        state["trades_today"] += 1
        state["traded_coins"].append(sig['symbol'])
        save_state(state)
        print(f"Alert bheja: {sig['symbol']}")
    if len(top_signals) == 0:
        print("Is round me koi pakka signal nahi mila. Agle round me phir check karenge.")
    save_state(state)
    print("=== BOT KHATAM - ROUND POORA ===")

if __name__ == "__main__":
    main()
