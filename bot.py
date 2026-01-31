print("DEBUG: Script started")
import os
import shutil
import asyncio
import time
import math
import pyzipper
import aiohttp
import img2pdf
from PIL import Image
from dotenv import load_dotenv

# Fix for Python 3.14 / Pyrogram event loop issue - MUST BE BEFORE PYROGRAM IMPORT
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import Client, filters, idle, errors
from pyrogram.types import Message, BotCommand, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery

# Import Config & DB
from config import Config
import database as db

# Load environment variables (kept for safety, but Config class is primary)
load_dotenv()

# Initialize DB
db.init_db()

app = Client(
    "zipper_bot", 
    api_id=Config.API_ID, 
    api_hash=Config.API_HASH, 
    bot_token=Config.BOT_TOKEN,
    plugins=dict(root="plugins") # Load plugins from plugins folder
)

# --- Queues ---
user_queues = {} # {user_id: asyncio.Queue}
user_workers = {} # {user_id: asyncio.Task}

# --- Middleware / Checks ---

async def check_user(client: Client, message: Message):
    if message.from_user:
        user_id = message.from_user.id
        username = message.from_user.username or "Unknown"
    elif message.sender_chat:
        user_id = message.sender_chat.id
        username = message.sender_chat.title or message.sender_chat.username or "Channel"
    else:
        return False
    
    # 1. Add to DB / Update
    db.add_user(user_id, username)
    
    # 2. Check Ban
    db_user = db.get_user(user_id)
    if db_user and db_user['banned']:
        return False

    # 3. Force Subscribe
    if Config.FORCE_SUB_CHANNEL:
        try:
            # Check if user is member
            await client.get_chat_member(Config.FORCE_SUB_CHANNEL, user.id)
        except errors.UserNotParticipant:
            # Invite Link
            try:
                chat = await client.get_chat(Config.FORCE_SUB_CHANNEL)
                link = chat.invite_link or f"https://t.me/{chat.username}"
            except:
                link = f"https://t.me/{Config.FORCE_SUB_CHANNEL}"
                
            await message.reply_text(
                "⚠️ **You must join our channel to use this bot!**",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("Join Channel", url=link)]
                ])
            )
            return False
        except Exception as e:
            print(f"Force Sub Error: {e}")
            # Fail open if error (e.g. bot not admin in channel)
            pass

    return True

async def check_quota_available(client, message, size_bytes, q_type="tg_in"):
    user_id = message.from_user.id if message.from_user else message.sender_chat.id
    db.check_reset_quota(user_id) # Daily Reset
    
    user = db.get_user(user_id)
    if not user: return False
    
    role = user['role']
    
    # Defaults
    used = 0
    limit = 0
    type_name = "Transfer"
    
    if q_type == "tg_in":
        used = user['ingress_used']
        limit = Config.QUOTA_TG_INPUT
        type_name = "File Upload (Sent to Bot)"
    elif q_type == "url":
        used = user['url_used']
        limit = Config.QUOTA_URL_INPUT
        type_name = "URL Download"
    else: # egress
        used = user['egress_used']
        limit = Config.QUOTA_TG_OUTPUT
        type_name = "Zip/PDF Output (Sent to You)"
        
    if role in ['pro', 'admin']:
        limit = Config.PRO_QUOTA
        
    if used + size_bytes > limit:
        remaining_mb = (limit - used) / (1024*1024)
        remaining_mb = max(0, remaining_mb)
        
        await message.reply_text(
            f"❌ **{type_name} Quota Exceeded!**\n\n"
            f"Your Plan: `{role.upper()}`\n"
            f"Remaining Today: `{remaining_mb:.2f} MB`\n\n"
            f"Type /pro to get Unlimited access."
        )
        return False
        
    return True

# --- Worker ---

async def download_worker(user_id):
    queue = user_queues.get(user_id)
    if not queue: return

    while True:
        try:
            # Wait 60s for new files
            message, status_msg = await asyncio.wait_for(queue.get(), timeout=60)
            
            # Start Download
            user_dir = os.path.join(Config.DOWNLOAD_DIR, str(user_id))
            if not os.path.exists(user_dir): os.makedirs(user_dir)

            file_size = message.document.file_size if message.document else (
                        message.video.file_size if message.video else (
                        message.audio.file_size if message.audio else (
                        message.photo.file_size if message.photo else 0)))

            # Check Quota (TG IN)
            client = app # Reference
            if not await check_quota_available(client, message, file_size, "tg_in"):
                 await status_msg.edit_text("❌ Download Cancelled: Quota Exceeded.")
                 queue.task_done()
                 continue

            await status_msg.edit_text("⬇️ Downloading...")
            start_time = time.time()

            try:
                await message.download(
                    os.path.join(user_dir, ""),
                    progress=progress_bar,
                    progress_args=(status_msg, start_time, "Down")
                )
                
                # Update Quota (TG IN)
                db.update_usage(user_id, file_size, "tg_in")
                
                await status_msg.edit_text("✅ Saved to Queue.")
            except Exception as e:
                await status_msg.edit_text(f"❌ Error: {e}")
            
            queue.task_done()
            
        except asyncio.TimeoutError:
            break
        except Exception as e:
            print(f"Worker Error: {e}")
            break
            
    # Cleanup
    if user_id in user_workers: del user_workers[user_id]
    if user_id in user_queues and queue.empty(): del user_queues[user_id]


# --- Helpers ---

def humanbytes(size):
    if not size: return "0 B"
    power = 2**10
    n = 0
    Dic_powerN = {0: ' ', 1: 'Ki', 2: 'Mi', 3: 'Gi', 4: 'Ti'}
    while size > power:
        size /= power
        n += 1
    return str(round(size, 2)) + " " + Dic_powerN[n] + 'B'

async def progress_bar(current, total, status_msg, start_time, action="Uploading"):
    now = time.time()
    diff = now - start_time
    if diff < 1: return
    
    percentage = current * 100 / total
    speed = current / diff
    elapsed_time = round(diff) * 1000
    time_to_completion = round((total - current) / speed) * 1000 if speed > 0 else 0
    estimated_total_time = elapsed_time + time_to_completion

    elapsed_str = time.strftime("%M:%S", time.gmtime(elapsed_time / 1000))
    estimated_str = time.strftime("%M:%S", time.gmtime(estimated_total_time / 1000))
    
    progress = "[{0}{1}] \n**Progress**: {2}%\n".format(
        ''.join(["●" for i in range(math.floor(percentage / 10))]),
        ''.join(["○" for i in range(10 - math.floor(percentage / 10))]),
        round(percentage, 2)
    )
    
    tmp = progress + "**{0}**: {1} of {2}\n**Speed**: {3}/s\n**Time**: {4}/{5}".format(
        action, humanbytes(current), humanbytes(total), humanbytes(speed),
        elapsed_str, estimated_str
    )
    try:
        await status_msg.edit_text(tmp)
    except:
        pass

# --- User Commands ---

@app.on_message(filters.command("start"))
async def start(client: Client, message: Message):
    if not await check_user(client, message): return
    
    await message.reply_text(
        "**🤖 Advanced File Zipper Bot**\n\n"
        "**User Actions:**\n"
        "`/list` - Show queue\n"
        "`/del <n>` - Delete file\n"
        "`/clear` - Clear queue\n"
        "`/zip [name] [pass]` - Create Zip\n"
        "`/pdf [name]` - Create PDF\n"
        "`/renameall [base]` - Rename files\n"
        "`/url <link>` - Download URL\n"
        "`/usage` - Check Quota\n"
        "`/pro` - Upgrade to Pro\n"
        "`/cancel` - Stop any running task (Upload/Zip/Export)\n\n"
        "**Infos:**\n"
        "`/how` - Help\n"
        "`/developer` - Contact Dev"
    )

@app.on_message(filters.command("pro"))
async def pro_command(client: Client, message: Message):
    await message.reply_text(
        "**💎 Upgrade to Pro**\n\n"
        "Unlock unlimited High-Speed quota and premium support!\n\n"
        "**Contact Admin:** [@sljohnwick](https://t.me/sljohnwick)"
    )

@app.on_message(filters.command("usage"))
async def usage_command(client: Client, message: Message):
    if not await check_user(client, message): return
    
    user_id = message.from_user.id if message.from_user else message.sender_chat.id
    db.check_reset_quota(user_id)
    user = db.get_user(user_id)
    
    if not user:
        await message.reply_text("Error loading profile.")
        return

    used_tg_in = user['ingress_used'] # Mapped to TG Input
    used_url = user['url_used']
    used_out = user['egress_used']
    role = user['role']
    
    limit_tg = Config.QUOTA_TG_INPUT if role == 'free' else "Unlimited"
    limit_url = Config.QUOTA_URL_INPUT if role == 'free' else "Unlimited"
    limit_out = Config.QUOTA_TG_OUTPUT if role == 'free' else "Unlimited"
    
    def fmt(val): return humanbytes(val) if isinstance(val, int) else val
    
    await message.reply_text(
        f"**📊 Usage Statistics**\n\n"
        f"👤 **User:** `{user['username']}`\n"
        f"🎖 **Plan:** `{role.upper()}`\n\n"
        f"📂 **File Uploads (You -> Bot):**\n"
        f"`{humanbytes(used_tg_in)} / {fmt(limit_tg)}`\n\n"
        f"🔗 **URL Downloads:**\n"
        f"`{humanbytes(used_url)} / {fmt(limit_url)}`\n\n"
        f"📦 **Zip/PDF Downloads (Bot -> You):**\n"
        f"`{humanbytes(used_out)} / {fmt(limit_out)}`"
    )

@app.on_message(filters.command("url"))
async def url_download(client: Client, message: Message):
    if not await check_user(client, message): return

    if len(message.command) < 2:
        await message.reply_text("Usage: `/url https://view.com/file.jpg`")
        return

    url = message.command[1]
    user_id = message.from_user.id if message.from_user else message.sender_chat.id # Int
    
    status_msg = await message.reply_text("⬇️ Checking URL...")
    start_time = time.time()
    
    try:
        async with aiohttp.ClientSession() as session:
            # HEAD Request for size check
            try:
                async with session.head(url) as head_resp:
                    size = int(head_resp.headers.get('content-length', 0))
                    if size > 0:
                        if not await check_quota_available(client, message, size, "url"):
                            await status_msg.edit_text("❌ Quota Exceeded (Pre-check).")
                            return
            except:
                pass # Some servers don't support HEAD or fail

            async with session.get(url) as resp:
                if resp.status != 200:
                    await status_msg.edit_text("❌ Failed to connect.")
                    return
                
                total_size = int(resp.headers.get('content-length', 0))
                
                # Double check if HEAD failed but GET returned size
                if total_size > 0:
                     if not await check_quota_available(client, message, total_size, "url"):
                        await status_msg.edit_text("❌ Quota Exceeded.")
                        return

                user_dir = os.path.join(Config.DOWNLOAD_DIR, str(user_id))
                if not os.path.exists(user_dir): os.makedirs(user_dir)
                
                filename = url.split("/")[-1].split("?")[0] or "downloaded_file"
                file_path = os.path.join(user_dir, filename)
                current_size = 0
                
                with open(file_path, 'wb') as f:
                    while True:
                        chunk = await resp.content.read(1024*1024)
                        if not chunk: break
                        f.write(chunk)
                        current_size += len(chunk)
                        if total_size > 0:
                            await progress_bar(current_size, total_size, status_msg, start_time, "Downloading URL")
        
        # Update Quota (URL)
        db.update_usage(user_id, current_size, "url")
        await status_msg.edit_text(f"✅ Downloaded: `{filename}`")
        
    except Exception as e:
        await status_msg.edit_text(f"❌ Error: {e}")

# Keep existing logic for Zip, PDF, Rename, List, Del, Clear
# Just add check_user to them

@app.on_message(filters.command("renameall"))
async def rename_all(client: Client, message: Message):
    if not await check_user(client, message): return
    if len(message.command) < 2:
        await message.reply_text("Usage: `/renameall MyFile`")
        return
    
    base_name = message.command[1]
    user_id = str(message.from_user.id if message.from_user else message.sender_chat.id)
    user_dir = os.path.join(Config.DOWNLOAD_DIR, user_id)
    
    if not os.path.exists(user_dir) or not os.listdir(user_dir):
        await message.reply_text("❌ Queue is empty.")
        return

    files = sorted(os.listdir(user_dir))
    count = 0
    for i, file in enumerate(files, 1):
        ext = os.path.splitext(file)[1]
        new_name = f"{base_name}_{i}{ext}"
        os.rename(os.path.join(user_dir, file), os.path.join(user_dir, new_name))
        count += 1
    
    await message.reply_text(f"✅ Renamed {count} files.")

@app.on_message(filters.command("pdf"))
async def convert_pdf(client: Client, message: Message):
    if not await check_user(client, message): return
    user_id = str(message.from_user.id if message.from_user else message.sender_chat.id)
    user_dir = os.path.join(Config.DOWNLOAD_DIR, user_id) # Using Config.DOWNLOAD_DIR
    
    pdf_name = message.command[1] if len(message.command) >= 2 else "Document"

    if not os.path.exists(user_dir) or not [f for f in os.listdir(user_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]:
        await message.reply_text("❌ No images in queue.")
        return

    files = [f for f in sorted(os.listdir(user_dir)) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
    # Calculate total size for Quota Check (Pre-check)
    total_size = sum(os.path.getsize(os.path.join(user_dir, f)) for f in files)
    if not await check_quota_available(client, message, total_size, "egress"):
        await message.reply_text("❌ Quota Exceeded! Not enough data left to create this PDF.")
        return

    status_msg = await message.reply_text("📄 Generating PDF...")
    pdf_path = os.path.join(Config.DOWNLOAD_DIR, f"{pdf_name}.pdf")
    
    try:
        img_paths = [os.path.join(user_dir, f) for f in files]
        with open(pdf_path, "wb") as f:
            f.write(img2pdf.convert(img_paths))
        
        # Check Quota again for actual output size (more accurate)
        pdf_size = os.path.getsize(pdf_path)
        # We already checked input size, which is roughly equal to PDF size. 
        # But let's be safe. If strict, check again. For now, we trust the pre-check to block obvious abuse.
        
        await status_msg.edit_text("📤 Uploading PDF...")
        start_time = time.time()
        thumb_path = img_paths[0] if img_paths else None

        await message.reply_document(
            document=pdf_path,
            caption=f"📄 **{pdf_name}.pdf** ({len(files)} pages)",
            thumb=thumb_path,
            progress=progress_bar,
            progress_args=(status_msg, start_time, "Uploading")
        )
        
        # Deduct Quota (Egress)
        db.update_usage(user_id, pdf_size, "egress")

        os.remove(pdf_path)
        shutil.rmtree(user_dir)
        await status_msg.delete()

    except Exception as e:
        await status_msg.edit_text(f"❌ PDF Error: {e}")

@app.on_message(filters.command("zip"))
async def zip_files_command(client: Client, message: Message):
    if not await check_user(client, message): return
    user_id = str(message.from_user.id if message.from_user else message.sender_chat.id)
    user_dir = os.path.join(Config.DOWNLOAD_DIR, user_id)
    
    if not os.path.exists(user_dir) or not os.listdir(user_dir):
        await message.reply_text("❌ Queue is empty.")
        return

    # Calculate total size for Quota Check (Pre-check)
    total_input_size = sum(os.path.getsize(os.path.join(user_dir, f)) for f in os.listdir(user_dir))
    if not await check_quota_available(client, message, total_input_size, "egress"):
       await message.reply_text("❌ Quota Exceeded! Not enough data to create this Archive.")
       return

    cmd_args = message.command
    zip_name = cmd_args[1] if len(cmd_args) >= 2 else "Archive"
    password = cmd_args[2] if len(cmd_args) >= 3 else None

    status_msg = await message.reply_text(f"🗜️ Zipping `{zip_name}.zip`...")

    thumb_path = None
    for f in sorted(os.listdir(user_dir)):
        if f.lower().endswith(('.jpg', '.jpeg', '.png')):
            thumb_path = os.path.join(user_dir, f)
            break

    # Encapsulation
    temp_folder = os.path.join(user_dir, zip_name)
    counter = 1
    while os.path.exists(temp_folder):
        temp_folder = os.path.join(user_dir, f"{zip_name}_{counter}")
        counter += 1
    os.makedirs(temp_folder)

    for file in os.listdir(user_dir):
        if os.path.join(user_dir, file) == temp_folder: continue
        shutil.move(os.path.join(user_dir, file), temp_folder)

    zip_path = os.path.join(Config.DOWNLOAD_DIR, f"{zip_name}.zip")
    
    try:
        if password:
            with pyzipper.AESZipFile(zip_path, 'w', compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zf:
                zf.setpassword(password.encode('utf-8'))
                for root, dirs, files in os.walk(temp_folder):
                    for file in files:
                        zf.write(os.path.join(root, file), os.path.relpath(os.path.join(root, file), user_dir))
        else:
            with pyzipper.ZipFile(zip_path, 'w', compression=pyzipper.ZIP_DEFLATED) as zf:
                for root, dirs, files in os.walk(temp_folder):
                    for file in files:
                        zf.write(os.path.join(root, file), os.path.relpath(os.path.join(root, file), user_dir))

        await status_msg.edit_text("📤 Uploading...")
        start_time = time.time()
        
        await message.reply_document(
            document=zip_path,
            caption=f"📦 **{zip_name}.zip**\n🔐 Pass: `{password}`" if password else f"📦 **{zip_name}.zip**",
            thumb=thumb_path,
            progress=progress_bar,
            progress_args=(status_msg, start_time, "Uploading")
        )
        
        # Deduct Quota (Egress)
        zip_size = os.path.getsize(zip_path)
        db.update_usage(user_id, zip_size, "egress")
        
        await status_msg.delete()

    except Exception as e:
        await status_msg.edit_text(f"❌ Zip Error: {e}")
    finally:
        if os.path.exists(zip_path): os.remove(zip_path)
        if os.path.exists(user_dir): shutil.rmtree(user_dir)

@app.on_message(filters.command("list"))
async def list_queue(client: Client, message: Message):
    if not await check_user(client, message): return
    user_id = str(message.from_user.id if message.from_user else message.sender_chat.id)
    user_dir = os.path.join(Config.DOWNLOAD_DIR, user_id)
    if not os.path.exists(user_dir) or not os.listdir(user_dir):
        await message.reply_text("📂 Queue empty.")
        return
    text = "**📂 Queue:**\n"
    for i, f in enumerate(sorted(os.listdir(user_dir)), 1):
        text += f"{i}. `{f}`\n"
    await message.reply_text(text)

@app.on_message(filters.command("del"))
async def del_file(client: Client, message: Message):
    if not await check_user(client, message): return
    try:
        idx = int(message.command[1]) - 1
        user_id = message.from_user.id if message.from_user else message.sender_chat.id
        user_dir = os.path.join(Config.DOWNLOAD_DIR, str(user_id))
        files = sorted(os.listdir(user_dir))
        os.remove(os.path.join(user_dir, files[idx]))
        await message.reply_text("🗑️ Deleted.")
    except:
        await message.reply_text("❌ Error.")

@app.on_message(filters.command("clear"))
async def clear(client: Client, message: Message):
    if not await check_user(client, message): return
    user_id = message.from_user.id if message.from_user else message.sender_chat.id
    path = os.path.join(Config.DOWNLOAD_DIR, str(user_id))
    if os.path.exists(path): shutil.rmtree(path)
    await message.reply_text("🧹 Cleared!")

@app.on_message(filters.command("how"))
async def how_command(client: Client, message: Message):
    if not await check_user(client, message): return
    await message.reply_text(
        "**📚 How to Use Advanced File Zipper Bot**\n\n"
        "**1️⃣ Queuing Stage**\n"
        "Send any file (Photo, Video, Audio, Document) to the bot.\n"
        "- It will be added to your personal queue.\n"
        "- You can also use `/url <link>` to download files directly to your queue.\n"
        "- Use `/list` to see your current queue.\n"
        "- Use `/del <n>` to delete the nth file.\n"
        "- Use `/clear` to start over.\n\n"
        "**2️⃣ Processing Stage**\n"
        "Once your files are in the queue, you can:\n"
        "- **Rename All:** `/renameall <base_name>` (e.g., `/renameall Episode` -> Episode_1.mp4...)\n"
        "- **Create PDF:** `/pdf <name>` (Converts images in queue to a single PDF)\n"
        "- **Zip It:** `/zip <name> [password]` (Compresses all files into a ZIP)\n"
        "  - _Files are automatically put inside a folder named after the zip._\n\n"
        "**ℹ️ New Features:**\n"
        "- **Force Sub:** You must join our channel to use the bot.\n"
        "- **Smart Quota:** Free users get 1GB/day. Pro users are Unlimited.\n"
        "- **Broadcast:** Admins can now broadcast messages to all users."
    )

@app.on_message(filters.command("developer"))
async def developer_command(client: Client, message: Message):
    if not await check_user(client, message): return
    await message.reply_text(
        "**👨‍💻 Developer Information**\n\n"
        "**Name:** Sadisa Harshana\n"
        "**Telegram:** [sljohnwick](https://t.me/sljohnwick)\n"
    )

@app.on_message(filters.document | filters.photo | filters.video | filters.audio)
async def handle_files(client: Client, message: Message):
    if not await check_user(client, message): return
    
    user_id = message.from_user.id if message.from_user else message.sender_chat.id
    
    if user_id not in user_queues:
        user_queues[user_id] = asyncio.Queue()
    
    status = await message.reply_text(f"⏳ Added using Smart Queue (Pos: {user_queues[user_id].qsize() + 1})", quote=True)
    await user_queues[user_id].put((message, status))
    
    if user_id not in user_workers or user_workers[user_id].done():
        user_workers[user_id] = asyncio.create_task(download_worker(user_id))

async def main():
    print("INFO: Starting Bot...")
    await app.start()
    
    # Set Bot Commands - User asked for Admin commands at BOTTOM (or hidden)
    # Actually Telegram treats them all same list, but we can order them.
    # We will list standard commands first. Admin commands are usually not shown or shown at end.
    try:
        commands = [
            BotCommand("start", "Start Bot"),
            BotCommand("url", "Download from URL"),
            BotCommand("renameall", "Rename All"),
            BotCommand("pdf", "Images to PDF"),
            BotCommand("zip", "Make Zip"),
            BotCommand("list", "Show Queue"),
            BotCommand("del", "Delete File"),
            BotCommand("clear", "Clear Queue"),
            BotCommand("usage", "Check Quota"),
            BotCommand("pro", "Get Unlimited"),
            BotCommand("how", "Help"),
            BotCommand("developer", "Contact")
        ]
        # We can add admin commands here if we want them visible
        commands.append(BotCommand("addadmin", "(Admin) Promote User"))
        commands.append(BotCommand("addpro", "(Admin) Promote Pro"))
        commands.append(BotCommand("broadcast", "(Admin) Broadcast"))
        commands.append(BotCommand("stats", "(Admin) Stats"))
        
        await app.set_bot_commands(commands)
        print("INFO: Commands Set")
    except Exception as e:
        print(f"Warn: {e}")

    print("-----------------------------------------------------")
    print("Bot is running. Project Titan V2 Active.")
    print("-----------------------------------------------------")
    await idle()
    await app.stop()

@app.on_message(filters.command("cancel"))
async def cancel_command(client: Client, message: Message):
    if not await check_user(client, message): return
    user_id = message.from_user.id if message.from_user else message.sender_chat.id
    
    cancelled = False
    
    # 1. Check Admin State (Broadcast)
    from states import admin_states, broadcast_payloads
    if user_id in admin_states:
        del admin_states[user_id]
        if user_id in broadcast_payloads: del broadcast_payloads[user_id]
        await message.reply_text("❌ **Broadcast Cancelled.**")
        cancelled = True
    
    # 2. Check Active Task (Worker)
    if user_id in user_workers:
        task = user_workers[user_id]
        task.cancel()
        del user_workers[user_id]
        cancelled = True
        
    # 3. Check Queue
    if user_id in user_queues:
        queue = user_queues[user_id]
        while not queue.empty():
            try:
                queue.get_nowait()
                queue.task_done()
            except: break
        del user_queues[user_id]
        cancelled = True
        
    # 4. Cleanup Files
    user_dir = os.path.join(Config.DOWNLOAD_DIR, str(user_id))
    if os.path.exists(user_dir):
        try:
            shutil.rmtree(user_dir)
            cancelled = True
        except: pass
        
    if cancelled:
        await message.reply_text("✅ **All active tasks and states have been cancelled.**")
    else:
        await message.reply_text("❌ **Nothing to cancel.**")

if __name__ == "__main__":
    loop = asyncio.get_event_loop()
    loop.run_until_complete(main())
