# sweep_bot.py - FINAL PROPER CODE - RULE 26 STRONG - OKX VERSION
# OKX KYUN? KYUNKE BINANCE + BYBIT NE GITHUB (USA) KO BLOCK KIYA HUA HAI
# OKX GITHUB PE BLOCK NAHI HOTA
# FUNDING + SWEEP + BREAKOUT + VOLUME RANKING - 400+ COINS -> TOP 3

import os
import json
import time
import requests
from datetime import date

HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}

TELEGRAM_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

TIMEFRAME = "15m"
MIN_24H_VOLUME = 20000000
VOLUME_MULTIPLIER = 5.0
FUNDING_LONG_MIN = -0.002
FUNDING_LONG_MAX = -0.0003
FUNDING_SHORT_MIN = 0.0003
FUNDING_SHORT_MAX = 0.002
MAX_TRADES_PER_DAY = 3
STATE_FILE = "sweep_state.json"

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

def safe_json(res):
    # Agar exchange ne HTML block page bheja to yahan pakra jayega
    try:
        txt = res.text[:200]
        if "<html" in txt.lower() or "<!doctype" in txt.lower():
            print(f"Exchange ne HTML Block Page bheja: {txt[:100]}")
            return None
        return res.json()
    except Exception as e:
        print(f"JSON Parse Error: {e} | Raw: {res.text[:200]}")
        return None

# --- 1. OKX SE 400+ COINS ---
def get_all_coins_okx():
    try:
        res = requests.get("https://www.okx.com/api/v5/market/tickers", params={"instType": "SWAP"}, headers=HEADERS, timeout=30)
        j = safe_json(res)
        if not j or j.get("code") != "0":
            print(f"OKX Ticker Error: {j}")
            return []
        data = j.get("data", [])
        coins = []
        for d in data:
            inst = d.get('instId', '')  # BTC-USDT-SWAP
            if not inst.endswith('USDT-SWAP'):
                continue
            sym = inst.replace('-SWAP', '').replace('-', '')  # BTCUSDT jaisa
            try:
                vol_24h = float(d.get('volCcy24h', 0))
                funding = float(d.get('fundingRate', 0))
            except:
                continue
            if vol_24h < MIN_24H_VOLUME:
                continue
            coins.append({"symbol": sym, "instId": inst, "vol_24h": vol_24h, "funding": funding, "exchange": "OKX"})
        coins.sort(key=lambda x: x['vol_24h'], reverse=True)
        print(f"OKX - TOTAL COINS: {len(data)} | FILTER KE BAAD: {len(coins)}")
        return coins
    except Exception as e:
        print(f"OKX Coins Error: {e}")
        return []

# --- 2. BACKUP - BITGET SE COINS (Agar OKX fail ho jaye) ---
def get_all_coins_bitget():
    try:
        res = requests.get("https://api.bitget.com/api/v2/mix/market/tickers", params={"productType": "USDT-FUTURES"}, headers=HEADERS, timeout=30)
        j = safe_json(res)
        if not j or j.get("code") != "0":
            print(f"Bitget Ticker Error: {j}")
            return []
        data = j.get("data", [])
        coins = []
        for d in data:
            sym = d.get('symbol', '')
            if not sym.endswith('USDT'):
                continue
            try:
                vol_24h = float(d.get('quoteVolume', 0))
                funding = float(d.get('fundingRate', 0))
            except:
                continue
            if vol_24h < MIN_24H_VOLUME:
                continue
            coins.append({"symbol": sym, "instId": sym, "vol_24h": vol_24h, "funding": funding, "exchange": "BITGET"})
        coins.sort(key=lambda x: x['vol_24h'], reverse=True)
        print(f"BITGET - TOTAL: {len(data)} | FILTER KE BAAD: {len(coins)}")
        return coins
    except Exception as e:
        print(f"Bitget Error: {e}")
        return []

def get_all_coins():
    coins = get_all_coins_okx()
    if len(coins) > 20:
        return coins
    print("OKX se kam coin mile, Bitget try kar raha hun...")
    coins2 = get_all_coins_bitget()
    if len(coins2) > 20:
        return coins2
    return coins

# --- 3. KLINES - OKX YA BITGET KE HISAB SE ---
def get_klines(coin):
    try:
        if coin.get("exchange") == "BITGET":
            res = requests.get("https://api.bitget.com/api/v2/mix/market/candles", params={"symbol": coin['symbol'], "productType": "USDT-FUTURES", "granularity": "15m", "limit": "50"}, headers=HEADERS, timeout=10)
            j = safe_json(res)
            if not j or j.get("code") != "0":
                return []
            k = j.get("data", [])
            candles = []
            for c in k:
                # [ts, open, high, low, close, vol, ...]
                candles.append({"open": float(c[1]), "high": float(c[2]), "low": float(c[3]), "close": float(c[4]), "volume": float(c[5])})
            candles = candles[::-1]
            return candles
        else:
            # OKX
            res = requests.get("https://www.okx.com/api/v5/market/candles", params={"instId": coin['instId'], "bar": TIMEFRAME, "limit": "50"}, headers=HEADERS, timeout=10)
            j = safe_json(res)
            if not j or j.get("code") != "0":
                return []
            k = j.get("data", [])
            candles = []
            for c in k:
                # [ts, open, high, low, close, vol, ...]
                candles.append({"open": float(c[1]), "high": float(c[2]), "low": float(c[3]), "close": float(c[4]), "volume": float(c[5])})
            candles = candles[::-1]
            return candles
    except Exception as e:
        print(f"Kline Error {coin['symbol']}: {e}")
        return []

def check_signal(coin):
    symbol = coin['symbol']
    funding = coin['funding']
    vol_24h = coin['vol_24h']
    is_funding_long = FUNDING_LONG_MIN < funding < FUNDING_LONG_MAX
    is_funding_short = FUNDING_SHORT_MIN < funding < FUNDING_SHORT_MAX
    if not is_funding_long and not is_funding_short:
        return None
    candles = get_klines(coin)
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
    if is_funding_long and last['low'] < prev['low'] and last['close'] > prev['high']:
        risk = last['close'] - last['low']
        if risk <= 0:
            return None
        return {"symbol": symbol, "side": "LONG", "entry": last['close'], "sl": last['low'] * 0.999, "tp1": last['close'] + risk * 1.5, "tp2": last['close'] + risk * 3, "funding": funding, "vol_x": round(vol_x, 2), "vol_24h": vol_24h, "score": vol_x * abs(funding) * 10000, "exchange": coin.get("exchange", "OKX")}
    if is_funding_short and last['high'] > prev['high'] and last['close'] < prev['low']:
        risk = last['high'] - last['close']
        if risk <= 0:
            return None
        return {"symbol": symbol, "side": "SHORT", "entry": last['close'], "sl": last['high'] * 1.001, "tp1": last['close'] - risk * 1.5, "tp2": last['close'] - risk * 3, "funding": funding, "vol_x": round(vol_x, 2), "vol_24h": vol_24h, "score": vol_x * abs(funding) * 10000, "exchange": coin.get("exchange", "OKX")}
    return None

def main():
    print("=== BOT START - RULE 26 STRONG - OKX ===")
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
        sig = check_signal(c)
        if sig:
            signals.append(sig)
            print(f"SIGNAL MILA: {sig['symbol']} {sig['side']} Vol {sig['vol_x']}x Funding {sig['funding']} Ex: {sig['exchange']}")
        time.sleep(0.05)
    signals.sort(key=lambda x: x['score'], reverse=True)
    top_signals = signals[:3]
    print(f"Total Signals: {len(signals)} | Top 3 bhej raha hun: {len(top_signals)}")
    for sig in top_signals:
        if state["trades_today"] >= MAX_TRADES_PER_DAY:
            break
        msg = (
            f"🔥 <b>#26 ALERT - TOP TRADE - {sig['exchange']}</b>\n\n"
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
