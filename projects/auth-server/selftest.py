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
show("注册 alice", call("POST", "/api/register", body={"username": "alice", "password": "testpass1"}))
show("注册 bob",   call("POST", "/api/register", body={"username": "bob",   "password": "testpass2"}))

ot = token_for("owner")
at = token_for("alice")
bt = token_for("bob")

print("\n### 角色分配（所有者） ###")
show("owner 把 alice 设为 admin", call("POST", f"/api/users/{uid('alice')}/role", ot, {"role": "admin"}))

# 重新签发 alice 的 token 以带上 admin 角色
at = token_for("alice")

print("\n### 铁律验证 ###")
show("admin(alice) 想把 bob 设为 admin -> 拒绝", call("POST", f"/api/users/{uid('bob')}/role", at, {"role": "admin"}))
show("admin(alice) 想把 owner 降级 -> 拒绝", call("POST", f"/api/users/{uid('owner')}/role", at, {"role": "user"}))
show("owner 自己想设第二个 owner -> 拒绝", call("POST", f"/api/users/{uid('bob')}/role", ot, {"role": "owner"}))
show("owner 想删自己 -> 拒绝", call("DELETE", f"/api/users/{uid('owner')}", ot))
show("owner 想禁用自己 -> 拒绝", call("POST", f"/api/users/{uid('owner')}/status", ot, {"disabled": True}))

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
show("单字用户名 -> 拒绝", call("POST", "/api/register", body={"username":"王","password":"wang1234"}))

print("\n### 新增：管理员主动创建用户 ###")
show("admin(alice) 创建普通用户 carol（带手机号）", call("POST", "/api/users", at, {"username":"carol","account":"13600004444","password":"carol123","role":"user"}))
show("admin(alice) 想创建管理员 -> 拒绝", call("POST", "/api/users", at, {"username":"dave","password":"dave1234","role":"admin"}))
show("admin(alice) 想创建 owner -> 拒绝", call("POST", "/api/users", at, {"username":"eve","password":"eve12345","role":"owner"}))
show("owner 创建管理员 frank", call("POST", "/api/users", ot, {"username":"frank","password":"frank123","role":"admin"}))
show("owner 想创建 owner -> 拒绝", call("POST", "/api/users", ot, {"username":"grant","password":"grant123","role":"owner"}))

print("\n### 新增：改自己密码 ###")
show("bob 改自己密码（错原密码）", call("POST", "/api/change-password", bt, {"old_password":"wrong","new_password":"newpass1"}))

print("\nDONE")
