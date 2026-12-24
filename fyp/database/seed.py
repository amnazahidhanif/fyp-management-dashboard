#!/usr/bin/env python3
"""
FYP Management System - dummy data seeder (MySQL 8).

    python seed.py              # drops and recreates fyp_db from schema.sql, then seeds
    python seed.py --no-reset   # seed into an already-created EMPTY schema

Deterministic: random.seed(42) + Faker.seed(42), so every run gives the same data.
Every derived total (Evaluation.total_marks, FYP1_evaluation.evaluation_score_100,
Phase_result.*, Final_result.*) is computed from the stored scores, never typed by hand.

All accounts use the password  Password123!
"""
import argparse
import os
import random
import re
import sys
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

import bcrypt
import pymysql
from dotenv import load_dotenv
from faker import Faker

HERE = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(HERE, ".env"))
load_dotenv(os.path.join(HERE, "..", ".env"))

PASSWORD = "Password123!"
NOW = datetime(2026, 12, 20, 12, 0)          # "today" of the demo
MIN_CREDITS = 100                            # earned credit hours needed to be eligible
TOTAL_CREDITS = 110
TURNITIN_LIMIT = Decimal("17")
SIMILARITY_FLAG = Decimal("75")

random.seed(42)
Faker.seed(42)
fake = Faker("en_US")


# ----------------------------------------------------------------- helpers
def D(x):
    return Decimal(str(x)).quantize(Decimal("0.01"), ROUND_HALF_UP)


def dt(y, m, d, h=10, mi=0):
    return datetime(y, m, d, h, mi)


def clip(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, v))


def marks(max_marks, pct):
    """Marks in 0.5 steps for a percentage of max_marks."""
    v = float(max_marks) * clip(pct) / 100.0
    return D(min(float(max_marks), round(v * 2) / 2))


def plus_years(d, n):
    try:
        return d.replace(year=d.year + n)
    except ValueError:                        # 29 Feb
        return d.replace(year=d.year + n, day=28)


def grade_for(total):
    t = float(total)
    for cut, g in [(85, "A"), (80, "A-"), (75, "B+"), (70, "B"), (65, "B-"),
                   (60, "C+"), (55, "C"), (50, "D")]:
        if t >= cut:
            return g
    return "F"


class DB:
    def __init__(self, conn):
        self.conn = conn
        self.cur = conn.cursor()

    def ins(self, table, **kw):
        cols = ", ".join(f"`{k}`" for k in kw)
        ph = ", ".join(["%s"] * len(kw))
        self.cur.execute(f"INSERT INTO `{table}` ({cols}) VALUES ({ph})", list(kw.values()))
        return self.cur.lastrowid

    def upd(self, table, pk_col, pk, **kw):
        sets = ", ".join(f"`{k}`=%s" for k in kw)
        self.cur.execute(f"UPDATE `{table}` SET {sets} WHERE `{pk_col}`=%s", list(kw.values()) + [pk])

    def q(self, sql, args=()):
        self.cur.execute(sql, args)
        return self.cur.fetchall()


def split_sql(sql):
    """Split on ';' that is outside quotes (the schema has ';' inside COMMENT text)."""
    out, buf, quote = [], [], None
    for ch in sql:
        if quote:
            buf.append(ch)
            if ch == quote:
                quote = None
        elif ch in ("'", "`"):
            quote = ch
            buf.append(ch)
        elif ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                out.append(stmt)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        out.append(tail)
    return out


def run_schema(conn, db_name):
    path = os.path.join(HERE, "schema.sql")
    sql = open(path, encoding="utf-8").read()
    sql = re.sub(r"(?m)^\s*--.*$", "", sql)          # full-line comments
    sql = sql.replace("fyp_db", db_name)
    cur = conn.cursor()
    cur.execute(f"DROP DATABASE IF EXISTS `{db_name}`")
    for stmt in split_sql(sql):
        cur.execute(stmt)
    conn.commit()


# ----------------------------------------------------------------- static content
PHASE_WEIGHTS = {   # scheme version -> {(phase, kind): (raw_max, weight to the FINAL total)}
    1: {("FYP-I", "panel"): (100, 24), ("FYP-I", "sup"): (40, 16),
        ("FYP-II", "panel"): (100, 36), ("FYP-II", "sup"): (40, 24)},      # 40 / 60
    2: {("FYP-I", "panel"): (100, 27), ("FYP-I", "sup"): (40, 18),
        ("FYP-II", "panel"): (100, 33), ("FYP-II", "sup"): (40, 22)},      # 45 / 55
}
CRITERIA = {
    "FYP-I": [("Problem Definition and Literature Review", 20), ("Requirements and Design", 25),
              ("Prototype and Feasibility", 20), ("Presentation Skills", 15),
              ("Report Quality", 10), ("Viva and Q&A", 10)],
    "FYP-II": [("Implementation Completeness", 30), ("Testing and Evaluation", 20),
               ("Innovation and Complexity", 15), ("Presentation and Demo", 15),
               ("Final Report", 10), ("Viva and Q&A", 10)],
}
BANDS = ("Excellent: exceeds expectations with clear evidence; Good: meets expectations; "
         "Average: partly meets expectations; Poor: does not meet expectations")

SCORE_COMMENTS = ["Clear and well argued.", "Needs more depth in the analysis.", "Good effort, minor gaps.",
                  "Strong demonstration.", "Could improve structure.", "Answered questions confidently.",
                  "Some requirements are still unclear.", None, None, None]
PROGRESS_ISSUES = ["Delay in API integration", "Dataset quality is low", "Team member availability",
                   "Hardware dependency not yet resolved", "Scope creep on reporting module",
                   "No major issues", "Third-party service limits slowed testing"]
PROGRESS_NEXT = ["Finish core modules", "Start system testing", "Improve UI and usability",
                 "Prepare the draft report", "Integrate and deploy the prototype",
                 "Run a pilot with real users", "Fix reported defects"]

ARCHIVE = [  # title, proposal_date
    ("Smart Attendance System Using Face Recognition", date(2024, 3, 15)),
    ("E-Learning Course Recommendation Engine", date(2025, 3, 12)),
    ("Library Management System with Barcode Scanning", date(2023, 3, 10)),
    ("Online Examination and Proctoring Portal", date(2023, 3, 22)),
    ("Hostel Allocation and Complaint Tracker", date(2023, 4, 2)),
    ("Crop Disease Detection Using Mobile Images", date(2024, 3, 20)),
    ("Real-Time Bus Tracking for University Transport", date(2024, 4, 1)),
    ("Job Portal for Fresh Graduates", date(2024, 4, 8)),
    ("Inventory Management for Small Shops", date(2025, 3, 5)),
    ("Telemedicine Platform for Rural Clinics", date(2025, 3, 18)),
]

INDUSTRIAL = [  # key, company idx, title, difficulty, status
    ("IP1", 0, "Fleet Route Optimization Dashboard", "Intermediate", "Approved"),
    ("IP2", 1, "Predictive Maintenance Dashboard for Textile Looms", "Advanced", "Taken"),
    ("IP3", 2, "Patient Record Digitization with OCR", "Intermediate", "Submitted"),
    ("IP4", 3, "Network Outage Prediction Using Logs", "Advanced", "Approved"),
    ("IP5", 0, "Warehouse Inventory Forecasting for Retail Distribution", "Intermediate", "Taken"),
    ("IP6", 2, "Telemedicine Appointment Scheduler", "Beginner", "Submitted"),
    ("IP7", 3, "Smart Meter Billing Analytics", "Advanced", "Rejected"),
]
COMPANIES = [("Nexa Logistics", "Logistics"), ("Indus Textiles", "Manufacturing"),
             ("Sapphire Health Systems", "Healthcare"), ("Karakoram Telecom", "Telecom")]

# One entry per group. 'students' are 1-based indexes into the 40 students.
GROUPS = [
    dict(k="G1", code="FYP-F22-01", batch="F22", students=[1, 2, 3, 4], sup=5, kind="own", q=86,
         status="Completed", panel="P1", title="Campus Shuttle Tracking and Scheduling App"),
    dict(k="G2", code="FYP-F22-02", batch="F22", students=[5, 6, 7, 8], sup=6, kind="industrial", q=74,
         status="Completed", panel="P5", ip="IP5"),
    dict(k="G3", code="FYP-F23-01", batch="F23", students=[9, 10, 11], sup=1, kind="own", q=71,
         status="Active", panel="P2", title="Smart Waste Collection Route Optimizer"),
    dict(k="G4", code="FYP-F23-02", batch="F23", students=[12, 13, 14], sup=7, kind="own", q=None,
         status="Forming", panel=None, title="Secure E-Voting Using Blockchain and Biometrics"),
    dict(k="G5", code="FYP-F23-03", batch="F23", students=[15, 16, 17], sup=8, kind="own", q=38,
         status="Completed", panel="P1", title="Hospital Appointment and Queue Management System"),
    dict(k="G6", code="FYP-F23-04", batch="F23", students=[18, 19, 20, 21], sup=2, kind="own", q=79,
         status="Active", panel="P1", title="Voice-Enabled Attendance and Participation Tracker"),
    dict(k="G7", code="FYP-F23-05", batch="F23", students=[22, 23, 24], sup=4, kind="own", q=66,
         status="Active", panel="P2", title="Peer-to-Peer Textbook Exchange Marketplace"),
    dict(k="G8", code="FYP-F23-06", batch="F23", students=[25, 26, 27], sup=6, kind="industrial", q=73,
         status="Active", panel="P5", ip="IP2"),
    dict(k="G9", code="FYP-F23-07", batch="F23", students=[28, 29, 30], sup=7, kind="own", q=77,
         status="Active", panel="P1", title="Personalized Learning Path Recommender"),
    dict(k="G10", code="FYP-F23-08", batch="F23", students=[31, 32], sup=8, kind="own", q=62,
         status="Active", panel="P2", title="Mental Wellness Chatbot for Students"),
    dict(k="G11", code="FYP-F24-01", batch="F24", students=[33, 34, 35, 36], sup=None, kind="own", q=None,
         status="Formed", panel=None, title=None),
    dict(k="G12", code="FYP-F24-02", batch="F24", students=[37], sup=None, kind="own", q=None,
         status="Formed", panel=None, title=None),     # + the 3 deferred G4 students (12,13,14)
]
BATCH_YEAR = {"F22": 2025, "F23": 2026, "F24": 2027}   # year of the 6th semester
BATCH_INFO = {"F22": ("Fall 22", "Completed", 1), "F23": ("Fall 23", "Active", 2),
              "F24": ("Fall 24", "Upcoming", 2)}
# groups that are evaluated in FYP-I (and the quality of their FYP-II, if reached)
EVALUATED = ["G1", "G2", "G3", "G5", "G6", "G7", "G8", "G9", "G10"]
FYP1_EVAL_DATE = {"F22": dt(2025, 12, 9), "F23": dt(2026, 12, 8)}
FYP1_PANEL_DAY = {"P1": 0, "P2": 1, "P5": 2}
SWITCHER = 30                  # student 30 moves from G9 to G10
DEFERRED = [12, 13, 14]        # G4 students, re-registered into G12
SHORT_CREDIT = [38, 39]
UNVERIFIED = 40


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-reset", action="store_true", help="do not drop/recreate the database")
    args = ap.parse_args()

    cfg = dict(host=os.getenv("DB_HOST", "127.0.0.1"), port=int(os.getenv("DB_PORT", "3306")),
               user=os.getenv("DB_USER", "root"), password=os.getenv("DB_PASSWORD", ""),
               charset="utf8mb4", autocommit=False)
    db_name = os.getenv("DB_NAME", "fyp_db")
    conn = pymysql.connect(**cfg)
    if not args.no_reset:
        print(f"Recreating database `{db_name}` from schema.sql ...")
        run_schema(conn, db_name)
    conn.select_db(db_name)
    db = DB(conn)
    try:
        seed(db)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ----------------------------------------------------------------- the seeding
def seed(db):
    pw_cache = {}

    def pw_hash():
        return bcrypt.hashpw(PASSWORD.encode(), bcrypt.gensalt(rounds=10)).decode()

    def user(email, name, role):
        return db.ins("User", full_name=name, email=email, password_hash=pw_hash(), role=role,
                      account_status="active")

    def mobile():
        return f"03{random.choice(['00', '01', '02', '03', '11', '21', '33', '45'])}-{random.randint(1000000, 9999999)}"

    def person():
        return f"{fake.first_name()} {fake.last_name()}"

    # ===== Layer 1: users and roles
    coord_user = user("coordinator@fyp.test", "Dr. " + person(), "coordinator")
    coord_id = db.ins("Coordinator", user_id=coord_user, designation="FYP Coordinator")

    desigs = ["Professor", "Associate Professor", "Associate Professor", "Assistant Professor",
              "Assistant Professor", "Assistant Professor", "Lecturer", "Lecturer"]
    depts = ["Computer Science", "Software Engineering"]
    SUP = {}          # 1..8 -> dict(user_id, supervisor_id)
    for i in range(1, 9):
        uid = user(f"supervisor{i}@fyp.test", "Dr. " + person(), "supervisor")
        sid = db.ins("Supervisor", user_id=uid, designation=desigs[i - 1], department=depts[i % 2])
        SUP[i] = dict(user_id=uid, supervisor_id=sid)

    PM = {}           # 1..6; 1-3 are also supervisors 1-3
    for i in range(1, 7):
        if i <= 3:
            uid, sid = SUP[i]["user_id"], SUP[i]["supervisor_id"]
            des, dep = desigs[i - 1], depts[i % 2]
        else:
            uid = user(f"panel{i - 3}@fyp.test", "Dr. " + person(), "panel_member")
            sid = None
            des, dep = random.choice(["Senior Engineer (External)", "Associate Professor", "Professor"]), \
                "Computer Science"
        pid = db.ins("Panel_member", user_id=uid, supervisor_id=sid, designation=des, department=dep)
        PM[i] = dict(user_id=uid, panel_member_id=pid, supervisor_id=sid)

    IM = []
    for i, (company, sector) in enumerate(COMPANIES, start=1):
        uid = user(f"industry{i}@fyp.test", person(), "industry")
        mid = db.ins("Industrial_member", user_id=uid, company_name=company,
                     designation=random.choice(["CTO", "Engineering Manager", "Head of IT", "Project Lead"]),
                     sector=sector, contact_phone=mobile())
        IM.append(mid)

    # ===== Layer 2: schemes, batches, components, rubrics
    SCHEME = {}       # version -> dict(id, comps{(phase,kind): component_id}, criteria{phase: [(rc_id, max)]}, w{...})
    for ver, created in [(1, date(2022, 8, 1)), (2, date(2023, 8, 1))]:
        sid = db.ins("Scheme", coordinator_id=coord_id, scheme_name="FYP Marking Scheme",
                     version_no=ver, created_on=created)
        info = dict(id=sid, comps={}, criteria={}, w={})
        for (phase, kind), (raw_max, weight) in PHASE_WEIGHTS[ver].items():
            name = f"{phase} " + ("Panel Evaluation" if kind == "panel" else "Supervisor Mark")
            cid = db.ins("Scheme_component", scheme_id=sid, component_name=name, phase=phase,
                         raw_max=raw_max, weight=weight)
            info["comps"][(phase, kind)] = cid
            info["w"][(phase, kind)] = weight
        for phase in ("FYP-I", "FYP-II"):
            rid = db.ins("Rubric", component_id=info["comps"][(phase, "panel")],
                         rubric_name=f"{phase} Panel Rubric", version_no=1, total_marks=100)
            info["criteria"][phase] = []
            for crit, mx in CRITERIA[phase]:
                rcid = db.ins("Rubric_component", rubric_id=rid, criterion_name=crit,
                              max_marks=mx, band_descriptors=BANDS)
                info["criteria"][phase].append((rcid, mx))
        SCHEME[ver] = info

    BATCH = {}
    for key, (name, status, ver) in BATCH_INFO.items():
        BATCH[key] = dict(id=db.ins("Batch", batch_name=name, scheme_id=SCHEME[ver]["id"], status=status),
                          scheme=ver)

    # ===== Layer 3: students, result records, registrations
    S = {}            # idx -> dict
    for i in range(1, 41):
        batch = "F22" if i <= 8 else ("F23" if i <= 32 else "F24")
        yy = {"F22": "22", "F23": "23", "F24": "24"}[batch]
        uid = user(f"student{i:02d}@fyp.test", person(), "student")
        stid = db.ins("Student", user_id=uid, batch_id=BATCH[batch]["id"],
                      reg_no=f"FA{yy}-BSE-{i:03d}", mobile=mobile())
        earned = random.randint(104, 110)
        if i in SHORT_CREDIT:
            earned = 92 if i == 38 else 96
        rid = db.ins("Result_record", student_id=stid, transcript_file=f"transcripts/FA{yy}-BSE-{i:03d}.pdf",
                     total_credit_hours=TOTAL_CREDITS, credit_hours_earned=earned,
                     credit_check_status="Pass" if earned >= MIN_CREDITS else "Fail",
                     verified="No" if i == UNVERIFIED else "Yes")
        reg_on = {"F22": dt(2025, 2, 10), "F23": dt(2026, 2, 9), "F24": dt(2026, 12, 1)}[batch] \
            + timedelta(minutes=7 * i)
        if i in SHORT_CREDIT:
            elig, rstat = "Not eligible", "Draft"
        elif i == UNVERIFIED:
            elig, rstat = "Eligible", "Draft"
        elif i in DEFERRED:
            elig, rstat = "Eligible", "Deferred"
        else:
            elig, rstat = "Eligible", "Approved"
        reg = db.ins("Registration", result_id=rid, deferral_id=None, semester=6,
                     eligibility_status=elig, status=rstat, registered_on=reg_on)
        S[i] = dict(idx=i, batch=batch, user_id=uid, student_id=stid, result_id=rid,
                    reg_id=reg, regs=[reg], fr=None, pr={})

    # ===== Layer 4: groups, memberships, supervisor requests
    G = {g["k"]: g for g in GROUPS}
    for g in GROUPS:
        y = BATCH_YEAR[g["batch"]]
        if g["batch"] == "F24":
            g["formed"] = dt(2026, 12, 10 if g["k"] == "G11" else 14)
            g["req_on"] = dt(2026, 12, 14 if g["k"] == "G11" else 17)
            g["resp_on"] = None
        else:
            g["formed"] = dt(y, 2, 24)
            g["req_on"] = dt(y, 2, 26)
            g["resp_on"] = dt(y, 3, 2)
        if g["k"] == "G7":
            g["req_on"], g["resp_on"] = dt(y, 2, 26), dt(y, 3, 6)
        g["gid"] = db.ins("fyp_group", batch_id=BATCH[g["batch"]]["id"],
                          supervisor_id=SUP[g["sup"]]["supervisor_id"] if g["sup"] else None,
                          supervisor_assigned_on=g["resp_on"] if g["sup"] else None,
                          group_code=g["code"], title=None, status=g["status"], formed_on=g["formed"])
        g["members"] = list(g["students"])        # active members at evaluation time

    def join(idx, gkey, when, left=None, reg=None):
        db.ins("Group_membership", registration_id=reg or S[idx]["reg_id"], group_id=G[gkey]["gid"],
               joined_on=when, left_on=left, status="Left" if left else "Active")

    for g in GROUPS:
        for n, idx in enumerate(g["students"]):
            if g["k"] == "G4":
                continue                           # handled below (left on deferral)
            join(idx, g["k"], g["formed"] + timedelta(hours=n + 1))
    # switcher: G9 -> G10
    db.cur.execute("UPDATE Group_membership SET left_on=%s, status='Left' WHERE registration_id=%s AND group_id=%s",
                   (dt(2026, 5, 20), S[SWITCHER]["reg_id"], G["G9"]["gid"]))
    join(SWITCHER, "G10", dt(2026, 5, 22))
    G["G9"]["members"] = [28, 29]
    G["G10"]["members"] = [31, 32, 30]

    # supervisor requests
    def sreq(gk, sup, status, req, resp):
        db.ins("Supervisor_request", group_id=G[gk]["gid"], supervisor_id=SUP[sup]["supervisor_id"],
               status=status, requested_on=req, responded_on=resp)

    for g in GROUPS:
        if g["sup"]:
            if g["k"] == "G7":
                sreq("G7", 3, "Rejected", dt(2026, 2, 26), dt(2026, 3, 1))
                sreq("G7", 4, "Accepted", dt(2026, 3, 2), g["resp_on"])
            else:
                sreq(g["k"], g["sup"], "Accepted", g["req_on"], g["resp_on"])
    sreq("G11", 4, "Pending", dt(2026, 12, 14), None)
    sreq("G12", 5, "Pending", dt(2026, 12, 17), None)

    # ===== Layer 5: archive, proposals, similarity, industrial projects
    ARC = []
    for title, pdate in ARCHIVE:
        ARC.append(db.ins("Archive_proposal", batch_id=BATCH["F22"]["id"], title=title,
                          summary=f"Archived FYP: {title}. Completed and locked for reuse for 3 years from the proposal date.",
                          proposal_date=pdate))

    IP = {}
    taken_by = {g["ip"]: g for g in GROUPS if g["kind"] == "industrial"}
    for key, ci, title, diff, status in INDUSTRIAL:
        grp = taken_by.get(key)
        IP[key] = db.ins("Industrial_project", industrial_member_id=IM[ci], group_id=grp["gid"] if grp else None,
                         title=title,
                         description=f"{title}. Proposed by {COMPANIES[ci][0]} as a real problem from their operations.",
                         difficulty_level=diff, reference_resources="Company API docs and sample datasets",
                         expected_deliverables="Working prototype, source code, user manual, final report",
                         skills_needed="Python or JavaScript, SQL, data visualisation",
                         duration="8 months (FYP-I and FYP-II)",
                         confidentiality_notes="Company data must stay inside the university network.",
                         status=status,
                         rejection_reason="Please describe which datasets the students will receive and "
                                          "who will support them, then resubmit." if status == "Rejected" else None)
    for g in GROUPS:
        if g["kind"] == "industrial":
            g["title"] = [t for k, _, t, _, _ in INDUSTRIAL if k == g["ip"]][0]
    for g in GROUPS:
        if g.get("title"):
            db.upd("fyp_group", "group_id", g["gid"], title=g["title"])

    # proposals + submissions (layer 6 pieces that hang off proposals)
    def text_for(title):
        t = title.lower()
        return (f"Current handling of {t} is manual and error-prone, wasting time for students and staff.",
                f"Design and build a working system for {t}; evaluate it with real users; document the results.",
                f"Web-based system with a database back end, role-based access and reporting. Hardware and payments are out of scope.")

    SUBMISSION = {}   # group key -> accepted submission id
    PROPOSAL = {}
    DEFERRAL = {}

    def proposal(gk, title, version, outcome, submitted, decided, sims, reason=None):
        p, o, s = text_for(title)
        top = max([x[1] for x in sims]) if sims else None
        lock = plus_years(decided.date(), 3) if outcome == "Accepted" else None
        pid = db.ins("Proposal", group_id=G[gk]["gid"], title=title, problem_statement=p, objectives=o,
                     scope_description=s, version_no=version, similarity_pct=D(top) if top is not None else None,
                     lock_until=lock, outcome=outcome, submitted_on=submitted)
        for arc_i, pct in sims:
            db.ins("Similarity_check", proposal_id=pid, archive_id=ARC[arc_i], similarity_pct=D(pct),
                   checked_on=submitted.date())
        attempt = 1 if version == 1 else 2
        # version 1 of a group that only ever submits once is attempt 1; revised proposals are attempt 2
        sid = db.ins("Submission", proposal_id=pid, coordinator_id=coord_id,
                     file_path=f"uploads/proposals/{G[gk]['code']}_v{version}.pdf", attempt_no=attempt,
                     submitted_at=submitted, decision="Accepted" if outcome == "Accepted" else "Rejected",
                     decision_reason=reason, decided_on=decided)
        return pid, sid

    def rnd_sims(skip=None):
        picks = random.sample([i for i in range(len(ARC)) if i != skip], 3)
        return [(i, round(random.uniform(8, 48), 2)) for i in picks]

    for g in GROUPS:
        if g["kind"] != "own" or g["k"] in ("G11", "G12"):
            continue
        y = BATCH_YEAR[g["batch"]]
        k = g["k"]
        a1_sub, a1_dec = dt(y, 3, 10), dt(y, 3, 20)
        a2_sub, a2_dec = dt(y, 9, 5), dt(y, 9, 15)
        if k == "G3":
            db_title_v1 = "Smart City Platform"
            _, s1 = proposal(k, db_title_v1, 1, "Revise", a1_sub, a1_dec, rnd_sims(),
                             "Scope is too broad. Narrow it to one service and resubmit.")
            _, SUBMISSION[k] = proposal(k, g["title"], 2, "Accepted", a2_sub, a2_dec, rnd_sims())
        elif k == "G4":
            _, s1 = proposal(k, "Online Voting Using Blockchain", 1, "Rejected", a1_sub, a1_dec, rnd_sims(),
                             "Security approach not justified.")
            _, s2 = proposal(k, g["title"], 2, "Rejected", a2_sub, dt(y, 10, 12), rnd_sims(),
                             "Biometric component is not feasible in the time available.")
            DEFERRAL[k] = db.ins("Deferral_record", submission_id=s2,
                                 reason="Proposal rejected twice. Student repeats the proposal stage next semester.",
                                 deferred_on=date(y, 10, 14))
        elif k == "G6":
            sims = [(0, 82.50), (3, 21.40), (6, 17.10)]          # 82.5% vs a locked archive topic
            _, s1 = proposal(k, "Face Recognition Attendance Portal for Universities", 1, "Rejected",
                             a1_sub, a1_dec, sims,
                             "Similarity 82.50% with 'Smart Attendance System Using Face Recognition' "
                             "(locked until 2027-03-15).")
            _, SUBMISSION[k] = proposal(k, g["title"], 2, "Accepted", a2_sub, a2_dec, rnd_sims(skip=0))
        elif k == "G9":
            sims = [(1, 74.50), (2, 18.30), (8, 12.90)]          # just under the 75% flag
            _, SUBMISSION[k] = proposal(k, g["title"], 1, "Accepted", a1_sub, a1_dec, sims)
        else:
            _, SUBMISSION[k] = proposal(k, g["title"], 1, "Accepted", a1_sub, a1_dec, rnd_sims())

    # ===== Layer 6 (rest): document checks
    DOCCHK = {}       # (group key, type) -> latest passing doc_check id

    def doccheck(gk, dtype, received, pct, submission=None, project=None):
        pct = D(pct)
        cid = db.ins("Document_check", submission_id=submission, project_id=project, document_type=dtype,
                     received_on=received, file_path=f"uploads/docs/{G[gk]['code']}_{dtype.replace(' ', '_')}_{received}.pdf",
                     turnitin_pct=pct, status="Fail" if pct > TURNITIN_LIMIT else "Pass")
        if pct <= TURNITIN_LIMIT:
            DOCCHK[(gk, dtype)] = cid
        return cid

    def ok_pct():
        return round(random.uniform(5, 16.5), 2)

    for g in GROUPS:
        if g["k"] in ("G4", "G11", "G12"):
            continue
        y = BATCH_YEAR[g["batch"]]
        k = g["k"]
        if g["kind"] == "own":
            sub = SUBMISSION[k]
            doccheck(k, "Proposal", dt(y, 9 if k in ("G3", "G6") else 3, 12).date(), ok_pct(), submission=sub)
            if k == "G3":
                doccheck(k, "FYP-I Report", date(y, 11, 28), 19.80, submission=sub)     # Turnitin FAIL
                doccheck(k, "FYP-I Report", date(y, 12, 2), 13.10, submission=sub)      # then PASS
            else:
                doccheck(k, "FYP-I Report", date(y, 11, 28), ok_pct(), submission=sub)
            if g["batch"] == "F22":
                doccheck(k, "Final Report", date(y + 1, 5, 25), ok_pct(), submission=sub)
        else:
            prj = IP[g["ip"]]
            if k == "G8":
                doccheck(k, "Project Proposal", date(y, 3, 18), 24.50, project=prj)    # FAIL
                doccheck(k, "Project Proposal", date(y, 3, 25), 11.90, project=prj)    # PASS
            else:
                doccheck(k, "Project Proposal", date(y, 3, 18), ok_pct(), project=prj)
            doccheck(k, "FYP-I Report", date(y, 11, 28), ok_pct(), project=prj)
            if g["batch"] == "F22":
                doccheck(k, "Final Report", date(y + 1, 5, 25), ok_pct(), project=prj)

    # deferral: G4 members leave G4 and re-register into G12
    for n, idx in enumerate(DEFERRED):
        join(idx, "G4", dt(2026, 3, 1) + timedelta(hours=n), left=dt(2026, 10, 14))
        reg2 = db.ins("Registration", result_id=S[idx]["result_id"], deferral_id=DEFERRAL["G4"], semester=6,
                      eligibility_status="Eligible", status="Approved", registered_on=dt(2026, 12, 15, 9, n))
        S[idx]["reg_id"] = reg2
        S[idx]["regs"].append(reg2)
        join(idx, "G12", dt(2026, 12, 16, 10, n), reg=reg2)
    G["G12"]["members"] = [37] + DEFERRED
    # the unaffected F24 student 37 joined G12 on formation (join() done above); G4 itself drops back to Forming (no active members)

    # ===== Layer 7: panels, assignments, group allocation, permissions
    PANELS = {
        "P1": ("Defense Panel A", "defense", date(2026, 12, 8), [1, 4, 5]),
        "P2": ("Defense Panel B", "defense", date(2026, 12, 9), [2, 3, 6]),
        "P3": ("Technical Panel", "technical", date(2027, 1, 12), [4, 5, 6]),
        "P4": ("Poster Panel", "poster", None, [1, 2, 3]),
        "P5": ("Industrial Panel", "industrial", date(2026, 12, 10), [3, 5, 6]),
    }
    PANEL = {}
    for pk, (name, ptype, edate, members) in PANELS.items():
        pid = db.ins("Panel", panel_name=name, panel_type=ptype, eval_date=edate)
        PANEL[pk] = dict(id=pid, members=members)
        for m in members:
            db.ins("Panel_assignment", panel_id=pid, panel_member_id=PM[m]["panel_member_id"],
                   assigned_on=dt(2025, 9, 1))

    PERM = {}
    # an old, revoked permission for panel member 6 (re-granted below)
    db.ins("Evaluation_permission", panel_member_id=PM[6]["panel_member_id"], supervisor_id=None,
           coordinator_id=coord_id, granted_on=dt(2024, 9, 1), status="Revoked")
    for m in range(1, 7):
        PERM[m] = db.ins("Evaluation_permission", panel_member_id=PM[m]["panel_member_id"],
                         supervisor_id=PM[m]["supervisor_id"], coordinator_id=coord_id,
                         granted_on=dt(2025, 9, 1), status="Active")

    def conflict(panel_key, gkey):
        sup = G[gkey]["sup"]
        return sup is not None and any(PM[m]["supervisor_id"] == SUP[sup]["supervisor_id"]
                                       for m in PANEL[panel_key]["members"])

    GP = {}           # group key -> group_panel id (the evaluating panel)
    for g in GROUPS:
        if g["panel"]:
            assert not conflict(g["panel"], g["k"]), f"supervisor conflict {g['k']}"
            when = dt(BATCH_YEAR[g["batch"]] - (0 if g["batch"] == "F22" else 0), 11, 20)
            when = dt(2025, 11, 20) if g["batch"] == "F22" else dt(2026, 11, 20)
            GP[g["k"]] = db.ins("Group_panel", group_id=g["gid"], panel_id=PANEL[g["panel"]]["id"],
                                assigned_on=when)
    for gk, pk in [("G6", "P3"), ("G7", "P3"), ("G9", "P4"), ("G10", "P4")]:   # planned, not yet evaluated
        assert not conflict(pk, gk)
        db.ins("Group_panel", group_id=G[gk]["gid"], panel_id=PANEL[pk]["id"], assigned_on=dt(2026, 12, 12))

    # ===== Layer 8a: milestones and submissions, progress reports
    MS_DEF = [("Proposal Submission", "FYP-I", (3, 15)), ("SRS Document", "FYP-I", (10, 10)),
              ("Mid Evaluation Report", "FYP-I", (11, 5)), ("FYP-I Final Report", "FYP-I", (11, 28)),
              ("Implementation Progress", "FYP-II", (3, 20, 1)), ("FYP-II Final Report", "FYP-II", (5, 25, 1)),
              ("Final Poster", "FYP-II", (6, 5, 1))]
    MS = {}           # (batch, title) -> dict(id, due)
    for b in ("F22", "F23", "F24"):
        y = BATCH_YEAR[b]
        for title, phase, md in MS_DEF:
            if b == "F24" and title != "Proposal Submission":
                continue
            due = dt(y + (md[2] if len(md) == 3 else 0), md[0], md[1], 23, 59)
            mid = db.ins("Milestone", batch_id=BATCH[b]["id"], coordinator_id=coord_id, title=title,
                         description=f"{title} for batch {BATCH_INFO[b][0]}.", phase=phase, due_date=due)
            MS[(b, title)] = dict(id=mid, due=due)

    OVERRIDE = {("G8", "SRS Document"): "Late", ("G7", "Mid Evaluation Report"): "Missing",
                ("G10", "FYP-I Final Report"): "Late", ("G2", "Final Poster"): "Late"}
    for g in GROUPS:
        b, k = g["batch"], g["k"]
        for (bb, title), m in MS.items():
            if bb != b:
                continue
            phase2 = title in ("Implementation Progress", "FYP-II Final Report", "Final Poster")
            if k == "G4" and title != "Proposal Submission":
                continue
            if k == "G5" and phase2:
                continue
            if k == "G12" and False:
                continue
            ov = OVERRIDE.get((k, title))
            if m["due"] > NOW:
                status, at, path = "Pending", None, None
            elif ov == "Missing":
                status, at, path = "Missing", None, None
            elif ov == "Late":
                status, at = "Late", m["due"] + timedelta(days=2, hours=3)
                path = f"uploads/milestones/{g['code']}_{title.replace(' ', '_')}.pdf"
            else:
                status, at = "On time", m["due"] - timedelta(hours=random.randint(6, 150))
                path = f"uploads/milestones/{g['code']}_{title.replace(' ', '_')}.pdf"
            db.ins("Milestone_submission", milestone_id=m["id"], group_id=g["gid"], file_path=path,
                   submitted_at=at, status=status)

    # progress reports (monotonic percentage per group)
    def reports(gk, start, end, n, final_pct):
        g = G[gk]
        span = (end - start).days
        pct = 0.0
        for i in range(n):
            pct = min(final_pct, pct + random.uniform(final_pct / n * 0.6, final_pct / n * 1.3))
            if i == n - 1:
                pct = final_pct
            d = start + timedelta(days=int(span * i / max(1, n - 1)))
            db.ins("Progress_report", group_id=g["gid"], supervisor_id=SUP[g["sup"]]["supervisor_id"],
                   report_date=d.date(), implementation_pct=D(pct), completed_iterations=int(pct // 12),
                   issues=random.choice(PROGRESS_ISSUES), next_steps=random.choice(PROGRESS_NEXT),
                   created_at=d)

    reports("G1", dt(2025, 4, 20), dt(2026, 5, 20), 12, 100)
    reports("G2", dt(2025, 4, 22), dt(2026, 5, 22), 11, 100)
    reports("G3", dt(2026, 10, 1), dt(2026, 12, 1), 4, 55)
    reports("G4", dt(2026, 4, 20), dt(2026, 4, 20), 1, 5)
    reports("G5", dt(2026, 4, 25), dt(2026, 11, 25), 4, 32)
    reports("G6", dt(2026, 10, 1), dt(2026, 12, 1), 4, 62)
    reports("G7", dt(2026, 4, 28), dt(2026, 12, 1), 6, 58)
    reports("G8", dt(2026, 4, 27), dt(2026, 12, 1), 7, 66)
    reports("G9", dt(2026, 4, 29), dt(2026, 12, 1), 7, 70)
    reports("G10", dt(2026, 5, 29), dt(2026, 12, 1), 5, 52)

    # ===== Layers 9-10: evaluations, scores, results
    def pr_for(idx, phase):
        st = S[idx]
        if st["fr"] is None:
            st["fr"] = db.ins("Final_result", student_id=st["student_id"])
        if phase not in st["pr"]:
            st["pr"][phase] = db.ins("Phase_result", final_result_id=st["fr"], phase=phase)
        return st["pr"][phase]

    def chair_perm(gk):
        return PERM[PANEL[G[gk]["panel"]]["members"][0]]

    def score_students(gk, phase, members, fyp1_eval_id, enrollment_id, sup_when):
        g = G[gk]
        ver = BATCH[g["batch"]]["scheme"]
        crit = SCHEME[ver]["criteria"][phase]
        for idx in members:
            pr = pr_for(idx, phase)
            qs = clip(g["q"] + (3 if phase == "FYP-II" else 0) + random.gauss(0, 5))
            for rc_id, mx in crit:
                db.ins("Evaluation_score", rubric_component_id=rc_id, fyp1_eval_id=fyp1_eval_id,
                       enrollment_id=enrollment_id, phase_result_id=pr,
                       marks_obtained=marks(mx, qs + random.gauss(0, 6)), comment=random.choice(SCORE_COMMENTS))
            db.ins("Supervisor_mark", supervisor_id=SUP[g["sup"]]["supervisor_id"],
                   student_id=S[idx]["student_id"], phase=phase,
                   marks_obtained=marks(40, qs + random.gauss(0, 4)),
                   remarks=random.choice(["Consistent contribution.", "Regular meetings, good progress.",
                                          "Needs to be more proactive.", "Strong technical ownership."]),
                   entered_on=sup_when)

    def finalize_phase(gk, phase, members):
        """Compute Phase_result totals from stored scores; return (group avg panel score, [phase_totals])."""
        g = G[gk]
        ver = BATCH[g["batch"]]["scheme"]
        wp = SCHEME[ver]["w"][(phase, "panel")]
        ws = SCHEME[ver]["w"][(phase, "sup")]
        e_list, totals = [], []
        for idx in members:
            pr = S[idx]["pr"][phase]
            e100 = db.q("SELECT COALESCE(SUM(marks_obtained),0) FROM Evaluation_score WHERE phase_result_id=%s", (pr,))[0][0]
            s40 = db.q("SELECT marks_obtained FROM Supervisor_mark WHERE student_id=%s AND phase=%s",
                       (S[idx]["student_id"], phase))[0][0]
            total = D((e100 / 100 * wp + s40 / 40 * ws) / (wp + ws) * 100)
            db.upd("Phase_result", "phase_result_id", pr, evaluation_total_100=e100, supervisor_mark_40=s40,
                   phase_total=total)
            e_list.append(e100)
            totals.append(total)
        return D(sum(e_list) / len(e_list)), totals

    EVAL = {}         # (gk, phase) -> evaluation id
    FYP1 = {}
    ENROLL = {}
    FB_TARGETS = []   # (evaluation id, group key, generated_at)

    # ---- phase 1
    for gk in EVALUATED:
        g = G[gk]
        pk = g["panel"]
        edate = FYP1_EVAL_DATE[g["batch"]] + timedelta(days=FYP1_PANEL_DAY[pk])
        dc = DOCCHK[(gk, "FYP-I Report")]
        state = "Submitted" if gk == "G10" else "Locked"
        ev = db.ins("Evaluation", group_panel_id=GP[gk], permission_id=chair_perm(gk), doc_check_id=dc, phase=1,
                    eval_date=edate.date(), state=state, total_marks=None,
                    comments="Panel consensus entered by the panel chair.")
        f1 = db.ins("FYP1_evaluation", evaluation_id=ev, evaluation_score_100=None, progress_decision=None,
                    remarks=None)
        EVAL[(gk, "FYP-I")], FYP1[gk] = ev, f1
        members = g["members"]
        score_students(gk, "FYP-I", members, f1, None, edate - timedelta(days=1))
        avg, totals = finalize_phase(gk, "FYP-I", members)
        progress = sum(totals) / len(totals) >= 50
        db.upd("Evaluation", "evaluation_id", ev, total_marks=avg)
        db.upd("FYP1_evaluation", "fyp1_eval_id", f1, evaluation_score_100=avg,
               progress_decision="Progresses to FYP-II" if progress else "Does not progress",
               remarks="Group meets the FYP-I requirements." if progress else
               "Group did not reach the FYP-I pass mark; must repeat.")
        g["progress"] = progress
        if state == "Locked":
            FB_TARGETS.append((ev, gk, edate + timedelta(days=2)))

    # ---- FYP-II enrollment (+ phase 2 for the completed batch)
    for gk in EVALUATED:
        g = G[gk]
        if not g["progress"]:
            continue
        enrolled = (FYP1_EVAL_DATE[g["batch"]] + timedelta(days=14)).date()
        completed = g["batch"] == "F22"
        enr = db.ins("FYP_enrollment_II", group_id=g["gid"], evaluation_id=None, fyp1_eval_id=FYP1[gk],
                     enrolled_on=enrolled, status="Completed" if completed else "Ongoing")
        ENROLL[gk] = enr
        if completed:
            edate = dt(2026, 6, 16) + timedelta(days=FYP1_PANEL_DAY[g["panel"]])
            ev2 = db.ins("Evaluation", group_panel_id=GP[gk], permission_id=chair_perm(gk), doc_check_id=None,
                         phase=2, eval_date=edate.date(), state="Locked", total_marks=None,
                         comments="Final demonstration and viva. Panel consensus entered by the chair.")
            db.upd("FYP_enrollment_II", "enrollment_id", enr, evaluation_id=ev2)
            EVAL[(gk, "FYP-II")] = ev2
            score_students(gk, "FYP-II", g["members"], None, enr, edate - timedelta(days=1))
            avg, _ = finalize_phase(gk, "FYP-II", g["members"])
            db.upd("Evaluation", "evaluation_id", ev2, total_marks=avg)
            FB_TARGETS.append((ev2, gk, edate + timedelta(days=2)))

    # ---- Final_result per evaluated student
    for gk in EVALUATED:
        g = G[gk]
        ver = BATCH[g["batch"]]["scheme"]
        w1 = SCHEME[ver]["w"][("FYP-I", "panel")] + SCHEME[ver]["w"][("FYP-I", "sup")]
        w2 = SCHEME[ver]["w"][("FYP-II", "panel")] + SCHEME[ver]["w"][("FYP-II", "sup")]
        for idx in g["members"]:
            st = S[idx]
            p1 = db.q("SELECT phase_total FROM Phase_result WHERE phase_result_id=%s", (st["pr"]["FYP-I"],))[0][0]
            p2 = None
            if "FYP-II" in st["pr"]:
                p2 = db.q("SELECT phase_total FROM Phase_result WHERE phase_result_id=%s", (st["pr"]["FYP-II"],))[0][0]
            if p2 is not None:
                final = D(float(p1) * w1 / 100 + float(p2) * w2 / 100)
                db.upd("Final_result", "final_result_id", st["fr"], fyp1_total=p1, fyp2_total=p2,
                       final_total=final, grade=grade_for(final), result_status="Pass" if final >= 50 else "Fail")
            elif not g["progress"]:
                db.upd("Final_result", "final_result_id", st["fr"], fyp1_total=p1, grade="F", result_status="Fail")
            else:
                db.upd("Final_result", "final_result_id", st["fr"], fyp1_total=p1)      # FYP-II still running

    # ===== Layer 11: marksheets, feedback, emails, audit
    for gk in ("G1", "G2"):
        for idx in G[gk]["members"]:
            st = S[idx]
            db.ins("Marksheet_record", student_id=st["student_id"], final_result_id=st["fr"],
                   issued_on=date(2026, 7, 10), file_path=f"marksheets/{S[idx]['batch']}_{idx:02d}.pdf")

    def email(idx, subject, sent, status="Sent", fb=None, ms=None, err=None):
        u = db.q("SELECT email FROM User WHERE user_id=%s", (S[idx]["user_id"],))[0][0]
        db.ins("Email_log", recipient_user_id=S[idx]["user_id"], feedback_id=fb, milestone_id=ms,
               recipient_email=u, subject=subject, sent_at=sent if status == "Sent" else None,
               delivery_status=status, error_message=err)

    for n, (ev, gk, when) in enumerate(FB_TARGETS):
        fb = db.ins("Feedback_document", evaluation_id=ev, file_path=f"feedback/evaluation_{ev}_v1.pdf",
                    version_no=1, generated_at=when)
        if gk == "G1" and ev == EVAL[("G1", "FYP-I")]:          # regenerated after a comment fix
            fb2 = db.ins("Feedback_document", evaluation_id=ev, file_path=f"feedback/evaluation_{ev}_v2.pdf",
                         version_no=2, generated_at=when + timedelta(days=1))
        for j, idx in enumerate(G[gk]["members"]):
            phase_txt = "FYP-I" if db.q("SELECT phase FROM Evaluation WHERE evaluation_id=%s", (ev,))[0][0] == 1 else "FYP-II"
            subj = f"Your {phase_txt} evaluation feedback ({G[gk]['code']})"
            if gk == "G6" and j == 0:
                email(idx, subj, when, "Failed", fb=fb, err="SMTP 550 mailbox unavailable")
            elif gk == "G9" and j == 0:
                email(idx, subj, when, "Pending", fb=fb)
            else:
                email(idx, subj, when + timedelta(minutes=j), "Sent", fb=fb)

    rem = MS[("F23", "Implementation Progress")]["id"]
    for gk in ("G3", "G6", "G7", "G8", "G9", "G10"):
        for idx in G[gk]["members"]:
            email(idx, "Reminder: Implementation Progress is due 20 Mar 2027", dt(2026, 12, 18, 9, 0), "Sent", ms=rem)
    for idx in G["G7"]["members"]:
        email(idx, "Missing submission: Mid Evaluation Report", dt(2026, 11, 7, 9, 0), "Sent",
              ms=MS[("F23", "Mid Evaluation Report")]["id"])

    # audit log
    users = [coord_user] + [SUP[i]["user_id"] for i in SUP] + [S[i]["user_id"] for i in range(1, 33)]
    for _ in range(70):
        u = random.choice(users)
        t = NOW - timedelta(days=random.randint(0, 40), hours=random.randint(0, 9), minutes=random.randint(0, 59))
        db.ins("Audit_log", user_id=u, action="login", logged_at=t)
        db.ins("Audit_log", user_id=u, action="logout", logged_at=t + timedelta(minutes=random.randint(5, 120)))

    # summary
    print("\nSeed complete. Row counts:")
    tables = [r[0] for r in db.q("SHOW TABLES")]
    for t in tables:
        n = db.q(f"SELECT COUNT(*) FROM `{t}`")[0][0]
        print(f"  {t:<24}{n:>6}")
    print(f"\nAll logins use the password: {PASSWORD}")
    print("  coordinator@fyp.test | supervisor1..8@fyp.test | panel1..3@fyp.test (panel-only members)")
    print("  industry1..4@fyp.test | student01..student40@fyp.test")
    print("  (supervisor1..3 are also panel members)")


if __name__ == "__main__":
    main()
