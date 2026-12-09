"""应用配置：通过环境变量覆盖，避免硬编码。

新增配置项时在此处声明，并在 .env.example 中补充说明即可。
"""
import os
from functools import lru_cache
from pathlib import Path


class Settings:
    def __init__(self) -> None:
        self.app_name = os.getenv("APP_NAME", "data-process-platform")
        self.app_version = os.getenv("APP_VERSION", "0.1.0")
        self.host = os.getenv("HOST", "0.0.0.0")
        self.port = int(os.getenv("PORT", "8000"))
        self.upload_dir = Path(os.getenv("UPLOAD_DIR", "uploads"))
        self.output_dir = Path(os.getenv("OUTPUT_DIR", "outputs"))
        self.config_file = Path(os.getenv("CONFIG_FILE", "config/processing.yaml"))
        self.max_upload_mb = int(os.getenv("MAX_UPLOAD_MB", "50"))
        # 上传统一限制在 upload_dir，产物统一落在 output_dir，运行前确保存在
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
