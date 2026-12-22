import time

import pytest
from fastapi.testclient import TestClient

from app import config


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", str(tmp_path / "a.db"))
    monkeypatch.setattr(config, "CHECKPOINT_PATH", str(tmp_path / "c.db"))
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    monkeypatch.setattr(config, "APP_PASSWORD", "")


@pytest.fixture
def client(env):
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def resume():
    return (config.ROOT / "data" / "sample_resume.txt").read_text()


def wait(client):
    for _ in range(200):
        run = client.get("/api/state").json()["run"]
        if run["status"] != "running":
            return run
        time.sleep(0.05)
    raise AssertionError("run did not finish")
