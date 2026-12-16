"""
Tests for Nginx reverse-proxy subpath (/aiinv/) and root (/) dual-mount support.
"""
import pytest

from app import create_app
from config import PORT, MAX_CONTENT_LENGTH, APP_PREFIX


@pytest.fixture
def client():
    app = create_app(app_prefix="/aiinv")
    app.config["TESTING"] = True
    return app.test_client()


def test_default_port_and_upload_limit():
    assert isinstance(PORT, int)
    assert PORT > 0
    assert MAX_CONTENT_LENGTH == 100 * 1024 * 1024
    assert APP_PREFIX == "/aiinv"


def test_root_and_subpath_routes_both_work(client):
    # Root /
    res_root = client.get("/")
    assert res_root.status_code == 200
    assert b'window.APP_BASE_PATH = ""' in res_root.data
    assert b'href="/inventory"' in res_root.data

    # Subpath /aiinv/
    res_sub = client.get("/aiinv/")
    assert res_sub.status_code == 200
    assert b'window.APP_BASE_PATH = "/aiinv"' in res_sub.data
    assert b'href="/aiinv/inventory"' in res_sub.data
    assert b'href="/aiinv/computers' in res_sub.data
    assert b'src="/aiinv/static/js/dashboard.js"' in res_sub.data


def test_subpath_pages_and_api_endpoints(client):
    for path in ["/aiinv/inventory", "/aiinv/computers", "/aiinv/api/assets", "/aiinv/api/computers/mappings"]:
        res = client.get(path)
        assert res.status_code == 200, f"Expected 200 for {path}, got {res.status_code}"

    # Static file under /aiinv/static/
    css_res = client.get("/aiinv/static/css/style.css")
    assert css_res.status_code == 200
    css_res.close()


def test_proxy_headers_accepted(client):
    res = client.get(
        "/aiinv/",
        headers={
            "Host": "aihelpmenu.vapstech.com",
            "X-Real-IP": "10.0.0.5",
            "X-Forwarded-For": "10.0.0.5",
            "X-Forwarded-Proto": "https",
        },
    )
    assert res.status_code == 200
