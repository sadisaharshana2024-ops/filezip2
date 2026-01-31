import os
import asyncio
from dotenv import load_dotenv

# Fix for Python 3.14 event loop MUST run before pyrogram import
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import Client

load_dotenv()

API_ID = os.getenv("API_ID")
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("BOT_TOKEN")

app = Client("test_bot", api_id=API_ID, api_hash=API_HASH, bot_token=BOT_TOKEN)

async def main():
    print("Attempting to connect...")
    try:
        await app.start()
        me = await app.get_me()
        print(f"SUCCESS! Connected as {me.first_name} (@{me.username})")
        await app.stop()
    except Exception as e:
        print(f"CONNECTION FAILED: {e}")

if __name__ == "__main__":
    asyncio.run(main())
