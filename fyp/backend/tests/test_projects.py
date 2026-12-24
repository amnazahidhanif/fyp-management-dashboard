import pytest
from sqlalchemy import text

from app.database import engine
from .conftest import auth_header


def idea(title="PYTEST Smart Parking Finder", **kw):
    d = dict(title=title, description="A mobile app that shows free parking spots using sensor data from the lot.",
             difficulty_level="Intermediate", expected_deliverables="Prototype app, report, demo",
             duration="8 months", skills_needed="React, Python", reference_resources=None,
             confidentiality_notes="Sensor data stays on campus")
    d.update(kw)
    return d


@pytest.fixture(autouse=True)
def clean_ideas():
    def wipe():
        with engine.begin() as c:
            c.execute(text("DELETE FROM Industrial_project WHERE title LIKE 'PYTEST%'"))
    wipe()
    yield
    wipe()


def test_roles_are_separated(client, coord):
    ind = auth_header(client, "industry1@fyp.test")
    stu = auth_header(client, "student01@fyp.test")
    assert client.post("/industry/projects", json=idea(), headers=stu).status_code == 403
    assert client.get("/industry/projects", headers=coord).status_code == 403
    assert client.get("/coordinator/projects", headers=ind).status_code == 403
    assert client.get("/student/projects", headers=ind).status_code == 403
    assert client.get("/student/projects").status_code == 401


def test_seeded_lists(client, coord):
    rows = client.get("/coordinator/projects", headers=coord).json()
    assert sorted(r["status"] for r in rows).count("Taken") == 2 and len(rows) == 7
    taken = [r for r in rows if r["status"] == "Taken"]
    assert {r["group_code"] for r in taken} == {"FYP-F22-02", "FYP-F23-06"}
    rejected = [r for r in rows if r["status"] == "Rejected"][0]
    assert "datasets" in rejected["rejection_reason"] and rejected["group_code"] is None
    assert len(client.get("/coordinator/projects?status_filter=Approved", headers=coord).json()) == 2
    assert client.get("/coordinator/projects?status_filter=Nope", headers=coord).status_code == 422

    own = client.get("/industry/projects", headers=auth_header(client, "industry1@fyp.test")).json()
    assert {r["title"] for r in own} == {"Fleet Route Optimization Dashboard",
                                         "Warehouse Inventory Forecasting for Retail Distribution"}
    assert all(r["company_name"] == "Nexa Logistics" for r in own)


def test_partner_submits_and_validation(client):
    ind = auth_header(client, "industry3@fyp.test")
    r = client.post("/industry/projects", json=idea(), headers=ind)
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "Submitted" and r.json()["company_name"] == "Sapphire Health Systems"
    assert client.post("/industry/projects", json=idea(difficulty_level="Easy"), headers=ind).status_code == 422
    assert client.post("/industry/projects", json=idea(title="abc"), headers=ind).status_code == 422
    assert client.post("/industry/projects", json=idea(description="too short"), headers=ind).status_code == 422
    # optional fields may be blank
    r2 = client.post("/industry/projects", json=idea("PYTEST second", skills_needed="  ", confidentiality_notes=""), headers=ind)
    assert r2.status_code == 201 and r2.json()["skills_needed"] is None


def test_partners_cannot_touch_each_others_ideas(client):
    a = auth_header(client, "industry1@fyp.test")
    b = auth_header(client, "industry2@fyp.test")
    pid = client.post("/industry/projects", json=idea(), headers=a).json()["project_id"]
    assert client.put(f"/industry/projects/{pid}", json=idea("PYTEST hacked"), headers=b).status_code == 404
    assert client.delete(f"/industry/projects/{pid}", headers=b).status_code == 404
    assert pid not in [p["project_id"] for p in client.get("/industry/projects", headers=b).json()]


def test_review_flow_approve_reject_resubmit(client, coord):
    ind = auth_header(client, "industry4@fyp.test")
    stu = auth_header(client, "student05@fyp.test")
    pid = client.post("/industry/projects", json=idea(), headers=ind).json()["project_id"]

    # students only see approved ideas
    assert pid not in [p["project_id"] for p in client.get("/student/projects", headers=stu).json()]

    # coordinator improves the wording; status stays Submitted
    r = client.put(f"/coordinator/projects/{pid}", json=idea("PYTEST Smart Parking Finder v2"), headers=coord)
    assert r.status_code == 200 and r.json()["title"].endswith("v2") and r.json()["status"] == "Submitted"

    # reject needs a reason
    assert client.post(f"/coordinator/projects/{pid}/reject", json={"reason": ""}, headers=coord).status_code == 422
    r = client.post(f"/coordinator/projects/{pid}/reject", json={"reason": "Please add who maintains the sensors."}, headers=coord)
    assert r.json()["status"] == "Rejected" and "sensors" in r.json()["rejection_reason"]
    own = [p for p in client.get("/industry/projects", headers=ind).json() if p["project_id"] == pid][0]
    assert own["status"] == "Rejected" and own["rejection_reason"]
    assert client.post(f"/coordinator/projects/{pid}/reject", json={"reason": "again please"}, headers=coord).status_code == 409

    # partner fixes and resubmits: back to Submitted, reason cleared
    r = client.put(f"/industry/projects/{pid}", json=idea("PYTEST Smart Parking Finder v3"), headers=ind)
    assert r.status_code == 200 and r.json()["status"] == "Submitted" and r.json()["rejection_reason"] is None

    # approve: visible to students, locked for the partner
    assert client.post(f"/coordinator/projects/{pid}/approve", headers=coord).json()["status"] == "Approved"
    seen = [p for p in client.get("/student/projects", headers=stu).json() if p["project_id"] == pid]
    assert len(seen) == 1 and seen[0]["company_name"] == "Karakoram Telecom" and seen[0]["rejection_reason"] is None
    assert client.put(f"/industry/projects/{pid}", json=idea(), headers=ind).status_code == 409
    assert client.delete(f"/industry/projects/{pid}", headers=ind).status_code == 409
    assert client.post(f"/coordinator/projects/{pid}/approve", headers=coord).status_code == 409

    # the coordinator can still withdraw an approval, and re-approve a rejected idea
    assert client.post(f"/coordinator/projects/{pid}/reject", json={"reason": "Withdrawn: sponsor left."}, headers=coord).status_code == 200
    assert pid not in [p["project_id"] for p in client.get("/student/projects", headers=stu).json()]
    assert client.post(f"/coordinator/projects/{pid}/approve", headers=coord).status_code == 200


def test_delete_own_unapproved_idea(client):
    ind = auth_header(client, "industry3@fyp.test")
    pid = client.post("/industry/projects", json=idea(), headers=ind).json()["project_id"]
    assert client.delete(f"/industry/projects/{pid}", headers=ind).status_code == 200
    assert client.delete(f"/industry/projects/{pid}", headers=ind).status_code == 404


def test_taken_ideas_are_frozen(client, coord):
    taken = [p for p in client.get("/coordinator/projects?status_filter=Taken", headers=coord).json()][0]
    pid = taken["project_id"]
    assert client.put(f"/coordinator/projects/{pid}", json=idea(), headers=coord).status_code == 409
    assert client.post(f"/coordinator/projects/{pid}/approve", headers=coord).status_code == 409
    assert client.post(f"/coordinator/projects/{pid}/reject", json={"reason": "no longer wanted"}, headers=coord).status_code == 409
    owner = {"Indus Textiles": "industry2@fyp.test", "Nexa Logistics": "industry1@fyp.test"}[taken["company_name"]]
    h = auth_header(client, owner)
    assert client.put(f"/industry/projects/{pid}", json=idea(), headers=h).status_code == 409
    assert client.delete(f"/industry/projects/{pid}", headers=h).status_code == 409
    approved_ids = [p["project_id"] for p in client.get("/student/projects", headers=auth_header(client, "student01@fyp.test")).json()]
    assert pid not in approved_ids
