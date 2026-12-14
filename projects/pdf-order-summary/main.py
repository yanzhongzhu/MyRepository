# -*- coding: utf-8 -*-
"""
运输单 PDF 合并与数据汇总工具

功能：
  1. 合并指定文件夹下所有 PDF 为当日汇总 PDF
  2. 用 pdfplumber 提取每页文本与表格，正则抓取运输单号、收货方、地址、电话等字段
  3. 整理列顺序后输出 Excel 汇总表

用法：
  1. pip install -r requirements.txt
  2. 设置高德 Key（可选，脚本保留原逻辑但已不强制地区校验）：
     - Windows: set AMAP_AK=你的key
     - Linux/Mac: export AMAP_AK=你的key
  3. python main.py，按提示输入 PDF 所在文件夹路径
"""
import openpyxl
import pdfplumber
import re
import os
from PyPDF2 import PdfMerger
import pandas as pd
import requests
import warnings
import sys

warnings.filterwarnings('ignore')

# 高德 Key 从环境变量读取，切勿把密钥明文写进代码或提交到仓库
AK = os.environ.get("AMAP_AK", "").strip()

# ---------------- 用户配置 ----------------
L1 = str(input("邮箱下载PDF存储路径，例：E:\\桌面\\待处理PDF文件：")).strip().strip('"')
L2 = os.path.join(L1, "当日PDF合并文件.pdf")
L3 = os.path.join(L1, "当日PDF数据汇总.xlsx")
target_path = L1

if not os.path.isdir(target_path):
    print("路径不存在：", target_path)
    sys.exit(1)

# 文件夹下面所有PDF文件合并成一个PDF
pdf_lst = [f for f in os.listdir(target_path) if f.lower().endswith('.pdf')]
pdf_lst = [os.path.join(target_path, filename) for filename in pdf_lst]
if not pdf_lst:
    print("该文件夹下没有 PDF 文件")
    sys.exit(1)

file_merger = PdfMerger()
for pdf in pdf_lst:
    file_merger.append(pdf, import_outline=False)
file_merger.write(L2)
file_merger.close()

with pdfplumber.open(L2) as pdf:
    page1 = len(pdf.pages)
    print("PDF 总页数：", page1)
    workbook = openpyxl.Workbook()
    worksheet = workbook.active

    for num in range(0, len(pdf.pages)):
        page_one = pdf.pages[num]
        first_page = pdf.pages[num]
        text = first_page.extract_text() or ""

        pattern = re.compile('运输单号 : (.+)')
        pattern1 = re.compile('收货方 : (.+)-')
        pattern2 = re.compile('收货地址 : (.+) 承运方代码')
        pattern3 = re.compile('收货方电话 : (.+) 收货方联系人')
        pattern4 = re.compile('收货方联系人 : (.+) 车牌号')
        pattern5 = re.compile('备注 : (.+)')
        pattern6 = re.compile('承运方 : (.+)')
        pattern7 = re.compile('发货仓库 : (.+) 发货')

        result = str(pattern.findall(text))
        result1 = pattern1.findall(text)
        if not result1:
            pattern1 = re.compile('收货方 : (.+) 承运方')
            result1 = str(pattern1.findall(text))
        else:
            result1 = str(pattern1.findall(text))
        result2 = str(pattern2.findall(text))
        result3 = str(pattern3.findall(text))
        result4 = str(pattern4.findall(text))
        result5 = str(pattern5.findall(text))
        result6 = str(pattern6.findall(text))
        result7 = str(pattern7.findall(text))

        table_1 = page_one.extract_table()
        if not table_1:
            continue
        col1 = table_1[0]
        row_Excel = worksheet.max_row
        for i in range(0, len(table_1[0:])):
            data = table_1[0:][i]
            for j in range(0, len(col1)):
                worksheet.cell(row_Excel + i + 1, j + 9, data[j])
                row1_Excel = worksheet.max_row
                worksheet.cell(row1_Excel, 1).value = result
                worksheet.cell(row1_Excel, 2).value = result1
                worksheet.cell(row1_Excel, 3).value = result2
                worksheet.cell(row1_Excel, 4).value = result3
                worksheet.cell(row1_Excel, 5).value = result4
                worksheet.cell(row1_Excel, 6).value = result5
                worksheet.cell(row1_Excel, 7).value = result6
                worksheet.cell(row1_Excel, 8).value = result7

# 删除表头重复行（行号）
row_number = 0
for row in worksheet.iter_rows():
    if row[8].value == '行号':
        row_number = row[8].row
        worksheet.delete_rows(idx=row_number)
        break

# 删除不需要的列（从后往前删，避免列号错位）
for idx in (20, 17, 13, 12, 10):
    worksheet.delete_cols(idx=idx)

# 设置第一行名称
worksheet['A1'] = '运输单号'
worksheet['B1'] = '收货方'
worksheet['C1'] = '收货地址'
worksheet['D1'] = '收货方电话'
worksheet['E1'] = '收货方联系人'
worksheet['F1'] = '订单备注'
worksheet['G1'] = '承运方'
worksheet['H1'] = '发货仓库'
worksheet['I1'] = '行号'
worksheet['J1'] = '物料名称'
worksheet['K1'] = '数量'
worksheet['L1'] = '重量/吨'
worksheet['M1'] = '货源地订单号'
worksheet['N1'] = '外部单据号'
worksheet['O1'] = '订单号'
worksheet['P1'] = '带板'
worksheet['Q1'] = '托盘数量'
worksheet['R1'] = '品种备注'

worksheet.move_range(cell_range='A1:A500', rows=0, cols=20)
worksheet.move_range(cell_range='H1:H500', rows=0, cols=12)
worksheet.move_range(cell_range='N1:N500', rows=0, cols=8)
worksheet.move_range(cell_range='O1:O500', rows=0, cols=8)
worksheet.move_range(cell_range='M1:M500', rows=0, cols=11)
worksheet.move_range(cell_range='G1:G500', rows=0, cols=18)
worksheet.move_range(cell_range='I1:I500', rows=0, cols=17)
worksheet.move_range(cell_range='B1:B500', rows=0, cols=25)
worksheet.move_range(cell_range='C1:C500', rows=0, cols=25)
worksheet.move_range(cell_range='J1:J500', rows=0, cols=19)
worksheet.move_range(cell_range='K1:K500', rows=0, cols=19)
worksheet.move_range(cell_range='L1:L500', rows=0, cols=19)
worksheet.move_range(cell_range='F1:F500', rows=0, cols=26)
worksheet.move_range(cell_range='R1:R500', rows=0, cols=15)
worksheet.move_range(cell_range='E1:E500', rows=0, cols=29)
worksheet.move_range(cell_range='D1:D500', rows=0, cols=31)
worksheet.move_range(cell_range='P1:P500', rows=0, cols=20)
worksheet.move_range(cell_range='Q1:Q500', rows=0, cols=20)

worksheet.move_range(cell_range='T1:T500', rows=0, cols=-19)
worksheet.move_range(cell_range='U1:U500', rows=0, cols=-19)
worksheet.move_range(cell_range='V1:V500', rows=0, cols=-19)
worksheet.move_range(cell_range='W1:W500', rows=0, cols=-19)
worksheet.move_range(cell_range='X1:X500', rows=0, cols=-19)
worksheet.move_range(cell_range='Y1:Y500', rows=0, cols=-19)
worksheet.move_range(cell_range='Z1:Z500', rows=0, cols=-19)
worksheet.move_range(cell_range='AA1:AA500', rows=0, cols=-19)
worksheet.move_range(cell_range='AB1:AB500', rows=0, cols=-19)
worksheet.move_range(cell_range='AC1:AC500', rows=0, cols=-19)
worksheet.move_range(cell_range='AD1:AD500', rows=0, cols=-19)
worksheet.move_range(cell_range='AH1:AH500', rows=0, cols=-19)
worksheet.move_range(cell_range='AG1:AG500', rows=0, cols=-19)
worksheet.move_range(cell_range='AE1:AE500', rows=0, cols=-19)
worksheet.move_range(cell_range='AF1:AF500', rows=0, cols=-19)
worksheet.move_range(cell_range='AI1:AI500', rows=0, cols=-19)
worksheet.move_range(cell_range='AJ1:AJ500', rows=0, cols=-19)
worksheet.move_range(cell_range='AK1:AK500', rows=0, cols=-19)

workbook.save(L3)

df = pd.DataFrame(pd.read_excel(L3))
df1 = df.replace("\'", '', regex=True)
df2 = df1.replace('\n', '', regex=True)
df3 = df2.replace('\\[', '', regex=True)
df4 = df3.replace('\\]', '', regex=True)
df4.to_excel(L3, index=False)

print("完成：", L3)
