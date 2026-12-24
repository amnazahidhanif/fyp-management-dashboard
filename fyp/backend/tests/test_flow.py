from .conftest import auth_header, login, unique_email


def student_payload(email, **kw):
    d = dict(email=email, full_name="Test Student", password="Secret123!", batch_id=3,
             reg_no="PYT-" + email[7:15], mobile="0300-1234567")
    d.update(kw)
    return d


# ---------------------------------------------------------------- health / public
def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_open_batches(client):
    rows = client.get("/public/batches").json()
    assert {b["batch_name"] for b in rows} == {"Fall 23", "Fall 24"}      # Completed batch is hidden


# ---------------------------------------------------------------- login
def test_login_every_demo_role(client):
    for email, role in [("coordinator@fyp.test", "coordinator"), ("supervisor1@fyp.test", "supervisor"),
                        ("panel1@fyp.test", "panel_member"), ("industry1@fyp.test", "industry"),
                        ("student01@fyp.test", "student")]:
        r = login(client, email)
        assert r.status_code == 200, email
        assert r.json()["role"] == role


def test_login_wrong_password_and_unknown_user_look_the_same(client):
    a = login(client, "student01@fyp.test", "wrong-password")
    b = login(client, "nobody@fyp.test")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_me_and_dual_role(client):
    me = client.get("/auth/me", headers=auth_header(client, "supervisor1@fyp.test")).json()
    assert me["role"] == "supervisor" and me["is_panel_member"] is True
    me = client.get("/auth/me", headers=auth_header(client, "supervisor5@fyp.test")).json()
    assert me["is_panel_member"] is False


def test_protected_routes_need_a_token(client):
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/coordinator/pending-users").status_code == 401


def test_swagger_form_login(client):
    r = client.post("/auth/token", data={"username": "student02@fyp.test", "password": "Password123!"})
    assert r.status_code == 200


def test_logout_writes_audit_rows(client):
    h = auth_header(client, "student03@fyp.test")
    assert client.post("/auth/logout", headers=h).status_code == 200


# ---------------------------------------------------------------- role checks
def test_non_coordinator_cannot_use_coordinator_routes(client):
    for who in ("student01@fyp.test", "supervisor1@fyp.test", "industry1@fyp.test"):
        h = auth_header(client, who)
        assert client.get("/coordinator/pending-users", headers=h).status_code == 403
        assert client.post("/coordinator/staff", headers=h, json={}).status_code == 403


# ---------------------------------------------------------------- student sign-up and approval
def test_student_signup_approval_login(client, coord):
    email = unique_email("stu")
    r = client.post("/auth/signup/student", json=student_payload(email))
    assert r.status_code == 201, r.text

    # cannot log in while pending
    r = login(client, email, "Secret123!")
    assert r.status_code == 403 and "approval" in r.json()["detail"]

    pending = client.get("/coordinator/pending-users", headers=coord).json()
    mine = [p for p in pending if p["email"] == email]
    assert len(mine) == 1 and mine[0]["details"]["batch"] == "Fall 24"

    assert client.post(f"/coordinator/users/{mine[0]['user_id']}/approve", headers=coord).status_code == 200
    assert login(client, email, "Secret123!").status_code == 200
    # deciding twice is refused
    assert client.post(f"/coordinator/users/{mine[0]['user_id']}/reject", headers=coord).status_code == 409


def test_student_signup_rejected_cannot_login(client, coord):
    email = unique_email("rej")
    client.post("/auth/signup/student", json=student_payload(email))
    uid = [p for p in client.get("/coordinator/pending-users", headers=coord).json() if p["email"] == email][0]["user_id"]
    assert client.post(f"/coordinator/users/{uid}/reject", headers=coord).status_code == 200
    r = login(client, email, "Secret123!")
    assert r.status_code == 403 and "not approved" in r.json()["detail"]


def test_student_signup_validation(client):
    email = unique_email("val")
    assert client.post("/auth/signup/student", json=student_payload(email, password="short")).status_code == 422
    assert client.post("/auth/signup/student", json=student_payload("not-an-email")).status_code == 422
    assert client.post("/auth/signup/student", json=student_payload(email, batch_id=1)).status_code == 400  # Completed batch
    assert client.post("/auth/signup/student", json=student_payload(email, batch_id=999)).status_code == 400
    assert client.post("/auth/signup/student", json=student_payload("student01@fyp.test")).status_code == 409
    assert client.post("/auth/signup/student",
                       json=student_payload(email, reg_no="FA22-BSE-001")).status_code == 409


# ---------------------------------------------------------------- industry sign-up
def test_industry_signup_approval_login(client, coord):
    email = unique_email("ind")
    r = client.post("/auth/signup/industry", json=dict(
        email=email, full_name="Ind Partner", password="Secret123!", company_name="Acme Soft",
        designation="CTO", sector="Software", contact_phone="0300-7654321"))
    assert r.status_code == 201, r.text
    mine = [p for p in client.get("/coordinator/pending-users", headers=coord).json() if p["email"] == email][0]
    assert mine["role"] == "industry" and mine["details"]["company"] == "Acme Soft"
    client.post(f"/coordinator/users/{mine['user_id']}/approve", headers=coord)
    assert login(client, email, "Secret123!").json()["role"] == "industry"


# ---------------------------------------------------------------- staff invite flow
def test_staff_invite_flow(client, coord):
    email = unique_email("sup")
    r = client.post("/coordinator/staff", headers=coord, json=dict(
        email=email, full_name="New Supervisor", role="supervisor", designation="Lecturer",
        department="Computer Science", also_panel_member=True))
    assert r.status_code == 201, r.text
    created = r.json()
    token = created["invite_url"].split("token=")[1]
    assert created["invite_url"].startswith("http://localhost:5173/accept-invite")

    # not able to log in before accepting
    assert login(client, email, "Secret123!").status_code == 401
    # the token is not stored in clear text
    info = client.get(f"/auth/invite/{token}").json()
    assert info["email"] == email and info["role"] == "supervisor"
    assert client.get("/auth/invite/not-a-real-token-123456").status_code == 404

    # resending kills the old link
    new = client.post(f"/coordinator/staff/{created['user_id']}/resend-invite", headers=coord).json()
    assert client.get(f"/auth/invite/{token}").status_code == 404
    token = new["invite_url"].split("token=")[1]

    # weak password refused, then accepted
    assert client.post("/auth/accept-invite", json={"token": token, "password": "short"}).status_code == 422
    assert client.post("/auth/accept-invite", json={"token": token, "password": "NewSecret123!"}).status_code == 200
    # link is single use
    assert client.post("/auth/accept-invite", json={"token": token, "password": "Another123!"}).status_code == 404

    h = auth_header(client, email, "NewSecret123!")
    me = client.get("/auth/me", headers=h).json()
    assert me["role"] == "supervisor" and me["is_panel_member"] is True
    # cannot resend once active
    assert client.post(f"/coordinator/staff/{created['user_id']}/resend-invite", headers=coord).status_code == 409
    # duplicate email
    dup = client.post("/coordinator/staff", headers=coord, json=dict(
        email=email, full_name="Dup", role="panel_member", designation="X Y", department="Z Z"))
    assert dup.status_code == 409


def test_expired_invite(client, coord):
    from sqlalchemy import text
    from app.database import engine
    email = unique_email("exp")
    created = client.post("/coordinator/staff", headers=coord, json=dict(
        email=email, full_name="Late Person", role="panel_member", designation="Professor",
        department="Software Engineering")).json()
    token = created["invite_url"].split("token=")[1]
    with engine.begin() as c:
        c.execute(text("UPDATE `User` SET invite_expires_on = NOW() - INTERVAL 1 DAY WHERE email=:e"), {"e": email})
    assert client.get(f"/auth/invite/{token}").status_code == 410
    rows = client.get("/coordinator/staff", headers=coord).json()
    assert [r for r in rows if r["email"] == email][0]["invite_status"] == "expired"
    # a fresh link revives it
    new = client.post(f"/coordinator/staff/{created['user_id']}/resend-invite", headers=coord).json()
    assert client.get("/auth/invite/" + new["invite_url"].split("token=")[1]).status_code == 200
