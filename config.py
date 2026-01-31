import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    API_ID = int(os.getenv("API_ID", "0"))
    API_HASH = os.getenv("API_HASH")
    BOT_TOKEN = os.getenv("BOT_TOKEN")
    
    # Growth & Control
    # Channel ID for Force Sub (e.g., -100123456789) or Username (without @)
    FORCE_SUB_CHANNEL = os.getenv("FORCE_SUB_CHANNEL", "mpmprojects") 
    # Channel ID for Logs
    LOG_CHANNEL = int(os.getenv("LOG_CHANNEL", "0"))
    
    # Admins (Comma-separated IDs or Usernames)
    ADMIN_VARS = os.getenv("ADMINS", "1866380630,680608268,5979509375,sljohnwick")
    ADMINS = set()
    for x in ADMIN_VARS.split(","):
        x = x.strip().replace("@", "")
        if not x: continue
        if x.replace("-", "").isdigit(): 
            ADMINS.add(int(x))
        else: 
            ADMINS.add(x.lower()) # Store lowercase for easier comparison
    
    # Quota Settings (in bytes)
    QUOTA_TG_INPUT = int(os.getenv("QUOTA_TG_INPUT", 1 * 1024 * 1024 * 1024))
    QUOTA_URL_INPUT = int(os.getenv("QUOTA_URL_INPUT", 1 * 1024 * 1024 * 1024))
    QUOTA_TG_OUTPUT = int(os.getenv("QUOTA_TG_OUTPUT", 1 * 1024 * 1024 * 1024))
    PRO_QUOTA = float('inf')
    
    # Paths
    DOWNLOAD_DIR = "downloads"
