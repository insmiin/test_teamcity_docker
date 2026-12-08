import pytest
import requests
from jsonschema import validate
from schemas import PRODUCT_SCHEMA, ORDER_SCHEMA, ERROR_SCHEMA


# ---------------------------------------------------------------------------
# 1. AUTH — basic contract + negative cases
# ---------------------------------------------------------------------------
class TestAuth:
    def test_register_then_login(self, base_url):
        email, password = "flow_user@example.com", "SPass1!"
        r = requests.post(f"{base_url}/auth/register", json={"email": email, "password": password})
        assert r.status_code == 201
        assert r.json()["email"] == email

        r = requests.post(f"{base_url}/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200
        body = r.json()
        assert "token" in body and body["role"] == "customer"

    def test_login_wrong_password_is_rejected(self, base_url, new_user):
        r = requests.post(f"{base_url}/auth/login", json={"email": new_user["email"], "password": "wrong"})
        assert r.status_code == 401
        validate(instance=r.json(), schema=ERROR_SCHEMA)

    # --- data-driven negative testing: one test, many bad payloads ---
    @pytest.mark.parametrize(
        "payload, expected_status",
        [
            ({"email": "no_password@example.com"}, 400),
            ({"password": "NoEmail1!"}, 400),
            ({"email": "short@example.com", "password": "short"}, 400),
            ({"email": "admin@example.com", "password": "AdminPass1!"}, 409),  # already exists
        ],
        ids=["missing_password", "missing_email", "password_too_short", "duplicate_email"],
    )
    def test_register_rejects_invalid_payloads(self, base_url, payload, expected_status):
        r = requests.post(f"{base_url}/auth/register", json=payload)
        assert r.status_code == expected_status


# ---------------------------------------------------------------------------
# 2. PRODUCTS — RBAC + schema validation
# ---------------------------------------------------------------------------
class TestProducts:
    def test_list_products_matches_schema(self, base_url):
        r = requests.get(f"{base_url}/products")
        assert r.status_code == 200
        products = r.json()
        assert len(products) >= 1
        for p in products:
            validate(instance=p, schema=PRODUCT_SCHEMA)

    def test_filter_by_category_and_price(self, base_url):
        r = requests.get(f"{base_url}/products", params={"category": "electronics", "max_price": 100})
        assert r.status_code == 200
        for p in r.json():
            assert p["category"] == "electronics"
            assert p["price"] <= 100

    def test_customer_cannot_create_product(self, base_url, auth_headers):
        r = requests.post(
            f"{base_url}/products",
            headers=auth_headers,
            json={"name": "Hack Attempt", "price": 1, "category": "x", "stock": 1},
        )
        assert r.status_code == 403  # RBAC enforced

    def test_admin_can_create_product(self, base_url, admin_headers):
        r = requests.post(
            f"{base_url}/products",
            headers=admin_headers,
            json={"name": "Mechanical Keyboard", "price": 89.99, "category": "electronics", "stock": 15},
        )
        assert r.status_code == 201
        validate(instance=r.json(), schema=PRODUCT_SCHEMA)

    def test_get_nonexistent_product_returns_404(self, base_url):
        r = requests.get(f"{base_url}/products/does-not-exist")
        assert r.status_code == 404
        validate(instance=r.json(), schema=ERROR_SCHEMA)


# ---------------------------------------------------------------------------
# 3. END-TO-END CHECKOUT FLOW
#    This is the "complicated real-world" case: each step depends on the
#    output of the previous one (login -> browse -> cart -> checkout -> verify),
#    plus a stock-side-effect assertion and an ownership/permission check.
# ---------------------------------------------------------------------------
class TestCheckoutFlow:
    def test_full_purchase_flow_updates_stock_and_creates_order(self, base_url, auth_headers, admin_headers):
        # Step 1: admin publishes a limited-stock product
        r = requests.post(
            f"{base_url}/products",
            headers=admin_headers,
            json={"name": "Limited Edition Headphones", "price": 199.0, "category": "electronics", "stock": 2},
        )
        assert r.status_code == 201
        product = r.json()

        # Step 2: customer browses and finds it via filter
        r = requests.get(f"{base_url}/products", params={"category": "electronics"})
        assert any(p["id"] == product["id"] for p in r.json())

        # Step 3: customer adds 2 units to cart (chained: uses product["id"] from step 1)
        r = requests.post(f"{base_url}/cart", headers=auth_headers, json={"product_id": product["id"], "qty": 2})
        assert r.status_code == 200
        assert r.json()["items"] == [{"product_id": product["id"], "qty": 2}]

        # Step 4: attempting to over-order beyond remaining stock fails cleanly
        r = requests.post(f"{base_url}/cart", headers=auth_headers, json={"product_id": product["id"], "qty": 99})
        assert r.status_code == 400

        # Step 5: checkout — order total must equal price * qty
        r = requests.post(f"{base_url}/orders", headers=auth_headers)
        assert r.status_code == 201
        order = r.json()
        validate(instance=order, schema=ORDER_SCHEMA)
        assert order["total"] == pytest.approx(199.0 * 2)
        assert order["status"] == "confirmed"

        # Step 6: side-effect check — stock was decremented on the server
        r = requests.get(f"{base_url}/products/{product['id']}")
        assert r.json()["stock"] == 0

        # Step 7: owner can fetch their own order; a *different* customer cannot (403)
        r = requests.get(f"{base_url}/orders/{order['id']}", headers=auth_headers)
        assert r.status_code == 200

        other_customer_email = "eavesdropper@example.com"
        requests.post(f"{base_url}/auth/register", json={"email": other_customer_email, "password": "Passw0rd1!"})
        other_token = requests.post(
            f"{base_url}/auth/login", json={"email": other_customer_email, "password": "Passw0rd1!"}
        ).json()["token"]
        r = requests.get(f"{base_url}/orders/{order['id']}", headers={"Authorization": f"Bearer {other_token}"})
        assert r.status_code == 403

        # Step 8: but an admin CAN view it
        r = requests.get(f"{base_url}/orders/{order['id']}", headers=admin_headers)
        assert r.status_code == 200

    def test_checkout_with_empty_cart_fails(self, base_url, auth_headers):
        r = requests.post(f"{base_url}/orders", headers=auth_headers)
        assert r.status_code == 400
        validate(instance=r.json(), schema=ERROR_SCHEMA)

    def test_unauthenticated_checkout_is_rejected(self, base_url):
        r = requests.post(f"{base_url}/orders")
        assert r.status_code == 401
