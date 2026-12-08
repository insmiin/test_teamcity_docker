"""
mock_api.py — a small in-memory e-commerce API used as the "system under test".

In a real project this file wouldn't exist — you'd point the test suite at your
staging/QA environment instead (see BASE_URL in conftest.py). It's included here
so the whole example runs end-to-end with no external dependencies.

Endpoints:
  POST /auth/register        {email, password}                -> 201 {id, email}
  POST /auth/login           {email, password}                -> 200 {token, role}
  GET  /products             ?category=&min_price=&max_price=  -> 200 [product...]
  POST /products              (admin token required)            -> 201 product
  GET  /products/<id>                                          -> 200 product | 404
  POST /cart                 (auth) {product_id, qty}          -> 200 cart
  GET  /cart                 (auth)                            -> 200 cart
  POST /orders                (auth) checkout current cart      -> 201 order
  GET  /orders/<id>           (auth, owner or admin)            -> 200 order | 403/404
"""
from flask import Flask, request, jsonify
import uuid

app = Flask(__name__)

USERS = {}          # email -> {id, password, role}
TOKENS = {}          # token -> email
PRODUCTS = {}        # id -> product
CARTS = {}           # email -> [{product_id, qty}]
ORDERS = {}          # id -> order

# seed a couple of products and an admin
PRODUCTS["p1"] = {"id": "p1", "name": "Wireless Mouse", "price": 25.0, "category": "electronics", "stock": 10}
PRODUCTS["p2"] = {"id": "p2", "name": "Standing Desk", "price": 350.0, "category": "furniture", "stock": 3}
USERS["admin@example.com"] = {"id": "u-admin", "password": "AdminPass1!", "role": "admin"}


def current_user():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None, None, None
    token = auth.split(" ", 1)[1]
    email = TOKENS.get(token)
    return USERS.get(email), email, token


@app.post("/auth/register")
def register():
    body = request.get_json(silent=True) or {}
    email, password = body.get("email"), body.get("password")
    if not email or not password or len(password) < 8:
        return jsonify({"error": "email and password (min 8 chars) required"}), 400
    if email in USERS:
        return jsonify({"error": "email already registered"}), 409
    USERS[email] = {"id": str(uuid.uuid4()), "password": password, "role": "customer"}
    return jsonify({"id": USERS[email]["id"], "email": email}), 201


@app.post("/auth/login")
def login():
    body = request.get_json(silent=True) or {}
    email, password = body.get("email"), body.get("password")
    user = USERS.get(email)
    if not user or user["password"] != password:
        return jsonify({"error": "invalid credentials"}), 401
    token = str(uuid.uuid4())
    TOKENS[token] = email
    return jsonify({"token": token, "role": user["role"]}), 200


@app.get("/products")
def list_products():
    items = list(PRODUCTS.values())
    category = request.args.get("category")
    min_price = request.args.get("min_price", type=float)
    max_price = request.args.get("max_price", type=float)
    if category:
        items = [p for p in items if p["category"] == category]
    if min_price is not None:
        items = [p for p in items if p["price"] >= min_price]
    if max_price is not None:
        items = [p for p in items if p["price"] <= max_price]
    return jsonify(items), 200


@app.post("/products")
def create_product():
    user, email, _ = current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    if user["role"] != "admin":
        return jsonify({"error": "admin role required"}), 403
    body = request.get_json(silent=True) or {}
    for field in ("name", "price", "category", "stock"):
        if field not in body:
            return jsonify({"error": f"missing field: {field}"}), 400
    pid = str(uuid.uuid4())
    PRODUCTS[pid] = {"id": pid, **body}
    return jsonify(PRODUCTS[pid]), 201


@app.get("/products/<pid>")
def get_product(pid):
    p = PRODUCTS.get(pid)
    if not p:
        return jsonify({"error": "product not found"}), 404
    return jsonify(p), 200


@app.post("/cart")
def add_to_cart():
    user, email, _ = current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    body = request.get_json(silent=True) or {}
    pid, qty = body.get("product_id"), body.get("qty", 1)
    product = PRODUCTS.get(pid)
    if not product:
        return jsonify({"error": "product not found"}), 404
    if qty < 1 or qty > product["stock"]:
        return jsonify({"error": "invalid quantity / insufficient stock"}), 400
    CARTS.setdefault(email, []).append({"product_id": pid, "qty": qty})
    return jsonify({"items": CARTS[email]}), 200


@app.get("/cart")
def get_cart():
    user, email, _ = current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    return jsonify({"items": CARTS.get(email, [])}), 200


@app.post("/orders")
def checkout():
    user, email, _ = current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    items = CARTS.get(email, [])
    if not items:
        return jsonify({"error": "cart is empty"}), 400
    total = 0.0
    for item in items:
        p = PRODUCTS[item["product_id"]]
        total += p["price"] * item["qty"]
        p["stock"] -= item["qty"]
    order_id = str(uuid.uuid4())
    order = {"id": order_id, "owner": email, "items": items, "total": round(total, 2), "status": "confirmed"}
    ORDERS[order_id] = order
    CARTS[email] = []
    return jsonify(order), 201


@app.get("/orders/<order_id>")
def get_order(order_id):
    user, email, _ = current_user()
    if not user:
        return jsonify({"error": "authentication required"}), 401
    order = ORDERS.get(order_id)
    if not order:
        return jsonify({"error": "order not found"}), 404
    if order["owner"] != email and user["role"] != "admin":
        return jsonify({"error": "forbidden"}), 403
    return jsonify(order), 200


if __name__ == "__main__":
    app.run(port=5055)
