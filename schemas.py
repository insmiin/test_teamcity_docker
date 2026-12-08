"""JSON Schemas for response-contract validation (jsonschema library)."""

PRODUCT_SCHEMA = {
    "type": "object",
    "required": ["id", "name", "price", "category", "stock"],
    "properties": {
        "id": {"type": "string"},
        "name": {"type": "string"},
        "price": {"type": "number", "minimum": 0},
        "category": {"type": "string"},
        "stock": {"type": "integer", "minimum": 0},
    },
    "additionalProperties": False,
}

ORDER_SCHEMA = {
    "type": "object",
    "required": ["id", "owner", "items", "total", "status"],
    "properties": {
        "id": {"type": "string"},
        "owner": {"type": "string", "format": "email"},
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "required": ["product_id", "qty"],
                "properties": {
                    "product_id": {"type": "string"},
                    "qty": {"type": "integer", "minimum": 1},
                },
            },
        },
        "total": {"type": "number", "minimum": 0},
        "status": {"type": "string", "enum": ["confirmed", "shipped", "cancelled"]},
    },
    "additionalProperties": False,
}

ERROR_SCHEMA = {
    "type": "object",
    "required": ["error"],
    "properties": {"error": {"type": "string"}},
}
