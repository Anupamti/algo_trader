"""
Prints the latest messages from your Telegram channel.
Run: python check_latest.py
"""

import asyncio, os
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.tl.types import Channel

load_dotenv()

API_ID   = int(os.getenv("TELEGRAM_API_ID", "0"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "")
PHONE    = os.getenv("TELEGRAM_PHONE", "")
CHANNEL  = os.getenv("TELEGRAM_CHANNEL", "").strip()

async def main():
    client = TelegramClient("signal_session", API_ID, API_HASH)
    await client.start(phone=PHONE)

    # Build a clean numeric ID to match against
    target_id = None
    if CHANNEL.lstrip("-").isdigit():
        raw = abs(int(CHANNEL))
        # -1002127259353 → strip leading "100" → 2127259353
        s = str(raw)
        if s.startswith("100"):
            target_id = int(s[3:])
        else:
            target_id = raw

    print(f"\n🔍 Looking for channel ID: {target_id or CHANNEL}")

    found_dialog = None
    async for dialog in client.iter_dialogs():
        if not isinstance(dialog.entity, Channel):
            continue
        eid      = dialog.entity.id
        username = getattr(dialog.entity, "username", "") or ""

        if target_id and eid == target_id:
            found_dialog = dialog
            break
        if not target_id and username.lower() == CHANNEL.lstrip("@").lower():
            found_dialog = dialog
            break

    if not found_dialog:
        print(f"❌ Could not find channel '{CHANNEL}' in your dialogs.")
        print("   Make sure you are a member of the channel.")
        await client.disconnect()
        return

    print(f"✅ Found: {found_dialog.name}\n")
    print("─" * 60)

    # Use the dialog's input entity directly — avoids the cache miss
    async for msg in client.iter_messages(found_dialog.input_entity, limit=5):
        print(f"🕐 {msg.date.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"📩 {msg.text or '[image/media — no text]'}")
        print("─" * 60)

    await client.disconnect()

asyncio.run(main())