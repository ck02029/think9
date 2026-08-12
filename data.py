"""
Legacy seed documents — superseded by demo_exports/ ingested via ingestion.py.

Kept for reference. The demo pipeline reads Slack/Drive/email export JSON
from demo_exports/ instead of this file.

Each doc is tagged with:
  - brand:   which of Think9's 30+ brands it belongs to
  - domain:  sourcing / legal / brand / ops
  - outcome: what happened after the decision (used for confidence weighting)
"""

DOCUMENTS = [
    {
        "id": "doc_001",
        "brand": "NutriGlow",
        "domain": "sourcing",
        "title": "Vendor negotiation - PackRight Ltd",
        "text": (
            "NutriGlow negotiated packaging MOQ with PackRight Ltd down from "
            "10,000 to 4,000 units by committing to a 6-month rolling contract. "
            "Lead time confirmed at 18 days. Vendor was reliable, no quality issues "
            "reported after 3 shipment cycles."
        ),
        "outcome": "positive",
    },
    {
        "id": "doc_002",
        "brand": "PureCraft",
        "domain": "sourcing",
        "title": "Vendor dispute - PackRight Ltd",
        "text": (
            "PureCraft used PackRight Ltd for glass bottle sourcing. Two shipments "
            "arrived with cracked units exceeding 8% defect rate, above the 2% "
            "contractual threshold. Dispute resolved with a partial refund, but "
            "PureCraft moved sourcing to a backup vendor afterward."
        ),
        "outcome": "negative",
    },
    {
        "id": "doc_003",
        "brand": "Corporate",
        "domain": "legal",
        "title": "Standard vendor liability clause",
        "text": (
            "Think9's standard vendor contracts require a liability cap of 1.5x "
            "order value for defect-related claims, and a mandatory 48-hour "
            "defect reporting window. Any vendor refusing this clause requires "
            "legal sign-off before signing."
        ),
        "outcome": "policy",
    },
    {
        "id": "doc_004",
        "brand": "Corporate",
        "domain": "legal",
        "title": "Influencer contract dispute precedent",
        "text": (
            "A prior influencer collaboration for brand Verdant was halted after "
            "the creator violated an exclusivity clause by promoting a competitor. "
            "Legal recommends all influencer contracts now include a 90-day "
            "post-campaign exclusivity window with defined penalty terms."
        ),
        "outcome": "policy",
    },
    {
        "id": "doc_005",
        "brand": "Verdant",
        "domain": "brand",
        "title": "SKU discontinuation - Verdant Detox Tea",
        "text": (
            "Verdant Detox Tea was discontinued after 4 months due to low repeat "
            "purchase rate (9%) despite strong initial trial. Post-mortem found "
            "the flavor profile tested well in surveys but underperformed in "
            "real repurchase behavior. Recommendation: weight repurchase signals "
            "over survey scores for future flavor launches."
        ),
        "outcome": "negative",
    },
    {
        "id": "doc_006",
        "brand": "NutriGlow",
        "domain": "brand",
        "title": "Successful flavor launch - NutriGlow Mango Chia",
        "text": (
            "NutriGlow's Mango Chia variant hit 34% repeat purchase in the first "
            "quarter, well above the 20% category benchmark. Attributed to prior "
            "small-batch consumer testing with actual repurchase tracking rather "
            "than survey-only validation."
        ),
        "outcome": "positive",
    },
    {
        "id": "doc_007",
        "brand": "PureCraft",
        "domain": "ops",
        "title": "Meeting notes - Q2 ops sync",
        "text": (
            "PureCraft ops team flagged recurring 3-day customs delays for "
            "imported glass components. Team agreed to pre-clear customs "
            "documentation a week earlier starting next quarter to avoid "
            "production slowdowns."
        ),
        "outcome": "policy",
    },
    {
        "id": "doc_008",
        "brand": "Corporate",
        "domain": "ops",
        "title": "Cross-brand vendor bundling opportunity",
        "text": (
            "Ops review found three brands independently sourcing similar "
            "cardboard packaging from different vendors at different price "
            "points. Bundling volume across brands could unlock a 12-15% "
            "cost reduction based on vendor quote comparisons."
        ),
        "outcome": "policy",
    },
]
