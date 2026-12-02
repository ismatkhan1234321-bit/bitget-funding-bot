# sweep_bot.py - JAAN KA FINAL BOT
# STRATEGY #26 - FUNDING + LIQUIDITY SWEEP + VOLUME RANKING
# 400+ COINS SCAN -> TOP 3 TRADE ONLY

import os
import json
import time
import requests
from datetime import datetime, date

# --- CONFIG - REPLIT SECRETS SE AAYEGA ---
BINANCE_BASE = "https://fapi.binance.com"
TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# --- STRATEGY SETTING - STRONG WALI ---
TIMEFRAME = "15m"
MIN_24H_VOLUME = 20000000  # 2 Crore Dollar se kam wale coin ko chor do - 400 me se 150 bachenge
VOLUME_MULTIPLIER = 5.0    # Volume 5x se zyada hona chahiye
FUNDING_LONG_MIN = -0.002
FUNDING_LONG_MAX = -0.0003  # Funding is se zyada negative honi chahiye
FUNDING_SHORT_MIN = 0.0003
FUNDING_SHORT_MAX = 0.002
MAX_TRADES_PER_DAY = 3
STATE_FILE = "sweep_state.json"

# --- STATE LOAD KARNA - TUMHARI FILE sweep_state.json ---
def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            s = json.load(f)
        # Agar naya din hai to reset kar do
        if s.get("date") != str(date.today()):
            return {"date": str(date.today()), "trades_today": 0, "traded_coins": []}
        return s
    except:
        return {"date": str(date.today()), "trades_today": 0, "traded_coins": []}

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)

# --- TELEGRAM ALERT ---
def send_telegram(msg):
    if not TELEGRAM_TOKEN:
        print(msg)
        return
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
        requests.post(url, json={"chat_id": TELEGRAM_CHAT_ID, "text": msg, "parse_mode": "HTML"}, timeout=10)
    except Exception as e:
        print(f"Telegram Error: {e}")

# --- 1. 400+ COINS LENA + VOLUME SE FILTER ---
def get_all_coins():
    try:
        # 24h Ticker se saare USDT wale coin + unka volume
        res = requests.get(f"{BINANCE_BASE}/fapi/v1/ticker/24hr", timeout=20)
        data = res.json()
        coins = []
        for d in data:
            sym = d['symbol']
            if not sym.endswith('USDT'):
                continue
            if sym in ['USDCUSDT', 'FDUSDUSDT', 'USDPUSDT', 'TUSDUSDT']:
                continue
            vol_24h = float(d['quoteVolume'])
            # 2 Crore se kam wale ko chor do
            if vol_24h < MIN_24H_VOLUME:
                continue
            coins.append({"symbol": sym, "vol_24h": vol_24h, "price": float(d['lastPrice'])})
        # Volume ke hisab se sort karo - Sab se bara coin pehle
        coins.sort(key=lambda x: x['vol_24h'], reverse=True)
        print(f"400+ me se {len(coins)} coin bache Volume filter ke baad")
        return coins
    except Exception as e:
        print(f"Coins Error: {e}")
        return []

# --- 2. FUNDING RATE LENA ---
def get_funding(symbol):
    try:
        res = requests.get(f"{BINANCE_BASE}/fapi/v1/premiumIndex", params={"symbol": symbol}, timeout=10)
        return float(res.json().get('lastFundingRate', 0))
    except:
        return 0

# --- 3. KLINES LENA ---
def get_klines(symbol):
    try:
        res = requests.get(f"{BINANCE_BASE}/fapi/v1/klines", params={"symbol": symbol, "interval": TIMEFRAME, "limit": 50}, timeout=10)
        k = res.json()
        # [open_time, open, high, low, close, volume]
        candles = []
        for c in k:
            candles.append({"open": float(c[1]), "high": float(c[2]), "low": float(c[3]), "close": float(c[4]), "volume": float(c[5])})
        return candles
    except:
        return []

# --- 4. SIGNAL CHECK - FUNDING + SWEEP + BREAKOUT + VOLUME ---
def check_signal(symbol, vol_24h):
    candles = get_klines(symbol)
    if len(candles) < 25:
        return None

    last = candles[-1]
    prev = candles[-2]

    # Volume Average - Pichli 20 candle ka
    avg_vol = sum(c['volume'] for c in candles[-21:-1]) / 20
    if avg_vol == 0:
        return None
    vol_x = last['volume'] / avg_vol

    # Volume 5x se kam hai to chor do
    if vol_x < VOLUME_MULTIPLIER:
        return None

    funding = get_funding(symbol)

    # --- LONG: Sweep Low + Breakout High + Funding Negative ---
    # Sweep: Low ne pichla Low tora
    # Breakout: Close ne pichla High tora
    is_sweep_low = last['low'] < prev['low']
    is_breakout = last['close'] > prev['high']
    is_funding_long = FUNDING_LONG_MIN < funding < FUNDING_LONG_MAX

    if is_sweep_low and is_breakout and is_funding_long:
        risk = last['close'] - last['low']
        if risk <= 0:
            return None
        return {
            "symbol": symbol, "side": "LONG", "entry": last['close'],
            "sl": last['low'] * 0.999, "tp1": last['close'] + risk * 1.5,
            "tp2": last['close'] + risk * 3, "funding": funding,
            "vol_x": round(vol_x, 2), "vol_24h": vol_24h, "score": vol_x * abs(funding) * 10000
        }

    # --- SHORT: Sweep High + Breakdown Low + Funding Positive ---
    is_sweep_high = last['high'] > prev['high']
    is_breakdown = last['close'] < prev['low']
    is_funding_short = FUNDING_SHORT_MIN < funding < FUNDING_SHORT_MAX

    if is_sweep_high and is_breakdown and is_funding_short:
        risk = last['high'] - last['close']
        if risk <= 0:
            return None
        return {
            "symbol": symbol, "side": "SHORT", "entry": last['close'],
            "sl": last['high'] * 1.001, "tp1": last['close'] - risk * 1.5,
            "tp2": last['close'] - risk * 3, "funding": funding,
            "vol_x": round(vol_x, 2), "vol_24h": vol_24h, "score": vol_x * abs(funding) * 10000
        }

    return None

# --- MAIN LOOP ---
def main():
    print("JAAN KA BOT START - #26 STRONG - 400+ COINS SCAN")
    send_telegram("✅ <b>Bot Start Ho Gaya JAAN</b>\nStrategy: Funding + Sweep + Volume 5x\nCoins: 400+ Scan | Sirf Top 3 Trade")

    while True:
        state = load_state()
        if state["trades_today"] >= MAX_TRADES_PER_DAY:
            print(f"Aaj ki 3 trade poori. Soya hua hun. Date: {state['date']}")
            time.sleep(3600)  # 1 ghanta so jao
            continue

        coins = get_all_coins()
        signals = []

        for c in coins:
            # Jo coin aaj pehle trade kar liya usko dobara mat lo
            if c['symbol'] in state.get("traded_coins", []):
                continue
            sig = check_signal(c['symbol'], c['vol_24h'])
            if sig:
                signals.append(sig)
                print(f"Signal Mila: {sig['symbol']} {sig['side']} Vol: {sig['vol_x']}x Funding: {sig['funding']}")

        # --- TOP 3 RANKING - Score ke hisab se ---
        # Score = Volume_X * Funding
        # Jiska score zyada, wo behtareen trade hai
        signals.sort(key=lambda x: x['score'], reverse=True)
        top_signals = signals[:3]  # Sirf Top 3 lene hain

        for sig in top_signals:
            if state["trades_today"] >= MAX_TRADES_PER_DAY:
                break
            msg = (
                f"🔥 <b>#26 ALERT - TOP TRADE</b>\n\n"
                f"Coin: <b>{sig['symbol']}</b>\n"
                f"Side: <b>{sig['side']}</b>\n"
                f"Entry: <b>{sig['entry']}</b>\n"
                f"Stop Loss: <b>{sig['sl']:.4f}</b>\n"
                f"TP1 (1.5x): <b>{sig['tp1']:.4f}</b>\n"
                f"TP2 (3x): <b>{sig['tp2']:.4f}</b>\n\n"
                f"Funding: {sig['funding']}\n"
                f"Volume: {sig['vol_x']}x Spike\n"
                f"24h Volume: ${sig['vol_24h']/1000000:.1f}M\n\n"
                f"Risk: Capital ka 2% se zyada mat lagana!"
            )
            send_telegram(msg)
            print(msg)
            state["trades_today"] += 1
            state["traded_coins"].append(sig['symbol'])
            save_state(state)

        print(f"Round khatam. Signals: {len(signals)} | Top 3 bheje: {len(top_signals)} | Aaj ki trade: {state['trades_today']}")
        time.sleep(900)  # 15 minute wait

if __name__ == "__main__":
    main()
