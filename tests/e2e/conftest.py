from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[2]
PORT = int(os.environ.get("E2E_PORT", "8765"))
BASE = f"http://127.0.0.1:{PORT}"

expect.set_options(timeout=20_000)


def pytest_collection_modifyitems(items):
    for item in items:
        item.add_marker(pytest.mark.e2e)


def _port_open() -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", PORT)) == 0


@pytest.fixture(scope="session")
def server():
    if _port_open():
        raise RuntimeError(f"Port {PORT} is already in use; stop the other server or set E2E_PORT.")
    tmp = ROOT / ".tmp"
    tmp.mkdir(exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        (tmp / f"e2e.db{suffix}").unlink(missing_ok=True)
    env = {
        **os.environ,
        "APP_ENV": "test",
        "LLM_PROVIDER": "mock",
        "VECTOR_BACKEND": "memory",
        "WEB_RESEARCH": "fixture",
        "MOCK_STREAM_DELAY_MS": "1",
        "DATABASE_URL": "sqlite:///./.tmp/e2e.db",
        "OPENAI_API_KEY": "",
    }
    log = open(tmp / "e2e-server.log", "w")
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(PORT),
            "--log-level",
            "warning",
        ],
        cwd=ROOT,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"Server exited early; see {tmp / 'e2e-server.log'}")
        try:
            if httpx.get(f"{BASE}/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    else:
        proc.kill()
        raise RuntimeError("Server did not become healthy within 30s")
    yield BASE
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
    log.close()


@pytest.fixture(scope="session")
def base_url(server):
    return server


@pytest.fixture(autouse=True)
def _reset(server):
    r = httpx.post(f"{server}/api/test/reset", timeout=60)
    assert r.status_code == 200, r.text


@pytest.fixture
def api(server):
    with httpx.Client(base_url=server, timeout=60) as c:
        yield c


@pytest.fixture
def seeded(api):
    r = api.post("/api/kb/seed-samples")
    assert r.status_code == 200, r.text
    return r.json()
