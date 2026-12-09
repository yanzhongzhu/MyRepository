"""文件处理路由：上传文件 -> 读取配置 -> 调用处理器。"""
from pathlib import Path

import yaml
from fastapi import APIRouter, File, HTTPException, UploadFile

from app.config import get_settings
from app.processors import registry

router = APIRouter(tags=["process"])
settings = get_settings()


def _load_processing_config() -> dict:
    """读取 config/processing.yaml；文件不存在时返回空配置。"""
    if not settings.config_file.exists():
        return {}
    with open(settings.config_file, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


@router.get("/processors")
def list_processors() -> dict:
    """列出已注册处理器及当前生效的配置参数。"""
    config = _load_processing_config()
    configured = config.get("processors", {})
    return {
        "available": registry.list_processors(),
        "configured": {
            name: cfg.get("params", {}) for name, cfg in configured.items()
        },
    }


@router.post("/process/{processor_name}")
async def run_process(processor_name: str, file: UploadFile = File(...)) -> dict:
    """上传文件并调用指定处理器，返回处理结果摘要。"""
    if not registry.has(processor_name):
        raise HTTPException(
            status_code=404, detail=f"processor '{processor_name}' not found"
        )

    processor = registry.get(processor_name)
    config = _load_processing_config()
    params = (
        config.get("processors", {})
        .get(processor_name, {})
        .get("params", {})
    )

    # 保留原始文件名（仅取文件名部分，避免路径穿越）
    raw = (file.filename or f"upload_{processor_name}.txt").replace("\\", "/")
    safe_name = Path(raw).name or f"upload_{processor_name}.txt"
    input_path = settings.upload_dir / safe_name

    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"file too large, limit {settings.max_upload_mb} MB",
        )
    input_path.write_bytes(content)

    try:
        result = processor.process(input_path, params, settings.output_dir)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"processing failed: {exc}")

    result["processor"] = processor_name
    return {"ok": True, "result": result}
