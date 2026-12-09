"""应用入口。

示例项目用途：跑通「写代码 -> Git -> GitHub -> 服务器部署」全流程，
同时演示"处理参数配置化"（见 config/processing.yaml）与"处理器注册机制"
（未来整合 15+ 物流处理脚本时，只需新增继承 BaseProcessor 的类并注册）。
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.processors import registry
from app.routers import process

settings = get_settings()

app = FastAPI(
    title="Data Process Platform",
    version=settings.app_version,
    description="数据处理平台（示例）：文件上传 -> 按配置处理 -> 返回结果",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(process.router, prefix="/api")


@app.get("/")
def root() -> dict:
    """健康检查 + 服务信息。"""
    return {
        "app": settings.app_name,
        "version": settings.app_version,
        "processors": registry.list_processors(),
    }
