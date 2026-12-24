"""Steps 11b + 12 + 13: the whole path from a formed group to a marksheet, plus the rules around it."""
from datetime import date

from .conftest import auth_header
from .test_panels import formed_group, new_staff, member_id
from .test_proposals import BODY, PDF, submit

# batch Fall 24 uses scheme v2: FYP-I 27 panel + 18 supervisor, FYP-II 33 + 22
W = {1: (27, 18), 2: (33, 22)}


def phase_total(panel100, sup40, phase):
    wp, ws = W[phase]
    return round((panel100 / 100 * wp + sup40 / 40 * ws) / (wp + ws) * 100, 2)


def setup_group(client, coord, tag):
    """A supervised group with an accepted proposal, a passing FYP-I report, and a panel whose chair may enter marks."""
    gid, code, a, b = formed_group(client, coord, tag)
    assert client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": 7}, headers=coord).status_code == 200
    import uuid
    u = lambda: " ".join(uuid.uuid4().hex[i:i + 6] for i in range(0, 24, 6))
    r = submit(client, a, title=f"Marks flow {u()}", problem_statement=f"Unique problem {u()} {u()}", objectives=f"Unique objectives {u()} {u()}",
               scope_description=f"Unique scope {u()} {u()}")
    assert r.status_code == 201, r.text
    pid = r.json()["proposals"][0]["proposal_id"]
    assert client.post(f"/coordinator/proposals/{pid}/decision", json={"outcome": "Accepted"}, headers=coord).status_code == 200
    chair_mail, chair_name, chair = new_staff(client, coord, "panel_member")
    other_mail, other_name, other = new_staff(client, coord, "panel_member")
    cpm, opm = member_id(client, coord, chair_name), member_id(client, coord, other_name)
    panel = client.post("/coordinator/panels", json={"panel_name": f"PYTEST Marks {tag}", "panel_type": "defense", "eval_date": "2026-12-01"}, headers=coord).json()
    for pm in (cpm, opm):                                                    # chair first
        assert client.post(f"/coordinator/panels/{panel['panel_id']}/members", json={"panel_member_id": pm}, headers=coord).status_code == 201
    assert client.post(f"/coordinator/panels/{panel['panel_id']}/groups", json={"group_id": gid}, headers=coord).status_code == 201
    gp = client.get("/panel/evaluations", headers=chair).json()["groups"][0]["group_panel_id"]
    return dict(gid=gid, code=code, a=a, b=b, chair=chair, other=other, cpm=cpm, opm=opm, gp=gp, sup=auth_header(client, "supervisor7@fyp.test"),
                a_id=client.get("/student/group", headers=a).json()["members"][0]["student_id"], panel_id=panel["panel_id"])


def fill(form, factor):
    """Marks for every student and criterion: factor can be a number or {student_id: number}."""
    out = []
    for m in form["members"]:
        f = factor[m["student_id"]] if isinstance(factor, dict) else factor
        for c in form["criteria"]:
            out.append(dict(student_id=m["student_id"], rubric_component_id=c["rubric_component_id"], marks_obtained=round(c["max_marks"] * f, 2)))
    return out


def test_access_control(client, coord):
    for who in ("student01@fyp.test", "industry1@fyp.test"):
        h = auth_header(client, who)
        assert client.get("/panel/evaluations", headers=h).status_code == 403
        assert client.get("/coordinator/evaluations", headers=h).status_code == 403
    assert client.get("/coordinator/results", headers=auth_header(client, "supervisor1@fyp.test")).status_code == 403
    assert client.get("/student/results", headers=auth_header(client, "supervisor1@fyp.test")).status_code == 403
    assert client.get("/panel/evaluations").status_code == 401


def test_seeded_results(client, coord):
    rows = client.get("/coordinator/results", headers=coord).json()
    mine = [r for r in rows if r["group_code"] in ("FYP-F23-01",)] + [r for r in rows if r["final_total"]]
    assert any(r["result_status"] == "Pass" and r["marksheet_issued"] for r in rows)
    evs = client.get("/coordinator/evaluations", headers=coord).json()
    assert sum(1 for e in evs if e["state"] == "Submitted") == 1 and sum(1 for e in evs if e["state"] == "Locked") == 10
    # the one submitted demo evaluation (FYP-F23-08) is complete, so it can be locked; locking is shown in the browser test only
    assert [e for e in evs if e["state"] == "Submitted"][0]["ready"]


def test_whole_flow_to_marksheet(client, coord):
    c = setup_group(client, coord, "wf")
    a, b, chair, sup = c["a"], c["b"], c["chair"], c["sup"]
    base = f"/panel/evaluations/{c['gp']}"

    # --- gates: phase 1 waits for the Turnitin pass, phase 2 for FYP-I lock
    r = client.get(f"{base}/1", headers=chair).json()
    assert r["is_chair"] and not r["has_permission"] and r["blocked"] and "Turnitin" in r["blocked"] and not r["editable"]
    assert client.put(f"{base}/1", json={"scores": []}, headers=chair).status_code == 403          # no permission yet
    assert client.post(f"/coordinator/panel-members/{c['cpm']}/permission/grant", headers=coord).status_code == 200
    assert client.put(f"{base}/1", json={"scores": []}, headers=chair).status_code == 409          # report not checked
    docs = lambda pct: client.post("/coordinator/documents", data=dict(group_id=c["gid"], document_type="FYP-I Report", turnitin_pct=pct), files={"file": PDF}, headers=coord)
    assert docs(25).status_code == 201
    assert client.put(f"{base}/1", json={"scores": []}, headers=chair).status_code == 409          # failed check does not count
    assert docs(9).status_code == 201

    # --- chair rules
    form = client.get(f"{base}/1", headers=chair).json()
    assert form["editable"] and form["blocked"] is None and len(form["criteria"]) == 6 and sum(x["max_marks"] for x in form["criteria"]) == 100
    other = c["other"]
    assert client.put(f"{base}/1", json={"scores": []}, headers=other).status_code == 403          # second member is not the chair
    assert client.get(f"{base}/1", headers=a).status_code == 403
    assert client.get(f"{base}/1", headers=auth_header(client, "panel1@fyp.test")).status_code == 404   # not on this panel
    assert client.get(f"{base}/3", headers=chair).status_code == 404

    # --- validation, draft, submit
    crit = form["criteria"][0]
    bad = [dict(student_id=form["members"][0]["student_id"], rubric_component_id=crit["rubric_component_id"], marks_obtained=crit["max_marks"] + 1)]
    r = client.put(f"{base}/1", json={"scores": bad}, headers=chair)
    assert r.status_code == 400 and "too high" in r.json()["detail"]
    assert client.put(f"{base}/1", json={"scores": [dict(bad[0], student_id=1, marks_obtained=1)]}, headers=chair).status_code == 400   # not a member
    assert client.put(f"{base}/1", json={"scores": [dict(bad[0], rubric_component_id=99999, marks_obtained=1)]}, headers=chair).status_code == 400
    ids = [m["student_id"] for m in form["members"]]
    sa, sb = ids[0], ids[1]
    r = client.put(f"{base}/1", json={"comments": "draft", "scores": fill(form, {sa: 0.8, sb: 0.6})[:3]}, headers=chair)
    assert r.status_code == 200 and r.json()["state"] == "Draft"
    r = client.post(f"{base}/1/submit", headers=chair)
    assert r.status_code == 400 and "Missing" in r.json()["detail"]
    r = client.post(f"{base}/1/submit", json={"comments": "Good work", "scores": fill(form, {sa: 0.8, sb: 0.6})}, headers=chair)
    assert r.status_code == 200 and r.json()["state"] == "Submitted" and not r.json()["editable"] and r.json()["panel_total"] == 70.0
    assert client.put(f"{base}/1", json={"scores": []}, headers=chair).status_code == 409          # submitted: frozen

    # --- coordinator cannot lock before the supervisor has marked
    ev = [e for e in client.get("/coordinator/evaluations", headers=coord).json() if e["group_code"] == c["code"]][0]
    assert ev["state"] == "Submitted" and not ev["ready"] and ev["supervisor_marks_in"] == 0
    r = client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/lock", headers=coord)
    assert r.status_code == 409 and "0 of 2" in r.json()["detail"]

    # --- supervisor marks
    sm = client.get(f"/supervisor/groups/{c['gid']}/marks/1", headers=sup).json()
    assert [r["marks_obtained"] for r in sm["rows"]] == [None, None]
    assert client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=sa, marks_obtained=41)]}, headers=sup).status_code == 422
    assert client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=1, marks_obtained=10)]}, headers=sup).status_code == 400
    assert client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=sa, marks_obtained=32)]}, headers=auth_header(client, "supervisor8@fyp.test")).status_code == 404
    assert client.get(f"/supervisor/groups/{c['gid']}/marks/2", headers=sup).json()["blocked"]
    assert client.put(f"/supervisor/groups/{c['gid']}/marks/2", json={"marks": [dict(student_id=sa, marks_obtained=32)]}, headers=sup).status_code == 409
    client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=sa, marks_obtained=32, remarks="strong")]}, headers=sup)
    r = client.get(f"/coordinator/evaluations", headers=coord).json()
    assert [e for e in r if e["group_code"] == c["code"]][0]["supervisor_marks_in"] == 1
    assert client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/lock", headers=coord).status_code == 409
    r = client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=sb, marks_obtained=20)]}, headers=sup)
    assert r.status_code == 200 and [x["marks_obtained"] for x in r.json()["rows"]] == [32, 20]

    # --- students see nothing before publication; coordinator sends back, chair fixes, re-submit
    mine = client.get("/student/results", headers=a).json()
    assert all(p["total"] is None for p in mine["phases"]) and mine["grade"] is None
    assert client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/return", headers=coord).status_code == 200
    assert client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/return", headers=coord).status_code == 409
    assert client.post(f"{base}/1/submit", headers=chair).status_code == 200

    # --- lock phase 1: totals, decision, enrollment
    r = client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/lock", headers=coord)
    assert r.status_code == 200 and r.json()["state"] == "Locked"
    assert client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/lock", headers=coord).status_code == 409
    ta, tb = phase_total(80, 32, 1), phase_total(60, 20, 1)
    mine = client.get("/student/results", headers=a).json()["phases"][0]
    assert mine["total"] == ta and mine["panel_100"] == 80 and mine["supervisor_40"] == 32
    assert client.get("/student/results", headers=b).json()["phases"][0]["total"] == tb
    assert client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=sa, marks_obtained=10)]}, headers=sup).status_code == 409   # locked

    # --- phase 2
    form2 = client.get(f"{base}/2", headers=chair).json()
    assert form2["editable"] and form2["blocked"] is None and sum(x["max_marks"] for x in form2["criteria"]) == 100
    assert client.post(f"{base}/2/submit", json={"scores": fill(form2, {sa: 0.9, sb: 0.7})}, headers=chair).status_code == 200
    assert client.put(f"/supervisor/groups/{c['gid']}/marks/2", json={"marks": [dict(student_id=sa, marks_obtained=36), dict(student_id=sb, marks_obtained=28)]}, headers=sup).status_code == 200
    ev2 = [e for e in client.get("/coordinator/evaluations", headers=coord).json() if e["group_code"] == c["code"] and e["phase"] == 2][0]
    assert ev2["ready"]
    assert client.post(f"/coordinator/results/{sa}/marksheet", headers=coord).status_code == 409       # not final yet
    assert client.post(f"/coordinator/evaluations/{ev2['evaluation_id']}/lock", headers=coord).status_code == 200

    # --- final result: weights 45 / 55
    fa = round(ta * 45 / 100 + phase_total(90, 36, 2) * 55 / 100, 2)
    fb = round(tb * 45 / 100 + phase_total(70, 28, 2) * 55 / 100, 2)
    r = client.get("/student/results", headers=a).json()
    assert r["final_total"] == fa and r["grade"] and r["result_status"] == "Pass" and not r["marksheet"]
    assert client.get("/student/results", headers=b).json()["final_total"] == fb
    grade = lambda t: next(g for cut, g in [(85, "A"), (80, "A-"), (75, "B+"), (70, "B"), (65, "B-"), (60, "C+"), (55, "C"), (50, "D"), (0, "F")] if t >= cut)
    assert r["grade"] == grade(fa)
    assert [x for x in client.get("/coordinator/groups", headers=coord).json() if x["group_code"] == c["code"]][0]["status"] == "Completed"

    # --- marksheet
    assert client.get("/student/marksheet", headers=a).status_code == 404
    r = client.post(f"/coordinator/results/{sa}/marksheet", headers=coord)
    assert r.status_code == 200 and r.json()["marksheet_issued"] == str(date.today())
    pdf = client.get("/student/marksheet", headers=a)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-") and b"Final total" in pdf.content
    assert client.get(f"/coordinator/results/{sa}/marksheet", headers=coord).status_code == 200
    assert client.get("/student/marksheet", headers=b).status_code == 404
    assert client.get("/student/results", headers=a).json()["marksheet"]
    rows = [x for x in client.get("/coordinator/results?batch_id=3", headers=coord).json() if x["group_code"] is None or x["student_id"] in (sa, sb)]
    assert {x["student_id"] for x in rows} >= {sa, sb}

    # --- a completed group cannot be touched again
    assert client.put(f"{base}/2", json={"scores": []}, headers=chair).status_code == 409


def test_fail_in_phase_one_stops_the_group(client, coord):
    c = setup_group(client, coord, "ff")
    base = f"/panel/evaluations/{c['gp']}"
    client.post(f"/coordinator/panel-members/{c['cpm']}/permission/grant", headers=coord)
    assert client.post("/coordinator/documents", data=dict(group_id=c["gid"], document_type="FYP-I Report", turnitin_pct=3), files={"file": PDF}, headers=coord).status_code == 201
    form = client.get(f"{base}/1", headers=c["chair"]).json()
    ids = [m["student_id"] for m in form["members"]]
    assert client.post(f"{base}/1/submit", json={"scores": fill(form, 0.2)}, headers=c["chair"]).status_code == 200
    client.put(f"/supervisor/groups/{c['gid']}/marks/1", json={"marks": [dict(student_id=i, marks_obtained=8) for i in ids]}, headers=c["sup"])
    ev = [e for e in client.get("/coordinator/evaluations", headers=coord).json() if e["group_code"] == c["code"]][0]
    assert client.post(f"/coordinator/evaluations/{ev['evaluation_id']}/lock", headers=coord).status_code == 200
    r = client.get("/student/results", headers=c["a"]).json()
    assert r["grade"] == "F" and r["result_status"] == "Fail" and r["final_total"] is None
    assert client.get(f"{base}/2", headers=c["chair"]).json()["blocked"]                      # no FYP-II enrollment
    assert client.post(f"/coordinator/results/{ids[0]}/marksheet", headers=coord).status_code == 200


def test_revoked_permission_stops_marking(client, coord):
    c = setup_group(client, coord, "rv")
    client.post(f"/coordinator/panel-members/{c['cpm']}/permission/grant", headers=coord)
    client.post("/coordinator/documents", data=dict(group_id=c["gid"], document_type="FYP-I Report", turnitin_pct=3), files={"file": PDF}, headers=coord)
    base = f"/panel/evaluations/{c['gp']}"
    assert client.put(f"{base}/1", json={"scores": []}, headers=c["chair"]).status_code == 200
    client.post(f"/coordinator/panel-members/{c['cpm']}/permission/revoke", headers=coord)
    assert client.put(f"{base}/1", json={"scores": []}, headers=c["chair"]).status_code == 403
    assert client.get("/panel/evaluations", headers=c["chair"]).json()["permission"] == "None"
