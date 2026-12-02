import re


async def test_health(client):
    r = await client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["provider"] == "mock"
    assert body["vector_backend"] == "memory"
    assert body["env"] == "test"
    assert "version" in body


async def test_csp_header(client):
    r = await client.get("/api/health")
    csp = r.headers["content-security-policy"]
    assert (
        "default-src 'self'" in csp
        and "script-src 'self'" in csp
        and "frame-ancestors 'none'" in csp
    )


async def test_unknown_api_route_error_format(client):
    r = await client.get("/api/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "http_404"


async def test_favicon(client):
    r = await client.get("/favicon.ico")
    assert r.status_code == 200
    assert "svg" in r.headers.get("content-type", "")


async def test_pages_render(client):
    for path in [
        "/",
        "/kb",
        "/new",
        "/applications",
        "/settings",
        "/evals",
        "/kb/1",
        "/runs/x",
        "/runs/x/trace",
    ]:
        r = await client.get(path)
        assert r.status_code == 200, path
        assert not re.search(r"<script(?![^>]*\bsrc=)", r.text), path
        assert not re.search(r"<style|\sstyle=", r.text), path
