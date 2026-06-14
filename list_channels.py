"""
Lists all your Telegram channels/groups with IDs and usernames.
Run: python list_channels.py
"""

import asyncio, os
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.tl.types import Channel

load_dotenv()

API_ID   = int(os.getenv("TELEGRAM_API_ID", "0"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "")
PHONE    = os.getenv("TELEGRAM_PHONE", "")

async def main():
    client = TelegramClient("signal_session", API_ID, API_HASH)
    await client.start(phone=PHONE)

    print("\n📋 Your Telegram Channels & Groups\n")
    print(f"{'Name':<40} {'ID':<20} {'Username'}")
    print("─" * 80)

    async for dialog in client.iter_dialogs():
        if isinstance(dialog.entity, Channel):
            username = f"@{dialog.entity.username}" if dialog.entity.username else "private (no username)"
            print(f"{dialog.name:<40} {dialog.id:<20} {username}")

    print("\n✅ Copy the username (without @) or ID into your .env as TELEGRAM_CHANNEL")
    await client.disconnect()

asyncio.run(main())