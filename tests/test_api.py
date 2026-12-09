"""接口冒烟测试：验证入口、处理器注册与文件上传处理链路。"""
import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

# 保证以项目根目录运行（pytest 默认以 rootdir 加入 sys.path 需自备引导）
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture()
def client(tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "upload_dir", tmp_path / "uploads")
    monkeypatch.setattr(settings, "output_dir", tmp_path / "outputs")
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.output_dir.mkdir(parents=True, exist_ok=True)
    return TestClient(app)


def test_root(client):
    resp = client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["app"] == "data-process-platform"
    assert "csv_summary" in body["processors"]


def test_list_processors(client):
    resp = client.get("/api/processors")
    assert resp.status_code == 200
    body = resp.json()
    assert "csv_summary" in body["available"]
    assert body["configured"]["csv_summary"]["delimiter"] == ","


def test_process_csv_upload(client):
    demo = pd.DataFrame(
        {
            "name": ["a", "b", "b", "c"],
            "amount": [10, 20, 20, 30],
            "quantity": [1, 2, 2, 3],
        }
    )
    import io

    buf = io.StringIO()
    demo.to_csv(buf, index=False)

    resp = client.post(
        "/api/process/csv_summary",
        files={"file": ("demo.csv", buf.getvalue().encode("utf-8"), "text/csv")},
    )
    assert resp.status_code == 200
    result = resp.json()["result"]
    assert result["rows_original"] == 4
    assert result["rows_cleaned"] == 3  # 去重后
    assert result["summary"]["amount"]["sum"] == 60.0
    assert result["output_files"] == ["demo_cleaned.csv"]


def test_process_unknown_processor(client):
    resp = client.post(
        "/api/process/not_exists",
        files={"file": ("x.csv", b"a,b\n1,2\n", "text/csv")},
    )
    assert resp.status_code == 404
