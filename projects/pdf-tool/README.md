# 运输单 PDF 汇总工具（Web 版）

网页版运输单处理系统：在页面选择存放 PDF 的文件夹，自动合并、提取字段、生成 Excel，点击下载。

线上地址：`/pdf-tool/`（需先登录工作平台）

## 架构

- 前端：`index.html`，用 `<input webkitdirectory>` 选文件夹，复用平台登录 token（`bbj_auth_token`）
- 后端：`app.py`，Flask 服务，端口 5002，读取平台同一个 `.secret_key` 校验 token
- nginx：`/pdf-tool/` 静态页，`/pdf-api/` 反代到 5002
- 处理逻辑移植自 `projects/pdf-order-summary/main.py`，输出列顺序完全一致

## 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/pdf-api/health` | 健康检查 |
| POST | `/pdf-api/process` | 上传 PDF 文件列表（multipart，字段名 files），返回 job_id |
| GET | `/pdf-api/result/<job_id>` | 轮询状态：processing / done / error |
| GET | `/pdf-api/download/<job_id>` | 下载生成的 Excel |

处理异步执行，前端上传后轮询 result，完成后显示下载按钮。结果文件保留 1 小时。

## 部署

```bash
pip install -r requirements.txt
export PDF_DATA_DIR=/opt/web-repo/pdf-data
gunicorn --bind 127.0.0.1:5002 --workers 2 --timeout 120 wsgi:app
```

## 说明

- 密钥安全：不硬编码任何 AK；鉴权复用平台 token。
- 单元格写入前过滤了 openpyxl 不接受的控制字符，避免真实单据里的异常字符导致处理失败。
- 数据清洗（去引号/换行/方括号）用 openpyxl 直接实现，无需 pandas/numpy。
