"""处理器注册表：新增业务脚本时在此模块 import 该脚本即可自动注册。"""
from app.processors.base import registry  # noqa: F401
from app.processors import csv_summary  # noqa: F401  (必须 import 以触发注册)
