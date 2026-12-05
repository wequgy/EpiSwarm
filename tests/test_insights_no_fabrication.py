"""Phase 4 Insights Integrity Tests: zero fabricated literals, paired counterfactual matching, honest advisor."""

from pathlib import Path
from fastapi.testclient import TestClient

from episwarm.api.main import app


FORBIDDEN_LITERALS = [
    "Remedy X Cures Infection",
    "Hospital Bed Shortage False Flag",
    "+50 Ventilated Beds",
    "Decreases daytime commercial transmission contacts by 42%",
    "Lowers effective transmission reproduction R_eff by ~0.35",
    "Dispersion k = 0.18",
    "Seed = Day 0 (5 initial infections)",
    "Elder Residents (80+) & Low Income Workers",
    "Opted to self-isolate at home after noticing acute symptoms on Day 14",
]


def test_insights_and_advisor_contain_zero_fabricated_literals():
    insights_src = Path("src/episwarm/api/v2/insights.py").read_text(encoding="utf-8")
    main_src = Path("src/episwarm/api/main.py").read_text(encoding="utf-8")
    combined = insights_src + "\n" + main_src
    for lit in FORBIDDEN_LITERALS:
        assert lit not in combined, f"Forbidden fabricated literal found in insights/advisor: '{lit}'"


def test_advisor_unavailable_without_valid_job():
    with TestClient(app) as client:
        resp = client.post("/api/advisor/consult", json={"prompt": "Analyze", "simulation_context": {}})
        assert resp.status_code == 200
        data = resp.json()
        assert data["available"] is False
        assert data["status"] == "advisor_unavailable"
