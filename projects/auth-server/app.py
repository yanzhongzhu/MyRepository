# -*- coding: utf-8 -*-
"""
钵钵鸡工作平台 - 权限后端
Flask + SQLite + JWT + bcrypt

三级角色：
  owner  所有者（唯一，最高权限，账号不可被任何人改动）
  admin  系统管理员（较高权限，可管理普通用户与项目，不可任命管理员、不可动所有者）
  user   普通用户（只有使用权）
"""
import os
import sqlite3
import secrets
import functools
import datetime
from flask import Flask, request, jsonify, g
import bcrypt
import jwt

# ---------------- 配置 ----------------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("AUTH_DATA_DIR", BASE_DIR)
DB_PATH = os.path.join(DATA_DIR, "auth.db")
SECRET_FILE = os.path.join(DATA_DIR, ".secret_key")

# 持久化 secret，保证重启后 token 仍然有效
def load_secret():
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "r") as f:
            s = f.read().strip()
            if s:
                return s
    s = secrets.token_hex(32)
    with open(SECRET_FILE, "w") as f:
        f.write(s)
    return s

SECRET_KEY = os.environ.get("AUTH_SECRET_KEY") or load_secret()
TOKEN_TTL = 7 * 24 * 3600  # 7 天

app = Flask(__name__)

OWNER_USERNAME = "颜中柱"
ROLES = ("owner", "admin", "user")

# ---------------- 数据库 ----------------
def db():
    if "db" not in g:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db

@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn:
        conn.close()

def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            account TEXT DEFAULT '',
            disabled INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    # 迁移旧表：display_name -> account，保留数据
    cols = [r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()]
    if "display_name" in cols and "account" not in cols:
        # 关闭外键自动重指向，避免 projects 的外键跟 renamed 表跑掉
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("PRAGMA legacy_alter_table=ON")
        conn.execute("ALTER TABLE users RENAME TO users_old")
        conn.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user',
                account TEXT DEFAULT '',
                disabled INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        conn.execute("""INSERT INTO users(id,username,password_hash,role,account,disabled,created_at,updated_at)
                        SELECT id,username,password_hash,role,'',disabled,created_at,updated_at FROM users_old""")
        conn.execute("DROP TABLE users_old")
        conn.execute("PRAGMA legacy_alter_table=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.commit()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            cat TEXT DEFAULT '未分类',
            description TEXT DEFAULT '',
            icon TEXT DEFAULT '🚀',
            status TEXT DEFAULT 'active',
            color TEXT DEFAULT 'orange',
            link TEXT DEFAULT '',
            tags TEXT DEFAULT '[]',
            updated_at INTEGER NOT NULL,
            created_by INTEGER,
            FOREIGN KEY(created_by) REFERENCES users(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS audit_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor TEXT NOT NULL,
            action TEXT NOT NULL,
            target TEXT DEFAULT '',
            detail TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    # 可见性：项目 hidden 字段（1=隐藏：仅所有者与被直接授权者可见）
    pcols = [r[1] for r in conn.execute("PRAGMA table_info(projects)").fetchall()]
    if "hidden" not in pcols:
        conn.execute("ALTER TABLE projects ADD COLUMN hidden INTEGER NOT NULL DEFAULT 0")
    # 分类可见性（按分类名，hidden=1 表示整个分类隐藏）
    conn.execute("""
        CREATE TABLE IF NOT EXISTS category_settings (
            cat TEXT PRIMARY KEY,
            hidden INTEGER NOT NULL DEFAULT 0,
            updated_at TEXT NOT NULL
        )
    """)
    # 用户项目授权：kind='project' target=项目id；kind='category' target=分类名
    conn.execute("""
        CREATE TABLE IF NOT EXISTS project_grants (
            user_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            target TEXT NOT NULL,
            created_at TEXT NOT NULL,
            PRIMARY KEY (user_id, kind, target)
        )
    """)
    conn.commit()
    conn.close()

def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def audit(actor, action, target="", detail=""):
    db().execute(
        "INSERT INTO audit_log(actor,action,target,detail,created_at) VALUES(?,?,?,?,?)",
        (actor, action, target, detail, now_str()))

# ---------------- 工具 ----------------
def hash_pw(pw):
    return bcrypt.hashpw(pw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def check_pw(pw, hashed):
    try:
        return bcrypt.checkpw(pw.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False

def make_token(user):
    payload = {
        "uid": user["id"],
        "username": user["username"],
        "role": user["role"],
        "exp": datetime.datetime.utcnow() + datetime.timedelta(seconds=TOKEN_TTL),
        "iat": datetime.datetime.utcnow(),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

def valid_username(u):
    """用户名：2-32 位汉字、字母、数字、下划线"""
    import re
    return bool(re.fullmatch(r"[\u4e00-\u9fffA-Za-z0-9_]{2,32}", u))

def row_user(r):
    return {
        "id": r["id"], "username": r["username"], "role": r["role"],
        "account": r["account"] if "account" in r.keys() else "",
        "disabled": bool(r["disabled"]),
        "created_at": r["created_at"],
    }

def get_current_user():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None, None
    token = auth.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        return None, "登录已过期，请重新登录"
    except Exception:
        return None, "无效的登录凭证"
    u = db().execute("SELECT * FROM users WHERE id=?", (payload["uid"],)).fetchone()
    if not u:
        return None, "账号不存在"
    if u["disabled"]:
        return None, "账号已被禁用"
    return u, None

def require_auth(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        u, err = get_current_user()
        if err:
            return jsonify({"error": err}), 401
        g.current_user = u
        return fn(*a, **kw)
    return wrapper

def require_role(*roles):
    def deco(fn):
        @functools.wraps(fn)
        @require_auth
        def wrapper(*a, **kw):
            if g.current_user["role"] not in roles:
                return jsonify({"error": "权限不足"}), 403
            return fn(*a, **kw)
        return wrapper
    return deco

# ================= 认证 =================
def account_error(account, exclude_id=None):
    """校验账号（手机号）：必填、11 位手机号、唯一。返回错误信息或 None。"""
    account = str(account or "").strip()
    if not account:
        return "账号（手机号）不能为空"
    if len(account) != 11 or not account.isdigit() or not account.startswith("1"):
        return "账号需为 11 位手机号"
    row = db().execute("SELECT id FROM users WHERE account=?", (account,)).fetchone()
    if row and row["id"] != exclude_id:
        return "该手机号已被使用"
    return None

@app.post("/api/register")
def register():
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    account = str(data.get("account", "")).strip()
    # 所有者账号名保留，禁止注册
    if username == OWNER_USERNAME:
        return jsonify({"error": "该用户名已被保留"}), 400
    if not valid_username(username):
        return jsonify({"error": "用户名需为 2-32 位汉字、字母、数字或下划线"}), 400
    if len(password) < 6:
        return jsonify({"error": "密码至少 6 位"}), 400
    err = account_error(account)
    if err:
        return jsonify({"error": err}), 400
    if db().execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        return jsonify({"error": "用户名已存在"}), 409
    t = now_str()
    # 自助注册的用户默认处于「待启用」状态，需管理员启用后才能登录
    cur = db().execute(
        "INSERT INTO users(username,password_hash,role,account,disabled,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
        (username, hash_pw(password), "user", account, 1, t, t))
    db().commit()
    audit(username, "register", username, "自助注册为普通用户，待管理员启用")
    return jsonify({"ok": True, "message": "注册成功，请等待管理员审核通过后再登录", "pending": True}), 201

@app.post("/api/login")
def login():
    data = request.get_json(silent=True) or {}
    # 登录统一使用账号（手机号）；兼容旧字段 username
    account = str(data.get("account", data.get("username", ""))).strip()
    password = str(data.get("password", ""))
    u = db().execute("SELECT * FROM users WHERE account=? AND account!=''", (account,)).fetchone()
    # 安全兜底：所有者尚未绑定手机号时，允许用其真实用户名登录，避免把自己锁在外面。
    # 用户名从数据库动态读取，日后改名也不会把自己锁在外面。
    if not u:
        _owner = db().execute("SELECT * FROM users WHERE role='owner'").fetchone()
        if _owner and account and account == _owner["username"]:
            u = _owner
    if not u or not check_pw(password, u["password_hash"]):
        return jsonify({"error": "账号或密码错误"}), 401
    if u["disabled"]:
        return jsonify({"error": "账号尚未启用或已被停用，请联系管理员审核后再试"}), 403
    audit(u["username"], "login", detail="登录成功")
    return jsonify({"token": make_token(u), "user": row_user(u)})

@app.get("/api/me")
@require_auth
def me():
    return jsonify({"user": row_user(g.current_user)})

@app.put("/api/me")
@require_auth
def update_me():
    """编辑自己的账号（手机号）；用户名与角色不可自行改动"""
    data = request.get_json(silent=True) or {}
    account = str(data.get("account", "")).strip()
    u = g.current_user
    err = account_error(account, exclude_id=u["id"])
    if err:
        return jsonify({"error": err}), 400
    db().execute("UPDATE users SET account=?, updated_at=? WHERE id=?",
                 (account, now_str(), u["id"]))
    db().commit()
    audit(u["username"], "update_profile", u["username"], f"账号改为 {account}")
    return jsonify({"ok": True})

@app.post("/api/change-password")
@require_auth
def change_password():
    data = request.get_json(silent=True) or {}
    old = str(data.get("old_password", ""))
    new = str(data.get("new_password", ""))
    u = g.current_user
    if not check_pw(old, u["password_hash"]):
        return jsonify({"error": "原密码错误"}), 400
    if len(new) < 6:
        return jsonify({"error": "新密码至少 6 位"}), 400
    db().execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?",
                 (hash_pw(new), now_str(), u["id"]))
    db().commit()
    audit(u["username"], "change_password", u["username"], "修改自己的密码")
    return jsonify({"ok": True})

# ================= 用户管理 =================
@app.get("/api/users")
@require_role("owner", "admin")
def list_users():
    rows = db().execute("SELECT * FROM users ORDER BY id").fetchall()
    return jsonify({"users": [row_user(r) for r in rows]})

@app.post("/api/users")
@require_role("owner", "admin")
def create_user():
    """管理员/所有者主动创建用户。admin 只能建普通用户，owner 可建普通用户或管理员。"""
    data = request.get_json(silent=True) or {}
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    account = str(data.get("account", "")).strip()
    role = str(data.get("role", "user"))
    actor = g.current_user

    if username == OWNER_USERNAME:
        return jsonify({"error": "该用户名已被保留"}), 400
    if not valid_username(username):
        return jsonify({"error": "用户名需为 2-32 位汉字、字母、数字或下划线"}), 400
    if len(password) < 6:
        return jsonify({"error": "密码至少 6 位"}), 400
    if role not in ("user", "admin"):
        return jsonify({"error": "无效角色"}), 400
    # 不能创建所有者
    if role == "owner":
        return jsonify({"error": "不能创建所有者账号"}), 403
    # 管理员不能创建管理员
    if actor["role"] == "admin" and role == "admin":
        return jsonify({"error": "只有所有者能创建管理员"}), 403
    if db().execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
        return jsonify({"error": "用户名已存在"}), 409
    err = account_error(account)
    if err:
        return jsonify({"error": err}), 400

    t = now_str()
    cur = db().execute(
        "INSERT INTO users(username,password_hash,role,account,created_at,updated_at) VALUES(?,?,?,?,?,?)",
        (username, hash_pw(password), role, account, t, t))
    db().commit()
    audit(actor["username"], "create_user", username, f"创建用户，角色 {role}")
    return jsonify({"ok": True, "user": row_user(
        db().execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone())}), 201

@app.post("/api/users/<int:uid>/role")
@require_role("owner", "admin")
def set_role(uid):
    data = request.get_json(silent=True) or {}
    role = str(data.get("role", ""))
    actor = g.current_user
    target = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "用户不存在"}), 404
    if role not in ROLES:
        return jsonify({"error": "无效角色"}), 400

    # 铁律 1：任何人都不能改动所有者账号的角色
    if target["role"] == "owner" or target["username"] == OWNER_USERNAME:
        return jsonify({"error": "所有者账号不可被改动"}), 403
    # 铁律 2：不能把任何人提升为所有者
    if role == "owner":
        return jsonify({"error": "不能授予所有者权限"}), 403
    # 铁律 3：管理员不能任命管理员，只能管理普通用户
    if actor["role"] == "admin" and role == "admin":
        return jsonify({"error": "只有所有者能任命管理员"}), 403
    # 管理员不能操作其他管理员
    if actor["role"] == "admin" and target["role"] == "admin":
        return jsonify({"error": "无权操作管理员账号"}), 403

    db().execute("UPDATE users SET role=?, updated_at=? WHERE id=?", (role, now_str(), uid))
    db().commit()
    audit(actor["username"], "set_role", target["username"], f"角色改为 {role}")
    return jsonify({"ok": True})

@app.post("/api/users/<int:uid>/status")
@require_role("owner", "admin")
def set_status(uid):
    data = request.get_json(silent=True) or {}
    disabled = 1 if data.get("disabled") else 0
    actor = g.current_user
    target = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "用户不存在"}), 404
    if target["role"] == "owner" or target["username"] == OWNER_USERNAME:
        return jsonify({"error": "所有者账号不可被禁用"}), 403
    if actor["role"] == "admin" and target["role"] == "admin":
        return jsonify({"error": "无权操作管理员账号"}), 403

    db().execute("UPDATE users SET disabled=?, updated_at=? WHERE id=?", (disabled, now_str(), uid))
    db().commit()
    audit(actor["username"], "set_status", target["username"], "禁用" if disabled else "启用")
    return jsonify({"ok": True})

@app.delete("/api/users/<int:uid>")
@require_role("owner", "admin")
def delete_user(uid):
    actor = g.current_user
    target = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "用户不存在"}), 404
    if target["role"] == "owner" or target["username"] == OWNER_USERNAME:
        return jsonify({"error": "所有者账号不可被删除"}), 403
    if actor["role"] == "admin" and target["role"] == "admin":
        return jsonify({"error": "无权删除管理员账号"}), 403

    db().execute("DELETE FROM users WHERE id=?", (uid,))
    db().execute("DELETE FROM project_grants WHERE user_id=?", (uid,))
    db().commit()
    audit(actor["username"], "delete_user", target["username"], "删除用户")
    return jsonify({"ok": True})

@app.post("/api/users/<int:uid>/reset-password")
@require_role("owner")
def reset_password(uid):
    """仅所有者可重置他人密码"""
    data = request.get_json(silent=True) or {}
    new = str(data.get("new_password", ""))
    actor = g.current_user
    target = db().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        return jsonify({"error": "用户不存在"}), 404
    if target["role"] == "owner" or target["username"] == OWNER_USERNAME:
        return jsonify({"error": "请使用自己的密码修改功能"}), 403
    if len(new) < 6:
        return jsonify({"error": "新密码至少 6 位"}), 400
    db().execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?",
                 (hash_pw(new), now_str(), uid))
    db().commit()
    audit(actor["username"], "reset_password", target["username"], "重置密码")
    return jsonify({"ok": True})

# ================= 项目（共享数据，存在数据库） =================
# 可见性规则（方案 B：白名单式）
#  - owner 所有者：始终可见全部项目（包括隐藏项目与隐藏分类）
#  - admin 管理员：可见所有「开放」项目；隐藏项目 / 隐藏分类只在其被直接授权时可见
#  - user 普通用户：默认什么都看不到，只能看到被授权的项目或分类（分类授权=该分类下所有非隐藏项目）
#  - 项目被设为隐藏：除所有者外，只有被「直接授权该项目」的用户可见（分类授权不穿透隐藏项目）
#  - 分类被设为隐藏：该分类整体对未授权者不可见；被授权该分类（或直授项目）的用户可见
def row_project(r):
    import json
    return {
        "id": r["id"], "name": r["name"], "cat": r["cat"],
        "desc": r["description"], "icon": r["icon"], "status": r["status"],
        "color": r["color"], "link": r["link"],
        "tags": json.loads(r["tags"] or "[]"), "updated": r["updated_at"],
        "hidden": bool(r["hidden"]) if "hidden" in r.keys() else False,
        "created_by": r["created_by"] if "created_by" in r.keys() else None,
    }

def hidden_cats():
    return {r["cat"] for r in db().execute("SELECT cat FROM category_settings WHERE hidden=1").fetchall()}

def user_grants(uid):
    gp, gc = set(), set()
    for r in db().execute("SELECT kind,target FROM project_grants WHERE user_id=?", (uid,)).fetchall():
        if r["kind"] == "project":
            gp.add(r["target"])
        elif r["kind"] == "category":
            gc.add(r["target"])
    return gp, gc

def can_see_project(user, pr, hcats, gp, gc):
    """owner 全见；其余人（含 admin）一律按授权：直授项目 或（非隐藏项目且所属分类已授权）"""
    if user["role"] == "owner":
        return True
    cat = pr["cat"] or "未分类"
    if pr["hidden"]:
        return pr["id"] in gp
    if cat in hcats:
        return (pr["id"] in gp) or (cat in gc)
    return (pr["id"] in gp) or (cat in gc)

def visible_projects(user):
    rows = db().execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
    if user["role"] == "owner":
        return rows
    hcats = hidden_cats()
    gp, gc = user_grants(user["id"])
    return [r for r in rows if can_see_project(user, r, hcats, gp, gc)]

@app.get("/api/projects")
@require_auth
def list_projects():
    # owner 看全部；admin / user 一律只看授权给本人的项目
    return jsonify({"projects": [row_project(r) for r in visible_projects(g.current_user)]})

@app.post("/api/projects")
@require_role("owner", "admin")
def create_project():
    import json
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()
    if not name:
        return jsonify({"error": "项目名称不能为空"}), 400
    pid = "p" + secrets.token_hex(6)
    db().execute("""INSERT INTO projects(id,name,cat,description,icon,status,color,link,tags,updated_at,created_by,hidden)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                 (pid, name, str(data.get("cat", "未分类")), str(data.get("desc", "")),
                  str(data.get("icon", "🚀")), str(data.get("status", "active")),
                  str(data.get("color", "orange")), str(data.get("link", "")),
                  json.dumps(data.get("tags", []), ensure_ascii=False),
                  int(data.get("updated") or datetime.datetime.now().timestamp() * 1000),
                  g.current_user["id"], 1 if data.get("hidden") else 0))
    # 管理员的可见范围只来自授权：自己新建的项目自动直授给本人，否则建完自己也看不见
    if g.current_user["role"] == "admin":
        db().execute("INSERT OR IGNORE INTO project_grants(user_id,kind,target,created_at) VALUES(?,?,?,?)",
                     (g.current_user["id"], "project", pid, now_str()))
    db().commit()
    audit(g.current_user["username"], "create_project", name,
          "隐藏项目（仅授权可见）" if data.get("hidden") else "开放项目")
    return jsonify({"ok": True, "id": pid}), 201

@app.put("/api/projects/<pid>")
@require_role("owner", "admin")
def update_project(pid):
    import json
    data = request.get_json(silent=True) or {}
    p = db().execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        return jsonify({"error": "项目不存在"}), 404
    actor = g.current_user
    if actor["role"] != "owner" and p["id"] not in {r["id"] for r in visible_projects(actor)}:
        return jsonify({"error": "只能设置已授权给你的项目"}), 403
    hidden = 1 if data.get("hidden", p["hidden"]) else 0
    db().execute("""UPDATE projects SET name=?,cat=?,description=?,icon=?,status=?,color=?,link=?,tags=?,updated_at=?,hidden=?
                    WHERE id=?""",
                 (str(data.get("name", p["name"])),
                  str(data.get("cat", p["cat"])), str(data.get("desc", p["description"])),
                  str(data.get("icon", p["icon"])), str(data.get("status", p["status"])),
                  str(data.get("color", p["color"])), str(data.get("link", p["link"])),
                  json.dumps(data.get("tags", json.loads(p["tags"] or "[]")), ensure_ascii=False),
                  int(data.get("updated") or datetime.datetime.now().timestamp() * 1000), hidden, pid))
    # 管理员把项目设为隐藏后，分类授权不再覆盖它；自动直授给该管理员，避免本人也看不到
    if hidden and actor["role"] == "admin":
        db().execute("INSERT OR IGNORE INTO project_grants(user_id,kind,target,created_at) VALUES(?,?,?,?)",
                     (actor["id"], "project", pid, now_str()))
    db().commit()
    prune_categories()
    audit(actor["username"], "update_project", data.get("name", p["name"]),
          f"可见性：{'隐藏' if hidden else '开放'}")
    return jsonify({"ok": True})

@app.delete("/api/projects/<pid>")
@require_role("owner", "admin")
def delete_project(pid):
    p = db().execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
    if not p:
        return jsonify({"error": "项目不存在"}), 404
    actor = g.current_user
    if actor["role"] != "owner" and p["id"] not in {r["id"] for r in visible_projects(actor)}:
        return jsonify({"error": "只能删除已授权给你的项目"}), 403
    db().execute("DELETE FROM projects WHERE id=?", (pid,))
    db().execute("DELETE FROM project_grants WHERE kind='project' AND target=?", (pid,))
    db().commit()
    prune_categories()
    audit(g.current_user["username"], "delete_project", p["name"])
    return jsonify({"ok": True})

def prune_categories():
    """清理已不存在的分类的设置与授权，避免留下孤儿记录"""
    db().execute("DELETE FROM category_settings WHERE cat NOT IN (SELECT COALESCE(NULLIF(cat,''),'未分类') FROM projects)")
    db().execute("DELETE FROM project_grants WHERE kind='category' AND target NOT IN (SELECT COALESCE(NULLIF(cat,''),'未分类') FROM projects)")
    db().commit()

# ================= 可见性：分类开关 =================
@app.get("/api/categories")
@require_role("owner", "admin")
def list_categories():
    u = g.current_user
    rows = db().execute("SELECT cat, COUNT(*) AS n FROM projects GROUP BY cat").fetchall()
    out = [{"name": r["cat"] or "未分类", "count": r["n"], "hidden": (r["cat"] or "未分类") in hidden_cats()} for r in rows]
    if u["role"] != "owner":
        # 管理员只能看到/管理被授权给他的分类
        _, gc = user_grants(u["id"])
        out = [x for x in out if x["name"] in gc]
    out.sort(key=lambda x: x["name"])
    return jsonify({"categories": out})

@app.post("/api/categories/visibility")
@require_role("owner", "admin")
def set_category_visibility():
    data = request.get_json(silent=True) or {}
    cat = str(data.get("cat", "")).strip()
    hidden = 1 if data.get("hidden") else 0
    if not cat:
        return jsonify({"error": "分类名不能为空"}), 400
    actor = g.current_user
    if actor["role"] != "owner":
        _, gc = user_grants(actor["id"])
        if cat not in gc:
            return jsonify({"error": "只能设置已授权给你的分类"}), 403
    exists = db().execute("SELECT 1 FROM projects WHERE COALESCE(NULLIF(cat,''),'未分类')=?", (cat,)).fetchone()
    if not exists:
        return jsonify({"error": "分类不存在"}), 404
    db().execute("""INSERT INTO category_settings(cat,hidden,updated_at) VALUES(?,?,?)
                    ON CONFLICT(cat) DO UPDATE SET hidden=excluded.hidden, updated_at=excluded.updated_at""",
                 (cat, hidden, now_str()))
    db().commit()
    audit(g.current_user["username"], "set_category_visibility", cat, "隐藏分类" if hidden else "开放分类")
    return jsonify({"ok": True})

# ================= 可见性：用户项目授权 =================
def grant_target_ok(target):
    t = db().execute("SELECT * FROM users WHERE id=?", (target,)).fetchone()
    if not t:
        return None, (jsonify({"error": "用户不存在"}), 404)
    return t, None

@app.get("/api/users/<int:uid>/grants")
@require_role("owner", "admin")
def get_grants(uid):
    t, err = grant_target_ok(uid)
    if err:
        return err
    gp, gc = user_grants(uid)
    return jsonify({"projects": sorted(gp), "categories": sorted(gc), "role": t["role"]})

@app.put("/api/users/<int:uid>/grants")
@require_role("owner", "admin")
def set_grants(uid):
    t, err = grant_target_ok(uid)
    if err:
        return err
    actor = g.current_user
    if t["role"] == "owner":
        return jsonify({"error": "所有者始终可见全部项目，无需授权"}), 403
    if actor["role"] == "admin" and t["role"] == "admin":
        return jsonify({"error": "无权操作管理员账号"}), 403
    data = request.get_json(silent=True) or {}
    raw_p = data.get("projects") or []
    raw_c = data.get("categories") or []
    if not isinstance(raw_p, list) or not isinstance(raw_c, list):
        return jsonify({"error": "参数格式不正确"}), 400
    # 只保留仍然存在的项目/分类
    valid_p = {r["id"] for r in db().execute("SELECT id FROM projects").fetchall()}
    valid_c = {r["cat"] or "未分类" for r in db().execute("SELECT DISTINCT cat FROM projects").fetchall()}
    gps = sorted({str(x) for x in raw_p if str(x) in valid_p})
    gcs = sorted({str(x) for x in raw_c if str(x) in valid_c})
    # 管理员只能把自己拥有的权限授出去：分类必须本人已获授权；项目必须是本人当前可见的项目
    keep_p, keep_c = set(), set()
    if actor["role"] != "owner":
        _, agc = user_grants(actor["id"])
        bad_c = [c for c in gcs if c not in agc]
        if bad_c:
            return jsonify({"error": "只能分配已授权给你的分类：" + "、".join(bad_c)}), 403
        vis = {r["id"] for r in visible_projects(actor)}
        bad_p = [p for p in gps if p not in vis]
        if bad_p:
            return jsonify({"error": "只能分配已授权给你的项目"}), 403
        # 管理员无权管辖的既有授权（本人看不到的项目/未获授权的分类）原样保留，不因本次保存被清掉
        egp, egc = user_grants(uid)
        keep_p = {p for p in egp if p not in vis}
        keep_c = {c for c in egc if c not in agc}
    gps = sorted(set(gps) | keep_p)
    gcs = sorted(set(gcs) | keep_c)
    db().execute("DELETE FROM project_grants WHERE user_id=?", (uid,))
    ts = now_str()
    db().executemany("INSERT INTO project_grants(user_id,kind,target,created_at) VALUES(?,?,?,?)",
                     [(uid, "project", x, ts) for x in gps] + [(uid, "category", x, ts) for x in gcs])
    db().commit()
    audit(actor["username"], "set_grants", t["username"],
          f"项目 {len(gps)} 个，分类 {len(gcs)} 个")
    return jsonify({"ok": True, "projects": gps, "categories": gcs})

# ================= 审计日志 =================
@app.get("/api/audit")
@require_role("owner")
def audit_log():
    rows = db().execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify({"logs": [dict(r) for r in rows]})

# ================= 初始化所有者 =================
def ensure_owner():
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("SELECT id FROM users WHERE role='owner'").fetchone()
    if not row:
        pw = os.environ.get("OWNER_INIT_PASSWORD") or secrets.token_urlsafe(12)
        t = now_str()
        conn.execute("""INSERT INTO users(username,password_hash,role,account,created_at,updated_at)
                        VALUES(?,?,?,?,?,?)""",
                     (OWNER_USERNAME, hash_pw(pw), "owner", "", t, t))
        conn.commit()
        print("=== OWNER CREATED ===")
        print("username: owner")
        print("password:", pw)
        print("=====================")
    conn.close()

@app.get("/api/health")
def health():
    return jsonify({"ok": True, "service": "auth-server"})

# 启动时初始化
with app.app_context():
    init_db()
    ensure_owner()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5001, debug=False)
