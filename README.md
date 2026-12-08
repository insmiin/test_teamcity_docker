# API Testing Automation — Runnable Example

## Run it
```bash
pip install -r requirements.txt
pytest
```
Open `report.html` for a visual report; `junit.xml` is what your CI system reads.

## Files
| File | Role |
|---|---|
| `mock_api.py` | The "system under test" — a small e-commerce API (Flask). Swap this for your real staging URL in `conftest.py`. |
| `conftest.py` | Fixtures: spins up the server, provides `base_url`, admin/customer tokens, auto-registers a fresh user per test. |
| `schemas.py` | JSON Schema contracts for response shapes. |
| `test_api.py` | The test suite: auth, RBAC, a chained checkout flow, negative tests, data-driven tests, schema validation. |
| `pytest.ini` | Turns on HTML + JUnit XML reporting by default. |

## What actually happened when I built this
The first run of `test_unauthenticated_checkout_is_rejected` failed with a
`500` instead of the expected `401` — `current_user()` returned a bare `None`
instead of a `(None, None, None)` tuple when no token was present, and the
caller tried to unpack it. That's exactly the kind of bug this style of suite
is built to catch: a missing-auth edge case nobody manually re-tests after
week one. Fixed in `mock_api.py`; all 14 tests pass now.
