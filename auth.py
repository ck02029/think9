"""
Demo auth — role-based brand/domain access filters.

Production would use SSO and a real permissions service.
"""

DEMO_USERS = {
    "corporate_admin": {
        "brands": ["Corporate", "Verdant", "NutriGlow", "PureCraft"],
        "domains": ["sourcing", "legal", "brand", "ops"],
    },
    "nutriglow_ops": {
        "brands": ["NutriGlow"],
        "domains": ["sourcing", "brand", "ops"],
    },
    "verdant_sourcing": {
        "brands": ["Verdant", "NutriGlow", "PureCraft"],
        "domains": ["sourcing"],
    },
}


def get_user(user_id=None):
    import os

    user_id = user_id or os.environ.get("DEMO_USER", "corporate_admin")
    if user_id not in DEMO_USERS:
        raise ValueError(f"Unknown demo user '{user_id}'. Choose: {', '.join(DEMO_USERS)}")
    return {"id": user_id, **DEMO_USERS[user_id]}


def filter_domains(requested_domains, user):
    allowed = set(user["domains"])
    return [d for d in requested_domains if d in allowed]


def filter_sources(sources, user):
    allowed_brands = set(user["brands"])
    return [s for s in sources if s.get("brand") in allowed_brands]


def can_access_brand(brand, user):
    return brand in user["brands"]
