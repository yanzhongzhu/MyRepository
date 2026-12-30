# auth-server · 工作平台权限后端

Flask + SQLite + JWT + bcrypt 实现的三级权限系统。

## 用户字段

- **username 用户名**：2-32 位汉字/字母/数字/下划线，仅作显示标识，不可自行修改，**不用于登录**。
- **account 账号**：11 位手机号，必填且全库唯一，作为**登录凭据**；本人可在「编辑资料」里修改。
- 已移除原 display_name 显示名字段。

## 登录方式

统一用「账号（手机号）+ 密码」登录，用户名不再能登录。唯一例外：所有者尚未绑定手机号时，
可暂时用其真实用户名登录（代码层从数据库动态读取，防止改名或锁死），绑定手机号后即可用手机号登录。
当前所有者用户名为 `颜中柱`，已绑定手机号。所有者由 `role='owner'` 识别，改名不影响权限铁律。

## 项目 / 分类可见性与用户授权（白名单式）

- **项目可见性**：每个项目有 `hidden` 标记。开放（默认）= 被授权的用户可见；隐藏 = 除所有者外，只有被「直接授权该项目」的用户可见（分类授权不穿透隐藏项目）。所有人（含管理员）都看不到未授权的隐藏项目，只有 owner 始终可见全部。
- **分类可见性**：整个分类可设为隐藏（表 `category_settings`）。隐藏后该分类及其项目仅 owner 与被授权该分类（或直授项目）的用户可见。
- **用户授权**（表 `project_grants`）：owner/admin 在「用户管理 → 项目权限」里给用户勾选可见的分类或整个分类下的项目。
  - 普通用户（user）**默认看不到任何项目**，只能看到被授权的内容。
  - 管理员（admin）与普通用户一样默认看不到任何项目，只能看到被授权的内容；管理员只能对自己已获授权的项目/分类做隐藏/打开设置、编辑、删除，以及把自己拥有的权限分配给普通用户（不能打开未授权分类的隐藏，不能分配自己没有的项目/分类；自己新建的项目自动归属自己）。
  - 所有者（owner）始终全部可见，不能被授权、也无需授权。
  - 管理员不能改其他管理员的授权；授权范围只对普通用户开放给管理员。
- 可见性在服务端 `/api/projects` 过滤，前端只展示过滤后的结果。

## 三级角色

- **owner 所有者**：最高权限，可任命/撤销管理员、管理所有用户与项目、查看审计日志。
  所有者账号在代码层锁死：任何接口都不能改它的角色、不能禁用、不能删除、不能被降级，
  也不能把任何人提升为第二个 owner。
- **admin 系统管理员**：可管理普通用户（改角色为普通用户、禁用、删除、改密码需 owner）、
  可增删改项目；不能任命管理员、不能操作 owner 和其它 admin 账号。
- **user 普通用户**：只能浏览和打开项目，自助注册后即为此角色。
  - 自助注册的用户**默认处于「待启用」状态**，登录会被拦截并提示联系管理员；
    需 owner/admin 在「用户管理」中点「启用」后才能正常登录。管理员主动创建的用户不受此限制，创建即可用。

## 运行

```bash
pip install -r requirements.txt
export AUTH_DATA_DIR=/path/to/data   # 数据库与密钥存放目录，默认本项目目录
gunicorn --bind 127.0.0.1:5001 --workers 2 wsgi:app
```

首次启动会自动建库并生成 owner 账号，密码打印在控制台日志里。
如需指定初始密码：`export OWNER_INIT_PASSWORD='你的强密码'`。

## 服务器部署（当前线上）

- 代码目录：`/opt/web-repo/auth-server`
- 数据目录：`/opt/web-repo/auth-data`（auth.db + .secret_key）
- 进程：gunicorn 监听 127.0.0.1:5001
- nginx：8080 网关 `/api/` 反代到 5001
- 重启：在代码目录执行 `bash deploy.sh`

## 主要接口

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| POST | /api/register | 公开 | 注册为普通用户（默认待启用，需管理员启用后登录） |
| POST | /api/login | 公开 | 用账号(手机号)+密码登录，返回 JWT；owner 未绑手机号时可用用户名兜底 |
| GET | /api/me | 登录 | 当前用户信息 |
| PUT | /api/me | 登录 | 编辑自己的账号（手机号） |
| POST | /api/change-password | 登录 | 改自己密码 |
| GET | /api/users | owner/admin | 用户列表 |
| POST | /api/users | owner/admin | 新增用户（admin 只能建普通用户，owner 可建管理员） |
| POST | /api/users/\<id\>/role | owner/admin | 改角色 |
| POST | /api/users/\<id\>/status | owner/admin | 禁用/启用 |
| DELETE | /api/users/\<id\> | owner/admin | 删除用户 |
| POST | /api/users/\<id\>/reset-password | owner | 重置他人密码 |
| GET/POST/PUT/DELETE | /api/projects | 见代码 | 项目 CRUD（读=登录且按授权过滤，写=owner/admin 且 admin 只能操作被授权项目） |
| GET | /api/categories | owner/admin | 分类列表及隐藏状态（admin 只返回被授权的分类） |
| POST | /api/categories/visibility | owner/admin | 设置整个分类 开放/隐藏（admin 只能设置被授权的分类） |
| GET/PUT | /api/users/\<id\>/grants | owner/admin | 查询/覆盖保存某用户的项目与分类授权（不能操作 owner 与其他 admin；admin 只能分配自己拥有的权限，且不会清掉自己无权管辖的既有授权） |
| GET | /api/audit | owner | 审计日志 |

## 安全说明

- 密码用 bcrypt 加盐存储，不存明文。
- JWT 用持久化密钥签名，token 有效期 7 天。
- 所有管理接口在服务端做角色校验，前端隐藏按钮只是体验优化，不构成安全边界。
- 数据文件 auth.db 和 .secret_key 请勿提交到仓库。
