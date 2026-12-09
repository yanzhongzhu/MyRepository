# Data Process Platform（数据处理平台 - 示例）

用于跑通「**写代码 → Git → GitHub → 服务器部署**」全流程的示例项目。
在此骨架上逐步整合物流 / 供应链场景的各类数据处理脚本（录单、轨迹分析、合并表格等）。

## 核心设计

| 设计点 | 说明 |
|---|---|
| 处理参数配置化 | 处理参数写在 `config/processing.yaml`，改配置即可改行为，代码零改动 |
| 处理器注册机制 | 新脚本 = 新建一个继承 `BaseProcessor` 的类 + 加 `@registry.register`，自动出现在接口列表 |
| 多用户 Web 访问 | FastAPI 服务，浏览器直接调用，供团队共享使用 |
| 容器化部署 | Docker + docker-compose，服务器一次安装、处处复用 |

## 目录结构

```
data-process-platform/
├── app/
│   ├── main.py              # 应用入口（FastAPI）
│   ├── config.py            # 环境变量配置
│   ├── routers/process.py   # 文件上传处理路由
│   └── processors/          # 处理器（可扩展，未来 15+ 脚本放这里）
│       ├── base.py          # 基类 + 注册表
│       └── csv_summary.py   # 示例：CSV 清洗 + 数值统计
├── config/processing.yaml   # ★ 处理参数配置中心（核心）
├── tests/                   # 接口冒烟测试
├── uploads/  outputs/       # 运行产物目录（不入库）
├── Dockerfile
└── docker-compose.yml
```

## 本地运行

```bash
python -m venv .venv
.venv/Scripts/activate        # Windows；Linux/macOS 用 source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

访问 http://127.0.0.1:8000 （自动生成接口文档：http://127.0.0.1:8000/docs）

## 接口说明

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/` | 健康检查 + 已注册处理器列表 |
| GET | `/api/processors` | 查看可用处理器及当前生效的配置参数 |
| POST | `/api/process/{processor_name}` | 上传文件并处理（multipart，字段名 `file`） |

示例调用：

```bash
curl -F "file=@demo.csv" http://127.0.0.1:8000/api/process/csv_summary
```

## Docker 运行（与服务器部署一致）

```bash
docker compose up -d --build
curl http://127.0.0.1:8000
```

## 如何新增一个处理脚本

1. 新建 `app/processors/your_biz.py`，继承 `BaseProcessor` 并实现 `process()`；
2. 类上标注 `@registry.register`，`name` 设为唯一标识；
3. 在 `app/processors/__init__.py` 里 import 该模块；
4. 在 `config/processing.yaml` 的 `processors` 下添加该名称及其参数；
5. 重启服务，前端/接口自动可用。

## 测试

```bash
pytest -q
```

## 部署到服务器（阿里云示例）

```bash
# 服务器上（首次）
ssh userdb@<服务器IP>
sudo apt update && sudo apt install -y docker.io docker-compose-v2
git clone https://github.com/<你的账号>/data-process-platform.git
cd data-process-platform
docker compose up -d --build

# 后续更新
cd data-process-platform && git pull && docker compose up -d --build
```
