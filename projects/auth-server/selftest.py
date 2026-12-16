# -*- coding: utf-8 -*-
"""端到端自测：从 DB 读用户并用内部 SECRET 签发 token，走 8080 网关验证三级权限铁律。"""
import sys, os, json, sqlite3, datetime
import urllib.request, urllib.error
import jwt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as A

B = "http://127.0.0.1:8080"

def token_for(username):
    conn = sqlite3.connect(A.DB_PATH)
    conn.row_factory = sqlite3.Row
    r = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    payload = {"uid": r["id"], "username": r["username"], "role": r["role"],
               "exp": datetime.datetime.utcnow() + datetime.timedelta(days=1)}
    return jwt.encode(payload, A.SECRET_KEY, algorithm="HS256")

def call(method, path, token=None, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(B + path, data=data, method=method)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())

def show(label, resp):
    code, payload = resp
    print(f"[{code}] {label}: {str(payload)[:150]}")
    return code

def uid(username):
    conn = sqlite3.connect(A.DB_PATH)
    r = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    return r[0] if r else None

print("### 准备用户 ###")
show("注册 alice", call("POST", "/api/register", body={"username": "alice", "account": "13800002222", "password": "testpass1"}))
show("注册 bob",   call("POST", "/api/register", body={"username": "bob",   "account": "13800003333", "password": "testpass2"}))

print("\n### 注册待启用拦截 ###")
show("未启用 alice 登录 -> 应拒绝", call("POST", "/api/login", body={"account":"13800002222","password":"testpass1"}))
# 用 owner 启用 alice / bob（模拟管理员审核）
_ot0 = token_for("颜中柱")
show("owner 启用 alice", call("POST", f"/api/users/{uid('alice')}/status", _ot0, {"disabled": False}))
show("owner 启用 bob", call("POST", f"/api/users/{uid('bob')}/status", _ot0, {"disabled": False}))

print("\n### 手机号登录（启用后） ###")
show("手机号登录 alice -> 成功", call("POST", "/api/login", body={"account":"13800002222","password":"testpass1"}))
show("手机号登录 bob -> 成功", call("POST", "/api/login", body={"account":"13800003333","password":"testpass2"}))
show("用户名登录 alice -> 应失败", call("POST", "/api/login", body={"account":"alice","password":"testpass1"}))
show("错误密码 -> 应失败", call("POST", "/api/login", body={"account":"13800002222","password":"wrongpass"}))
show("重复手机号注册 -> 应拒绝", call("POST", "/api/register", body={"username":"dup","account":"13800002222","password":"dup12345"}))
# owner 兜底登录：临时替换密码哈希验证接口，测完恢复（脚本里不出现明文密码）
_conn = sqlite3.connect(A.DB_PATH)
_orig_hash = _conn.execute("SELECT password_hash FROM users WHERE role='owner'").fetchone()[0]
_conn.execute("UPDATE users SET password_hash=? WHERE role='owner'", (A.hash_pw("__selftest_pw__"),))
_conn.commit(); _conn.close()
try:
    show("owner 用户名兜底登录 -> 成功", call("POST", "/api/login", body={"account":"颜中柱","password":"__selftest_pw__"}))
    show("owner 空账号登录 -> 应失败", call("POST", "/api/login", body={"account":"","password":"__selftest_pw__"}))
finally:
    _conn = sqlite3.connect(A.DB_PATH)
    _conn.execute("UPDATE users SET password_hash=? WHERE role='owner'", (_orig_hash,))
    _conn.commit(); _conn.close()

ot = token_for("颜中柱")
at = token_for("alice")
bt = token_for("bob")

print("\n### 角色分配（所有者） ###")
show("owner 把 alice 设为 admin", call("POST", f"/api/users/{uid('alice')}/role", ot, {"role": "admin"}))

# 重新签发 alice 的 token 以带上 admin 角色
at = token_for("alice")

print("\n### 铁律验证 ###")
show("admin(alice) 想把 bob 设为 admin -> 拒绝", call("POST", f"/api/users/{uid('bob')}/role", at, {"role": "admin"}))
show("admin(alice) 想把 owner 降级 -> 拒绝", call("POST", f"/api/users/{uid('颜中柱')}/role", at, {"role": "user"}))
show("owner 自己想设第二个 owner -> 拒绝", call("POST", f"/api/users/{uid('bob')}/role", ot, {"role": "owner"}))
show("owner 想删自己 -> 拒绝", call("DELETE", f"/api/users/{uid('颜中柱')}", ot))
show("owner 想禁用自己 -> 拒绝", call("POST", f"/api/users/{uid('颜中柱')}/status", ot, {"disabled": True}))

print("\n### 管理员正常权限 ###")
show("admin(alice) 把 bob 设为 admin -> 应由 owner 做, 这里测 admin 管普通用户: 禁用 bob", call("POST", f"/api/users/{uid('bob')}/status", at, {"disabled": True}))
show("admin(alice) 启用 bob", call("POST", f"/api/users/{uid('bob')}/status", at, {"disabled": False}))

print("\n### 普通用户权限边界 ###")
show("普通用户 bob 读取用户列表 -> 拒绝", call("GET", "/api/users", bt))
show("普通用户 bob 创建项目 -> 拒绝", call("POST", "/api/projects", bt, {"name": "hack"}))
show("普通用户 bob 读取项目列表 -> 允许", call("GET", "/api/projects", bt))

print("\n### 项目 CRUD（管理员） ###")
code, resp = call("POST", "/api/projects", at, {"name": "测试项目", "cat": "测试", "icon": "🧪"})
pid = resp.get("id", "")
print(f"[{code}] 创建项目 id={pid}")
show("管理员改项目", call("PUT", f"/api/projects/{pid}", at, {"name": "测试项目改"}))
show("删除项目", call("DELETE", f"/api/projects/{pid}", at))

print("\n### 审计日志（仅 owner） ###")
show("owner 读审计日志", call("GET", "/api/audit", ot))
show("admin 读审计日志 -> 拒绝", call("GET", "/api/audit", at))

print("\n### 新增：编辑自己账号（手机号） ###")
show("bob 改自己账号", call("PUT", "/api/me", bt, {"account": "13800001111"}))

print("\n### 新增：汉字用户名 + 账号字段 ###")
show("owner 创建汉字用户名用户", call("POST", "/api/users", ot, {"username":"张三","account":"13900002222","password":"zhang123","role":"user"}))
show("注册汉字用户名", call("POST", "/api/register", body={"username":"李四","account":"13700003333","password":"lisi1234"}))
show("单字用户名 -> 拒绝", call("POST", "/api/register", body={"username":"王","account":"13700004444","password":"wang1234"}))
show("非法手机号注册 -> 拒绝", call("POST", "/api/register", body={"username":"陈六","account":"12345","password":"chen1234"}))

print("\n### 新增：管理员主动创建用户 ###")
show("admin(alice) 创建普通用户 carol（带手机号）", call("POST", "/api/users", at, {"username":"carol","account":"13600004444","password":"carol123","role":"user"}))
show("admin(alice) 想创建管理员 -> 拒绝", call("POST", "/api/users", at, {"username":"dave","account":"13500006666","password":"dave1234","role":"admin"}))
show("admin(alice) 想创建 owner -> 拒绝", call("POST", "/api/users", at, {"username":"eve","account":"13500007777","password":"eve12345","role":"owner"}))
show("owner 创建管理员 frank", call("POST", "/api/users", ot, {"username":"frank","account":"13500005555","password":"frank123","role":"admin"}))
show("owner 想创建 owner -> 拒绝", call("POST", "/api/users", ot, {"username":"grant","account":"13500008888","password":"grant123","role":"owner"}))

print("\n### 新增：改自己密码 ###")
show("bob 改自己密码（错原密码）", call("POST", "/api/change-password", bt, {"old_password":"wrong","new_password":"newpass1"}))

print("\nDONE")
