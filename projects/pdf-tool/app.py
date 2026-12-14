# -*- coding: utf-8 -*-
"""
运输单 PDF 汇总 Web 后端

独立 Flask 服务，复用工作平台的登录 token（读取同一个 .secret_key）。
接口：
  GET  /api/health            健康检查
  POST /pdf-api/process       上传 PDF 文件列表，处理并生成 Excel，返回结果 token
  GET  /pdf-api/download/<t>  凭结果 token 下载生成的 Excel
  GET  /pdf-api/result/<t>    查询处理结果状态（供轮询）
"""
import os
import re
import json
import time
import secrets
import datetime
import threading
import warnings

# openpyxl 不接受的控制字符（0x00-0x1F，保留 \t \n \r）
ILLEGAL_CHAR_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def safe_cell(value):
    """清洗单元格值，去掉 openpyxl 不接受的控制字符。"""
    if isinstance(value, str):
        return ILLEGAL_CHAR_RE.sub("", value)
    return value

import jwt
from flask import Flask, request, jsonify, send_file, g
from werkzeug.utils import secure_filename

import openpyxl
import pdfplumber
from PyPDF2 import PdfMerger

warnings.filterwarnings("ignore")

# ---------- 配置 ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("PDF_DATA_DIR", "/opt/web-repo/pdf-data")
RESULT_DIR = os.path.join(DATA_DIR, "results")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
JOBS_DIR = os.path.join(DATA_DIR, "jobs")
SECRET_FILE = "/opt/web-repo/auth-data/.secret_key"
for _d in (RESULT_DIR, UPLOAD_DIR, JOBS_DIR):
    os.makedirs(_d, exist_ok=True)


def load_secret():
    if os.path.exists(SECRET_FILE):
        with open(SECRET_FILE, "r") as f:
            return f.read().strip()
    return os.environ.get("AUTH_SECRET_KEY", "")


SECRET_KEY = load_secret()

JOB_TTL = 3600  # 结果保留 1 小时

# 任务状态持久化到磁盘：gunicorn 多 worker 之间进程内存不共享，
# 若用内存 dict 保存任务，上传落 worker A、轮询落 worker B 就会报“任务不存在”。
# 这里每个任务一个 JSON 文件，所有 worker 共享，服务重启后也能继续下载。
def _job_file(job_id):
    # job_id 来自 token_urlsafe，仅 URL 安全字符，无路径穿越风险
    return os.path.join(JOBS_DIR, job_id + ".json")


def save_job(job_id, info):
    p = _job_file(job_id)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(info, f, ensure_ascii=False)
    os.replace(tmp, p)


def load_job(job_id):
    p = _job_file(job_id)
    if not os.path.exists(p):
        return None
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB


# ---------- 鉴权：复用平台 token ----------
def require_auth(fn):
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **kw):
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return jsonify({"error": "请先登录工作平台"}), 401
        token = auth.split(" ", 1)[1].strip()
        try:
            payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "登录已过期，请重新登录"}), 401
        except Exception:
            return jsonify({"error": "无效的登录凭证"}), 401
        g.user = payload
        return fn(*a, **kw)

    return wrapper


# ---------- 核心处理逻辑（移植自原脚本） ----------
def process_pdfs(pdf_paths, out_xlsx):
    """合并 PDF 并提取字段，生成 Excel。返回生成的文件路径。"""
    merged_pdf = os.path.join(UPLOAD_DIR, "merged_" + secrets.token_hex(6) + ".pdf")

    merger = PdfMerger()
    for p in pdf_paths:
        merger.append(p, import_outline=False)
    merger.write(merged_pdf)
    merger.close()

    try:
        with pdfplumber.open(merged_pdf) as pdf:
            workbook = openpyxl.Workbook()
            worksheet = workbook.active

            for num in range(0, len(pdf.pages)):
                page_one = pdf.pages[num]
                text = page_one.extract_text() or ""

                pattern = re.compile("运输单号 : (.+)")
                pattern1 = re.compile("收货方 : (.+)-")
                pattern2 = re.compile("收货地址 : (.+) 承运方代码")
                pattern3 = re.compile("收货方电话 : (.+) 收货方联系人")
                pattern4 = re.compile("收货方联系人 : (.+) 车牌号")
                pattern5 = re.compile("备注 : (.+)")
                pattern6 = re.compile("承运方 : (.+)")
                pattern7 = re.compile("发货仓库 : (.+) 发货")

                def cap(pat, default="[]"):
                    m = pat.findall(text)
                    return str(m) if m else default

                result = cap(pattern)
                r1 = pattern1.findall(text)
                if not r1:
                    p1b = re.compile("收货方 : (.+) 承运方")
                    result1 = str(p1b.findall(text))
                else:
                    result1 = str(r1)
                result2 = cap(pattern2)
                result3 = cap(pattern3)
                result4 = cap(pattern4)
                result5 = cap(pattern5)
                result6 = cap(pattern6)
                result7 = cap(pattern7)

                table_1 = page_one.extract_table()
                if not table_1:
                    continue
                col1 = table_1[0]
                row_excel = worksheet.max_row
                for i in range(0, len(table_1)):
                    data = table_1[i]
                    for j in range(0, len(col1)):
                        worksheet.cell(row_excel + i + 1, j + 9, safe_cell(data[j]))
                        row1 = worksheet.max_row
                        for col, val in enumerate(
                            [result, result1, result2, result3,
                             result4, result5, result6, result7], start=1
                        ):
                            worksheet.cell(row1, col).value = safe_cell(val)

            # 删除所有重复的表头行（每页都有一行"行号"表头，必须全部删掉）
            # 严格对齐源码：不加 break，边遍历边删
            for row in worksheet.iter_rows():
                if len(row) > 8 and row[8].value == "行号":
                    worksheet.delete_rows(idx=row[8].row)

            # 删除不需要的列（从后往前）
            for idx in (20, 17, 13, 12, 10):
                worksheet.delete_cols(idx=idx)

            headers = [
                "运输单号", "收货方", "收货地址", "收货方电话", "收货方联系人",
                "订单备注", "承运方", "发货仓库", "行号", "物料名称", "数量",
                "重量/吨", "货源地订单号", "外部单据号", "订单号", "带板",
                "托盘数量", "品种备注",
            ]
            for i, h in enumerate(headers):
                worksheet.cell(1, i + 1).value = h

            moves_right = [
                ("A", 20), ("H", 12), ("N", 8), ("O", 8), ("M", 11),
                ("G", 18), ("I", 17), ("B", 25), ("C", 25), ("J", 19),
                ("K", 19), ("L", 19), ("F", 26), ("R", 15), ("E", 29),
                ("D", 31), ("P", 20), ("Q", 20),
            ]
            for col, n in moves_right:
                worksheet.move_range(cell_range=f"{col}1:{col}500", rows=0, cols=n)
            moves_left = ["T", "U", "V", "W", "X", "Y", "Z", "AA", "AB",
                          "AC", "AD", "AH", "AG", "AE", "AF", "AI", "AJ", "AK"]
            for col in moves_left:
                worksheet.move_range(cell_range=f"{col}1:{col}500", rows=0, cols=-19)

            workbook.save(out_xlsx)

        # 数据清洗：严格照搬源码，用 pandas 重读重写
        # 这一步既去掉引号/换行/方括号，也把 "1"/"392.00" 这类文本还原成真正的数字
        import pandas as pd
        df = pd.DataFrame(pd.read_excel(out_xlsx))
        df1 = df.replace("'", "", regex=True)
        df1 = df1.replace("\n", "", regex=True)
        df1 = df1.replace("\\[", "", regex=True)
        df1 = df1.replace("\\]", "", regex=True)
        df1.to_excel(out_xlsx, index=False)
    finally:
        if os.path.exists(merged_pdf):
            os.remove(merged_pdf)

    return out_xlsx


def cleanup_old_jobs():
    now = time.time()
    try:
        names = os.listdir(JOBS_DIR)
    except OSError:
        return
    for fn in names:
        if not fn.endswith(".json"):
            continue
        job_id = fn[:-5]
        info = load_job(job_id)
        if info is None:
            continue
        if now - info.get("created_at", 0) <= JOB_TTL:
            continue
        f = info.get("file")
        if f and os.path.exists(f):
            try:
                os.remove(f)
            except OSError:
                pass
        try:
            os.remove(_job_file(job_id))
        except OSError:
            pass


# ---------- 接口 ----------
@app.get("/pdf-api/health")
def health():
    return jsonify({"ok": True, "service": "pdf-tool"})


@app.post("/pdf-api/process")
@require_auth
def process():
    files = request.files.getlist("files")
    if not files:
        return jsonify({"error": "没有收到 PDF 文件"}), 400
    valid = [f for f in files if f.filename and f.filename.lower().endswith(".pdf")]
    if not valid:
        return jsonify({"error": "请选择 PDF 文件"}), 400

    job_id = secrets.token_urlsafe(12)
    save_job(job_id, {
        "status": "processing", "file": None, "name": None,
        "owner": g.user.get("username"), "created_at": time.time(), "error": None,
    })

    # 保存上传文件
    job_dir = os.path.join(UPLOAD_DIR, job_id)
    os.makedirs(job_dir, exist_ok=True)
    pdf_paths = []
    for f in valid:
        fn = secure_filename(f.filename)
        if not fn.lower().endswith(".pdf"):
            fn += ".pdf"
        path = os.path.join(job_dir, fn)
        f.save(path)
        pdf_paths.append(path)

    def run():
        try:
            out_name = "运输单数据汇总_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S") + ".xlsx"
            out_path = os.path.join(RESULT_DIR, job_id + ".xlsx")
            process_pdfs(pdf_paths, out_path)
            info = load_job(job_id) or {}
            info.update({"status": "done", "file": out_path, "name": out_name})
            save_job(job_id, info)
        except Exception as e:
            info = load_job(job_id) or {}
            info.update({"status": "error", "error": str(e)[:300]})
            save_job(job_id, info)
        finally:
            for p in pdf_paths:
                try:
                    os.remove(p)
                except OSError:
                    pass
            try:
                os.rmdir(job_dir)
            except OSError:
                pass

    threading.Thread(target=run, daemon=True).start()
    return jsonify({"ok": True, "job_id": job_id, "total": len(valid)}), 202


@app.get("/pdf-api/result/<job_id>")
@require_auth
def result(job_id):
    cleanup_old_jobs()
    info = load_job(job_id)
    if not info:
        return jsonify({"error": "任务不存在或已过期"}), 404
    if info["owner"] != g.user.get("username"):
        return jsonify({"error": "无权查看此任务"}), 403
    resp = {"status": info["status"]}
    if info["status"] == "done":
        resp["download"] = "/pdf-api/download/" + job_id
        resp["name"] = info["name"]
    elif info["status"] == "error":
        resp["error"] = info["error"]
    return jsonify(resp)


@app.get("/pdf-api/download/<job_id>")
@require_auth
def download(job_id):
    info = load_job(job_id)
    if not info or info["status"] != "done":
        return jsonify({"error": "文件尚未生成或已过期"}), 404
    if info["owner"] != g.user.get("username"):
        return jsonify({"error": "无权下载此文件"}), 403
    return send_file(info["file"], as_attachment=True, download_name=info["name"],
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5002)
