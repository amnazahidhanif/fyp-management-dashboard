"""Only the tables step 6 needs. Names and columns match database/schema.sql exactly."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "User"
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(255))
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    role: Mapped[str] = mapped_column(String(20))
    account_status: Mapped[str] = mapped_column(String(20), default="pending")
    invite_token_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    invite_expires_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    invite_status: Mapped[str | None] = mapped_column(String(10), nullable=True)


class Batch(Base):
    __tablename__ = "Batch"
    batch_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    batch_name: Mapped[str] = mapped_column(String(255))
    scheme_id: Mapped[int | None] = mapped_column(ForeignKey("Scheme.scheme_id"), nullable=True)
    status: Mapped[str] = mapped_column(String(255))


class Student(Base):
    __tablename__ = "Student"
    student_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("User.user_id"))
    batch_id: Mapped[int] = mapped_column(ForeignKey("Batch.batch_id"))
    reg_no: Mapped[str] = mapped_column(String(255), unique=True)
    mobile: Mapped[str] = mapped_column(String(20))
    user: Mapped[User] = relationship()
    batch: Mapped[Batch] = relationship()


class IndustrialMember(Base):
    __tablename__ = "Industrial_member"
    industrial_member_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("User.user_id"))
    company_name: Mapped[str] = mapped_column(String(255))
    designation: Mapped[str] = mapped_column(String(255))
    sector: Mapped[str] = mapped_column(String(255))
    contact_phone: Mapped[str] = mapped_column(String(20))
    user: Mapped[User] = relationship()


class Coordinator(Base):
    __tablename__ = "Coordinator"
    coordinator_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("User.user_id"))
    designation: Mapped[str] = mapped_column(String(255))


class Supervisor(Base):
    __tablename__ = "Supervisor"
    supervisor_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("User.user_id"))
    designation: Mapped[str] = mapped_column(String(255))
    department: Mapped[str] = mapped_column(String(255))
    user: Mapped[User] = relationship()


class PanelMember(Base):
    __tablename__ = "Panel_member"
    panel_member_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("User.user_id"))
    supervisor_id: Mapped[int | None] = mapped_column(ForeignKey("Supervisor.supervisor_id"), nullable=True)
    designation: Mapped[str] = mapped_column(String(255))
    department: Mapped[str] = mapped_column(String(255))
    user: Mapped[User] = relationship()


class AuditLog(Base):
    __tablename__ = "Audit_log"
    log_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("User.user_id"))
    action: Mapped[str] = mapped_column(String(255))
    logged_at: Mapped[datetime] = mapped_column(DateTime)


class Scheme(Base):
    __tablename__ = "Scheme"
    scheme_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    coordinator_id: Mapped[int] = mapped_column(ForeignKey("Coordinator.coordinator_id"))
    scheme_name: Mapped[str] = mapped_column(String(255))
    version_no: Mapped[int] = mapped_column(Integer)
    created_on: Mapped[date] = mapped_column(Date)
    components: Mapped[list["SchemeComponent"]] = relationship(
        back_populates="scheme", order_by="SchemeComponent.component_id", cascade="all, delete-orphan")


class SchemeComponent(Base):
    __tablename__ = "Scheme_component"
    component_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    scheme_id: Mapped[int] = mapped_column(ForeignKey("Scheme.scheme_id"))
    component_name: Mapped[str] = mapped_column(String(255))
    phase: Mapped[str] = mapped_column(String(10))
    raw_max: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    weight: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    scheme: Mapped[Scheme] = relationship(back_populates="components")
    rubrics: Mapped[list["Rubric"]] = relationship(
        back_populates="component", order_by="Rubric.rubric_id", cascade="all, delete-orphan")


class Rubric(Base):
    __tablename__ = "Rubric"
    rubric_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    component_id: Mapped[int] = mapped_column(ForeignKey("Scheme_component.component_id"))
    rubric_name: Mapped[str] = mapped_column(String(255))
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    total_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    component: Mapped[SchemeComponent] = relationship(back_populates="rubrics")
    criteria: Mapped[list["RubricComponent"]] = relationship(
        back_populates="rubric", order_by="RubricComponent.rubric_component_id", cascade="all, delete-orphan")


class RubricComponent(Base):
    __tablename__ = "Rubric_component"
    rubric_component_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rubric_id: Mapped[int] = mapped_column(ForeignKey("Rubric.rubric_id"))
    criterion_name: Mapped[str] = mapped_column(String(255))
    max_marks: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    band_descriptors: Mapped[str | None] = mapped_column(Text, nullable=True)
    rubric: Mapped[Rubric] = relationship(back_populates="criteria")


class FypGroup(Base):
    __tablename__ = "fyp_group"
    group_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("Batch.batch_id"))
    supervisor_id: Mapped[int | None] = mapped_column(ForeignKey("Supervisor.supervisor_id"), nullable=True)
    supervisor_assigned_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    group_code: Mapped[str] = mapped_column(String(255), unique=True)
    title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(255))
    formed_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    batch: Mapped[Batch] = relationship()
    supervisor: Mapped["Supervisor | None"] = relationship()


class ResultRecord(Base):
    __tablename__ = "Result_record"
    result_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Student.student_id"))
    transcript_file: Mapped[str] = mapped_column(String(255))
    total_credit_hours: Mapped[int] = mapped_column(Integer)
    credit_hours_earned: Mapped[int] = mapped_column(Integer)
    credit_check_status: Mapped[str] = mapped_column(String(255))
    verified: Mapped[str] = mapped_column(String(3), default="No")
    student: Mapped[Student] = relationship()


class Registration(Base):
    __tablename__ = "Registration"
    registration_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    result_id: Mapped[int] = mapped_column(ForeignKey("Result_record.result_id"))
    deferral_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    semester: Mapped[int] = mapped_column(Integer)
    eligibility_status: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(255))
    registered_on: Mapped[datetime] = mapped_column(DateTime)
    result: Mapped[ResultRecord] = relationship()


class GroupMembership(Base):
    """status: Active, Left (original schema) plus Invited, Declined, Withdrawn for pending invitations."""
    __tablename__ = "Group_membership"
    membership_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    registration_id: Mapped[int] = mapped_column(ForeignKey("Registration.registration_id"))
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    joined_on: Mapped[datetime] = mapped_column(DateTime)
    left_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(255))
    registration: Mapped[Registration] = relationship()
    group: Mapped[FypGroup] = relationship()


class SupervisorRequest(Base):
    __tablename__ = "Supervisor_request"
    request_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    supervisor_id: Mapped[int] = mapped_column(ForeignKey("Supervisor.supervisor_id"))
    status: Mapped[str] = mapped_column(String(255))
    requested_on: Mapped[datetime] = mapped_column(DateTime)
    responded_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    group: Mapped[FypGroup] = relationship()
    supervisor: Mapped["Supervisor"] = relationship()


class IndustrialProject(Base):
    __tablename__ = "Industrial_project"
    project_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    industrial_member_id: Mapped[int] = mapped_column(ForeignKey("Industrial_member.industrial_member_id"))
    group_id: Mapped[int | None] = mapped_column(ForeignKey("fyp_group.group_id"), nullable=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    difficulty_level: Mapped[str] = mapped_column(String(255))
    reference_resources: Mapped[str | None] = mapped_column(Text, nullable=True)
    expected_deliverables: Mapped[str] = mapped_column(Text)
    skills_needed: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration: Mapped[str] = mapped_column(String(255))
    confidentiality_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(255))
    rejection_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    member: Mapped[IndustrialMember] = relationship()
    group: Mapped[FypGroup | None] = relationship()


class Panel(Base):
    __tablename__ = "Panel"
    panel_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    panel_name: Mapped[str] = mapped_column(String(255))
    panel_type: Mapped[str] = mapped_column(String(255))
    eval_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    assignments: Mapped[list["PanelAssignment"]] = relationship(back_populates="panel", order_by="PanelAssignment.assignment_id", cascade="all, delete-orphan")
    group_panels: Mapped[list["GroupPanel"]] = relationship(back_populates="panel", order_by="GroupPanel.group_panel_id", cascade="all, delete-orphan")


class PanelAssignment(Base):
    __tablename__ = "Panel_assignment"
    assignment_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    panel_id: Mapped[int] = mapped_column(ForeignKey("Panel.panel_id"))
    panel_member_id: Mapped[int] = mapped_column(ForeignKey("Panel_member.panel_member_id"))
    assigned_on: Mapped[datetime] = mapped_column(DateTime)
    panel: Mapped[Panel] = relationship(back_populates="assignments")
    member: Mapped[PanelMember] = relationship()


class GroupPanel(Base):
    __tablename__ = "Group_panel"
    group_panel_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    panel_id: Mapped[int] = mapped_column(ForeignKey("Panel.panel_id"))
    assigned_on: Mapped[datetime] = mapped_column(DateTime)
    panel: Mapped[Panel] = relationship(back_populates="group_panels")
    group: Mapped[FypGroup] = relationship()


class EvaluationPermission(Base):
    __tablename__ = "Evaluation_permission"
    permission_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    panel_member_id: Mapped[int] = mapped_column(ForeignKey("Panel_member.panel_member_id"))
    supervisor_id: Mapped[int | None] = mapped_column(ForeignKey("Supervisor.supervisor_id"), nullable=True)
    coordinator_id: Mapped[int] = mapped_column(ForeignKey("Coordinator.coordinator_id"))
    granted_on: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(255))


class Milestone(Base):
    __tablename__ = "Milestone"
    milestone_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("Batch.batch_id"))
    coordinator_id: Mapped[int] = mapped_column(ForeignKey("Coordinator.coordinator_id"))
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    phase: Mapped[str] = mapped_column(String(10))
    due_date: Mapped[datetime] = mapped_column(DateTime)
    batch: Mapped[Batch] = relationship()


class MilestoneSubmission(Base):
    __tablename__ = "Milestone_submission"
    milestone_submission_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    milestone_id: Mapped[int] = mapped_column(ForeignKey("Milestone.milestone_id"))
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    file_path: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(255), default="Pending")


class ProgressReport(Base):
    __tablename__ = "Progress_report"
    report_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    supervisor_id: Mapped[int] = mapped_column(ForeignKey("Supervisor.supervisor_id"))
    report_date: Mapped[date] = mapped_column(Date)
    implementation_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    completed_iterations: Mapped[int] = mapped_column(Integer, default=0)
    issues: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_steps: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)


class ArchiveProposal(Base):
    __tablename__ = "Archive_proposal"
    archive_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("Batch.batch_id"))
    title: Mapped[str] = mapped_column(String(255))
    summary: Mapped[str] = mapped_column(Text)
    proposal_date: Mapped[date] = mapped_column(Date)


class Proposal(Base):
    __tablename__ = "Proposal"
    proposal_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    title: Mapped[str] = mapped_column(String(255))
    problem_statement: Mapped[str] = mapped_column(Text)
    objectives: Mapped[str] = mapped_column(Text)
    scope_description: Mapped[str] = mapped_column(Text)
    version_no: Mapped[int] = mapped_column(Integer, default=1)
    similarity_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    lock_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    outcome: Mapped[str | None] = mapped_column(String(255), nullable=True)
    submitted_on: Mapped[datetime] = mapped_column(DateTime)
    group: Mapped[FypGroup] = relationship()


class SimilarityCheck(Base):
    __tablename__ = "Similarity_check"
    proposal_id: Mapped[int] = mapped_column(ForeignKey("Proposal.proposal_id"), primary_key=True)
    archive_id: Mapped[int] = mapped_column(ForeignKey("Archive_proposal.archive_id"), primary_key=True)
    similarity_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    checked_on: Mapped[date] = mapped_column(Date)


class Submission(Base):
    __tablename__ = "Submission"
    submission_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    proposal_id: Mapped[int] = mapped_column(ForeignKey("Proposal.proposal_id"))
    coordinator_id: Mapped[int] = mapped_column(ForeignKey("Coordinator.coordinator_id"))
    file_path: Mapped[str] = mapped_column(String(255))
    attempt_no: Mapped[int] = mapped_column(Integer, default=1)
    submitted_at: Mapped[datetime] = mapped_column(DateTime)
    decision: Mapped[str | None] = mapped_column(String(255), nullable=True)
    decision_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    decided_on: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class DeferralRecord(Base):
    __tablename__ = "Deferral_record"
    deferral_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    submission_id: Mapped[int] = mapped_column(ForeignKey("Submission.submission_id"))
    reason: Mapped[str] = mapped_column(String(255))
    deferred_on: Mapped[date] = mapped_column(Date)


class DocumentCheck(Base):
    __tablename__ = "Document_check"
    doc_check_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    submission_id: Mapped[int | None] = mapped_column(ForeignKey("Submission.submission_id"), nullable=True)
    project_id: Mapped[int | None] = mapped_column(ForeignKey("Industrial_project.project_id"), nullable=True)
    document_type: Mapped[str] = mapped_column(String(255))
    received_on: Mapped[date] = mapped_column(Date)
    file_path: Mapped[str] = mapped_column(String(255))
    turnitin_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    status: Mapped[str] = mapped_column(String(255))


class Evaluation(Base):
    __tablename__ = "Evaluation"
    evaluation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    group_panel_id: Mapped[int] = mapped_column(ForeignKey("Group_panel.group_panel_id"))
    permission_id: Mapped[int] = mapped_column(ForeignKey("Evaluation_permission.permission_id"))
    doc_check_id: Mapped[int | None] = mapped_column(ForeignKey("Document_check.doc_check_id"), nullable=True)
    phase: Mapped[int] = mapped_column(Integer)
    eval_date: Mapped[date] = mapped_column(Date)
    state: Mapped[str] = mapped_column(String(255))
    total_marks: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_panel: Mapped["GroupPanel"] = relationship()


class FYP1Evaluation(Base):
    __tablename__ = "FYP1_evaluation"
    fyp1_eval_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    evaluation_id: Mapped[int] = mapped_column(ForeignKey("Evaluation.evaluation_id"))
    evaluation_score_100: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)
    progress_decision: Mapped[str | None] = mapped_column(String(255), nullable=True)
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)


class FYPEnrollmentII(Base):
    __tablename__ = "FYP_enrollment_II"
    enrollment_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("fyp_group.group_id"))
    evaluation_id: Mapped[int | None] = mapped_column(ForeignKey("Evaluation.evaluation_id"), nullable=True)
    fyp1_eval_id: Mapped[int] = mapped_column(ForeignKey("FYP1_evaluation.fyp1_eval_id"))
    enrolled_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(255))


class FinalResult(Base):
    __tablename__ = "Final_result"
    final_result_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Student.student_id"), unique=True)
    fyp1_total: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    fyp2_total: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    final_total: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    grade: Mapped[str | None] = mapped_column(String(5), nullable=True)
    result_status: Mapped[str | None] = mapped_column(String(255), nullable=True)


class PhaseResult(Base):
    __tablename__ = "Phase_result"
    phase_result_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    final_result_id: Mapped[int] = mapped_column(ForeignKey("Final_result.final_result_id"))
    phase: Mapped[str] = mapped_column(String(10))
    evaluation_total_100: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    supervisor_mark_40: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)
    phase_total: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)


class EvaluationScore(Base):
    __tablename__ = "Evaluation_score"
    score_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rubric_component_id: Mapped[int] = mapped_column(ForeignKey("Rubric_component.rubric_component_id"))
    fyp1_eval_id: Mapped[int | None] = mapped_column(ForeignKey("FYP1_evaluation.fyp1_eval_id"), nullable=True)
    enrollment_id: Mapped[int | None] = mapped_column(ForeignKey("FYP_enrollment_II.enrollment_id"), nullable=True)
    phase_result_id: Mapped[int] = mapped_column(ForeignKey("Phase_result.phase_result_id"))
    marks_obtained: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    comment: Mapped[str | None] = mapped_column(String(255), nullable=True)


class SupervisorMark(Base):
    __tablename__ = "Supervisor_mark"
    supervisor_mark_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    supervisor_id: Mapped[int] = mapped_column(ForeignKey("Supervisor.supervisor_id"))
    student_id: Mapped[int] = mapped_column(ForeignKey("Student.student_id"))
    phase: Mapped[str] = mapped_column(String(10))
    marks_obtained: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    remarks: Mapped[str | None] = mapped_column(Text, nullable=True)
    entered_on: Mapped[datetime] = mapped_column(DateTime)


class MarksheetRecord(Base):
    __tablename__ = "Marksheet_record"
    marksheet_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("Student.student_id"))
    final_result_id: Mapped[int] = mapped_column(ForeignKey("Final_result.final_result_id"))
    issued_on: Mapped[date] = mapped_column(Date)
    file_path: Mapped[str] = mapped_column(String(255))
