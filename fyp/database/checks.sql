-- =====================================================================
-- FYP Management System - post-seed check queries
-- Every block starts with "-- CHECK: <name>" and returns the VIOLATING rows.
-- A check PASSES when it returns zero rows.
-- Run all of them with:  python run_checks.py
-- or paste into MySQL Workbench (USE fyp_db; first).
-- =====================================================================

-- ---------------------------------------------------------------------
-- A. Business rules
-- ---------------------------------------------------------------------
-- CHECK: every group with members has 2-4 ACTIVE members (groups whose members all left are dissolved)
SELECT g.group_id, g.group_code, SUM(m.status='Active') AS active_members, COUNT(*) AS rows_total
FROM fyp_group g JOIN Group_membership m ON m.group_id = g.group_id
GROUP BY g.group_id, g.group_code
HAVING active_members > 0 AND active_members NOT BETWEEN 2 AND 4;

-- CHECK: a student never has two ACTIVE memberships at once
SELECT s.student_id, COUNT(*) AS active_memberships
FROM Group_membership m
JOIN Registration r ON r.registration_id = m.registration_id
JOIN Result_record rr ON rr.result_id = r.result_id
JOIN Student s ON s.student_id = rr.student_id
WHERE m.status = 'Active'
GROUP BY s.student_id HAVING COUNT(*) > 1;

-- CHECK: left memberships have left_on, active ones do not
SELECT * FROM Group_membership
WHERE (status='Left' AND left_on IS NULL) OR (status='Active' AND left_on IS NOT NULL);

-- CHECK: supervisor marks are between 0 and 40
SELECT * FROM Supervisor_mark WHERE marks_obtained < 0 OR marks_obtained > 40;

-- CHECK: Turnitin status is Fail exactly when percentage is above 17
SELECT doc_check_id, turnitin_pct, status FROM Document_check
WHERE (turnitin_pct > 17 AND status <> 'Fail') OR (turnitin_pct <= 17 AND status <> 'Pass');

-- CHECK: each document check belongs to exactly one of submission or industrial project
SELECT * FROM Document_check WHERE (submission_id IS NULL) = (project_id IS NULL);

-- CHECK: each evaluation score belongs to exactly one of FYP-I evaluation or FYP-II enrollment
SELECT * FROM Evaluation_score WHERE (fyp1_eval_id IS NULL) = (enrollment_id IS NULL);

-- CHECK: an ACCEPTED proposal never has similarity of 75 or more
SELECT proposal_id, title, similarity_pct, outcome FROM Proposal
WHERE outcome = 'Accepted' AND similarity_pct >= 75;

-- CHECK: Proposal.similarity_pct equals the highest Similarity_check for it
SELECT p.proposal_id, p.similarity_pct, MAX(sc.similarity_pct) AS highest
FROM Proposal p JOIN Similarity_check sc ON sc.proposal_id = p.proposal_id
GROUP BY p.proposal_id, p.similarity_pct
HAVING p.similarity_pct <> MAX(sc.similarity_pct);

-- CHECK: accepted proposals have a 3-year lock from the decision date, others have none
SELECT p.proposal_id, p.outcome, p.lock_until, s.decided_on
FROM Proposal p JOIN Submission s ON s.proposal_id = p.proposal_id
WHERE (p.outcome = 'Accepted' AND (p.lock_until IS NULL OR p.lock_until <> DATE_ADD(DATE(s.decided_on), INTERVAL 3 YEAR)))
   OR (p.outcome <> 'Accepted' AND p.lock_until IS NOT NULL);

-- CHECK: submission decision agrees with proposal outcome
SELECT s.submission_id, s.decision, p.outcome FROM Submission s JOIN Proposal p ON p.proposal_id = s.proposal_id
WHERE (s.decision = 'Accepted') <> (p.outcome = 'Accepted');

-- CHECK: a deferral exists only after a second rejected attempt, and re-registrations point to one
SELECT d.deferral_id, s.attempt_no, s.decision FROM Deferral_record d JOIN Submission s ON s.submission_id = d.submission_id
WHERE NOT (s.attempt_no = 2 AND s.decision = 'Rejected');

-- CHECK: credit check status is Pass exactly when earned credit hours reach 100
SELECT result_id, credit_hours_earned, credit_check_status FROM Result_record
WHERE (credit_hours_earned >= 100) <> (credit_check_status = 'Pass');

-- CHECK: students who failed the credit check are Not eligible and never in a group
SELECT r.registration_id, rr.credit_check_status, r.eligibility_status
FROM Registration r JOIN Result_record rr ON rr.result_id = r.result_id
LEFT JOIN Group_membership m ON m.registration_id = r.registration_id
WHERE rr.credit_check_status = 'Fail' AND (r.eligibility_status <> 'Not eligible' OR m.membership_id IS NOT NULL);

-- CHECK: Group.supervisor_id equals the single Accepted supervisor request (and vice versa)
SELECT g.group_id, g.group_code, g.supervisor_id,
       (SELECT COUNT(*) FROM Supervisor_request r WHERE r.group_id = g.group_id AND r.status='Accepted') AS accepted_requests
FROM fyp_group g
WHERE (g.supervisor_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM Supervisor_request r
         WHERE r.group_id = g.group_id AND r.status='Accepted' AND r.supervisor_id = g.supervisor_id))
   OR (g.supervisor_id IS NULL AND EXISTS (SELECT 1 FROM Supervisor_request r WHERE r.group_id = g.group_id AND r.status='Accepted'))
   OR (g.supervisor_id IS NOT NULL AND g.supervisor_assigned_on IS NULL);

-- CHECK: membership status is a known value and its dates agree (Invited/Declined/Withdrawn are used by group invitations)
SELECT * FROM Group_membership
WHERE status NOT IN ('Active','Left','Invited','Declined','Withdrawn')
   OR (status IN ('Left','Declined','Withdrawn') AND left_on IS NULL)
   OR (status IN ('Active','Invited') AND left_on IS NOT NULL);

-- CHECK: a group has at most one Pending supervisor request, and none once it has a supervisor
SELECT g.group_id, g.group_code, SUM(r.status='Pending') AS pending
FROM fyp_group g JOIN Supervisor_request r ON r.group_id = g.group_id
GROUP BY g.group_id, g.group_code, g.supervisor_id
HAVING SUM(r.status='Pending') > 1 OR (g.supervisor_id IS NOT NULL AND SUM(r.status='Pending') > 0);

-- CHECK: a group whose status is Active has a supervisor
SELECT group_id, group_code, status FROM fyp_group WHERE status = 'Active' AND supervisor_id IS NULL;

-- CHECK: industrial project is Taken exactly when a group has it
SELECT project_id, status, group_id FROM Industrial_project WHERE (status='Taken') <> (group_id IS NOT NULL);

-- CHECK: a rejection reason exists exactly when the project is Rejected
SELECT project_id, status, rejection_reason FROM Industrial_project WHERE (status='Rejected') <> (rejection_reason IS NOT NULL);

-- CHECK: a group never owns more than one industrial project
SELECT group_id, COUNT(*) AS projects FROM Industrial_project WHERE group_id IS NOT NULL GROUP BY group_id HAVING COUNT(*) > 1;

-- CHECK: an evaluating panel never contains the group's own supervisor
SELECT gp.group_panel_id, g.group_code, pm.panel_member_id
FROM Group_panel gp JOIN fyp_group g ON g.group_id = gp.group_id
JOIN Panel_assignment pa ON pa.panel_id = gp.panel_id
JOIN Panel_member pm ON pm.panel_member_id = pa.panel_member_id
WHERE pm.supervisor_id IS NOT NULL AND pm.supervisor_id = g.supervisor_id;

-- CHECK: FYP-I evaluations have a PASSING document check; FYP-II evaluations have none
SELECT e.evaluation_id, e.phase, e.doc_check_id, d.status
FROM Evaluation e LEFT JOIN Document_check d ON d.doc_check_id = e.doc_check_id
WHERE (e.phase = 1 AND (e.doc_check_id IS NULL OR d.status <> 'Pass')) OR (e.phase = 2 AND e.doc_check_id IS NOT NULL);

-- CHECK: evaluation permission used is Active
SELECT e.evaluation_id, p.status FROM Evaluation e JOIN Evaluation_permission p ON p.permission_id = e.permission_id
WHERE p.status <> 'Active';

-- CHECK: milestone submission status agrees with its dates
SELECT ms.milestone_submission_id, ms.status, ms.submitted_at, m.due_date
FROM Milestone_submission ms JOIN Milestone m ON m.milestone_id = ms.milestone_id
WHERE (ms.status = 'On time' AND (ms.submitted_at IS NULL OR ms.submitted_at > m.due_date))
   OR (ms.status = 'Late' AND (ms.submitted_at IS NULL OR ms.submitted_at <= m.due_date))
   OR (ms.status IN ('Pending','Missing') AND ms.submitted_at IS NOT NULL);

-- CHECK: progress report percentage never goes down over time for a group
SELECT a.group_id, a.report_date, a.implementation_pct, b.report_date AS later_date, b.implementation_pct AS later_pct
FROM Progress_report a JOIN Progress_report b ON b.group_id = a.group_id AND b.report_date > a.report_date
WHERE b.implementation_pct < a.implementation_pct;

-- ---------------------------------------------------------------------
-- B. Marking scheme integrity
-- ---------------------------------------------------------------------
-- CHECK: scheme component weights add up to 100 per scheme
SELECT scheme_id, SUM(weight) AS total_weight FROM Scheme_component GROUP BY scheme_id HAVING SUM(weight) <> 100;

-- CHECK: rubric criteria add up to the rubric total
SELECT r.rubric_id, r.total_marks, SUM(rc.max_marks) AS criteria_sum
FROM Rubric r JOIN Rubric_component rc ON rc.rubric_id = r.rubric_id
GROUP BY r.rubric_id, r.total_marks HAVING r.total_marks <> SUM(rc.max_marks);

-- CHECK: no score is above its criterion maximum or below zero
SELECT es.score_id, es.marks_obtained, rc.max_marks
FROM Evaluation_score es JOIN Rubric_component rc ON rc.rubric_component_id = es.rubric_component_id
WHERE es.marks_obtained < 0 OR es.marks_obtained > rc.max_marks;

-- CHECK: scores use the rubric of the phase they belong to (FYP-I score -> FYP-I rubric, and so on)
SELECT es.score_id, pr.phase AS result_phase, sc.phase AS rubric_phase
FROM Evaluation_score es
JOIN Phase_result pr ON pr.phase_result_id = es.phase_result_id
JOIN Rubric_component rc ON rc.rubric_component_id = es.rubric_component_id
JOIN Rubric r ON r.rubric_id = rc.rubric_id
JOIN Scheme_component sc ON sc.component_id = r.component_id
WHERE pr.phase <> sc.phase
   OR (es.fyp1_eval_id IS NOT NULL AND pr.phase <> 'FYP-I')
   OR (es.enrollment_id IS NOT NULL AND pr.phase <> 'FYP-II');

-- CHECK: every student's batch scheme is the scheme whose rubric was used to score them
SELECT es.score_id, b.scheme_id AS batch_scheme, sc.scheme_id AS rubric_scheme
FROM Evaluation_score es
JOIN Phase_result pr ON pr.phase_result_id = es.phase_result_id
JOIN Final_result fr ON fr.final_result_id = pr.final_result_id
JOIN Student s ON s.student_id = fr.student_id
JOIN Batch b ON b.batch_id = s.batch_id
JOIN Rubric_component rc ON rc.rubric_component_id = es.rubric_component_id
JOIN Rubric r ON r.rubric_id = rc.rubric_id
JOIN Scheme_component sc ON sc.component_id = r.component_id
WHERE b.scheme_id <> sc.scheme_id;

-- ---------------------------------------------------------------------
-- C. Derived totals must match the stored scores (tolerance 0.02 for rounding)
-- ---------------------------------------------------------------------
-- CHECK: Phase_result.evaluation_total_100 = sum of the student's scores
SELECT pr.phase_result_id, pr.evaluation_total_100, SUM(es.marks_obtained) AS summed
FROM Phase_result pr LEFT JOIN Evaluation_score es ON es.phase_result_id = pr.phase_result_id
GROUP BY pr.phase_result_id, pr.evaluation_total_100
HAVING ABS(COALESCE(pr.evaluation_total_100,-1) - COALESCE(SUM(es.marks_obtained),-1)) > 0.02;

-- CHECK: Phase_result.supervisor_mark_40 = Supervisor_mark for that student and phase
SELECT pr.phase_result_id, pr.supervisor_mark_40, sm.marks_obtained
FROM Phase_result pr JOIN Final_result fr ON fr.final_result_id = pr.final_result_id
LEFT JOIN Supervisor_mark sm ON sm.student_id = fr.student_id AND sm.phase = pr.phase
WHERE sm.supervisor_mark_id IS NULL OR pr.supervisor_mark_40 <> sm.marks_obtained;

-- CHECK: Phase_result.phase_total follows the scheme weights (FYP-I with 45/18-style weights = 60% panel + 40% supervisor)
SELECT pr.phase_result_id, pr.phase, pr.phase_total,
       ROUND((pr.evaluation_total_100/100*wp.weight + pr.supervisor_mark_40/40*ws.weight)/(wp.weight+ws.weight)*100, 2) AS expected
FROM Phase_result pr
JOIN Final_result fr ON fr.final_result_id = pr.final_result_id
JOIN Student s ON s.student_id = fr.student_id
JOIN Batch b ON b.batch_id = s.batch_id
JOIN Scheme_component wp ON wp.scheme_id = b.scheme_id AND wp.phase = pr.phase AND wp.component_name LIKE '%Panel Evaluation'
JOIN Scheme_component ws ON ws.scheme_id = b.scheme_id AND ws.phase = pr.phase AND ws.component_name LIKE '%Supervisor Mark'
WHERE ABS(pr.phase_total - ROUND((pr.evaluation_total_100/100*wp.weight + pr.supervisor_mark_40/40*ws.weight)/(wp.weight+ws.weight)*100, 2)) > 0.02;

-- CHECK: Final_result.fyp1_total / fyp2_total copy the Phase_result totals
SELECT fr.final_result_id, fr.fyp1_total, p1.phase_total AS p1, fr.fyp2_total, p2.phase_total AS p2
FROM Final_result fr
LEFT JOIN Phase_result p1 ON p1.final_result_id = fr.final_result_id AND p1.phase = 'FYP-I'
LEFT JOIN Phase_result p2 ON p2.final_result_id = fr.final_result_id AND p2.phase = 'FYP-II'
WHERE NOT (fr.fyp1_total <=> p1.phase_total) OR NOT (fr.fyp2_total <=> p2.phase_total);

-- CHECK: Final_result.final_total = FYP-I share + FYP-II share (shares come from the scheme: 45/55 or 40/60)
SELECT fr.final_result_id, fr.final_total,
       ROUND(fr.fyp1_total*w1.w/100 + fr.fyp2_total*w2.w/100, 2) AS expected
FROM Final_result fr
JOIN Student s ON s.student_id = fr.student_id
JOIN Batch b ON b.batch_id = s.batch_id
JOIN (SELECT scheme_id, SUM(weight) AS w FROM Scheme_component WHERE phase='FYP-I'  GROUP BY scheme_id) w1 ON w1.scheme_id = b.scheme_id
JOIN (SELECT scheme_id, SUM(weight) AS w FROM Scheme_component WHERE phase='FYP-II' GROUP BY scheme_id) w2 ON w2.scheme_id = b.scheme_id
WHERE fr.fyp1_total IS NOT NULL AND fr.fyp2_total IS NOT NULL
  AND (fr.final_total IS NULL OR ABS(fr.final_total - ROUND(fr.fyp1_total*w1.w/100 + fr.fyp2_total*w2.w/100, 2)) > 0.02);

-- CHECK: grade and pass/fail agree with the final total (50 to pass)
SELECT final_result_id, final_total, grade, result_status FROM Final_result
WHERE final_total IS NOT NULL AND ((final_total >= 50) <> (result_status = 'Pass') OR (final_total < 50) <> (grade = 'F'));

-- CHECK: Evaluation.total_marks = average panel score of the students in that evaluation
SELECT e.evaluation_id, e.total_marks, x.avg_score
FROM Evaluation e
JOIN (SELECT t.evaluation_id, AVG(t.evaluation_total_100) AS avg_score
      FROM (SELECT DISTINCT f.evaluation_id, pr.phase_result_id, pr.evaluation_total_100
              FROM Evaluation_score es JOIN FYP1_evaluation f ON f.fyp1_eval_id = es.fyp1_eval_id
              JOIN Phase_result pr ON pr.phase_result_id = es.phase_result_id
            UNION
            SELECT DISTINCT en.evaluation_id, pr.phase_result_id, pr.evaluation_total_100
              FROM Evaluation_score es JOIN FYP_enrollment_II en ON en.enrollment_id = es.enrollment_id
              JOIN Phase_result pr ON pr.phase_result_id = es.phase_result_id) t
      GROUP BY t.evaluation_id) x ON x.evaluation_id = e.evaluation_id
WHERE e.total_marks IS NULL OR ABS(e.total_marks - x.avg_score) > 0.02;

-- CHECK: FYP1_evaluation.evaluation_score_100 equals Evaluation.total_marks
SELECT f.fyp1_eval_id, f.evaluation_score_100, e.total_marks
FROM FYP1_evaluation f JOIN Evaluation e ON e.evaluation_id = f.evaluation_id
WHERE NOT (f.evaluation_score_100 <=> e.total_marks);

-- CHECK: a group only progresses to FYP-II if it has an FYP_enrollment_II, and vice versa
SELECT f.fyp1_eval_id, f.progress_decision, en.enrollment_id
FROM FYP1_evaluation f LEFT JOIN FYP_enrollment_II en ON en.fyp1_eval_id = f.fyp1_eval_id
WHERE (f.progress_decision LIKE 'Progresses%' AND en.enrollment_id IS NULL)
   OR (f.progress_decision NOT LIKE 'Progresses%' AND en.enrollment_id IS NOT NULL);

-- CHECK: every scored student is a member (any status) of the group that was evaluated
SELECT es.score_id, fr.student_id, g.group_code
FROM Evaluation_score es
JOIN Phase_result pr ON pr.phase_result_id = es.phase_result_id
JOIN Final_result fr ON fr.final_result_id = pr.final_result_id
LEFT JOIN FYP1_evaluation f ON f.fyp1_eval_id = es.fyp1_eval_id
LEFT JOIN FYP_enrollment_II en ON en.enrollment_id = es.enrollment_id
JOIN Evaluation e ON e.evaluation_id = COALESCE(f.evaluation_id, en.evaluation_id)
JOIN Group_panel gp ON gp.group_panel_id = e.group_panel_id
JOIN fyp_group g ON g.group_id = gp.group_id
WHERE NOT EXISTS (
  SELECT 1 FROM Group_membership m
  JOIN Registration r ON r.registration_id = m.registration_id
  JOIN Result_record rr ON rr.result_id = r.result_id
  WHERE rr.student_id = fr.student_id AND m.group_id = g.group_id);


-- ---------------------------------------------------------------------
-- C2. Accounts: role must match the profile table the user appears in
-- ---------------------------------------------------------------------
-- CHECK: every user has exactly the profile row their role says
SELECT u.user_id, u.email, u.role FROM `User` u
WHERE (u.role='student'      AND NOT EXISTS (SELECT 1 FROM Student s WHERE s.user_id=u.user_id))
   OR (u.role='coordinator'  AND NOT EXISTS (SELECT 1 FROM Coordinator c WHERE c.user_id=u.user_id))
   OR (u.role='supervisor'   AND NOT EXISTS (SELECT 1 FROM Supervisor s WHERE s.user_id=u.user_id))
   OR (u.role='panel_member' AND NOT EXISTS (SELECT 1 FROM Panel_member p WHERE p.user_id=u.user_id))
   OR (u.role='industry'     AND NOT EXISTS (SELECT 1 FROM Industrial_member i WHERE i.user_id=u.user_id));

-- CHECK: no profile row belongs to a user of a different role
SELECT u.user_id, u.email, u.role FROM `User` u
WHERE (u.role<>'student'      AND EXISTS (SELECT 1 FROM Student s WHERE s.user_id=u.user_id))
   OR (u.role<>'coordinator'  AND EXISTS (SELECT 1 FROM Coordinator c WHERE c.user_id=u.user_id))
   OR (u.role NOT IN ('supervisor','panel_member') AND EXISTS (SELECT 1 FROM Supervisor s WHERE s.user_id=u.user_id))
   OR (u.role NOT IN ('supervisor','panel_member') AND EXISTS (SELECT 1 FROM Panel_member p WHERE p.user_id=u.user_id))
   OR (u.role<>'industry'     AND EXISTS (SELECT 1 FROM Industrial_member i WHERE i.user_id=u.user_id));

-- CHECK: a panel member linked to a supervisor row is that same user
SELECT p.panel_member_id FROM Panel_member p JOIN Supervisor s ON s.supervisor_id = p.supervisor_id
WHERE s.user_id <> p.user_id;

-- CHECK: invited accounts have a token and expiry; others have no pending invite
SELECT user_id, email, account_status, invite_status FROM `User`
WHERE (account_status='invited' AND (invite_token_hash IS NULL OR invite_expires_on IS NULL OR invite_status <> 'pending'))
   OR (account_status<>'invited' AND invite_status='pending');

-- ---------------------------------------------------------------------
-- D. Foreign keys: no orphans (generated from the schema, one per FK)
-- ---------------------------------------------------------------------
-- CHECK: orphan FK Archive_proposal.batch_id -> Batch.batch_id
SELECT c.* FROM `Archive_proposal` c LEFT JOIN `Batch` p ON p.`batch_id` = c.`batch_id` WHERE c.`batch_id` IS NOT NULL AND p.`batch_id` IS NULL;

-- CHECK: orphan FK Audit_log.user_id -> User.user_id
SELECT c.* FROM `Audit_log` c LEFT JOIN `User` p ON p.`user_id` = c.`user_id` WHERE c.`user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Batch.scheme_id -> Scheme.scheme_id
SELECT c.* FROM `Batch` c LEFT JOIN `Scheme` p ON p.`scheme_id` = c.`scheme_id` WHERE c.`scheme_id` IS NOT NULL AND p.`scheme_id` IS NULL;

-- CHECK: orphan FK Coordinator.user_id -> User.user_id
SELECT c.* FROM `Coordinator` c LEFT JOIN `User` p ON p.`user_id` = c.`user_id` WHERE c.`user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Deferral_record.submission_id -> Submission.submission_id
SELECT c.* FROM `Deferral_record` c LEFT JOIN `Submission` p ON p.`submission_id` = c.`submission_id` WHERE c.`submission_id` IS NOT NULL AND p.`submission_id` IS NULL;

-- CHECK: orphan FK Document_check.project_id -> Industrial_project.project_id
SELECT c.* FROM `Document_check` c LEFT JOIN `Industrial_project` p ON p.`project_id` = c.`project_id` WHERE c.`project_id` IS NOT NULL AND p.`project_id` IS NULL;

-- CHECK: orphan FK Document_check.submission_id -> Submission.submission_id
SELECT c.* FROM `Document_check` c LEFT JOIN `Submission` p ON p.`submission_id` = c.`submission_id` WHERE c.`submission_id` IS NOT NULL AND p.`submission_id` IS NULL;

-- CHECK: orphan FK Email_log.feedback_id -> Feedback_document.feedback_id
SELECT c.* FROM `Email_log` c LEFT JOIN `Feedback_document` p ON p.`feedback_id` = c.`feedback_id` WHERE c.`feedback_id` IS NOT NULL AND p.`feedback_id` IS NULL;

-- CHECK: orphan FK Email_log.milestone_id -> Milestone.milestone_id
SELECT c.* FROM `Email_log` c LEFT JOIN `Milestone` p ON p.`milestone_id` = c.`milestone_id` WHERE c.`milestone_id` IS NOT NULL AND p.`milestone_id` IS NULL;

-- CHECK: orphan FK Email_log.recipient_user_id -> User.user_id
SELECT c.* FROM `Email_log` c LEFT JOIN `User` p ON p.`user_id` = c.`recipient_user_id` WHERE c.`recipient_user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Evaluation.doc_check_id -> Document_check.doc_check_id
SELECT c.* FROM `Evaluation` c LEFT JOIN `Document_check` p ON p.`doc_check_id` = c.`doc_check_id` WHERE c.`doc_check_id` IS NOT NULL AND p.`doc_check_id` IS NULL;

-- CHECK: orphan FK Evaluation.group_panel_id -> Group_panel.group_panel_id
SELECT c.* FROM `Evaluation` c LEFT JOIN `Group_panel` p ON p.`group_panel_id` = c.`group_panel_id` WHERE c.`group_panel_id` IS NOT NULL AND p.`group_panel_id` IS NULL;

-- CHECK: orphan FK Evaluation.permission_id -> Evaluation_permission.permission_id
SELECT c.* FROM `Evaluation` c LEFT JOIN `Evaluation_permission` p ON p.`permission_id` = c.`permission_id` WHERE c.`permission_id` IS NOT NULL AND p.`permission_id` IS NULL;

-- CHECK: orphan FK Evaluation_permission.coordinator_id -> Coordinator.coordinator_id
SELECT c.* FROM `Evaluation_permission` c LEFT JOIN `Coordinator` p ON p.`coordinator_id` = c.`coordinator_id` WHERE c.`coordinator_id` IS NOT NULL AND p.`coordinator_id` IS NULL;

-- CHECK: orphan FK Evaluation_permission.panel_member_id -> Panel_member.panel_member_id
SELECT c.* FROM `Evaluation_permission` c LEFT JOIN `Panel_member` p ON p.`panel_member_id` = c.`panel_member_id` WHERE c.`panel_member_id` IS NOT NULL AND p.`panel_member_id` IS NULL;

-- CHECK: orphan FK Evaluation_permission.supervisor_id -> Supervisor.supervisor_id
SELECT c.* FROM `Evaluation_permission` c LEFT JOIN `Supervisor` p ON p.`supervisor_id` = c.`supervisor_id` WHERE c.`supervisor_id` IS NOT NULL AND p.`supervisor_id` IS NULL;

-- CHECK: orphan FK Evaluation_score.enrollment_id -> FYP_enrollment_II.enrollment_id
SELECT c.* FROM `Evaluation_score` c LEFT JOIN `FYP_enrollment_II` p ON p.`enrollment_id` = c.`enrollment_id` WHERE c.`enrollment_id` IS NOT NULL AND p.`enrollment_id` IS NULL;

-- CHECK: orphan FK Evaluation_score.fyp1_eval_id -> FYP1_evaluation.fyp1_eval_id
SELECT c.* FROM `Evaluation_score` c LEFT JOIN `FYP1_evaluation` p ON p.`fyp1_eval_id` = c.`fyp1_eval_id` WHERE c.`fyp1_eval_id` IS NOT NULL AND p.`fyp1_eval_id` IS NULL;

-- CHECK: orphan FK Evaluation_score.phase_result_id -> Phase_result.phase_result_id
SELECT c.* FROM `Evaluation_score` c LEFT JOIN `Phase_result` p ON p.`phase_result_id` = c.`phase_result_id` WHERE c.`phase_result_id` IS NOT NULL AND p.`phase_result_id` IS NULL;

-- CHECK: orphan FK Evaluation_score.rubric_component_id -> Rubric_component.rubric_component_id
SELECT c.* FROM `Evaluation_score` c LEFT JOIN `Rubric_component` p ON p.`rubric_component_id` = c.`rubric_component_id` WHERE c.`rubric_component_id` IS NOT NULL AND p.`rubric_component_id` IS NULL;

-- CHECK: orphan FK FYP1_evaluation.evaluation_id -> Evaluation.evaluation_id
SELECT c.* FROM `FYP1_evaluation` c LEFT JOIN `Evaluation` p ON p.`evaluation_id` = c.`evaluation_id` WHERE c.`evaluation_id` IS NOT NULL AND p.`evaluation_id` IS NULL;

-- CHECK: orphan FK FYP_enrollment_II.evaluation_id -> Evaluation.evaluation_id
SELECT c.* FROM `FYP_enrollment_II` c LEFT JOIN `Evaluation` p ON p.`evaluation_id` = c.`evaluation_id` WHERE c.`evaluation_id` IS NOT NULL AND p.`evaluation_id` IS NULL;

-- CHECK: orphan FK FYP_enrollment_II.fyp1_eval_id -> FYP1_evaluation.fyp1_eval_id
SELECT c.* FROM `FYP_enrollment_II` c LEFT JOIN `FYP1_evaluation` p ON p.`fyp1_eval_id` = c.`fyp1_eval_id` WHERE c.`fyp1_eval_id` IS NOT NULL AND p.`fyp1_eval_id` IS NULL;

-- CHECK: orphan FK FYP_enrollment_II.group_id -> fyp_group.group_id
SELECT c.* FROM `FYP_enrollment_II` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Feedback_document.evaluation_id -> Evaluation.evaluation_id
SELECT c.* FROM `Feedback_document` c LEFT JOIN `Evaluation` p ON p.`evaluation_id` = c.`evaluation_id` WHERE c.`evaluation_id` IS NOT NULL AND p.`evaluation_id` IS NULL;

-- CHECK: orphan FK Final_result.student_id -> Student.student_id
SELECT c.* FROM `Final_result` c LEFT JOIN `Student` p ON p.`student_id` = c.`student_id` WHERE c.`student_id` IS NOT NULL AND p.`student_id` IS NULL;

-- CHECK: orphan FK Group_membership.group_id -> fyp_group.group_id
SELECT c.* FROM `Group_membership` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Group_membership.registration_id -> Registration.registration_id
SELECT c.* FROM `Group_membership` c LEFT JOIN `Registration` p ON p.`registration_id` = c.`registration_id` WHERE c.`registration_id` IS NOT NULL AND p.`registration_id` IS NULL;

-- CHECK: orphan FK Group_panel.group_id -> fyp_group.group_id
SELECT c.* FROM `Group_panel` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Group_panel.panel_id -> Panel.panel_id
SELECT c.* FROM `Group_panel` c LEFT JOIN `Panel` p ON p.`panel_id` = c.`panel_id` WHERE c.`panel_id` IS NOT NULL AND p.`panel_id` IS NULL;

-- CHECK: orphan FK Industrial_member.user_id -> User.user_id
SELECT c.* FROM `Industrial_member` c LEFT JOIN `User` p ON p.`user_id` = c.`user_id` WHERE c.`user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Industrial_project.group_id -> fyp_group.group_id
SELECT c.* FROM `Industrial_project` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Industrial_project.industrial_member_id -> Industrial_member.industrial_member_id
SELECT c.* FROM `Industrial_project` c LEFT JOIN `Industrial_member` p ON p.`industrial_member_id` = c.`industrial_member_id` WHERE c.`industrial_member_id` IS NOT NULL AND p.`industrial_member_id` IS NULL;

-- CHECK: orphan FK Marksheet_record.final_result_id -> Final_result.final_result_id
SELECT c.* FROM `Marksheet_record` c LEFT JOIN `Final_result` p ON p.`final_result_id` = c.`final_result_id` WHERE c.`final_result_id` IS NOT NULL AND p.`final_result_id` IS NULL;

-- CHECK: orphan FK Marksheet_record.student_id -> Student.student_id
SELECT c.* FROM `Marksheet_record` c LEFT JOIN `Student` p ON p.`student_id` = c.`student_id` WHERE c.`student_id` IS NOT NULL AND p.`student_id` IS NULL;

-- CHECK: orphan FK Milestone.batch_id -> Batch.batch_id
SELECT c.* FROM `Milestone` c LEFT JOIN `Batch` p ON p.`batch_id` = c.`batch_id` WHERE c.`batch_id` IS NOT NULL AND p.`batch_id` IS NULL;

-- CHECK: orphan FK Milestone.coordinator_id -> Coordinator.coordinator_id
SELECT c.* FROM `Milestone` c LEFT JOIN `Coordinator` p ON p.`coordinator_id` = c.`coordinator_id` WHERE c.`coordinator_id` IS NOT NULL AND p.`coordinator_id` IS NULL;

-- CHECK: orphan FK Milestone_submission.group_id -> fyp_group.group_id
SELECT c.* FROM `Milestone_submission` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Milestone_submission.milestone_id -> Milestone.milestone_id
SELECT c.* FROM `Milestone_submission` c LEFT JOIN `Milestone` p ON p.`milestone_id` = c.`milestone_id` WHERE c.`milestone_id` IS NOT NULL AND p.`milestone_id` IS NULL;

-- CHECK: orphan FK Panel_assignment.panel_id -> Panel.panel_id
SELECT c.* FROM `Panel_assignment` c LEFT JOIN `Panel` p ON p.`panel_id` = c.`panel_id` WHERE c.`panel_id` IS NOT NULL AND p.`panel_id` IS NULL;

-- CHECK: orphan FK Panel_assignment.panel_member_id -> Panel_member.panel_member_id
SELECT c.* FROM `Panel_assignment` c LEFT JOIN `Panel_member` p ON p.`panel_member_id` = c.`panel_member_id` WHERE c.`panel_member_id` IS NOT NULL AND p.`panel_member_id` IS NULL;

-- CHECK: orphan FK Panel_member.supervisor_id -> Supervisor.supervisor_id
SELECT c.* FROM `Panel_member` c LEFT JOIN `Supervisor` p ON p.`supervisor_id` = c.`supervisor_id` WHERE c.`supervisor_id` IS NOT NULL AND p.`supervisor_id` IS NULL;

-- CHECK: orphan FK Panel_member.user_id -> User.user_id
SELECT c.* FROM `Panel_member` c LEFT JOIN `User` p ON p.`user_id` = c.`user_id` WHERE c.`user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Phase_result.final_result_id -> Final_result.final_result_id
SELECT c.* FROM `Phase_result` c LEFT JOIN `Final_result` p ON p.`final_result_id` = c.`final_result_id` WHERE c.`final_result_id` IS NOT NULL AND p.`final_result_id` IS NULL;

-- CHECK: orphan FK Progress_report.group_id -> fyp_group.group_id
SELECT c.* FROM `Progress_report` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Progress_report.supervisor_id -> Supervisor.supervisor_id
SELECT c.* FROM `Progress_report` c LEFT JOIN `Supervisor` p ON p.`supervisor_id` = c.`supervisor_id` WHERE c.`supervisor_id` IS NOT NULL AND p.`supervisor_id` IS NULL;

-- CHECK: orphan FK Proposal.group_id -> fyp_group.group_id
SELECT c.* FROM `Proposal` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Registration.deferral_id -> Deferral_record.deferral_id
SELECT c.* FROM `Registration` c LEFT JOIN `Deferral_record` p ON p.`deferral_id` = c.`deferral_id` WHERE c.`deferral_id` IS NOT NULL AND p.`deferral_id` IS NULL;

-- CHECK: orphan FK Registration.result_id -> Result_record.result_id
SELECT c.* FROM `Registration` c LEFT JOIN `Result_record` p ON p.`result_id` = c.`result_id` WHERE c.`result_id` IS NOT NULL AND p.`result_id` IS NULL;

-- CHECK: orphan FK Result_record.student_id -> Student.student_id
SELECT c.* FROM `Result_record` c LEFT JOIN `Student` p ON p.`student_id` = c.`student_id` WHERE c.`student_id` IS NOT NULL AND p.`student_id` IS NULL;

-- CHECK: orphan FK Rubric.component_id -> Scheme_component.component_id
SELECT c.* FROM `Rubric` c LEFT JOIN `Scheme_component` p ON p.`component_id` = c.`component_id` WHERE c.`component_id` IS NOT NULL AND p.`component_id` IS NULL;

-- CHECK: orphan FK Rubric_component.rubric_id -> Rubric.rubric_id
SELECT c.* FROM `Rubric_component` c LEFT JOIN `Rubric` p ON p.`rubric_id` = c.`rubric_id` WHERE c.`rubric_id` IS NOT NULL AND p.`rubric_id` IS NULL;

-- CHECK: orphan FK Scheme.coordinator_id -> Coordinator.coordinator_id
SELECT c.* FROM `Scheme` c LEFT JOIN `Coordinator` p ON p.`coordinator_id` = c.`coordinator_id` WHERE c.`coordinator_id` IS NOT NULL AND p.`coordinator_id` IS NULL;

-- CHECK: orphan FK Scheme_component.scheme_id -> Scheme.scheme_id
SELECT c.* FROM `Scheme_component` c LEFT JOIN `Scheme` p ON p.`scheme_id` = c.`scheme_id` WHERE c.`scheme_id` IS NOT NULL AND p.`scheme_id` IS NULL;

-- CHECK: orphan FK Similarity_check.archive_id -> Archive_proposal.archive_id
SELECT c.* FROM `Similarity_check` c LEFT JOIN `Archive_proposal` p ON p.`archive_id` = c.`archive_id` WHERE c.`archive_id` IS NOT NULL AND p.`archive_id` IS NULL;

-- CHECK: orphan FK Similarity_check.proposal_id -> Proposal.proposal_id
SELECT c.* FROM `Similarity_check` c LEFT JOIN `Proposal` p ON p.`proposal_id` = c.`proposal_id` WHERE c.`proposal_id` IS NOT NULL AND p.`proposal_id` IS NULL;

-- CHECK: orphan FK Student.batch_id -> Batch.batch_id
SELECT c.* FROM `Student` c LEFT JOIN `Batch` p ON p.`batch_id` = c.`batch_id` WHERE c.`batch_id` IS NOT NULL AND p.`batch_id` IS NULL;

-- CHECK: orphan FK Student.user_id -> User.user_id
SELECT c.* FROM `Student` c LEFT JOIN `User` p ON p.`user_id` = c.`user_id` WHERE c.`user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Submission.coordinator_id -> Coordinator.coordinator_id
SELECT c.* FROM `Submission` c LEFT JOIN `Coordinator` p ON p.`coordinator_id` = c.`coordinator_id` WHERE c.`coordinator_id` IS NOT NULL AND p.`coordinator_id` IS NULL;

-- CHECK: orphan FK Submission.proposal_id -> Proposal.proposal_id
SELECT c.* FROM `Submission` c LEFT JOIN `Proposal` p ON p.`proposal_id` = c.`proposal_id` WHERE c.`proposal_id` IS NOT NULL AND p.`proposal_id` IS NULL;

-- CHECK: orphan FK Supervisor.user_id -> User.user_id
SELECT c.* FROM `Supervisor` c LEFT JOIN `User` p ON p.`user_id` = c.`user_id` WHERE c.`user_id` IS NOT NULL AND p.`user_id` IS NULL;

-- CHECK: orphan FK Supervisor_mark.student_id -> Student.student_id
SELECT c.* FROM `Supervisor_mark` c LEFT JOIN `Student` p ON p.`student_id` = c.`student_id` WHERE c.`student_id` IS NOT NULL AND p.`student_id` IS NULL;

-- CHECK: orphan FK Supervisor_mark.supervisor_id -> Supervisor.supervisor_id
SELECT c.* FROM `Supervisor_mark` c LEFT JOIN `Supervisor` p ON p.`supervisor_id` = c.`supervisor_id` WHERE c.`supervisor_id` IS NOT NULL AND p.`supervisor_id` IS NULL;

-- CHECK: orphan FK Supervisor_request.group_id -> fyp_group.group_id
SELECT c.* FROM `Supervisor_request` c LEFT JOIN `fyp_group` p ON p.`group_id` = c.`group_id` WHERE c.`group_id` IS NOT NULL AND p.`group_id` IS NULL;

-- CHECK: orphan FK Supervisor_request.supervisor_id -> Supervisor.supervisor_id
SELECT c.* FROM `Supervisor_request` c LEFT JOIN `Supervisor` p ON p.`supervisor_id` = c.`supervisor_id` WHERE c.`supervisor_id` IS NOT NULL AND p.`supervisor_id` IS NULL;

-- CHECK: orphan FK fyp_group.batch_id -> Batch.batch_id
SELECT c.* FROM `fyp_group` c LEFT JOIN `Batch` p ON p.`batch_id` = c.`batch_id` WHERE c.`batch_id` IS NOT NULL AND p.`batch_id` IS NULL;

-- CHECK: orphan FK fyp_group.supervisor_id -> Supervisor.supervisor_id
SELECT c.* FROM `fyp_group` c LEFT JOIN `Supervisor` p ON p.`supervisor_id` = c.`supervisor_id` WHERE c.`supervisor_id` IS NOT NULL AND p.`supervisor_id` IS NULL;


-- ---------------------------------------------------------------------
-- E. Scenario coverage: each INFO query should return at least one row
-- ---------------------------------------------------------------------
-- INFO: proposal rejected once, then accepted
SELECT group_id FROM Proposal GROUP BY group_id
HAVING SUM(outcome <> 'Accepted') = 1 AND SUM(outcome = 'Accepted') = 1;

-- INFO: proposal rejected twice -> deferral -> re-registration
SELECT d.deferral_id, r.registration_id FROM Deferral_record d JOIN Registration r ON r.deferral_id = d.deferral_id;

-- INFO: supervisor request rejected then accepted for the same group
SELECT group_id FROM Supervisor_request GROUP BY group_id
HAVING SUM(status='Rejected') >= 1 AND SUM(status='Accepted') >= 1;

-- INFO: student who switched groups
SELECT registration_id FROM Group_membership GROUP BY registration_id HAVING COUNT(DISTINCT group_id) > 1 AND SUM(status='Active') = 1 AND SUM(status='Left') >= 1;

-- INFO: proposal flagged at 75% or more similarity, and one just below the flag
SELECT proposal_id, title, similarity_pct, outcome FROM Proposal WHERE similarity_pct >= 74 ORDER BY similarity_pct DESC;

-- INFO: Turnitin fail followed by pass
SELECT COALESCE(submission_id, CONCAT('P', project_id)) AS target, document_type, GROUP_CONCAT(CONCAT(turnitin_pct, ' ', status) ORDER BY doc_check_id) AS history
FROM Document_check GROUP BY COALESCE(submission_id, CONCAT('P', project_id)), document_type HAVING SUM(status='Fail') >= 1 AND SUM(status='Pass') >= 1;

-- INFO: late and missing milestones
SELECT status, COUNT(*) AS n FROM Milestone_submission WHERE status IN ('Late','Missing') GROUP BY status;

-- INFO: group that failed FYP-I
SELECT f.fyp1_eval_id, f.progress_decision FROM FYP1_evaluation f WHERE f.progress_decision = 'Does not progress';

-- INFO: groups that completed both phases and have marksheets
SELECT g.group_code, COUNT(DISTINCT ms.marksheet_id) AS marksheets
FROM Marksheet_record ms JOIN Student s ON s.student_id = ms.student_id
JOIN Registration r ON r.result_id IN (SELECT result_id FROM Result_record WHERE student_id = s.student_id)
JOIN Group_membership m ON m.registration_id = r.registration_id
JOIN fyp_group g ON g.group_id = m.group_id GROUP BY g.group_code;

-- INFO: panel members who are also supervisors, and a group they supervise
SELECT pm.panel_member_id, pm.supervisor_id, (SELECT GROUP_CONCAT(g.group_code) FROM fyp_group g WHERE g.supervisor_id = pm.supervisor_id) AS supervises
FROM Panel_member pm WHERE pm.supervisor_id IS NOT NULL;

-- INFO: students short of credit hours
SELECT s.reg_no, rr.credit_hours_earned, r.eligibility_status FROM Result_record rr
JOIN Student s ON s.student_id = rr.student_id JOIN Registration r ON r.result_id = rr.result_id WHERE rr.credit_check_status = 'Fail';

-- INFO: email delivery states
SELECT delivery_status, COUNT(*) AS n FROM Email_log GROUP BY delivery_status;
