import uuid

from .conftest import auth_header, unique_email

PDF = b"%PDF-1.4\n%pytest transcript\n"


def new_student(client, coord, tag, batch_id=3):
    email = unique_email(tag)
    r = client.post("/auth/signup/student", json=dict(email=email, full_name=f"Test {tag}", password="Secret123!",
                                                        batch_id=batch_id, reg_no="PYT-" + uuid.uuid4().hex[:8], mobile="0300-1234567"))
    assert r.status_code == 201, r.text
    uid = [p for p in client.get("/coordinator/pending-users", headers=coord).json() if p["email"] == email][0]["user_id"]
    client.post(f"/coordinator/users/{uid}/approve", headers=coord)
    return email, auth_header(client, email, "Secret123!")


def submit(client, h, total=110, earned=105, file=True):
    files = {"transcript": ("t.pdf", PDF, "application/pdf")} if file else None
    return client.post("/student/eligibility", data={"total_credit_hours": total, "credit_hours_earned": earned}, files=files, headers=h)


def verify(client, coord, email, **body):
    rows = client.get("/coordinator/eligibility?filter=all", headers=coord).json()
    rid = [r for r in rows if r["email"] == email][0]["result_id"]
    return client.post(f"/coordinator/eligibility/{rid}/verify", json=body or None, headers=coord)


def eligible_student(client, coord, tag):
    email, h = new_student(client, coord, tag)
    assert submit(client, h).status_code == 200
    assert verify(client, coord, email).status_code == 200
    return email, h


def sid(client, h):
    return client.get("/student/group", headers=h).json()["members"][0]["student_id"]


# ---------------------------------------------------------------- 9a eligibility
def test_eligibility_flow(client, coord):
    email, h = new_student(client, coord, "elig")
    e = client.get("/student/eligibility", headers=h).json()
    assert e["state"] == "not_submitted" and e["min_credits"] == 100 and e["can_submit"]

    assert submit(client, h, file=False).status_code == 400                                    # transcript required first time
    r = client.post("/student/eligibility", data={"total_credit_hours": 110, "credit_hours_earned": 105},
                    files={"transcript": ("t.pdf", b"not a pdf", "application/pdf")}, headers=h)
    assert r.status_code == 400 and "PDF" in r.json()["detail"]
    assert submit(client, h, total=100, earned=105).status_code == 400                         # earned > total
    assert client.post("/student/eligibility", data={"total_credit_hours": 0, "credit_hours_earned": 0},
                       files={"transcript": ("t.pdf", PDF, "application/pdf")}, headers=h).status_code == 422

    # not eligible yet: cannot create a group
    assert client.post("/student/group", headers=h).status_code == 403

    r = submit(client, h, earned=90)
    assert r.status_code == 200 and r.json()["state"] == "waiting_verification" and r.json()["credit_check_status"] == "Fail"
    assert client.post("/student/group", headers=h).status_code == 403

    pend = [x for x in client.get("/coordinator/eligibility", headers=coord).json() if x["email"] == email][0]
    assert pend["has_file"] and pend["verified"] == "No" and pend["credit_check_status"] == "Fail"
    pdf = client.get(f"/coordinator/eligibility/{pend['result_id']}/transcript", headers=coord)
    assert pdf.status_code == 200 and pdf.content == PDF

    # verified but not enough credits
    assert verify(client, coord, email).json()["eligibility_status"] == "Not eligible"
    e = client.get("/student/eligibility", headers=h).json()
    assert e["state"] == "not_eligible" and e["can_submit"] and "100" in e["message"]
    assert not [x for x in client.get("/coordinator/eligibility", headers=coord).json() if x["email"] == email]   # left the pending queue

    # resubmitting without a new file is fine; coordinator corrects the numbers
    r = submit(client, h, earned=95, file=False)
    assert r.json()["state"] == "waiting_verification"
    v = verify(client, coord, email, credit_hours_earned=104)
    assert v.status_code == 200 and v.json()["credit_check_status"] == "Pass" and v.json()["registration_status"] == "Approved"
    assert client.get("/student/eligibility", headers=h).json()["state"] == "approved"

    # approved: locked
    assert submit(client, h).status_code == 409
    assert client.post("/student/group", headers=h).status_code == 201


def test_eligibility_permissions_and_demo_records(client, coord):
    sup = auth_header(client, "supervisor1@fyp.test")
    assert client.get("/student/eligibility", headers=sup).status_code == 403
    stu = auth_header(client, "student01@fyp.test")
    assert client.get("/coordinator/eligibility", headers=stu).status_code == 403
    pending = client.get("/coordinator/eligibility", headers=coord).json()
    assert "FA24-BSE-040" in [p["reg_no"] for p in pending]          # seeded, unverified
    allrows = client.get("/coordinator/eligibility?filter=all", headers=coord).json()
    bad = [r for r in allrows if r["reg_no"] in ("FA24-BSE-038", "FA24-BSE-039")]
    assert len(bad) == 2 and all(r["credit_check_status"] == "Fail" for r in bad)
    s40 = [r for r in pending if r["reg_no"] == "FA24-BSE-040"][0]
    assert client.get(f"/coordinator/eligibility/{s40['result_id']}/transcript", headers=coord).status_code == 404   # no file for demo data
    # a student who is already in a group cannot be re-verified
    g1 = [r for r in allrows if r["reg_no"] == "FA22-BSE-001"][0]
    assert client.post(f"/coordinator/eligibility/{g1['result_id']}/verify", headers=coord).status_code == 409


# ---------------------------------------------------------------- 9b groups and invitations
def test_group_invitation_lifecycle(client, coord):
    a_mail, a = eligible_student(client, coord, "ga")
    b_mail, b = eligible_student(client, coord, "gb")
    c_mail, c = eligible_student(client, coord, "gc")
    assert client.get("/student/group", headers=a).json() is None

    g = client.post("/student/group", headers=a).json()
    assert g["status"] == "Forming" and g["group_code"].startswith("FYP-F24-") and len(g["members"]) == 1
    assert client.post("/student/group", headers=a).status_code == 409                          # already in one
    assert not g["can_request_supervisor"] and g["can_invite"]

    cands = {x["full_name"] for x in client.get("/student/group/candidates", headers=a).json()}
    assert {"Test gb", "Test gc"} <= cands and "Test ga" not in cands
    b_student = [x for x in client.get("/student/group/candidates", headers=a).json() if x["full_name"] == "Test gb"][0]["student_id"]
    c_student = [x for x in client.get("/student/group/candidates", headers=a).json() if x["full_name"] == "Test gc"][0]["student_id"]

    # invite B and C
    g = client.post("/student/group/invite", json={"student_id": b_student}, headers=a).json()
    assert [i["full_name"] for i in g["invites"]] == ["Test gb"]
    assert client.post("/student/group/invite", json={"student_id": b_student}, headers=a).status_code == 409     # twice
    assert client.post("/student/group/invite", json={"student_id": 999999}, headers=a).status_code == 404
    client.post("/student/group/invite", json={"student_id": c_student}, headers=a)

    # B accepts -> group Formed with 2
    inv = client.get("/student/invitations", headers=b).json()
    assert len(inv) == 1 and inv[0]["members"] == ["Test ga"]
    g = client.post(f"/student/invitations/{inv[0]['membership_id']}/accept", headers=b).json()
    assert g["status"] == "Formed" and len(g["members"]) == 2 and len(g["invites"]) == 1
    assert client.post(f"/student/invitations/{inv[0]['membership_id']}/accept", headers=b).status_code == 404   # used
    assert client.get("/student/invitations", headers=b).json() == []
    assert client.post("/student/group", headers=b).status_code == 409

    # C declines
    inv = client.get("/student/invitations", headers=c).json()
    assert client.post(f"/student/invitations/{inv[0]['membership_id']}/decline", headers=c).status_code == 200
    assert client.get("/student/group", headers=c).json() is None
    assert len(client.get("/student/group", headers=a).json()["invites"]) == 0

    # someone else's invitation id is invisible
    assert client.post(f"/student/invitations/{inv[0]['membership_id']}/accept", headers=a).status_code == 404

    # B leaves: back to Forming; A (last member) leaving deletes the group
    assert client.post("/student/group/leave", headers=b).status_code == 200
    g = client.get("/student/group", headers=a).json()
    assert g["status"] == "Forming" and len(g["members"]) == 1 and not g["can_request_supervisor"]
    assert "deleted" in client.post("/student/group/leave", headers=a).json()["message"]
    assert client.get("/student/group", headers=a).json() is None
    assert client.post("/student/group/leave", headers=a).status_code == 404


def test_group_limits_and_cancel(client, coord):
    people = [eligible_student(client, coord, f"l{i}") for i in range(5)]
    a = people[0][1]
    client.post("/student/group", headers=a)
    ids = {x["full_name"]: x["student_id"] for x in client.get("/student/group/candidates", headers=a).json()}
    for i in (1, 2, 3):
        assert client.post("/student/group/invite", json={"student_id": ids[f"Test l{i}"]}, headers=a).status_code == 200
    # 1 active + 3 invited = 4: the fifth is refused
    r = client.post("/student/group/invite", json={"student_id": ids["Test l4"]}, headers=a)
    assert r.status_code == 409 and "at most 4" in r.json()["detail"]
    # cancel one invitation -> room again
    g = client.get("/student/group", headers=a).json()
    assert client.delete(f"/student/group/invites/{g['invites'][0]['membership_id']}", headers=a).status_code == 200
    assert client.post("/student/group/invite", json={"student_id": ids["Test l4"]}, headers=a).status_code == 200
    # everyone accepts: four members
    for i in (2, 3, 4):
        inv = client.get("/student/invitations", headers=people[i][1]).json()
        assert client.post(f"/student/invitations/{inv[0]['membership_id']}/accept", headers=people[i][1]).status_code == 200
    g = client.get("/student/group", headers=a).json()
    assert len(g["members"]) == 4 and g["status"] == "Formed" and not g["can_invite"]
    # student 1's cancelled invitation is gone
    assert client.get("/student/invitations", headers=people[1][1]).json() == []
    # cleanup path: members leave one by one down to the last
    for i in (2, 3, 4):
        assert client.post("/student/group/leave", headers=people[i][1]).status_code == 200


def test_invite_rules(client, coord):
    a_mail, a = eligible_student(client, coord, "ra")
    n_mail, n = new_student(client, coord, "rn")                 # approved account, no eligibility yet
    o_mail, o = new_student(client, coord, "ro", batch_id=2)      # other batch
    submit(client, o); verify(client, coord, o_mail)
    client.post("/student/group", headers=a)
    cands = [x["full_name"] for x in client.get("/student/group/candidates", headers=a).json()]
    assert "Test rn" not in cands and "Test ro" not in cands
    # seeded Fall 24 students that are grouped, short on credits or unverified never show up
    regs = {c["reg_no"] for c in client.get("/student/group/candidates", headers=a).json()}
    assert not regs & {"FA24-BSE-033", "FA24-BSE-037", "FA24-BSE-038", "FA24-BSE-039", "FA24-BSE-040"}
    # forcing an ineligible or other-batch student by id is refused even if the id is known
    ids = {}
    from app.database import engine
    from sqlalchemy import text
    with engine.connect() as conn:
        for email in (n_mail, o_mail, "student33@fyp.test", "student38@fyp.test"):
            ids[email] = conn.execute(text("SELECT s.student_id FROM Student s JOIN `User` u ON u.user_id=s.user_id WHERE u.email=:e"), {"e": email}).scalar()
    assert client.post("/student/group/invite", json={"student_id": ids[n_mail]}, headers=a).status_code == 409      # not eligible
    assert client.post("/student/group/invite", json={"student_id": ids[o_mail]}, headers=a).status_code == 404      # other batch
    assert client.post("/student/group/invite", json={"student_id": ids["student33@fyp.test"]}, headers=a).status_code == 409   # already grouped
    assert client.post("/student/group/invite", json={"student_id": ids["student38@fyp.test"]}, headers=a).status_code == 409   # short on credits
    client.post("/student/group/leave", headers=a)


# ---------------------------------------------------------------- 9c supervisor requests
def test_supervisor_request_flow(client, coord):
    a_mail, a = eligible_student(client, coord, "sa")
    b_mail, b = eligible_student(client, coord, "sb")
    sup5 = auth_header(client, "supervisor5@fyp.test")
    sup6 = auth_header(client, "supervisor6@fyp.test")
    client.post("/student/group", headers=a)
    b_id = [x for x in client.get("/student/group/candidates", headers=a).json() if x["full_name"] == "Test sb"][0]["student_id"]

    # supervisors list is available; request needs 2 members
    sups = client.get("/student/supervisors", headers=a).json()
    assert len(sups) >= 8 and {"supervisor_id", "full_name", "designation", "department", "groups"} <= set(sups[0])
    sp5, sp6 = sups[4]["supervisor_id"], sups[5]["supervisor_id"]        # seeded supervisors have ids 1-8 in order
    assert (sp5, sp6) == (5, 6)
    assert client.post("/student/group/supervisor-requests", json={"supervisor_id": sp5}, headers=a).status_code == 409

    client.post("/student/group/invite", json={"student_id": b_id}, headers=a)
    client.post(f"/student/invitations/{client.get('/student/invitations', headers=b).json()[0]['membership_id']}/accept", headers=b)
    g = client.get("/student/group", headers=a).json()
    assert g["can_request_supervisor"]

    # request 1 -> supervisor rejects
    g = client.post("/student/group/supervisor-requests", json={"supervisor_id": sp5}, headers=a).json()
    assert g["requests"][0]["status"] == "Pending" and not g["can_request_supervisor"]
    assert client.post("/student/group/supervisor-requests", json={"supervisor_id": sp6}, headers=a).status_code == 409   # one at a time
    code = g["group_code"]
    inbox = [r for r in client.get("/supervisor/requests", headers=sup5).json() if r["group_code"] == code]
    assert len(inbox) == 1 and sorted(inbox[0]["members"]) == ["Test sa", "Test sb"]
    # another supervisor cannot answer it
    assert client.post(f"/supervisor/requests/{inbox[0]['request_id']}/accept", headers=sup6).status_code == 404
    assert client.post(f"/supervisor/requests/{inbox[0]['request_id']}/reject", headers=sup5).status_code == 200
    assert client.post(f"/supervisor/requests/{inbox[0]['request_id']}/accept", headers=sup5).status_code == 409        # already answered

    # same supervisor again is refused, a different one works; cancel and re-send
    assert client.post("/student/group/supervisor-requests", json={"supervisor_id": sp5}, headers=a).status_code == 409
    g = client.post("/student/group/supervisor-requests", json={"supervisor_id": sp6}, headers=b).json()
    pend = [r for r in g["requests"] if r["status"] == "Pending"][0]
    assert client.delete(f"/student/group/supervisor-requests/{pend['request_id']}", headers=a).status_code == 200
    client.post("/student/group/supervisor-requests", json={"supervisor_id": sp6}, headers=a)

    # supervisor 6 accepts -> group Active, locked
    req = [r for r in client.get("/supervisor/requests", headers=sup6).json() if r["group_code"] == code and r["status"] == "Pending"][0]
    assert client.post(f"/supervisor/requests/{req['request_id']}/accept", headers=sup6).status_code == 200
    g = client.get("/student/group", headers=b).json()
    assert g["status"] == "Active" and g["supervisor"]["supervisor_id"] == sp6 and not g["can_invite"] and not g["can_leave"]
    assert client.post("/student/group/leave", headers=a).status_code == 409
    assert client.post("/student/group/invite", json={"student_id": 1}, headers=a).status_code == 409
    assert code in [x["group_code"] for x in client.get("/supervisor/groups", headers=sup6).json()]
    assert code not in [x["group_code"] for x in client.get("/supervisor/groups", headers=sup5).json()]

    # coordinator overview
    row = [x for x in client.get("/coordinator/groups", headers=coord).json() if x["group_code"] == code][0]
    assert row["status"] == "Active" and row["supervisor"] and sorted(row["members"]) == ["Test sa", "Test sb"]


def test_group_permissions(client, coord):
    ind = auth_header(client, "industry1@fyp.test")
    stu = auth_header(client, "student01@fyp.test")
    sup = auth_header(client, "supervisor1@fyp.test")
    assert client.get("/student/group", headers=sup).status_code == 403
    assert client.get("/supervisor/requests", headers=stu).status_code == 403
    assert client.get("/coordinator/groups", headers=stu).status_code == 403
    assert client.get("/supervisor/groups", headers=ind).status_code == 403
    assert client.get("/student/group").status_code == 401
    rows = client.get("/coordinator/groups", headers=coord).json()
    assert len(rows) >= 12
    g11 = [r for r in rows if r["group_code"] == "FYP-F24-01"][0]
    assert g11["pending_requests"] == 1 and len(g11["members"]) == 4
    # a seeded student sees their seeded group
    g = client.get("/student/group", headers=auth_header(client, "student33@fyp.test")).json()
    assert g["group_code"] == "FYP-F24-01" and len(g["members"]) == 4 and g["requests"][0]["status"] == "Pending"
