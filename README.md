# MyRepository

曾春的个人项目仓库 —— 所有项目集中管理，一个项目一个目录。

## 目录结构

```
MyRepository/
├── projects/              # 所有项目都放在这里，每个项目一个子目录
│   ├── profile/           # 个人主页（自我介绍页）
│   │   ├── index.html
│   │   └── avatar.svg
│   └── workbench/         # 工作平台（项目的统一入口与管理台）
│       └── index.html
├── .github/workflows/     # 自动部署脚本
└── README.md              # 本说明
```

## 如何新增一个项目

1. 在 `projects/` 下新建一个目录，例如 `projects/my-new-project/`
2. 把项目文件放进去，入口文件命名为 `index.html`
3. 更新本 README 的「项目清单」
4. 提交并推送，自动部署脚本会识别新目录并部署

## 项目清单

| 目录 | 项目 | 说明 | 在线地址 |
|------|------|------|----------|
| `projects/profile` | 个人主页 | 关于我、能力、经历与联系方式 | http://47.108.26.94:8080/profile/ |
| `projects/workbench` | 工作平台 | 所有项目的统一入口，可自行添加/管理项目 | http://47.108.26.94:8080/workbench/ |

## 本地数据说明

工作平台的项目数据保存在浏览器 localStorage 中（key: `bbj_workbench_projects_v1`），
不随代码提交。请定期在页面右上角导出 JSON 备份。

## 部署

`.github/workflows/deploy.yml` 会在推送到 `main` 后，把 `projects/` 下每个子目录
部署到服务器 `/opt/web-repo/<项目名>/`，并配置 nginx 访问路径。

需要在 GitHub 仓库 Settings → Secrets and variables → Actions 中配置：

- `SERVER_HOST`：服务器 IP
- `SERVER_USER`：SSH 用户
- `SERVER_SSH_KEY`：SSH 私钥
- `SERVER_PORT`：SSH 端口（可选，默认 22）
