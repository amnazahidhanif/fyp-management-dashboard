import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database import engine
from app.main import app

PREFIX = "pytest_"


def cleanup_students():
    """Remove everything that test students created: groups, invitations, requests, eligibility records, files."""
    import os
    from app import config
    with engine.begin() as conn:
        q = lambda sql, **kw: conn.execute(text(sql), kw).all()
        sids = [r[0] for r in q("SELECT s.student_id FROM Student s JOIN `User` u ON u.user_id=s.user_id WHERE u.email LIKE 'pytest\\_%'")]
        if not sids:
            return
        mark = ",".join(map(str, sids))
        rids = [r[0] for r in q(f"SELECT result_id FROM Result_record WHERE student_id IN ({mark})")]
        files = [r[0] for r in q(f"SELECT transcript_file FROM Result_record WHERE student_id IN ({mark})")]
        regs = [r[0] for r in q(f"SELECT registration_id FROM Registration WHERE result_id IN ({','.join(map(str, rids))})")] if rids else []
        gids = [r[0] for r in q(f"SELECT DISTINCT group_id FROM Group_membership WHERE registration_id IN ({','.join(map(str, regs))})")] if regs else []
        if gids:
            g = ",".join(map(str, gids))
            for f in q(f"SELECT file_path FROM Milestone_submission WHERE group_id IN ({g}) AND file_path IS NOT NULL"):
                files.append(f[0])
            fr = f"SELECT final_result_id FROM Final_result WHERE student_id IN ({mark})"
            ev = f"SELECT e.evaluation_id FROM Evaluation e JOIN Group_panel gp ON gp.group_panel_id=e.group_panel_id WHERE gp.group_id IN ({g})"
            for f in q(f"SELECT file_path FROM Marksheet_record WHERE student_id IN ({mark})"):
                files.append(f[0])
            for sql in [f"DELETE FROM Marksheet_record WHERE student_id IN ({mark})",
                        f"DELETE FROM Evaluation_score WHERE phase_result_id IN (SELECT phase_result_id FROM Phase_result WHERE final_result_id IN ({fr}))",
                        f"DELETE FROM FYP_enrollment_II WHERE group_id IN ({g})",
                        f"DELETE FROM FYP1_evaluation WHERE evaluation_id IN ({ev})",
                        f"DELETE e FROM Evaluation e JOIN Group_panel gp ON gp.group_panel_id=e.group_panel_id WHERE gp.group_id IN ({g})",
                        f"DELETE FROM Phase_result WHERE final_result_id IN ({fr})",
                        f"DELETE FROM Final_result WHERE student_id IN ({mark})",
                        f"DELETE FROM Supervisor_mark WHERE student_id IN ({mark})"]:
                conn.execute(text(sql))
            pids = [r[0] for r in q(f"SELECT proposal_id FROM Proposal WHERE group_id IN ({g})")]
            for f in q(f"SELECT file_path FROM Document_check WHERE project_id IN (SELECT project_id FROM Industrial_project WHERE group_id IN ({g}))"):
                files.append(f[0])
            conn.execute(text(f"DELETE FROM Document_check WHERE project_id IN (SELECT project_id FROM Industrial_project WHERE group_id IN ({g}))"))
            conn.execute(text(f"UPDATE Industrial_project SET group_id=NULL, status='Approved' WHERE group_id IN ({g})"))
            if pids:
                pl = ",".join(map(str, pids))
                sub = f"SELECT submission_id FROM Submission WHERE proposal_id IN ({pl})"
                for f in q(f"SELECT file_path FROM Submission WHERE proposal_id IN ({pl}) UNION SELECT file_path FROM Document_check WHERE submission_id IN ({sub})"):
                    files.append(f[0])
                conn.execute(text(f"DELETE FROM Document_check WHERE submission_id IN ({sub})"))
                conn.execute(text(f"DELETE FROM Deferral_record WHERE submission_id IN ({sub})"))
                conn.execute(text(f"DELETE FROM Submission WHERE proposal_id IN ({pl})"))
                conn.execute(text(f"DELETE FROM Similarity_check WHERE proposal_id IN ({pl})"))
                conn.execute(text(f"DELETE FROM Proposal WHERE proposal_id IN ({pl})"))
            conn.execute(text(f"DELETE FROM Milestone_submission WHERE group_id IN ({g})"))
            conn.execute(text(f"DELETE FROM Progress_report WHERE group_id IN ({g})"))
            conn.execute(text(f"DELETE FROM Group_panel WHERE group_id IN ({g})"))
            conn.execute(text(f"DELETE FROM Supervisor_request WHERE group_id IN ({g})"))
            conn.execute(text(f"DELETE FROM Group_membership WHERE group_id IN ({g})"))
            conn.execute(text(f"DELETE FROM fyp_group WHERE group_id IN ({g})"))
        if regs:
            conn.execute(text(f"DELETE FROM Group_membership WHERE registration_id IN ({','.join(map(str, regs))})"))
            conn.execute(text(f"DELETE FROM Registration WHERE registration_id IN ({','.join(map(str, regs))})"))
        if rids:
            conn.execute(text(f"DELETE FROM Result_record WHERE result_id IN ({','.join(map(str, rids))})"))
    for f in files:
        if f.startswith("uploads/"):
            try:
                os.remove(os.path.join(os.path.dirname(config.UPLOAD_DIR), f))
            except OSError:
                pass


def cleanup_marking():
    """Remove schemes (version 3 and up, or named PYTEST...), batches, panels and test students' data."""
    cleanup_students()
    with engine.begin() as conn:
        for sql in ["DELETE gp FROM Group_panel gp JOIN Panel p ON p.panel_id=gp.panel_id WHERE p.panel_name LIKE 'PYTEST%'",
                    "DELETE a FROM Panel_assignment a JOIN Panel p ON p.panel_id=a.panel_id WHERE p.panel_name LIKE 'PYTEST%'",
                    "DELETE FROM Panel WHERE panel_name LIKE 'PYTEST%'"]:
            conn.execute(text(sql))
    with engine.begin() as conn:
        for sql in [
            "DELETE ms FROM Milestone_submission ms JOIN Milestone m ON m.milestone_id=ms.milestone_id WHERE m.title LIKE 'PYTEST%'",
            "DELETE FROM Milestone WHERE title LIKE 'PYTEST%'",
            "DELETE FROM Batch WHERE batch_name LIKE 'PYTEST%'",
            "UPDATE Batch SET scheme_id = 2 WHERE batch_name = 'Fall 24' AND scheme_id <> 2",
            "DELETE rc FROM Rubric_component rc JOIN Rubric r ON r.rubric_id=rc.rubric_id JOIN Scheme_component c ON c.component_id=r.component_id JOIN Scheme s ON s.scheme_id=c.scheme_id WHERE s.version_no > 2 OR s.scheme_name LIKE 'PYTEST%'",
            "DELETE r FROM Rubric r JOIN Scheme_component c ON c.component_id=r.component_id JOIN Scheme s ON s.scheme_id=c.scheme_id WHERE s.version_no > 2 OR s.scheme_name LIKE 'PYTEST%'",
            "DELETE c FROM Scheme_component c JOIN Scheme s ON s.scheme_id=c.scheme_id WHERE s.version_no > 2 OR s.scheme_name LIKE 'PYTEST%'",
            "DELETE FROM Scheme WHERE version_no > 2 OR scheme_name LIKE 'PYTEST%'",
        ]:
            conn.execute(text(sql))


@pytest.fixture(scope="session")
def client():
    cleanup_marking()
    with TestClient(app) as c:
        yield c
    cleanup_marking()
    # remove everything the tests created (demo data is left alone)
    with engine.begin() as conn:
        ids = "SELECT user_id FROM `User` WHERE email LIKE 'pytest\\_%'"
        for sql in [
            f"DELETE FROM Audit_log WHERE user_id IN ({ids}) AND user_id > 56",
            f"DELETE FROM Student WHERE user_id IN ({ids})",
            f"DELETE FROM Industrial_member WHERE user_id IN ({ids})",
            f"DELETE FROM Evaluation_permission WHERE panel_member_id IN (SELECT panel_member_id FROM Panel_member WHERE user_id IN ({ids}))",
            f"DELETE FROM Panel_assignment WHERE panel_member_id IN (SELECT panel_member_id FROM Panel_member WHERE user_id IN ({ids}))",
            f"DELETE FROM Panel_member WHERE user_id IN ({ids})",
            f"DELETE FROM Supervisor WHERE user_id IN ({ids})",
            "DELETE FROM `User` WHERE email LIKE 'pytest\\_%'",
        ]:
            conn.execute(text(sql))


def unique_email(tag="u"):
    return f"{PREFIX}{tag}_{uuid.uuid4().hex[:8]}@fyp.test"


def login(client, email, password="Password123!"):
    return client.post("/auth/login", json={"email": email, "password": password})


def auth_header(client, email, password="Password123!"):
    r = login(client, email, password)
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="session")
def coord(client):
    return auth_header(client, "coordinator@fyp.test")
