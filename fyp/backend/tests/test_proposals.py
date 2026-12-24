from .conftest import auth_header
from .test_panels import formed_group

PDF = ("p.pdf", b"%PDF-1.4 test", "application/pdf")
BODY = dict(title="Smart Irrigation Scheduler", problem_statement="Farmers waste water because irrigation is scheduled by guesswork.",
            objectives="Build a soil sensor dashboard and an automatic watering schedule.", scope_description="Web dashboard and a simulated sensor feed. No hardware.")


def submit(client, h, files=None, **over):
    return client.post("/student/project/proposals", data={**BODY, **over}, files={"file": PDF} if files is None else files, headers=h)


def approved_ids(client, h):
    return [p["project_id"] for p in client.get("/student/projects", headers=h).json()]


def test_access_control(client, coord):
    s = auth_header(client, "student01@fyp.test")
    assert client.get("/coordinator/proposals", headers=s).status_code == 403
    assert client.post("/coordinator/proposals/1/decision", json={"outcome": "Accepted"}, headers=auth_header(client, "supervisor1@fyp.test")).status_code == 403
    assert client.get("/student/project", headers=auth_header(client, "supervisor1@fyp.test")).status_code == 403


def test_seeded_proposals(client, coord):
    rows = client.get("/coordinator/proposals", headers=coord).json()
    by = {r["group_code"]: r for r in rows}
    assert by["FYP-F23-02"]["attempts_rejected"] == 2 and by["FYP-F23-02"]["deferred"] and by["FYP-F23-02"]["outcome"] == "Rejected"
    assert by["FYP-F23-04"]["outcome"] == "Accepted" and by["FYP-F23-04"]["version_no"] == 2 and not by["FYP-F23-04"]["flagged"]
    assert by["FYP-F23-01"]["version_no"] == 2 and not by["FYP-F23-01"]["deferred"]
    one = client.get(f"/coordinator/proposals/{by['FYP-F23-04']['proposal_id']}", headers=coord).json()
    assert one["title"] and one["lock_until"]


def test_choose_industry_project(client, coord):
    gid, code, a, b = formed_group(client, coord, "ip")
    v = client.get("/student/project", headers=a).json()
    assert v["kind"] == "none" and v["can_choose"] and v["turnitin_limit"] == 17
    pid = approved_ids(client, a)[0]
    assert client.post("/student/project/choose", json={"project_id": 99999}, headers=a).status_code == 404
    r = client.post("/student/project/choose", json={"project_id": pid}, headers=a)
    assert r.status_code == 200 and r.json()["kind"] == "industrial" and r.json()["project"]["group_code"] == code
    assert pid not in approved_ids(client, b)                                                      # taken
    assert client.post("/student/project/choose", json={"project_id": pid}, headers=b).status_code == 409
    assert submit(client, a).status_code == 409                                                    # industrial groups do not submit own proposals
    # coordinator Turnitin check against the project
    d = lambda pct, typ="Project Proposal": client.post("/coordinator/documents", data=dict(group_id=gid, document_type=typ, turnitin_pct=pct), files={"file": PDF}, headers=coord)
    assert d(5, "Proposal").status_code == 400
    r = d(20)
    assert r.status_code == 201 and r.json()["checks"][-1]["status"] == "Fail"
    r = d(17.0)
    assert r.json()["checks"][-1]["status"] == "Pass" and len(r.json()["checks"]) == 2              # 17 is still a pass
    assert d(17.01, "FYP-I Report").json()["checks"][-1]["status"] == "Fail"
    assert [c["status"] for c in client.get("/student/project", headers=b).json()["doc_checks"]] == ["Fail", "Pass", "Fail"]
    assert client.post("/coordinator/documents", data=dict(group_id=gid, document_type="Bogus", turnitin_pct=1), files={"file": PDF}, headers=coord).status_code == 400
    assert client.post("/coordinator/documents", data=dict(group_id=gid, document_type="FYP-I Report", turnitin_pct=1), files={"file": ("a.txt", b"x", "text/plain")}, headers=coord).status_code == 400
    # cannot give the project back once checked
    assert client.delete("/student/project/choose", headers=a).status_code == 409


def test_release_project(client, coord):
    gid, code, a, b = formed_group(client, coord, "rl")
    pid = approved_ids(client, a)[0]
    client.post("/student/project/choose", json={"project_id": pid}, headers=a)
    r = client.delete("/student/project/choose", headers=b)
    assert r.status_code == 200 and r.json()["kind"] == "none" and pid in approved_ids(client, a)


def test_proposal_flow(client, coord):
    gid, code, a, b = formed_group(client, coord, "pf")
    assert submit(client, a, files={"file": ("x.txt", b"hi", "text/plain")}).status_code == 400
    assert submit(client, a, title="x").status_code == 422
    # flagged: copy an archived proposal word for word
    arch = client.get("/coordinator/proposals", headers=coord)            # make sure the endpoint works before
    assert arch.status_code == 200
    from sqlalchemy import text
    from app.database import engine
    with engine.connect() as c:
        title, summary = c.execute(text("SELECT title, summary FROM Archive_proposal ORDER BY archive_id LIMIT 1")).one()
    r = submit(client, a, title=title, problem_statement=summary, objectives=summary, scope_description=summary)
    assert r.status_code == 201
    p = r.json()["proposals"][0]
    assert p["flagged"] and p["similarity_pct"] >= 75 and p["version_no"] == 1 and p["matches"] and title in p["matches"][0]
    assert not r.json()["can_submit"]                                      # waiting for a decision
    assert submit(client, b).status_code == 409
    pid = p["proposal_id"]
    row = [x for x in client.get("/coordinator/proposals?pending_only=true", headers=coord).json() if x["group_code"] == code][0]
    assert row["flagged"] and row["outcome"] is None
    assert client.post(f"/coordinator/proposals/{pid}/decision", json={"outcome": "Accepted"}, headers=coord).status_code == 409   # too similar
    assert client.post(f"/coordinator/proposals/{pid}/decision", json={"outcome": "Revise"}, headers=coord).status_code == 400     # reason needed
    assert client.get(f"/coordinator/proposals/{pid}/file", headers=coord).status_code == 200
    r = client.post(f"/coordinator/proposals/{pid}/decision", json={"outcome": "Revise", "reason": "Too close to an archived project."}, headers=coord)
    assert r.status_code == 200 and r.json()["outcome"] == "Revise" and not r.json()["deferred"]
    assert client.post(f"/coordinator/proposals/{pid}/decision", json={"outcome": "Rejected", "reason": "x"}, headers=coord).status_code == 409   # decided already
    v = client.get("/student/project", headers=a).json()
    assert v["can_submit"] and v["proposals"][0]["decision_reason"] == "Too close to an archived project."

    # a fresh version is accepted; version 2 locks the idea for three years and names the group's project
    r = submit(client, b)
    assert r.status_code == 201 and r.json()["proposals"][0]["version_no"] == 2 and not r.json()["proposals"][0]["flagged"]
    pid2 = r.json()["proposals"][0]["proposal_id"]
    r = client.post(f"/coordinator/proposals/{pid2}/decision", json={"outcome": "Accepted"}, headers=coord)
    assert r.status_code == 200 and r.json()["outcome"] == "Accepted"
    v = client.get("/student/project", headers=a).json()
    assert v["proposals"][0]["lock_until"] and int(v["proposals"][0]["lock_until"][:4]) >= 2029 and not v["can_submit"]
    assert [g for g in client.get("/coordinator/groups", headers=coord).json() if g["group_code"] == code]
    assert submit(client, a).status_code == 409                         # already accepted
    # Turnitin on the accepted proposal and the later report
    docs = lambda pct, typ: client.post("/coordinator/documents", data=dict(group_id=gid, document_type=typ, turnitin_pct=pct), files={"file": PDF}, headers=coord)
    assert docs(8, "Proposal").status_code == 201
    assert docs(8, "Project Proposal").status_code == 400
    assert docs(12.5, "FYP-I Report").json()["checks"][-1]["status"] == "Pass"
    assert [x for x in client.get("/coordinator/documents", headers=coord).json() if x["group_code"] == code][0]["kind"] == "own"


def test_two_rejections_defer(client, coord):
    gid, code, a, b = formed_group(client, coord, "df")
    for n in (1, 2):
        r = submit(client, a, title=f"Weak idea {n} on campus parking", problem_statement="Parking is hard to find at the campus every morning.")
        assert r.status_code == 201, r.text
        pid = r.json()["proposals"][0]["proposal_id"]
        r = client.post(f"/coordinator/proposals/{pid}/decision", json={"outcome": "Rejected", "reason": "Scope too broad."}, headers=coord)
        assert r.status_code == 200 and r.json()["attempts_rejected"] == n and r.json()["deferred"] == (n == 2)
    v = client.get("/student/project", headers=a).json()
    assert v["deferred"] and not v["can_submit"] and "deferral" in v["notice"]
    assert submit(client, a).status_code == 409
