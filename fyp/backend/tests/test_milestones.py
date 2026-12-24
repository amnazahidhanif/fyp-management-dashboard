from datetime import datetime, timedelta, timezone

from .conftest import auth_header
from .test_panels import formed_group, group_id


def local_now():
    return datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(hours=5)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S")


def batch_of(client, coord, code):
    return [g for g in client.get("/coordinator/groups", headers=coord).json() if g["group_code"] == code][0]["batch_name"]


def batch_id(client, coord, name):
    return [b for b in client.get("/coordinator/batches", headers=coord).json() if b["batch_name"] == name][0]["batch_id"]


def new_ms(client, coord, bid, title, due, phase="FYP-I"):
    r = client.post("/coordinator/milestones", headers=coord, json=dict(batch_id=bid, title=title, phase=phase, due_date=iso(due)))
    assert r.status_code == 201, r.text
    return r.json()


PDF = ("a.pdf", b"%PDF-1.4 test", "application/pdf")


def test_access_control(client, coord):
    for who in ("student01@fyp.test", "supervisor1@fyp.test", "industry1@fyp.test"):
        assert client.get("/coordinator/milestones", headers=auth_header(client, who)).status_code == 403
    assert client.get("/student/milestones", headers=auth_header(client, "supervisor1@fyp.test")).status_code == 403
    assert client.get("/supervisor/groups/1/progress", headers=auth_header(client, "student01@fyp.test")).status_code == 403
    assert client.get("/coordinator/milestones").status_code == 401


def test_seeded_tracker(client, coord):
    ms = client.get("/coordinator/milestones", headers=coord).json()
    f23 = [m for m in ms if m["batch_name"] == "Fall 23" and m["title"] == "SRS Document"][0]
    t = client.get(f"/coordinator/milestones/{f23['milestone_id']}/tracker", headers=coord).json()
    by = {r["group_code"]: r for r in t["rows"]}
    assert by["FYP-F23-06"]["status"] == "Late" and by["FYP-F23-01"]["status"] == "On time"
    assert t["milestone"]["late"] == 1 and t["milestone"]["on_time"] == 6 and not t["milestone"]["can_delete"]
    mid = [m for m in ms if m["batch_name"] == "Fall 23" and m["title"] == "Mid Evaluation Report"][0]
    row = client.get(f"/coordinator/milestones/{mid['milestone_id']}/tracker", headers=coord).json()
    assert {r["group_code"]: r["status"] for r in row["rows"]}["FYP-F23-05"] == "Missing"
    future = [m for m in ms if m["batch_name"] == "Fall 23" and m["title"] == "FYP-II Final Report"][0]
    assert future["pending"] == future["groups"] and future["can_delete"]
    assert client.get("/coordinator/milestones/99999/tracker", headers=coord).status_code == 404


def test_milestone_crud(client, coord):
    bid = batch_id(client, coord, "Fall 24")
    due = local_now() + timedelta(days=10)
    m = new_ms(client, coord, bid, "PYTEST Milestone", due)
    assert m["pending"] == m["groups"] and m["can_delete"]
    # duplicates in the same batch and phase are refused
    assert client.post("/coordinator/milestones", headers=coord, json=dict(batch_id=bid, title="pytest milestone", phase="FYP-I", due_date=iso(due))).status_code == 409
    assert client.post("/coordinator/milestones", headers=coord, json=dict(batch_id=bid, title="PYTEST Milestone", phase="FYP-II", due_date=iso(due))).status_code == 201
    assert client.post("/coordinator/milestones", headers=coord, json=dict(batch_id=99999, title="PYTEST x", phase="FYP-I", due_date=iso(due))).status_code == 404
    assert client.post("/coordinator/milestones", headers=coord, json=dict(batch_id=bid, title="PYTEST x", phase="FYP-III", due_date=iso(due))).status_code == 422
    r = client.put(f"/coordinator/milestones/{m['milestone_id']}", headers=coord,
                   json=dict(title="PYTEST Milestone", phase="FYP-II", description="d", due_date=iso(due)))
    assert r.status_code == 409                                               # equals the other milestone
    r = client.put(f"/coordinator/milestones/{m['milestone_id']}", headers=coord,
                   json=dict(title="PYTEST Renamed", phase="FYP-I", description="d", due_date=iso(due + timedelta(days=1))))
    assert r.status_code == 200 and r.json()["title"] == "PYTEST Renamed" and r.json()["description"] == "d"
    assert client.put("/coordinator/milestones/99999", headers=coord, json=dict(title="PYTEST q", phase="FYP-I", due_date=iso(due))).status_code == 404
    listed = client.get(f"/coordinator/milestones?batch_id={bid}", headers=coord).json()
    assert all(x["batch_id"] == bid for x in listed)
    for x in listed:
        if x["title"].startswith("PYTEST"):
            assert client.delete(f"/coordinator/milestones/{x['milestone_id']}", headers=coord).status_code == 200
    assert client.delete(f"/coordinator/milestones/{m['milestone_id']}", headers=coord).status_code == 404


def test_submit_flow_and_status(client, coord):
    gid, code, a, b = formed_group(client, coord, "ms")
    bname = client.get("/student/group", headers=a).json()["batch_name"]
    bid = batch_id(client, coord, bname)
    now = local_now()
    open_ms = new_ms(client, coord, bid, "PYTEST Open", now + timedelta(days=5))
    past_ms = new_ms(client, coord, bid, "PYTEST Past", now - timedelta(days=1), phase="FYP-II")

    mine = {m["title"]: m for m in client.get("/student/milestones", headers=a).json()}
    assert mine["PYTEST Open"]["status"] == "Pending" and mine["PYTEST Past"]["status"] == "Missing"
    assert not mine["PYTEST Open"]["has_file"] and mine["PYTEST Open"]["can_submit"]

    # file checks
    url = f"/student/milestones/{open_ms['milestone_id']}/submit"
    assert client.post(url, files={"file": ("a.txt", b"hello", "text/plain")}, headers=a).status_code == 400
    assert client.post(url, files={"file": ("a.pdf", b"%PDF-" + b"x" * (5 * 1024 * 1024), "application/pdf")}, headers=a).status_code == 413
    assert client.post("/student/milestones/99999/submit", files={"file": PDF}, headers=a).status_code == 404
    assert client.post(url, files={"file": PDF}, headers=auth_header(client, "supervisor1@fyp.test")).status_code == 403

    # on time (either member can upload for the group)
    r = client.post(url, files={"file": PDF}, headers=b)
    assert r.status_code == 200 and r.json()["status"] == "On time" and r.json()["has_file"]
    r = client.post(url, files={"file": ("c.zip", b"PK\x03\x04zip", "application/zip")}, headers=a)        # replace the file
    assert r.status_code == 200 and r.json()["status"] == "On time"
    assert client.get(f"/student/milestones/{open_ms['milestone_id']}/file", headers=a).status_code == 200
    assert client.get(f"/student/milestones/{past_ms['milestone_id']}/file", headers=a).status_code == 404

    # late
    r = client.post(f"/student/milestones/{past_ms['milestone_id']}/submit", files={"file": PDF}, headers=a)
    assert r.json()["status"] == "Late"

    # coordinator sees it and can download
    t = client.get(f"/coordinator/milestones/{open_ms['milestone_id']}/tracker", headers=coord).json()
    row = [x for x in t["rows"] if x["group_code"] == code][0]
    assert row["status"] == "On time" and row["has_file"] and t["milestone"]["on_time"] == 1 and not t["milestone"]["can_delete"]
    assert client.get(f"/coordinator/milestones/{open_ms['milestone_id']}/groups/{gid}/file", headers=coord).status_code == 200
    assert client.delete(f"/coordinator/milestones/{open_ms['milestone_id']}", headers=coord).status_code == 409

    # a student from another batch's group cannot submit to this milestone
    other = [m for m in client.get("/coordinator/milestones", headers=coord).json() if m["batch_name"] == "Fall 23"][0]
    assert client.post(f"/student/milestones/{other['milestone_id']}/submit", files={"file": PDF}, headers=a).status_code == 404


def test_progress_reports(client, coord):
    gid, code, a, b = formed_group(client, coord, "pr")
    sup = auth_header(client, "supervisor7@fyp.test")
    other = auth_header(client, "supervisor8@fyp.test")
    body = dict(report_date=str(local_now().date() - timedelta(days=3)), implementation_pct=20, completed_iterations=2, issues="none", next_steps="tests")
    # not supervised yet, then supervised by someone else
    assert client.post(f"/supervisor/groups/{gid}/reports", json=body, headers=sup).status_code == 404
    assert client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": 7}, headers=coord).status_code == 200
    assert client.post(f"/supervisor/groups/{gid}/reports", json=body, headers=other).status_code == 404
    assert client.get(f"/supervisor/groups/{gid}/progress", headers=other).status_code == 404

    r = client.post(f"/supervisor/groups/{gid}/reports", json=body, headers=sup)
    assert r.status_code == 201 and r.json()[0]["implementation_pct"] == 20 and r.json()[0]["can_edit"]
    # validation
    assert client.post(f"/supervisor/groups/{gid}/reports", json={**body, "implementation_pct": 101}, headers=sup).status_code == 422
    assert client.post(f"/supervisor/groups/{gid}/reports", json={**body, "report_date": str(local_now().date() + timedelta(days=2))}, headers=sup).status_code == 400
    r = client.post(f"/supervisor/groups/{gid}/reports", json={**body, "report_date": str(local_now().date()), "implementation_pct": 10}, headers=sup)
    assert r.status_code == 400 and "lower" in r.json()["detail"]
    # a later report with more progress
    r = client.post(f"/supervisor/groups/{gid}/reports", json={**body, "report_date": str(local_now().date()), "implementation_pct": 45}, headers=sup)
    assert r.status_code == 201 and [x["implementation_pct"] for x in r.json()] == [45, 20] and [x["can_edit"] for x in r.json()] == [True, False]
    # a back-dated report cannot exceed later progress
    r = client.post(f"/supervisor/groups/{gid}/reports", json={**body, "report_date": str(local_now().date() - timedelta(days=1)), "implementation_pct": 60}, headers=sup)
    assert r.status_code == 400 and "higher" in r.json()["detail"]

    # only the latest can be corrected
    reps = client.get(f"/supervisor/groups/{gid}/progress", headers=sup).json()["reports"]
    assert client.put(f"/supervisor/groups/{gid}/reports/{reps[1]['report_id']}", json=body, headers=sup).status_code == 409
    r = client.put(f"/supervisor/groups/{gid}/reports/{reps[0]['report_id']}", json={**body, "report_date": str(local_now().date()), "implementation_pct": 50, "issues": "fixed"}, headers=sup)
    assert r.status_code == 200 and r.json()[0]["implementation_pct"] == 50 and r.json()[0]["issues"] == "fixed"

    # students and coordinator can read them, nobody else
    assert [x["implementation_pct"] for x in client.get("/student/reports", headers=a).json()] == [50, 20]
    assert not any(x["can_edit"] for x in client.get("/student/reports", headers=b).json())
    assert len(client.get(f"/coordinator/groups/{gid}/reports", headers=coord).json()) == 2
    assert client.get("/coordinator/groups/99999/reports", headers=coord).status_code == 404
    assert client.get("/student/reports", headers=auth_header(client, "student01@fyp.test")).status_code == 200
    prog = client.get(f"/supervisor/groups/{gid}/progress", headers=sup).json()
    assert prog["group_code"] == code and prog["status"] == "Active" and prog["milestones"] is not None


def test_reports_need_active_group(client, coord):
    gid, code, a, b = formed_group(client, coord, "pa")
    done = group_id(client, coord, "FYP-F22-01")                   # completed, supervised by supervisor5
    sup5 = auth_header(client, "supervisor5@fyp.test")
    body = dict(report_date=str(local_now().date()), implementation_pct=100, completed_iterations=9)
    r = client.post(f"/supervisor/groups/{done}/reports", json=body, headers=sup5)
    assert r.status_code == 409 and "active" in r.json()["detail"]
