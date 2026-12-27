"""The network airlock must inspect every input form fetch and XHR accept, not only string URLs."""
import json
from pathlib import Path

import pytest

AIRLOCK_JS = (Path(__file__).resolve().parent.parent / "extension" / "network_airlock.js").read_text(encoding="utf-8")
PROMPT_URL = "https://chatgpt.com/backend-api/conversation"
SECRET = "AKIA" "9X7K2M4P8Q1R5T3V"

# Each entry sends `body` to `url`; the page's real fetch/XHR does the work, so an unblocked call reaches the routed network.
SENDERS = {
    "fetch_string": "(url, body) => fetch(url, { method: 'POST', body })",
    "fetch_url_object": "(url, body) => fetch(new URL(url), { method: 'POST', body })",
    "fetch_stringifiable_object": "(url, body) => fetch({ toString: () => url }, { method: 'POST', body })",
    "fetch_request": "(url, body) => fetch(new Request(url, { method: 'POST', body }))",
    "fetch_request_from_url_object": "(url, body) => fetch(new Request(new URL(url), { method: 'POST', body }))",
    "fetch_request_with_init_body": "(url, body) => fetch(new Request(url, { method: 'POST', body: 'clean' }), { body })",
    "xhr_url_object": """(url, body) => new Promise((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open('POST', new URL(url));
        xhr.onload = resolve;
        xhr.onerror = () => reject(new Error('network error'));
        xhr.send(body);
    })""",
}


@pytest.fixture()
def airlock_page(engine_page):
    """A page with the airlock installed; chatgpt.com is answered locally and every body that gets out is recorded."""
    sent = []

    def answer(route):
        sent.append(route.request.post_data)
        route.fulfill(status=200, headers={"Access-Control-Allow-Origin": "*"}, body="ok")

    engine_page.route("https://chatgpt.com/**", answer)
    engine_page.evaluate(AIRLOCK_JS)
    return engine_page, sent


def _send(page, sender, body):
    return page.evaluate(
        f"""async ([url, body]) => {{
            try {{
                await ({SENDERS[sender]})(url, body);
                return 'sent';
            }} catch (err) {{
                return err.name;
            }}
        }}""",
        [PROMPT_URL, body],
    )


@pytest.mark.parametrize("sender", SENDERS)
def test_airlock_blocks_a_secret_for_every_input_form(airlock_page, sender):
    page, sent = airlock_page
    assert _send(page, sender, json.dumps({"prompt": SECRET})) == "AbortError"
    assert sent == []


@pytest.mark.parametrize("sender", SENDERS)
def test_airlock_sends_a_clean_body_unchanged_for_every_input_form(airlock_page, sender):
    page, sent = airlock_page
    body = json.dumps({"prompt": "hello"})
    assert _send(page, sender, body) == "sent"
    assert sent == [body]
