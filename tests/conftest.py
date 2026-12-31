import functools
import http.server
import json
import os
import shutil
import socketserver
import sys
import threading
import types
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

REPO_ROOT = Path(__file__).resolve().parent.parent
# A page opens many connections at once; the default queue of 5 refuses the rest when the machine is busy.
socketserver.TCPServer.request_queue_size = 128


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format, *args):  # hollow-ok: static test server access log is silenced on purpose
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


def _forbid_secret_reads(event, args):
    """The test process must never open anything under secrets/."""
    if event == "open" and args and isinstance(args[0], (str, bytes, os.PathLike)):
        path = os.path.normcase(os.path.abspath(os.fsdecode(args[0])))
        if path.startswith(os.path.normcase(str(REPO_ROOT / "secrets")) + os.sep):
            raise PermissionError("tests must never read secrets/")


sys.addaudithook(_forbid_secret_reads)


@pytest.fixture(scope="session")
def test_license(tmp_path_factory):
    """A throwaway P-256 key pair: (verifier source trusting it, one signed Pro token). The real key is never used."""
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    import license_issuer as li

    folder = tmp_path_factory.mktemp("license")
    verifier, key = folder / "license_verifier.js", folder / "throwaway-signing-key.pem"
    shutil.copy2(li.VERIFIER, verifier)
    li.keygen(key, verifier)
    return verifier.read_text(encoding="utf-8"), li.issue("pro", 1, key_path=key, verifier=verifier)[0]


@pytest.fixture()
def unlock_pro(test_license):
    verifier_js, token = test_license

    def apply(context, activate=True):
        context.route("**/engine/license_verifier.js",
                      lambda route: route.fulfill(status=200, content_type="text/javascript", body=verifier_js))
        if activate:
            context.add_init_script(f"localStorage.setItem('maskdock.license', {json.dumps(token)})")
        return token

    return apply


@pytest.fixture(scope="session")
def licensed_extension(tmp_path_factory):
    """A copy of extension/ that trusts a throwaway key, plus one signed Pro license for it (`.directory`, `.token`).

    The real extension only trusts the vendor key, whose private half is never available to tests; real-browser tests load this copy instead.
    """
    sys.path.insert(0, str(REPO_ROOT / "tools"))
    import license_issuer as li

    base = tmp_path_factory.mktemp("licensed_extension")
    directory = base / "extension"
    shutil.copytree(REPO_ROOT / "extension", directory)
    verifier = directory / "engine" / "license_verifier.js"
    li.keygen_to_dir(base / "keys", embed=True, verifier=verifier)
    token = li.issue_mdk1("pro", key_path=base / "keys" / li.MDK1_KEY_NAME, verifier=verifier)
    return types.SimpleNamespace(directory=directory, token=token)
