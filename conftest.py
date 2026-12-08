import json
import threading
import time
import uuid
import pytest
import requests
from werkzeug.serving import make_server
from mock_api import app

PORT = 5055
BASE_URL = f"http://127.0.0.1:{PORT}"


# ---------------------------------------------------------------------------
# Automatic request/response logging -> attached to the pytest-html report
# ---------------------------------------------------------------------------
def _safe_body(response):
    """Try JSON first, fall back to raw text so nothing throws mid-test."""
    try:
        return response.json()
    except ValueError:
        return response.text


@pytest.fixture(autouse=True)
def api_logger(request):
    """
    Patches requests.Session.request for the duration of each test so every
    call made via requests.get/post/put/... (which all funnel through a
    Session under the hood) is captured, regardless of which test file or
    fixture made the call.

    The captured list is stashed on the test item itself so the
    pytest_runtest_makereport hook below can pick it up and attach it to
    the pytest-html report for that test.
    """
    captured = []
    request.node.captured_requests = captured

    original_request = requests.Session.request

    def logging_request(self, method, url, **kwargs):
        start = time.time()
        response = original_request(self, method, url, **kwargs)
        duration_ms = round((time.time() - start) * 1000, 2)

        # Read the body off the *actual* PreparedRequest, not the raw kwargs,
        # so it reflects what was truly sent (headers merged in by the
        # session/auth fixtures included).
        req_body = getattr(response.request, "body", None)
        if req_body:
            try:
                req_body = json.loads(req_body)
            except (json.JSONDecodeError, TypeError):
                pass  # leave as raw string/bytes

        captured.append(
            {
                "method": response.request.method,
                "url": response.request.url,
                "request_headers": dict(response.request.headers),
                "request_body": req_body,
                "status_code": response.status_code,
                "response_headers": dict(response.headers),
                "response_body": _safe_body(response),
                "duration_ms": duration_ms,
            }
        )
        return response

    requests.Session.request = logging_request
    yield
    requests.Session.request = original_request


def _entry_to_html(i, entry):
    """
    Render one captured request/response as a <details> block so it shows up
    inline in the report (no link, no new tab, no data: URI navigation).
    Click the summary line to expand/collapse it.
    """
    import html as _html

    pretty = json.dumps(entry, indent=2, default=str)
    label = _html.escape(f"{i}. {entry['method']} {entry['url']} -> {entry['status_code']}")
    body = _html.escape(pretty)
    return (
        "<details style='margin:4px 0;'>"
        f"<summary style='cursor:pointer;'>{label}</summary>"
        f"<pre style='text-align:left;white-space:pre-wrap;background:#f5f5f5;"
        f"padding:8px;border-radius:4px;'>{body}</pre>"
        "</details>"
    )


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """
    After the 'call' phase of each test, attach every captured request/response
    pair to the pytest-html report as an inline, expandable block, labelled
    with the method + URL so it's easy to scan a failing test.
    """
    outcome = yield
    report = outcome.get_result()

    if report.when != "call":
        return

    pytest_html = item.config.pluginmanager.getplugin("html")
    captured = getattr(item, "captured_requests", [])
    if not pytest_html or not captured:
        return

    extras = getattr(report, "extra", [])
    combined_html = "".join(_entry_to_html(i, entry) for i, entry in enumerate(captured, start=1))
    extras.append(pytest_html.extras.html(combined_html))
    report.extra = extras


class ServerThread(threading.Thread):
    """Runs the Flask app in a background thread for the whole test session.
    Swap this fixture out for BASE_URL='https://staging.yourapi.com' in a real project."""

    def __init__(self):
        super().__init__(daemon=True)
        self.server = make_server("127.0.0.1", PORT, app)

    def run(self):
        self.server.serve_forever()

    def stop(self):
        self.server.shutdown()


@pytest.fixture(scope="session", autouse=True)
def live_server():
    t = ServerThread()
    t.start()
    for _ in range(20):
        try:
            requests.get(f"{BASE_URL}/products", timeout=0.2)
            break
        except requests.exceptions.ConnectionError:
            time.sleep(0.1)
    yield
    t.stop()


@pytest.fixture(scope="session")
def base_url():
    return BASE_URL


@pytest.fixture(scope="session")
def admin_token(base_url):
    r = requests.post(f"{base_url}/auth/login", json={"email": "admin@example.com", "password": "AdminPass1!"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture
def new_user(base_url):
    """Registers a fresh, unique customer for each test that needs one — avoids test interdependence."""
    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    password = "CustomerPass1!"
    r = requests.post(f"{base_url}/auth/register", json={"email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"email": email, "password": password}


@pytest.fixture
def user_token(base_url, new_user):
    r = requests.post(f"{base_url}/auth/login", json=new_user)
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture
def auth_headers(user_token):
    return {"Authorization": f"Bearer {user_token}"}


@pytest.fixture
def admin_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}"}

