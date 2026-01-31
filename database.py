import sqlite3
import time
from datetime import datetime

DB_NAME = "zipper.db"

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    # Schema: ingress_used (now TG Input), egress_used (TG Output), url_used (New)
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            role TEXT DEFAULT 'free',
            bandwidth_used INTEGER DEFAULT 0,
            ingress_used INTEGER DEFAULT 0,
            egress_used INTEGER DEFAULT 0,
            url_used INTEGER DEFAULT 0,
            last_reset_date TEXT,
            banned INTEGER DEFAULT 0,
            joined_date INTEGER
        )
    ''')
    # Migration
    try:
        c.execute("ALTER TABLE users ADD COLUMN ingress_used INTEGER DEFAULT 0") # Reuse as TG Input
        c.execute("ALTER TABLE users ADD COLUMN egress_used INTEGER DEFAULT 0")  # Reuse as TG Output
        c.execute("ALTER TABLE users ADD COLUMN url_used INTEGER DEFAULT 0")     # New URL Input
    except:
        pass 
        
    conn.commit()
    conn.close()

def get_connection():
    return sqlite3.connect(DB_NAME)

def add_user(user_id, username):
    conn = get_connection()
    c = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    now_ts = int(time.time())
    
    try:
        c.execute("INSERT OR IGNORE INTO users (user_id, username, role, ingress_used, egress_used, url_used, last_reset_date, banned, joined_date) VALUES (?, ?, 'free', 0, 0, 0, ?, 0, ?)", 
                  (user_id, username, today, now_ts))
        c.execute("UPDATE users SET username = ? WHERE user_id = ?", (username, user_id))
        conn.commit()
    except Exception as e:
        print(f"DB Error (add_user): {e}")
    finally:
        conn.close()

def get_user(user_id):
    conn = get_connection()
    conn.row_factory = sqlite3.Row
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = c.fetchone()
    conn.close()
    
    if user:
        # Handle cases where column might not exist if migration failed subtly (unlikely with try/except)
        # Using dict access with fallback or just mapping
        u_dict = dict(user)
        return {
            "user_id": u_dict["user_id"],
            "username": u_dict["username"],
            "role": u_dict["role"],
            "ingress_used": u_dict.get("ingress_used", 0), # TG Input
            "egress_used": u_dict.get("egress_used", 0),   # TG Output
            "url_used": u_dict.get("url_used", 0),         # URL Input
            "last_reset_date": u_dict["last_reset_date"],
            "banned": bool(u_dict["banned"]),
        }
    return None

def update_usage(user_id, usage_bytes, type="tg_in"):
    conn = get_connection()
    c = conn.cursor()
    if type == "tg_in":
        c.execute("UPDATE users SET ingress_used = ingress_used + ? WHERE user_id = ?", (usage_bytes, user_id))
    elif type == "url":
        c.execute("UPDATE users SET url_used = url_used + ? WHERE user_id = ?", (usage_bytes, user_id))
    else: # egress / tg_out
        c.execute("UPDATE users SET egress_used = egress_used + ? WHERE user_id = ?", (usage_bytes, user_id))
    conn.commit()
    conn.close()

def set_role(target_id, role):
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE users SET role = ? WHERE user_id = ?", (role, target_id))
    c.execute("UPDATE users SET role = ? WHERE username = ?", (role, str(target_id).replace("@", "")))
    conn.commit()
    return c.rowcount > 0

def ban_user(target_id, ban_status=True):
    conn = get_connection()
    c = conn.cursor()
    val = 1 if ban_status else 0
    c.execute("UPDATE users SET banned = ? WHERE user_id = ?", (val, target_id))
    conn.commit()
    conn.close()

def check_reset_quota(user_id):
    conn = get_connection()
    c = conn.cursor()
    user = c.execute("SELECT last_reset_date FROM users WHERE user_id = ?", (user_id,)).fetchone()
    if not user:
        conn.close()
        return
        
    last_date = user[0]
    today = datetime.now().strftime("%Y-%m-%d")
    
    if last_date != today:
        # Reset all 3
        c.execute("UPDATE users SET ingress_used = 0, egress_used = 0, url_used = 0, last_reset_date = ? WHERE user_id = ?", (today, user_id))
        conn.commit()
    
    conn.close()

def get_all_users_count():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    count = c.fetchone()[0]
    conn.close()
    return count

def get_all_user_ids():
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT user_id FROM users")
    ids = [row[0] for row in c.fetchall()]
    conn.close()
    return ids
