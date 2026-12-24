import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
Password = Field(min_length=8, max_length=72)       # bcrypt only reads the first 72 bytes


class _Email(BaseModel):
    email: str = Field(max_length=255)

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: str) -> str:
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address")
        return v


class LoginIn(_Email):
    password: str = Field(min_length=1, max_length=200)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    role: str
    full_name: str


class MeOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    role: str
    is_panel_member: bool = False


class StudentSignup(_Email):
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Password
    batch_id: int
    reg_no: str = Field(min_length=3, max_length=255)
    mobile: str = Field(min_length=7, max_length=20)


class IndustrySignup(_Email):
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Password
    company_name: str = Field(min_length=2, max_length=255)
    designation: str = Field(min_length=2, max_length=255)
    sector: str = Field(min_length=2, max_length=255)
    contact_phone: str = Field(min_length=7, max_length=20)


class MessageOut(BaseModel):
    message: str


class BatchOut(BaseModel):
    batch_id: int
    batch_name: str
    status: str


class PendingUserOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    role: str
    account_status: str
    details: dict


class StaffCreate(_Email):
    full_name: str = Field(min_length=2, max_length=255)
    role: Literal["supervisor", "panel_member"]
    designation: str = Field(min_length=2, max_length=255)
    department: str = Field(min_length=2, max_length=255)
    also_panel_member: bool = False          # a supervisor who also sits on panels


class StaffOut(BaseModel):
    user_id: int
    full_name: str
    email: str
    role: str
    account_status: str
    invite_status: str | None
    invite_expires_on: str | None


class InviteCreated(BaseModel):
    user_id: int
    email: str
    invite_url: str
    expires_on: str
    email_sent: bool = False
    note: str = "Email sending is not built yet. Send this link to the staff member yourself."


class InviteInfo(BaseModel):
    full_name: str
    email: str
    role: str


class AcceptInvite(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: str = Password


# ---------------------------------------------------------------- step 7: marking setup
from datetime import datetime            # noqa: E402
from datetime import date as _date            # noqa: E402
from decimal import Decimal                    # noqa: E402
from typing import Annotated, Optional         # noqa: E402

Money = Annotated[Decimal, Field(gt=0, lt=10000, max_digits=6, decimal_places=2)]
Weight = Annotated[Decimal, Field(gt=0, le=100, max_digits=6, decimal_places=2)]
BatchStatus = Literal["Upcoming", "Active", "Completed"]
Phase = Literal["FYP-I", "FYP-II"]


class BatchCreate(BaseModel):
    batch_name: str = Field(min_length=2, max_length=255)
    status: BatchStatus = "Upcoming"
    scheme_id: Optional[int] = None


class BatchUpdate(BaseModel):
    batch_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    status: Optional[BatchStatus] = None
    scheme_id: Optional[int] = None            # send null to remove the scheme


class BatchRow(BaseModel):
    batch_id: int
    batch_name: str
    status: str
    scheme_id: Optional[int]
    scheme_label: Optional[str]
    students: int
    groups: int
    has_results: bool


class SchemeCreate(BaseModel):
    scheme_name: Optional[str] = Field(default=None, min_length=2, max_length=255)
    copy_from_id: Optional[int] = None


class SchemeRow(BaseModel):
    scheme_id: int
    scheme_name: str
    version_no: int
    created_on: str
    batches: list[str]
    total_weight: float
    state: str                                  # Locked, Ready or Draft


class ComponentIn(BaseModel):
    component_name: str = Field(min_length=2, max_length=255)
    phase: Phase
    raw_max: Money
    weight: Weight


class CriterionIn(BaseModel):
    criterion_name: str = Field(min_length=2, max_length=255)
    max_marks: Money
    band_descriptors: Optional[str] = Field(default=None, max_length=2000)


class RubricIn(BaseModel):
    rubric_name: str = Field(min_length=2, max_length=255)
    criteria: list[CriterionIn] = Field(min_length=1, max_length=30)


class CriterionOut(BaseModel):
    rubric_component_id: int
    criterion_name: str
    max_marks: float
    band_descriptors: Optional[str]


class RubricOut(BaseModel):
    rubric_id: int
    rubric_name: str
    total_marks: float
    criteria: list[CriterionOut]


class ComponentOut(BaseModel):
    component_id: int
    component_name: str
    phase: str
    raw_max: float
    weight: float
    rubric: Optional[RubricOut]


class SchemeDetail(BaseModel):
    scheme_id: int
    scheme_name: str
    version_no: int
    created_on: str
    locked: bool
    locked_reason: Optional[str]
    batches: list[str]
    total_weight: float
    phase_weights: dict[str, float]
    complete: bool
    problems: list[str]
    components: list[ComponentOut]


# ---------------------------------------------------------------- step 8: industry project ideas
Difficulty = Literal["Beginner", "Intermediate", "Advanced"]


class ProjectIn(BaseModel):
    title: str = Field(min_length=5, max_length=255)
    description: str = Field(min_length=20, max_length=5000)
    difficulty_level: Difficulty
    expected_deliverables: str = Field(min_length=5, max_length=3000)
    duration: str = Field(min_length=2, max_length=255)
    skills_needed: Optional[str] = Field(default=None, max_length=2000)
    reference_resources: Optional[str] = Field(default=None, max_length=3000)
    confidentiality_notes: Optional[str] = Field(default=None, max_length=2000)


class RejectIn(BaseModel):
    reason: str = Field(min_length=5, max_length=500)


class ProjectOut(BaseModel):
    project_id: int
    title: str
    description: str
    difficulty_level: str
    expected_deliverables: str
    duration: str
    skills_needed: Optional[str]
    reference_resources: Optional[str]
    confidentiality_notes: Optional[str]
    status: str
    rejection_reason: Optional[str]
    company_name: str
    partner_name: str
    group_code: Optional[str]


# ---------------------------------------------------------------- step 9: eligibility, groups, supervisor requests
class EligibilityOut(BaseModel):
    state: str                       # not_submitted, waiting_verification, approved, not_eligible
    message: str
    min_credits: int
    total_credit_hours: Optional[int] = None
    credit_hours_earned: Optional[int] = None
    credit_check_status: Optional[str] = None
    verified: Optional[str] = None
    transcript_uploaded: bool = False
    can_submit: bool = True


class EligibilityRow(BaseModel):
    result_id: int
    student_name: str
    email: str
    reg_no: str
    batch_name: str
    total_credit_hours: int
    credit_hours_earned: int
    credit_check_status: str
    verified: str
    registration_status: str
    eligibility_status: str
    has_file: bool
    in_group: bool


class VerifyIn(BaseModel):
    total_credit_hours: Optional[int] = Field(default=None, ge=1, le=400)
    credit_hours_earned: Optional[int] = Field(default=None, ge=0, le=400)


class MemberOut(BaseModel):
    membership_id: int
    student_id: int
    full_name: str
    reg_no: str
    status: str


class SupervisorBrief(BaseModel):
    supervisor_id: int
    full_name: str
    designation: str
    department: str


class SupervisorListItem(SupervisorBrief):
    groups: int


class RequestOut(BaseModel):
    request_id: int
    supervisor_id: int
    supervisor_name: str
    status: str
    requested_on: str
    responded_on: Optional[str]


class GroupView(BaseModel):
    group_id: int
    group_code: str
    status: str
    batch_name: str
    members: list[MemberOut]
    invites: list[MemberOut]
    supervisor: Optional[SupervisorBrief]
    requests: list[RequestOut]
    min_members: int
    max_members: int
    can_invite: bool
    can_leave: bool
    can_request_supervisor: bool
    hint: str


class InvitationOut(BaseModel):
    membership_id: int
    group_code: str
    batch_name: str
    members: list[str]
    invited_on: str


class InviteIn(BaseModel):
    student_id: int


class SupervisorRequestIn(BaseModel):
    supervisor_id: int


class CandidateOut(BaseModel):
    student_id: int
    full_name: str
    reg_no: str


class IncomingRequest(BaseModel):
    request_id: int
    group_code: str
    batch_name: str
    status: str
    requested_on: str
    responded_on: Optional[str]
    members: list[str]


class AssignedGroup(BaseModel):
    group_id: int
    group_code: str
    batch_name: str
    status: str
    title: Optional[str]
    members: list[str]


class GroupRow(BaseModel):
    supervisor_id: Optional[int] = None
    group_id: int
    group_code: str
    batch_name: str
    status: str
    supervisor: Optional[str]
    members: list[str]
    pending_invites: int
    pending_requests: int


# ---------------------------------------------------------------- step 10: panels and allocation
PanelType = Literal["defense", "technical", "poster", "industrial"]


class PanelIn(BaseModel):
    panel_name: str = Field(min_length=2, max_length=255)
    panel_type: PanelType
    eval_date: Optional[_date] = None


class PanelMemberRef(BaseModel):
    panel_member_id: int
    full_name: str
    is_supervisor: bool


class PanelGroupRef(BaseModel):
    group_id: int
    group_code: str
    batch_name: str
    supervisor: Optional[str]
    members: list[str]
    can_remove: bool


class PanelOut(BaseModel):
    panel_id: int
    panel_name: str
    panel_type: str
    eval_date: Optional[str]
    members: list[PanelMemberRef]
    groups: list[PanelGroupRef]
    has_evaluations: bool


class PoolMember(BaseModel):
    panel_member_id: int
    full_name: str
    email: str
    designation: str
    department: str
    is_supervisor: bool
    account_status: str
    permission: str                     # Active, Revoked or None
    panels: int


class SupervisorChoice(BaseModel):
    supervisor_id: int
    full_name: str
    groups: int


class AddMemberIn(BaseModel):
    panel_member_id: int


class AddGroupIn(BaseModel):
    group_id: int


class AssignSupervisorIn(BaseModel):
    supervisor_id: int


class MyPanelGroup(BaseModel):
    group_code: str
    batch_name: str
    title: Optional[str]
    supervisor: Optional[str]
    members: list[str]


class MyPanel(BaseModel):
    panel_id: int
    panel_name: str
    panel_type: str
    eval_date: Optional[str]
    fellow_members: list[str]
    groups: list[MyPanelGroup]


class MyPanels(BaseModel):
    permission: str                     # Active, Revoked or None
    panels: list[MyPanel]


# ---------------------------------------------------------------- step 11a: milestones, progress reports
Phase = Literal["FYP-I", "FYP-II"]


class MilestoneIn(BaseModel):
    batch_id: int
    title: str = Field(min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    phase: Phase
    due_date: datetime


class MilestoneUpdate(BaseModel):
    title: str = Field(min_length=2, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    phase: Phase
    due_date: datetime


class MilestoneOut(BaseModel):
    milestone_id: int
    batch_id: int
    batch_name: str
    title: str
    description: Optional[str]
    phase: str
    due_date: str
    groups: int
    on_time: int
    late: int
    missing: int
    pending: int
    can_delete: bool


class TrackerRow(BaseModel):
    group_id: int
    group_code: str
    status: str
    submitted_at: Optional[str]
    has_file: bool
    milestone_submission_id: Optional[int]


class Tracker(BaseModel):
    milestone: MilestoneOut
    rows: list[TrackerRow]


class MyMilestone(BaseModel):
    milestone_id: int
    title: str
    description: Optional[str]
    phase: str
    due_date: str
    status: str
    submitted_at: Optional[str]
    has_file: bool
    can_submit: bool


class ReportIn(BaseModel):
    report_date: _date
    implementation_pct: float = Field(ge=0, le=100)
    completed_iterations: int = Field(ge=0, le=100)
    issues: Optional[str] = Field(default=None, max_length=2000)
    next_steps: Optional[str] = Field(default=None, max_length=2000)


class ReportOut(BaseModel):
    report_id: int
    report_date: str
    implementation_pct: float
    completed_iterations: int
    issues: Optional[str]
    next_steps: Optional[str]
    can_edit: bool = False


class GroupProgress(BaseModel):
    group_id: int
    group_code: str
    batch_name: str
    status: str
    supervisor: Optional[str]
    milestones: list[MyMilestone]
    reports: list[ReportOut]


# ---------------------------------------------------------------- step 11b: proposals, project choice, document checks
class DocCheckOut(BaseModel):
    doc_check_id: int
    document_type: str
    received_on: str
    turnitin_pct: float
    status: str


class ProposalOut(BaseModel):
    proposal_id: int
    version_no: int
    title: str
    problem_statement: str
    objectives: str
    scope_description: str
    similarity_pct: Optional[float]
    flagged: bool
    outcome: Optional[str]
    decision_reason: Optional[str]
    submitted_on: str
    lock_until: Optional[str]
    matches: list[str] = []


class MyProject(BaseModel):
    kind: str                           # none, own, industrial
    group_code: Optional[str] = None
    can_choose: bool
    notice: str
    proposals: list[ProposalOut] = []
    can_submit: bool = False
    project: Optional[ProjectOut] = None
    doc_checks: list[DocCheckOut] = []
    deferred: bool = False
    similarity_flag_pct: float
    turnitin_limit: float


class ProposalIn(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    problem_statement: str = Field(min_length=10, max_length=4000)
    objectives: str = Field(min_length=10, max_length=4000)
    scope_description: str = Field(min_length=10, max_length=4000)


class ChooseProjectIn(BaseModel):
    project_id: int


class ProposalRow(BaseModel):
    proposal_id: int
    group_id: int
    group_code: str
    batch_name: str
    version_no: int
    title: str
    similarity_pct: Optional[float]
    flagged: bool
    outcome: Optional[str]
    submitted_on: str
    attempts_rejected: int
    deferred: bool


class DecisionIn(BaseModel):
    outcome: Literal["Accepted", "Revise", "Rejected"]
    reason: Optional[str] = Field(default=None, max_length=255)


class GroupDocs(BaseModel):
    group_id: int
    group_code: str
    batch_name: str
    kind: str
    checks: list[DocCheckOut]
