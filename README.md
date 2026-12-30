# MyRepository

曾春的个人项目仓库 —— 所有项目集中管理，一个项目一个目录。

## 目录结构

```
MyRepository/
├── projects/                  # 所有项目都放在这里，每个项目一个子目录
│   ├── profile/               # 个人主页（自我介绍页）
│   ├── workbench/             # 工作平台（带三级权限的项目入口与管理台）
│   ├── auth-server/           # 权限后端（Flask + SQLite + JWT）
│   ├── pdf-tool/              # 运输单 PDF 汇总工具
│   ├── merge-files/           # 表格合并工具（多文件合成一个 Sheet）
│   ├── box-optimizer/         # 郎酒装箱优化工具（24 方案比选）
│   └── composite-entry/       # 复合材料录单工具（Word通知单→Excel）
├── .github/workflows/         # 自动部署脚本
└── README.md                  # 本说明
```

## 项目清单

| 目录 | 项目 | 在线地址 |
|------|------|----------|
| `projects/profile` | 个人主页 | http://47.108.26.94:8080/profile/ |
| `projects/workbench` | 工作平台（需登录） | http://47.108.26.94:8080/workbench/ |
| `projects/auth-server` | 权限后端 API | http://47.108.26.94:8080/api/health |
| `projects/pdf-tool` | 运输单 PDF 汇总工具 | http://47.108.26.94:8080/pdf-tool/ |
| `projects/merge-files` | 表格合并工具 | http://47.108.26.94:8080/merge-files/ |
| `projects/box-optimizer` | 郎酒装箱优化工具 | http://47.108.26.94:8080/box-optimizer/ |
| `projects/composite-entry` | 复合材料录单工具 | http://47.108.26.94:8080/composite-entry/ |

## 工作平台权限模型（三级）

| 角色 | 权限 | 谁能任命 |
|------|------|----------|
| **owner 所有者** | 最高权限，管理一切；账号被代码层锁死，任何人无法改动/降级/删除 | 系统内置，唯一 |
| **admin 系统管理员** | 较高权限，可管理普通用户与所有项目，可接手权限控制 | 仅所有者 |
| **user 普通用户** | 只有使用权，浏览/打开项目，不能改项目或权限 | 自助注册，或管理员/所有者指定 |

铁律：所有者账号不可被除自己外的任何人改动；管理员不能任命管理员、不能动所有者和其它管理员账号。

可见性（白名单式）：普通用户与管理员登录后默认都看不到任何项目，需由所有者（普通用户也可由管理员用自己拥有的权限）在「用户管理 → 项目权限」里勾选可见的分类或单个项目；项目与整个分类都可设为「隐藏」，隐藏后除所有者外仅被直接授权的用户可见；管理员只能对自己被授权的项目/分类做隐藏/打开设置和权限分配。

初始所有者账号：`owner`（首次启动自动生成密码，见 auth-server/README.md）。

## 如何新增一个项目

1. 在 `projects/` 下新建目录，例如 `projects/my-new-project/`，入口文件命名 `index.html`
2. 更新本 README 的项目清单
3. 提交推送；静态项目由自动部署脚本处理，后端项目参考 auth-server 的部署方式

## 部署

- 静态站点：`.github/workflows/deploy.yml` 推送到 `main` 后部署 `projects/` 各子目录到 `/opt/web-repo/<项目名>/`
- 后端服务：见 `projects/auth-server/README.md`
- 统一走 8080 nginx 网关；API 通过 `/api/` 反代到本地 5001

GitHub Actions 部署需在仓库 Settings → Secrets and variables → Actions 配置：
`SERVER_HOST` / `SERVER_USER` / `SERVER_SSH_KEY` / `SERVER_PORT`（可选）。
