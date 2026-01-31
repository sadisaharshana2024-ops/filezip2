# 🤖 Advanced File Zipper Bot

A portable, powerful Telegram bot for zipping, converting, and managing files.

## 🚀 Quick Start (Local PC)

### Windows
1. Install [Python 3.11+](https://www.python.org/).
2. Fill in your API details in `.env`.
3. Double-click `start.bat`.

### Linux / macOS
1. Open terminal in this folder.
2. Run `chmod +x start.sh` (first time only).
3. Run `./start.sh`.

---

## ☁️ Cloud Deployment (Heroku)

1. Create a **Private** repository on GitHub.
2. Upload all files (except `.env` and `zipper.db`).
3. On Heroku:
   - Connect GitHub repo.
   - Add **Config Vars** in Settings (`API_ID`, `API_HASH`, `BOT_TOKEN`).
   - Enable the `worker` under **Resources**.

---

## 🛠 Configuration
The bot uses Environment Variables. You can set these in `.env` (local) or Config Vars (Heroku):
- `API_ID` / `API_HASH`: From [my.telegram.org](https://my.telegram.org).
- `BOT_TOKEN`: From [@BotFather](https://t.me/BotFather).
- `ADMINS`: Comma-separated user IDs.
- `FORCE_SUB_CHANNEL`: Username of the channel to join.

---

## 🔄 How to Update

### 1. Update your code
Make your changes here in VS Code or any editor.

### 2. Push to GitHub
Upload the new files to your GitHub repository.

### 3. Deploy on Heroku
If you enabled **Automatic Deploys**, it will update instantly!
If not:
- Go to the **Deploy** tab on Heroku.
- Click **Deploy Branch** again.
- The bot will restart with your new code automatically.

---

## 📂 How to Upload to GitHub (A-Z)

### Option 1: Using the Website (Easiest)
1. Open your repository on [GitHub.com](https://github.com/).
2. Click the **Add file** button -> **Upload files**.
3. **Drag and drop** the files from your computer (e.g., `bot.py`, `plugins/admin.py`) into the box.
4. Scroll down and click **Commit changes**.

### Option 2: Using the Terminal (Fastest)
1. Open your terminal in this folder.
2. Run these 3 commands:
   ```bash
   git add .
   git commit -m "Updated bot"
   git push origin main
   ```
