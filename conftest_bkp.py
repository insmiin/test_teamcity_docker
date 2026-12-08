import threading
import time
import uuid
import pytest
import requests
from werkzeug.serving import make_server
from mock_api import app

PORT = 5055
BASE_URL = f"http://127.0.0.1:{PORT}"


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

