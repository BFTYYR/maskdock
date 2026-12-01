import functools
import http.server
import socketserver
import threading
from pathlib import Path
import pytest
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


@pytest.fixture(scope="session")
def static_server_url():
    handler = functools.partial(_QuietHandler, directory=str(REPO_ROOT))
    httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture(scope="session")
def playwright_instance():
    with sync_playwright() as p:
        yield p


@pytest.fixture(scope="session")
def playwright_browser(playwright_instance):
    browser = playwright_instance.chromium.launch(headless=True)
    yield browser
    browser.close()


@pytest.fixture()
def engine_page(playwright_browser, static_server_url):
    context = playwright_browser.new_context()
    page = context.new_page()
    page.set_content(
        "<!doctype html><html><head><meta charset='utf-8'></head><body></body></html>"
    )
    # Navigate to blank page on the local origin so ES module imports work without CORS issues
    page.goto(f"{static_server_url}/tests/harness_blank.html")
    yield page
    context.close()
