import uuid

from .conftest import auth_header, unique_email
from .test_groups import eligible_student


def by_name(rows, key, value):
    return [r for r in rows if r[key] == value][0]


def new_staff(client, coord, role, also_panel=False):
    """Create, activate and return (email, full_name, headers) for a staff member."""
    email = unique_email("pm")
    name = "PYTEST Staff " + uuid.uuid4().hex[:5]
    r = client.post("/coordinator/staff", headers=coord, json=dict(
        email=email, full_name=name, role=role, designation="Lecturer", department="Computer Science", also_panel_member=also_panel))
    assert r.status_code == 201, r.text
    token = r.json()["invite_url"].split("token=")[1]
    assert client.post("/auth/accept-invite", json={"token": token, "password": "StaffPass123!"}).status_code == 200
    return email, name, auth_header(client, email, "StaffPass123!")


def member_id(client, coord, name):
    return by_name(client.get("/coordinator/panel-members", headers=coord).json(), "full_name", name)["panel_member_id"]


def supervisor_id(client, coord, name):
    return by_name(client.get("/coordinator/supervisors", headers=coord).json(), "full_name", name)["supervisor_id"]


def group_id(client, coord, code):
    return by_name(client.get("/coordinator/groups", headers=coord).json(), "group_code", code)["group_id"]


def formed_group(client, coord, tag):
    """Two eligible students, one group with both as members, no supervisor. Returns (group_id, code, headers_a, headers_b)."""
    a_mail, a = eligible_student(client, coord, tag + "a")
    b_mail, b = eligible_student(client, coord, tag + "b")
    client.post("/student/group", headers=a)
    bid = [c for c in client.get("/student/group/candidates", headers=a).json() if c["full_name"] == f"Test {tag}b"][0]["student_id"]
    client.post("/student/group/invite", json={"student_id": bid}, headers=a)
    client.post(f"/student/invitations/{client.get('/student/invitations', headers=b).json()[0]['membership_id']}/accept", headers=b)
    code = client.get("/student/group", headers=a).json()["group_code"]
    return group_id(client, coord, code), code, a, b


# ---------------------------------------------------------------- access
def test_access_control(client, coord):
    for who in ("student01@fyp.test", "supervisor1@fyp.test", "panel1@fyp.test", "industry1@fyp.test"):
        h = auth_header(client, who)
        assert client.get("/coordinator/panels", headers=h).status_code == 403
        assert client.get("/coordinator/panel-members", headers=h).status_code == 403
        assert client.put("/coordinator/groups/1/supervisor", json={"supervisor_id": 1}, headers=h).status_code == 403
    assert client.get("/coordinator/panels").status_code == 401
    assert client.get("/panel/my").status_code == 401


# ---------------------------------------------------------------- seeded data
def test_pool_and_seeded_panels(client, coord):
    pool = client.get("/coordinator/panel-members", headers=coord).json()
    seeded = [p for p in pool if not p["email"].startswith("pytest")]
    assert len(seeded) == 6
    assert sorted(p["email"] for p in seeded if p["is_supervisor"]) == ["supervisor1@fyp.test", "supervisor2@fyp.test", "supervisor3@fyp.test"]
    assert all(p["permission"] == "Active" for p in seeded)
    assert by_name(pool, "email", "panel3@fyp.test")["panels"] == 3      # P2, P3, P5

    panels = client.get("/coordinator/panels", headers=coord).json()
    p1 = by_name(panels, "panel_name", "Defense Panel A")
    assert p1["panel_type"] == "defense" and len(p1["members"]) == 3 and p1["has_evaluations"]
    assert {g["group_code"] for g in p1["groups"]} == {"FYP-F22-01", "FYP-F23-03", "FYP-F23-04", "FYP-F23-07"}
    assert not any(g["can_remove"] for g in p1["groups"])                          # all evaluated
    p3 = by_name(panels, "panel_name", "Technical Panel")
    assert not p3["has_evaluations"] and all(g["can_remove"] for g in p3["groups"])
    assert {g["group_code"] for g in p3["groups"]} == {"FYP-F23-04", "FYP-F23-05"}
    # nobody sits on the panel that evaluates their own group
    for p in panels:
        sup_on_panel = {m["full_name"] for m in p["members"] if m["is_supervisor"]}
        assert not sup_on_panel & {g["supervisor"] for g in p["groups"]}


# ---------------------------------------------------------------- panel CRUD and the conflict rule
def test_panel_lifecycle_and_conflicts(client, coord):
    pool = client.get("/coordinator/panel-members", headers=coord).json()
    pm1 = by_name(pool, "email", "supervisor1@fyp.test")["panel_member_id"]
    pm2 = by_name(pool, "email", "supervisor2@fyp.test")["panel_member_id"]
    ext = by_name(pool, "email", "panel2@fyp.test")["panel_member_id"]

    assert client.post("/coordinator/panels", json={"panel_name": "PYTEST bad", "panel_type": "party"}, headers=coord).status_code == 422
    r = client.post("/coordinator/panels", json={"panel_name": "PYTEST Panel", "panel_type": "defense", "eval_date": "2027-01-20"}, headers=coord)
    assert r.status_code == 201 and r.json()["eval_date"] == "2027-01-20" and r.json()["members"] == []
    pid = r.json()["panel_id"]
    r = client.put(f"/coordinator/panels/{pid}", json={"panel_name": "PYTEST Panel renamed", "panel_type": "poster", "eval_date": None}, headers=coord)
    assert r.json()["panel_type"] == "poster" and r.json()["eval_date"] is None
    assert client.put("/coordinator/panels/99999", json={"panel_name": "xx", "panel_type": "poster"}, headers=coord).status_code == 404

    # members
    assert client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": pm1}, headers=coord).status_code == 201
    assert client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": pm1}, headers=coord).status_code == 409
    assert client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": 99999}, headers=coord).status_code == 404
    client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": ext}, headers=coord)

    # groups: need a supervisor; own supervisor on the panel is refused
    g_f2402 = group_id(client, coord, "FYP-F24-02")        # formed, no supervisor
    r = client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": g_f2402}, headers=coord)
    assert r.status_code == 400 and "supervisor" in r.json()["detail"]
    g_f2301 = group_id(client, coord, "FYP-F23-01")        # supervised by supervisor1 (on this panel)
    r = client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": g_f2301}, headers=coord)
    assert r.status_code == 409 and "cannot evaluate their own group" in r.json()["detail"]
    g_f2305 = group_id(client, coord, "FYP-F23-05")        # supervisor4
    g_f2304 = group_id(client, coord, "FYP-F23-04")        # supervisor2
    r = client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": g_f2305}, headers=coord)
    assert r.status_code == 201 and r.json()["groups"][0]["group_code"] == "FYP-F23-05" and r.json()["groups"][0]["can_remove"]
    assert client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": g_f2305}, headers=coord).status_code == 409
    assert client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": 99999}, headers=coord).status_code == 404
    client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": g_f2304}, headers=coord)
    # adding supervisor2 now would put them on the panel that evaluates their own group
    r = client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": pm2}, headers=coord)
    assert r.status_code == 409 and "FYP-F23-04" in r.json()["detail"]

    # removing
    assert client.delete(f"/coordinator/panels/{pid}/groups/{g_f2304}", headers=coord).status_code == 200
    assert client.delete(f"/coordinator/panels/{pid}/groups/{g_f2304}", headers=coord).status_code == 404
    assert client.delete(f"/coordinator/panels/{pid}/members/{ext}", headers=coord).status_code == 200
    assert client.delete(f"/coordinator/panels/{pid}/members/{ext}", headers=coord).status_code == 404
    assert client.delete(f"/coordinator/panels/{pid}", headers=coord).status_code == 200
    assert client.delete(f"/coordinator/panels/{pid}", headers=coord).status_code == 404


def test_evaluated_panels_are_protected(client, coord):
    panels = client.get("/coordinator/panels", headers=coord).json()
    p1 = by_name(panels, "panel_name", "Defense Panel A")
    assert client.delete(f"/coordinator/panels/{p1['panel_id']}", headers=coord).status_code == 409
    gid = p1["groups"][0]["group_id"]
    assert client.delete(f"/coordinator/panels/{p1['panel_id']}/groups/{gid}", headers=coord).status_code == 409
    chair = p1["members"][0]["panel_member_id"]                    # the member whose permission the evaluations use
    r = client.delete(f"/coordinator/panels/{p1['panel_id']}/members/{chair}", headers=coord)
    assert r.status_code == 409 and "already entered an evaluation" in r.json()["detail"]
    # rename and date change stay possible
    r = client.put(f"/coordinator/panels/{p1['panel_id']}", headers=coord,
                   json={"panel_name": p1["panel_name"], "panel_type": p1["panel_type"], "eval_date": p1["eval_date"]})
    assert r.status_code == 200


# ---------------------------------------------------------------- permissions
def test_permission_grant_and_revoke(client, coord):
    email, name, _ = new_staff(client, coord, "panel_member")
    pm = member_id(client, coord, name)
    row = by_name(client.get("/coordinator/panel-members", headers=coord).json(), "panel_member_id", pm)
    assert row["permission"] == "None" and not row["is_supervisor"]
    assert client.post(f"/coordinator/panel-members/{pm}/permission/revoke", headers=coord).status_code == 409   # nothing to revoke
    assert client.post(f"/coordinator/panel-members/{pm}/permission/grant", headers=coord).json()["permission"] == "Active"
    assert client.post(f"/coordinator/panel-members/{pm}/permission/grant", headers=coord).status_code == 409
    assert client.post(f"/coordinator/panel-members/{pm}/permission/revoke", headers=coord).json()["permission"] == "Revoked"
    assert client.post(f"/coordinator/panel-members/{pm}/permission/revoke", headers=coord).status_code == 409
    assert client.post(f"/coordinator/panel-members/{pm}/permission/grant", headers=coord).json()["permission"] == "Active"
    assert client.post("/coordinator/panel-members/99999/permission/grant", headers=coord).status_code == 404
    assert client.get("/panel/my", headers=auth_header(client, email, "StaffPass123!")).json()["permission"] == "Active"


def test_invited_member_cannot_be_used_yet(client, coord):
    email = unique_email("inv")
    name = "PYTEST Staff pending"
    client.post("/coordinator/staff", headers=coord, json=dict(email=email, full_name=name, role="panel_member",
                                                               designation="Lecturer", department="Computer Science"))
    pm = member_id(client, coord, name)
    pid = client.post("/coordinator/panels", json={"panel_name": "PYTEST Pending", "panel_type": "poster"}, headers=coord).json()["panel_id"]
    assert client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": pm}, headers=coord).status_code == 409
    assert client.post(f"/coordinator/panel-members/{pm}/permission/grant", headers=coord).status_code == 409
    assert by_name(client.get("/coordinator/panel-members", headers=coord).json(), "panel_member_id", pm)["account_status"] == "invited"
    client.delete(f"/coordinator/panels/{pid}", headers=coord)


# ---------------------------------------------------------------- supervisor assignment
def test_assign_and_change_supervisor(client, coord):
    gid, code, a, b = formed_group(client, coord, "as")
    sups = client.get("/coordinator/supervisors", headers=coord).json()
    s7, s8 = sups[6]["supervisor_id"], sups[7]["supervisor_id"]
    assert (s7, s8) == (7, 8)

    # a pending student request exists; the coordinator then decides directly
    client.post("/student/group/supervisor-requests", json={"supervisor_id": s8}, headers=a)
    assert client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": 99999}, headers=coord).status_code == 404
    r = client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": s7}, headers=coord)
    assert r.status_code == 200 and code in r.json()["message"]
    g = client.get("/student/group", headers=b).json()
    assert g["status"] == "Active" and g["supervisor"]["supervisor_id"] == s7
    assert [(x["supervisor_id"], x["status"]) for x in g["requests"]] == [(s7, "Accepted")]        # pending one removed, one Accepted row
    assert client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": s7}, headers=coord).json()["message"].endswith("already the supervisor of " + code + ".")

    # change to another supervisor: still exactly one Accepted request
    assert client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": s8}, headers=coord).status_code == 200
    g = client.get("/student/group", headers=a).json()
    assert g["supervisor"]["supervisor_id"] == s8 and [(x["supervisor_id"], x["status"]) for x in g["requests"]] == [(s8, "Accepted")]
    row = by_name(client.get("/coordinator/groups", headers=coord).json(), "group_code", code)
    assert row["supervisor_id"] == s8 and row["status"] == "Active"


def test_assign_supervisor_rules(client, coord):
    gid, code, a, b = formed_group(client, coord, "ar")
    # group already evaluated / completed cannot change
    done = group_id(client, coord, "FYP-F22-01")
    assert client.put(f"/coordinator/groups/{done}/supervisor", json={"supervisor_id": 1}, headers=coord).status_code == 409       # completed
    evaluated = group_id(client, coord, "FYP-F23-01")
    r = client.put(f"/coordinator/groups/{evaluated}/supervisor", json={"supervisor_id": 8}, headers=coord)
    assert r.status_code == 409 and "already submitted" in r.json()["detail"]

    # panel conflict: supervisor sits on the panel that evaluates the group
    email, name, _ = new_staff(client, coord, "supervisor", also_panel=True)
    new_sup = supervisor_id(client, coord, name)
    pm = member_id(client, coord, name)
    pid = client.post("/coordinator/panels", json={"panel_name": "PYTEST Conflict", "panel_type": "defense"}, headers=coord).json()["panel_id"]
    client.post(f"/coordinator/panels/{pid}/members", json={"panel_member_id": pm}, headers=coord)
    client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": 7}, headers=coord)
    assert client.post(f"/coordinator/panels/{pid}/groups", json={"group_id": gid}, headers=coord).status_code == 201
    r = client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": new_sup}, headers=coord)
    assert r.status_code == 409 and "PYTEST Conflict" in r.json()["detail"]
    client.delete(f"/coordinator/panels/{pid}", headers=coord)


def test_group_with_one_member_cannot_get_a_supervisor(client, coord):
    a_mail, a = eligible_student(client, coord, "one")
    client.post("/student/group", headers=a)
    code = client.get("/student/group", headers=a).json()["group_code"]
    gid = group_id(client, coord, code)
    r = client.put(f"/coordinator/groups/{gid}/supervisor", json={"supervisor_id": 7}, headers=coord)
    assert r.status_code == 409 and "fewer than 2" in r.json()["detail"]


# ---------------------------------------------------------------- the panel member's own page
def test_my_panels(client, coord):
    sup1 = client.get("/panel/my", headers=auth_header(client, "supervisor1@fyp.test")).json()
    assert sup1["permission"] == "Active"
    assert [p["panel_name"] for p in sup1["panels"]] == ["Defense Panel A", "Poster Panel"]
    p1 = sup1["panels"][0]
    assert p1["eval_date"] == "2026-12-08" and len(p1["fellow_members"]) == 2
    assert {g["group_code"] for g in p1["groups"]} == {"FYP-F22-01", "FYP-F23-03", "FYP-F23-04", "FYP-F23-07"}
    g = [x for x in p1["groups"] if x["group_code"] == "FYP-F23-04"][0]
    assert g["supervisor"] and len(g["members"]) == 4 and g["batch_name"] == "Fall 23"

    ext = client.get("/panel/my", headers=auth_header(client, "panel1@fyp.test")).json()
    assert [p["panel_name"] for p in ext["panels"]] == ["Defense Panel A", "Technical Panel"]

    for who in ("supervisor5@fyp.test", "student01@fyp.test", "industry1@fyp.test"):
        assert client.get("/panel/my", headers=auth_header(client, who)).status_code == 403
