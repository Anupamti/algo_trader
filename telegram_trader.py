"""
╔══════════════════════════════════════════════════════════════════╗
║         TELEGRAM OPTIONS SIGNAL TRADER (USERBOT)                 ║
║         Uses Telethon — reads channel even if copy/fwd disabled  ║
║         Run: python telegram_trader.py                           ║
╚══════════════════════════════════════════════════════════════════╝

SETUP:
    pip install telethon requests python-dotenv

.env file:
    TELEGRAM_API_ID=12345678
    TELEGRAM_API_HASH=abcdef1234567890abcdef
    TELEGRAM_PHONE=+919876543210
    TELEGRAM_CHANNEL=arjunoptionsbyliquide
    ALERT_CHAT_ID=your_personal_chat_id

    UPSTOX_API_KEY=your_key
    UPSTOX_API_SECRET=your_secret
    REDIRECT_URI=https://127.0.0.1/
    PRODUCT_TYPE=MIS
    QUANTITY=1

GET TELEGRAM API CREDENTIALS:
    1. Go to https://my.telegram.org
    2. Log in with your phone number
    3. API development tools → Create app
    4. Copy api_id and api_hash
"""

import os, sys, re, time, asyncio, webbrowser, requests
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()
print("\033[92m[ENV] ✅ .env loaded\033[0m")

try:
    from telethon import TelegramClient, events
    from telethon.tl.types import MessageMediaPhoto, MessageMediaDocument
except ImportError:
    print("\033[91m[ERROR] Telethon not installed. Run: pip install telethon\033[0m")
    sys.exit(1)

# ═══════════════════════════════════════════════════════════════════
#  CONFIG
# ═══════════════════════════════════════════════════════════════════

TELEGRAM_API_ID   = int(os.getenv("TELEGRAM_API_ID", "0"))
TELEGRAM_API_HASH = os.getenv("TELEGRAM_API_HASH", "")
TELEGRAM_PHONE    = os.getenv("TELEGRAM_PHONE", "")
TELEGRAM_CHANNEL  = os.getenv("TELEGRAM_CHANNEL", "")   # channel username
ALERT_CHAT_ID     = os.getenv("ALERT_CHAT_ID", "")      # your personal chat for alerts

API_KEY           = os.getenv("UPSTOX_API_KEY", "")
API_SECRET        = os.getenv("UPSTOX_API_SECRET", "")
REDIRECT_URI      = os.getenv("REDIRECT_URI", "https://127.0.0.1/")
PRODUCT_TYPE      = os.getenv("PRODUCT_TYPE", "MIS")
DEFAULT_QTY       = int(os.getenv("QUANTITY", "1"))

TOKEN_FILE        = "upstox_token.txt"

MONTH_MAP = {
    "JAN":"01","FEB":"02","MAR":"03","APR":"04","MAY":"05","JUN":"06",
    "JUL":"07","AUG":"08","SEP":"09","OCT":"10","NOV":"11","DEC":"12"
}

# ═══════════════════════════════════════════════════════════════════
#  LOGGING
# ═══════════════════════════════════════════════════════════════════

def ts(): return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def log(tag, msg):
    col = {"INFO":"\033[96m","OK":"\033[92m","WARN":"\033[93m",
           "ERROR":"\033[91m","ORDER":"\033[92m","TG":"\033[94m",
           "SIGNAL":"\033[95m","SL":"\033[91m","TARGET":"\033[92m"}.get(tag,"\033[0m")
    print(f"{col}[{ts()}] [{tag}]\033[0m  {msg}")

def sep(c="─", n=68): print("\033[90m" + c*n + "\033[0m")

# ═══════════════════════════════════════════════════════════════════
#  UPSTOX TOKEN
# ═══════════════════════════════════════════════════════════════════

def load_token():
    try:
        lines = open(TOKEN_FILE).read().strip().split("\n")
        if lines[0] == datetime.now().strftime("%Y-%m-%d"):
            return lines[1]
        log("WARN", f"Token from {lines[0]} expired.")
    except: pass
    return ""

def save_token(t):
    open(TOKEN_FILE, "w").write(f"{datetime.now().strftime('%Y-%m-%d')}\n{t}")

def get_upstox_token():
    t = load_token()
    if t:
        log("OK", "Using saved Upstox token.")
        return t

    if not API_KEY or not API_SECRET:
        log("ERROR", "UPSTOX_API_KEY or UPSTOX_API_SECRET missing"); sys.exit(1)

    url = (f"https://api.upstox.com/v2/login/authorization/dialog"
           f"?response_type=code&client_id={API_KEY}&redirect_uri={REDIRECT_URI}")
    print(f"\n\033[96m{'─'*60}\n  UPSTOX LOGIN\n{'─'*60}\033[0m")
    webbrowser.open(url)
    print(f"\n  URL: \033[94m{url}\033[0m\n")
    redirect = input("  Paste redirect URL: ").strip()
    code = redirect.split("?code=")[1].split("&")[0] if "?code=" in redirect else ""
    if not code:
        log("ERROR", "No code found."); sys.exit(1)

    r = requests.post(
        "https://api.upstox.com/v2/login/authorization/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={"code": code, "client_id": API_KEY, "client_secret": API_SECRET,
              "redirect_uri": REDIRECT_URI, "grant_type": "authorization_code"},
        timeout=15)
    t = r.json().get("access_token", "")
    if not t:
        log("ERROR", f"Token failed: {r.json()}"); sys.exit(1)
    save_token(t)
    log("OK", "Upstox token saved.")
    return t

# ═══════════════════════════════════════════════════════════════════
#  TELEGRAM ALERTS  (sends to your personal chat)
# ═══════════════════════════════════════════════════════════════════

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")   # optional bot for sending alerts

def send_alert(msg):
    """Send alert via bot to your personal chat."""
    if not BOT_TOKEN or not ALERT_CHAT_ID:
        print(f"\033[94m[ALERT]\033[0m {msg[:100]}")
        return
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
            json={"chat_id": ALERT_CHAT_ID, "text": msg, "parse_mode": "HTML"},
            timeout=10)
    except Exception as e:
        log("WARN", f"Alert failed → {e}")

# ═══════════════════════════════════════════════════════════════════
#  SIGNAL PARSER
#  Handles the exact format from the channel:
#
#  New Options Trade
#  BUY AXISBANK 30 JUN 1340 CE at ₹24
#  Target: ₹33
#  Stoploss: ₹17.5
# ═══════════════════════════════════════════════════════════════════

def parse_signal(text: str):
    text_up = text.upper()

    # Must have BUY/SELL and CE/PE to be a signal
    if not re.search(r'\b(BUY|SELL)\b', text_up): return None
    if not re.search(r'\b(CE|PE)\b',    text_up): return None

    try:
        # Side
        side = "BUY" if re.search(r'\bBUY\b', text_up) else "SELL"

        # Symbol — word right after BUY/SELL
        side_match = re.search(r'\b(BUY|SELL)\b\s+([A-Z&]+)', text_up)
        if not side_match:
            return {"error": "Symbol not found after BUY/SELL"}
        symbol = side_match.group(2)

        # Expiry — e.g. "30 JUN" or "27JUN"
        exp_m = re.search(
            r'(\d{1,2})\s*(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)', text_up)
        if not exp_m:
            return {"error": "Expiry date not found (e.g. 30 JUN)"}
        exp_day   = exp_m.group(1).zfill(2)
        exp_month = MONTH_MAP[exp_m.group(2)]
        exp_year  = datetime.now().year
        if int(exp_month) < datetime.now().month:
            exp_year += 1
        expiry_str = f"{exp_year}-{exp_month}-{exp_day}"

        # Strike + CE/PE
        sk_m = re.search(r'(\d{3,6})\s*(CE|PE)', text_up)
        if not sk_m:
            return {"error": "Strike price + CE/PE not found"}
        strike     = int(sk_m.group(1))
        option_type = sk_m.group(2)

        # Entry price — "at ₹24" or "@ 24" or "at Rs.24"
        entry_m = re.search(r'(?:at|@)\s*[₹RsRS\.]*\s*([\d.]+)', text, re.IGNORECASE)
        if not entry_m:
            # Fallback: last number on the BUY/SELL line
            lines = text.split('\n')
            buy_line = next((l for l in lines if re.search(r'\b(buy|sell)\b', l, re.I)), "")
            nums = re.findall(r'[\d.]+', buy_line)
            entry = float(nums[-1]) if nums else None
        else:
            entry = float(entry_m.group(1))

        if not entry:
            return {"error": "Entry price not found"}

        # Target
        tgt_m = re.search(r'[Tt]arget\s*[:\-]?\s*[₹RsRS\.]*\s*([\d.]+)', text)
        if not tgt_m:
            return {"error": "Target not found"}
        target = float(tgt_m.group(1))

        # Stoploss — handles "Stoploss", "Stop Loss", "SL"
        sl_m = re.search(
            r'(?:[Ss]top\s*[Ll]oss|[Ss]toploss|SL)\s*[:\-]?\s*[₹RsRS\.]*\s*([\d.]+)', text)
        if not sl_m:
            return {"error": "Stoploss not found"}
        sl = float(sl_m.group(1))

        # Instrument key for Upstox options
        # Format: NSE_FO|SYMBOL+YYMMDD+STRIKE+CE/PE
        exp_short      = f"{str(exp_year)[2:]}{exp_month}{exp_day}"
        instrument_key = f"NSE_FO|{symbol}{exp_short}{strike}{option_type}"

        # Validate
        if side == "BUY":
            if sl >= entry:   return {"error": f"SL ₹{sl} must be < entry ₹{entry}"}
            if target <= entry: return {"error": f"Target ₹{target} must be > entry ₹{entry}"}
        else:
            if sl <= entry:   return {"error": f"SL ₹{sl} must be > entry ₹{entry}"}
            if target >= entry: return {"error": f"Target ₹{target} must be < entry ₹{entry}"}

        sl_pct  = round(abs(entry - sl) / entry * 100, 1)
        tgt_pct = round(abs(target - entry) / entry * 100, 1)
        rr      = round(abs(target - entry) / abs(entry - sl), 2)

        return {
            "side": side, "symbol": symbol, "strike": strike,
            "option_type": option_type, "expiry": expiry_str,
            "instrument_key": instrument_key,
            "entry": entry, "sl": sl, "target": target,
            "qty": DEFAULT_QTY,
            "sl_pct": sl_pct, "tgt_pct": tgt_pct, "rr": rr,
        }

    except Exception as e:
        return {"error": f"Parse error → {e}"}

# ═══════════════════════════════════════════════════════════════════
#  UPSTOX ORDERS
# ═══════════════════════════════════════════════════════════════════

def upstox_headers(token):
    return {"Authorization": f"Bearer {token}",
            "Content-Type": "application/json", "Accept": "application/json"}

def place_limit(token, key, side, price, qty):
    try:
        r = requests.post("https://api.upstox.com/v2/order/place",
            headers=upstox_headers(token), timeout=10,
            json={"quantity": qty, "product": PRODUCT_TYPE, "validity": "DAY",
                  "price": round(price, 2), "tag": "tg_signal",
                  "instrument_token": key, "order_type": "LIMIT",
                  "transaction_type": side, "disclosed_quantity": 0,
                  "trigger_price": 0, "is_amo": False})
        r.raise_for_status()
        return r.json()
    except requests.exceptions.HTTPError:
        return {"error": r.text}
    except Exception as e:
        return {"error": str(e)}

def place_sl(token, key, side, trigger, limit, qty):
    try:
        r = requests.post("https://api.upstox.com/v2/order/place",
            headers=upstox_headers(token), timeout=10,
            json={"quantity": qty, "product": PRODUCT_TYPE, "validity": "DAY",
                  "price": round(limit, 2), "tag": "tg_sl",
                  "instrument_token": key, "order_type": "SL",
                  "transaction_type": side, "disclosed_quantity": 0,
                  "trigger_price": round(trigger, 2), "is_amo": False})
        r.raise_for_status()
        return r.json()
    except requests.exceptions.HTTPError:
        return {"error": r.text}
    except Exception as e:
        return {"error": str(e)}

def place_target(token, key, side, price, qty):
    try:
        r = requests.post("https://api.upstox.com/v2/order/place",
            headers=upstox_headers(token), timeout=10,
            json={"quantity": qty, "product": PRODUCT_TYPE, "validity": "DAY",
                  "price": round(price, 2), "tag": "tg_target",
                  "instrument_token": key, "order_type": "LIMIT",
                  "transaction_type": side, "disclosed_quantity": 0,
                  "trigger_price": 0, "is_amo": False})
        r.raise_for_status()
        return r.json()
    except requests.exceptions.HTTPError:
        return {"error": r.text}
    except Exception as e:
        return {"error": str(e)}

def cancel(token, oid):
    try:
        r = requests.delete("https://api.upstox.com/v2/order/cancel",
                            headers=upstox_headers(token),
                            params={"order_id": oid}, timeout=10)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e)}

def get_status(token, oid):
    try:
        r = requests.get("https://api.upstox.com/v2/order/details",
                         headers=upstox_headers(token),
                         params={"order_id": oid}, timeout=10)
        r.raise_for_status()
        return r.json().get("data", {}).get("status", "UNKNOWN")
    except:
        return "UNKNOWN"

# ═══════════════════════════════════════════════════════════════════
#  TRADE EXECUTOR  (runs in a thread so it doesn't block Telethon)
# ═══════════════════════════════════════════════════════════════════

def execute_trade(signal: dict, token: str):
    side  = signal["side"]
    sym   = signal["symbol"]
    strk  = signal["strike"]
    opt   = signal["option_type"]
    key   = signal["instrument_key"]
    entry = signal["entry"]
    sl    = signal["sl"]
    tgt   = signal["target"]
    qty   = signal["qty"]
    cs    = "SELL" if side == "BUY" else "BUY"

    sep()
    log("SIGNAL", f"🔔 {side} {sym} {signal['expiry']} {strk}{opt} @ ₹{entry}")
    log("INFO",   f"   SL ₹{sl} ({signal['sl_pct']}%)  |  Target ₹{tgt} ({signal['tgt_pct']}%)  |  R:R 1:{signal['rr']}")
    log("INFO",   f"   Instrument key: {key}")
    sep()

    send_alert(
        f"🔔 <b>SIGNAL RECEIVED</b>\n"
        f"{side} {sym} {strk}{opt} {signal['expiry']}\n"
        f"Entry  : ₹{entry}\n"
        f"SL     : ₹{sl} ({signal['sl_pct']}%)\n"
        f"Target : ₹{tgt} ({signal['tgt_pct']}%)\n"
        f"R:R    : 1:{signal['rr']}  |  Qty: {qty}\n"
        f"⏳ Placing order …"
    )

    # Entry
    r = place_limit(token, key, side, entry, qty)
    if "error" in r:
        log("ERROR", f"Entry failed → {r['error']}")
        send_alert(f"❌ <b>ENTRY FAILED</b>\n{sym} {strk}{opt}\n{r['error']}")
        return

    eid = r.get("data", {}).get("order_id", "N/A")
    log("ORDER", f"✅ Entry placed | ID: {eid}")
    send_alert(f"✅ <b>ORDER PLACED</b>\n{side} {sym} {strk}{opt} @ ₹{entry}\nOrder ID: {eid}")

    # Wait for fill (5 min)
    log("INFO", "⏳ Waiting for fill …")
    filled = False
    for i in range(60):
        time.sleep(5)
        st = get_status(token, eid)
        log("INFO", f"  [{i+1}/60] {st}")
        if st == "complete":
            filled = True; break
        if st in ("cancelled", "rejected"):
            send_alert(f"❌ Order {st}\n{sym} {strk}{opt}")
            return

    if not filled:
        cancel(token, eid)
        send_alert(f"⏰ Not filled in 5 min — cancelled\n{sym} {strk}{opt}")
        return

    log("OK", f"✅ FILLED | {side} {sym} {strk}{opt} @ ₹{entry}")
    send_alert(f"🟢 <b>ENTRY FILLED</b>\n{side} {sym} {strk}{opt} @ ₹{entry}\nPlacing SL & Target …")

    # SL order
    sl_buf = round(sl * 0.98, 2)
    sr = place_sl(token, key, cs, sl, sl_buf, qty)
    sl_id = sr.get("data", {}).get("order_id") if "error" not in sr else None
    if sl_id:
        log("ORDER", f"✅ SL placed | ID: {sl_id}")
    else:
        log("ERROR", f"SL failed → {sr.get('error')}")
        send_alert(f"⚠️ <b>SL FAILED</b> — place manually @ ₹{sl}!\n{sym} {strk}{opt}")

    # Target order
    tr = place_target(token, key, cs, tgt, qty)
    tgt_id = tr.get("data", {}).get("order_id") if "error" not in tr else None
    if tgt_id:
        log("ORDER", f"✅ Target placed | ID: {tgt_id}")
    else:
        log("ERROR", f"Target failed → {tr.get('error')}")
        send_alert(f"⚠️ <b>TARGET FAILED</b> — place manually @ ₹{tgt}!\n{sym} {strk}{opt}")

    send_alert(
        f"📊 <b>POSITION OPEN</b>\n"
        f"{side} {sym} {strk}{opt}\n"
        f"Entry ₹{entry} | SL ₹{sl} | Target ₹{tgt}\n"
        f"Monitoring …"
    )

    log("INFO", "📊 Monitoring position …")

    # Monitor
    exit_reason = "TIMEOUT"
    for tick in range(4320):
        time.sleep(5)
        if sl_id and get_status(token, sl_id) == "complete":
            exit_reason = "SL_HIT"
            if tgt_id: cancel(token, tgt_id)
            break
        if tgt_id and get_status(token, tgt_id) == "complete":
            exit_reason = "TARGET_HIT"
            if sl_id: cancel(token, sl_id)
            break
        if tick % 60 == 0 and tick > 0:
            log("INFO", f"  Still monitoring … {tick//12} min elapsed")

    # Final alert
    if exit_reason == "TARGET_HIT":
        pnl = round((tgt - entry) * qty if side == "BUY" else (entry - tgt) * qty, 2)
        log("TARGET", f"🎯 TARGET HIT | P&L ≈ ₹{pnl}")
        send_alert(f"🎯 <b>TARGET HIT</b>\n{sym} {strk}{opt}\n₹{entry} → ₹{tgt}\nP&L: 🟢 ₹{pnl}")
    elif exit_reason == "SL_HIT":
        pnl = round((sl - entry) * qty if side == "BUY" else (entry - sl) * qty, 2)
        log("SL", f"🛑 SL HIT | P&L ≈ ₹{pnl}")
        send_alert(f"🛑 <b>STOP-LOSS HIT</b>\n{sym} {strk}{opt}\n₹{entry} → ₹{sl}\nP&L: 🔴 ₹{pnl}")
    else:
        send_alert(f"⏰ Monitor timeout\n{sym} {strk}{opt} — check manually")

# ═══════════════════════════════════════════════════════════════════
#  MAIN — Telethon userbot listens to channel
# ═══════════════════════════════════════════════════════════════════

active_trade = False

async def main():
    global active_trade

    # Validate config
    if not TELEGRAM_API_ID or not TELEGRAM_API_HASH:
        log("ERROR", "TELEGRAM_API_ID or TELEGRAM_API_HASH missing"); sys.exit(1)
    if not TELEGRAM_CHANNEL:
        log("ERROR", "TELEGRAM_CHANNEL missing"); sys.exit(1)

    # Get Upstox token before starting
    token = get_upstox_token()

    sep("═")
    print("\033[95m  TELEGRAM OPTIONS SIGNAL TRADER (USERBOT)\033[0m")
    print(f"  Channel : {TELEGRAM_CHANNEL}")
    print(f"  Product : {PRODUCT_TYPE}  |  Default Qty: {DEFAULT_QTY}")
    sep("═")

    # Start Telethon client — logs in as YOUR account
    client = TelegramClient("signal_session", TELEGRAM_API_ID, TELEGRAM_API_HASH)

    await client.start(phone=TELEGRAM_PHONE)
    log("OK", "✅ Telegram userbot logged in")
    log("TG", f"👂 Listening to channel: {TELEGRAM_CHANNEL}")
    log("TG", "Signal format:")
    log("TG", "  BUY AXISBANK 30 JUN 1340 CE at ₹24")
    log("TG", "  Target: ₹33")
    log("TG", "  Stoploss: ₹17.5")
    sep()

    send_alert(
        f"🤖 <b>Options Signal Trader ONLINE</b>\n"
        f"Listening: {TELEGRAM_CHANNEL}\n"
        f"Product: {PRODUCT_TYPE} | Qty: {DEFAULT_QTY}"
    )

    @client.on(events.NewMessage(chats=TELEGRAM_CHANNEL))
    async def handler(event):
        global active_trade
        text = event.message.message or ""

        if not text.strip():
            return

        log("TG", f"📩 New message: {text[:80]}")

        signal = parse_signal(text)

        if signal is None:
            return  # Not a trade signal

        if "error" in signal:
            log("WARN", f"Parse error → {signal['error']}")
            send_alert(f"⚠️ Could not parse signal:\n{signal['error']}\n\n{text[:200]}")
            return

        if active_trade:
            log("WARN", "Signal ignored — trade already active")
            send_alert(f"⚠️ Signal ignored — trade already running\n{text[:100]}")
            return

        active_trade = True
        try:
            # Run trade in executor so it doesn't block the event loop
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, execute_trade, signal, token)
        finally:
            active_trade = False

    log("INFO", "Running … Press Ctrl+C to stop")
    await client.run_until_disconnected()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        sep("═")
        log("INFO", "🛑 Stopped.")
        send_alert("🛑 Signal Trader stopped.")
        sep("═")