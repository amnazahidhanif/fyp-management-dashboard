-- =====================================================================
-- FYP Management System - full MySQL schema (v2.3)
-- v2.1: `Group` renamed to `fyp_group` (GROUP is a reserved word);
--       added XOR CHECKs on Evaluation_score and Document_check;
--       script now creates and selects the fyp_db database.
-- v2.3: Industrial_project gets status Rejected + rejection_reason, and CHECKs tying Taken to group_id.
-- v2.2: User gets role, account_status and invite columns (sign-up approval and staff invites).
-- Revised 2026-12-18. Table creation order respects FK dependencies.
-- All FK columns are BIGINT UNSIGNED to match the PK type.
-- Requires MySQL 8.0.16+ (CHECK constraints are enforced).
--
-- v2 changes:
--   A. Batch table added; Student, Group, Archive_proposal use batch_id.
--      Scheme no longer stores a batch (Batch.scheme_id points to Scheme).
--   B. Group.supervisor_id = the approved supervisor assignment.
--   C. Group_panel added (groups allocated to panels); Evaluation now
--      references group_panel_id instead of panel_id.
--   D. Final_result.student_id added (one final result per student).
--   E. Supervisor_mark and Progress_report added.
--   F. Milestone, Milestone_submission, Feedback_document, Email_log added.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS fyp_db CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE fyp_db;

SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------
-- 1. Users and roles
-- ---------------------------------------------------------------------
CREATE TABLE `User` (
    `user_id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `full_name`         VARCHAR(255) NOT NULL,
    `email`             VARCHAR(255) NOT NULL,
    `password_hash`     VARCHAR(255) NULL COMMENT 'Empty only while a staff invite has not been accepted',
    `role`              VARCHAR(20)  NOT NULL COMMENT 'student, coordinator, supervisor, panel_member or industry',
    `account_status`    VARCHAR(20)  NOT NULL DEFAULT 'pending' COMMENT 'pending (awaiting coordinator approval), active, rejected or invited (staff, invite not yet accepted)',
    `invite_token_hash` CHAR(64) NULL COMMENT 'SHA-256 of the invite token; the token itself is never stored',
    `invite_expires_on` DATETIME NULL,
    `invite_status`     VARCHAR(10) NULL COMMENT 'pending, accepted or expired (staff only)',
    UNIQUE KEY `user_email_unique` (`email`),
    UNIQUE KEY `user_invite_token_unique` (`invite_token_hash`),
    CONSTRAINT `user_role_check` CHECK (`role` IN ('student','coordinator','supervisor','panel_member','industry')),
    CONSTRAINT `user_status_check` CHECK (`account_status` IN ('pending','active','rejected','invited')),
    CONSTRAINT `user_invite_status_check` CHECK (`invite_status` IS NULL OR `invite_status` IN ('pending','accepted','expired')),
    CONSTRAINT `user_password_invite_check` CHECK ((`account_status` = 'invited') = (`password_hash` IS NULL))
) ENGINE=InnoDB;

CREATE TABLE `Industrial_member` (
    `industrial_member_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `user_id`       BIGINT UNSIGNED NOT NULL,
    `company_name`  VARCHAR(255) NOT NULL,
    `designation`   VARCHAR(255) NOT NULL,
    `sector`        VARCHAR(255) NOT NULL,
    `contact_phone` VARCHAR(20)  NOT NULL,
    UNIQUE KEY `industrial_member_user_id_unique` (`user_id`),
    CONSTRAINT `industrial_member_user_id_foreign` FOREIGN KEY (`user_id`) REFERENCES `User`(`user_id`)
) ENGINE=InnoDB;

CREATE TABLE `Supervisor` (
    `supervisor_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `user_id`       BIGINT UNSIGNED NOT NULL,
    `designation`   VARCHAR(255) NOT NULL,
    `department`    VARCHAR(255) NOT NULL,
    UNIQUE KEY `supervisor_user_id_unique` (`user_id`),
    CONSTRAINT `supervisor_user_id_foreign` FOREIGN KEY (`user_id`) REFERENCES `User`(`user_id`)
) ENGINE=InnoDB;

CREATE TABLE `Panel_member` (
    `panel_member_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `user_id`         BIGINT UNSIGNED NOT NULL,
    `supervisor_id`   BIGINT UNSIGNED NULL COMMENT 'Only when this panel member is also a Supervisor',
    `designation`     VARCHAR(255) NOT NULL,
    `department`      VARCHAR(255) NOT NULL,
    UNIQUE KEY `panel_member_user_id_unique` (`user_id`),
    CONSTRAINT `panel_member_user_id_foreign` FOREIGN KEY (`user_id`) REFERENCES `User`(`user_id`),
    CONSTRAINT `panel_member_supervisor_id_foreign` FOREIGN KEY (`supervisor_id`) REFERENCES `Supervisor`(`supervisor_id`)
) ENGINE=InnoDB;

CREATE TABLE `Coordinator` (
    `coordinator_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `user_id`        BIGINT UNSIGNED NOT NULL,
    `designation`    VARCHAR(255) NOT NULL,
    UNIQUE KEY `coordinator_user_id_unique` (`user_id`),
    CONSTRAINT `coordinator_user_id_foreign` FOREIGN KEY (`user_id`) REFERENCES `User`(`user_id`)
) ENGINE=InnoDB;

CREATE TABLE `Audit_log` (
    `log_id`    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `user_id`   BIGINT UNSIGNED NOT NULL,
    `action`    VARCHAR(255) NOT NULL COMMENT 'login or logout',
    `logged_at` DATETIME NOT NULL,
    CONSTRAINT `audit_log_user_id_foreign` FOREIGN KEY (`user_id`) REFERENCES `User`(`user_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 2. Marking scheme and Batch (Scheme first: Batch points to it)
-- ---------------------------------------------------------------------
CREATE TABLE `Scheme` (
    `scheme_id`      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `coordinator_id` BIGINT UNSIGNED NOT NULL,
    `scheme_name`    VARCHAR(255) NOT NULL,
    `version_no`     INT NOT NULL,
    `created_on`     DATE NOT NULL,
    UNIQUE KEY `scheme_name_version_unique` (`scheme_name`, `version_no`),
    CONSTRAINT `scheme_coordinator_id_foreign` FOREIGN KEY (`coordinator_id`) REFERENCES `Coordinator`(`coordinator_id`)
) ENGINE=InnoDB;

CREATE TABLE `Batch` (
    `batch_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `batch_name` VARCHAR(255) NOT NULL COMMENT 'For example Fall 23',
    `scheme_id`  BIGINT UNSIGNED NULL COMMENT 'Grading scheme version used by this batch',
    `status`     VARCHAR(255) NOT NULL DEFAULT 'Active' COMMENT 'Upcoming, Active or Completed',
    UNIQUE KEY `batch_batch_name_unique` (`batch_name`),
    CONSTRAINT `batch_scheme_id_foreign` FOREIGN KEY (`scheme_id`) REFERENCES `Scheme`(`scheme_id`)
) ENGINE=InnoDB;

CREATE TABLE `Scheme_component` (
    `component_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `scheme_id`      BIGINT UNSIGNED NOT NULL,
    `component_name` VARCHAR(255) NOT NULL,
    `phase`          VARCHAR(10) NOT NULL COMMENT 'FYP-I or FYP-II',
    `raw_max`        DECIMAL(6,2) NOT NULL,
    `weight`         DECIMAL(6,2) NOT NULL,
    CONSTRAINT `scheme_component_scheme_id_foreign` FOREIGN KEY (`scheme_id`) REFERENCES `Scheme`(`scheme_id`)
) ENGINE=InnoDB;

CREATE TABLE `Rubric` (
    `rubric_id`    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `component_id` BIGINT UNSIGNED NOT NULL,
    `rubric_name`  VARCHAR(255) NOT NULL,
    `version_no`   INT NOT NULL,
    `total_marks`  DECIMAL(6,2) NOT NULL,
    CONSTRAINT `rubric_component_id_foreign` FOREIGN KEY (`component_id`) REFERENCES `Scheme_component`(`component_id`)
) ENGINE=InnoDB;

CREATE TABLE `Rubric_component` (
    `rubric_component_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `rubric_id`           BIGINT UNSIGNED NOT NULL,
    `criterion_name`      VARCHAR(255) NOT NULL,
    `max_marks`           DECIMAL(6,2) NOT NULL,
    `band_descriptors`    TEXT NULL COMMENT 'Excellent, Good, Average, Poor',
    CONSTRAINT `rubric_component_rubric_id_foreign` FOREIGN KEY (`rubric_id`) REFERENCES `Rubric`(`rubric_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 3. Students, eligibility, groups
-- ---------------------------------------------------------------------
CREATE TABLE `Student` (
    `student_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `user_id`    BIGINT UNSIGNED NOT NULL,
    `batch_id`   BIGINT UNSIGNED NOT NULL,
    `reg_no`     VARCHAR(255) NOT NULL,
    `mobile`     VARCHAR(20)  NOT NULL,
    UNIQUE KEY `student_reg_no_unique` (`reg_no`),
    UNIQUE KEY `student_user_id_unique` (`user_id`),
    CONSTRAINT `student_user_id_foreign` FOREIGN KEY (`user_id`) REFERENCES `User`(`user_id`),
    CONSTRAINT `student_batch_id_foreign` FOREIGN KEY (`batch_id`) REFERENCES `Batch`(`batch_id`)
) ENGINE=InnoDB;

CREATE TABLE `Result_record` (
    `result_id`           BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `student_id`          BIGINT UNSIGNED NOT NULL,
    `transcript_file`     VARCHAR(255) NOT NULL,
    `total_credit_hours`  INT NOT NULL,
    `credit_hours_earned` INT NOT NULL,
    `credit_check_status` VARCHAR(255) NOT NULL COMMENT 'Pass or Fail',
    `verified`            VARCHAR(3)   NOT NULL DEFAULT 'No' COMMENT 'Yes or No',
    CONSTRAINT `result_record_student_id_foreign` FOREIGN KEY (`student_id`) REFERENCES `Student`(`student_id`)
) ENGINE=InnoDB;

CREATE TABLE `fyp_group` (
    `group_id`               BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `batch_id`               BIGINT UNSIGNED NOT NULL,
    `supervisor_id`          BIGINT UNSIGNED NULL COMMENT 'Approved supervisor; empty until a request is accepted',
    `supervisor_assigned_on` DATETIME NULL,
    `group_code`             VARCHAR(255) NOT NULL,
    `title`                  VARCHAR(255) NULL,
    `status`                 VARCHAR(255) NOT NULL COMMENT 'Forming, Formed, Active or Completed',
    `formed_on`              DATETIME NULL,
    UNIQUE KEY `group_group_code_unique` (`group_code`),
    CONSTRAINT `group_batch_id_foreign` FOREIGN KEY (`batch_id`) REFERENCES `Batch`(`batch_id`),
    CONSTRAINT `group_supervisor_id_foreign` FOREIGN KEY (`supervisor_id`) REFERENCES `Supervisor`(`supervisor_id`)
) ENGINE=InnoDB;

CREATE TABLE `Archive_proposal` (
    `archive_id`    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `batch_id`      BIGINT UNSIGNED NOT NULL,
    `title`         VARCHAR(255) NOT NULL,
    `summary`       TEXT NOT NULL,
    `proposal_date` DATE NOT NULL,
    CONSTRAINT `archive_proposal_batch_id_foreign` FOREIGN KEY (`batch_id`) REFERENCES `Batch`(`batch_id`)
) ENGINE=InnoDB;

CREATE TABLE `Proposal` (
    `proposal_id`       BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `group_id`          BIGINT UNSIGNED NOT NULL,
    `title`             VARCHAR(255) NOT NULL,
    `problem_statement` TEXT NOT NULL,
    `objectives`        TEXT NOT NULL,
    `scope_description` TEXT NOT NULL,
    `version_no`        INT NOT NULL DEFAULT 1,
    `similarity_pct`    DECIMAL(5,2) NULL COMMENT 'Flag at 75 or more',
    `lock_until`        DATE NULL COMMENT '3-year reuse lock',
    `outcome`           VARCHAR(255) NULL COMMENT 'Accepted, Revise or Rejected',
    `submitted_on`      DATETIME NOT NULL,
    CONSTRAINT `proposal_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`)
) ENGINE=InnoDB;

CREATE TABLE `Similarity_check` (
    `proposal_id`    BIGINT UNSIGNED NOT NULL,
    `archive_id`     BIGINT UNSIGNED NOT NULL,
    `similarity_pct` DECIMAL(5,2) NOT NULL COMMENT 'Flag at 75 or more',
    `checked_on`     DATE NOT NULL,
    PRIMARY KEY (`proposal_id`, `archive_id`),
    CONSTRAINT `similarity_check_proposal_id_foreign` FOREIGN KEY (`proposal_id`) REFERENCES `Proposal`(`proposal_id`),
    CONSTRAINT `similarity_check_archive_id_foreign`  FOREIGN KEY (`archive_id`)  REFERENCES `Archive_proposal`(`archive_id`)
) ENGINE=InnoDB;

CREATE TABLE `Industrial_project` (
    `project_id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `industrial_member_id`  BIGINT UNSIGNED NOT NULL,
    `group_id`              BIGINT UNSIGNED NULL COMMENT 'Empty until a group picks it',
    `title`                 VARCHAR(255) NOT NULL,
    `description`           TEXT NOT NULL,
    `difficulty_level`      VARCHAR(255) NOT NULL COMMENT 'Beginner, Intermediate or Advanced',
    `reference_resources`   TEXT NULL,
    `expected_deliverables` TEXT NOT NULL,
    `skills_needed`         TEXT NULL,
    `duration`              VARCHAR(255) NOT NULL,
    `confidentiality_notes` TEXT NULL,
    `status`                VARCHAR(255) NOT NULL COMMENT 'Submitted, Approved, Rejected or Taken',
    `rejection_reason`      VARCHAR(500) NULL COMMENT 'Filled only while status is Rejected',
    CONSTRAINT `industrial_project_status_check` CHECK (`status` IN ('Submitted','Approved','Rejected','Taken')),
    CONSTRAINT `industrial_project_taken_check` CHECK ((`status` = 'Taken') = (`group_id` IS NOT NULL)),
    CONSTRAINT `industrial_project_reason_check` CHECK ((`status` = 'Rejected') = (`rejection_reason` IS NOT NULL)),
    CONSTRAINT `industrial_project_industrial_member_id_foreign` FOREIGN KEY (`industrial_member_id`) REFERENCES `Industrial_member`(`industrial_member_id`),
    CONSTRAINT `industrial_project_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`)
) ENGINE=InnoDB;

-- Requests sent by groups. The approved result is copied to Group.supervisor_id.
CREATE TABLE `Supervisor_request` (
    `request_id`    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `group_id`      BIGINT UNSIGNED NOT NULL,
    `supervisor_id` BIGINT UNSIGNED NOT NULL,
    `status`        VARCHAR(255) NOT NULL COMMENT 'Pending, Accepted or Rejected',
    `requested_on`  DATETIME NOT NULL,
    `responded_on`  DATETIME NULL,
    CONSTRAINT `supervisor_request_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`),
    CONSTRAINT `supervisor_request_supervisor_id_foreign` FOREIGN KEY (`supervisor_id`) REFERENCES `Supervisor`(`supervisor_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 4. Submission, deferral, registration, membership, document check
-- ---------------------------------------------------------------------
CREATE TABLE `Submission` (
    `submission_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `proposal_id`     BIGINT UNSIGNED NOT NULL,
    `coordinator_id`  BIGINT UNSIGNED NOT NULL,
    `file_path`       VARCHAR(255) NOT NULL,
    `attempt_no`      INT NOT NULL DEFAULT 1,
    `submitted_at`    DATETIME NOT NULL,
    `decision`        VARCHAR(255) NULL COMMENT 'Accepted or Rejected',
    `decision_reason` VARCHAR(255) NULL,
    `decided_on`      DATETIME NULL,
    CONSTRAINT `submission_proposal_id_foreign` FOREIGN KEY (`proposal_id`) REFERENCES `Proposal`(`proposal_id`),
    CONSTRAINT `submission_coordinator_id_foreign` FOREIGN KEY (`coordinator_id`) REFERENCES `Coordinator`(`coordinator_id`)
) ENGINE=InnoDB;

CREATE TABLE `Deferral_record` (
    `deferral_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `submission_id` BIGINT UNSIGNED NOT NULL,
    `reason`        VARCHAR(255) NOT NULL,
    `deferred_on`   DATE NOT NULL,
    CONSTRAINT `deferral_record_submission_id_foreign` FOREIGN KEY (`submission_id`) REFERENCES `Submission`(`submission_id`)
) ENGINE=InnoDB;

CREATE TABLE `Registration` (
    `registration_id`    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `result_id`          BIGINT UNSIGNED NOT NULL,
    `deferral_id`        BIGINT UNSIGNED NULL COMMENT 'Empty for a first registration',
    `semester`           INT NOT NULL,
    `eligibility_status` VARCHAR(255) NOT NULL COMMENT 'Eligible or Not eligible',
    `status`             VARCHAR(255) NOT NULL COMMENT 'Draft, Approved or Deferred',
    `registered_on`      DATETIME NOT NULL,
    CONSTRAINT `registration_result_id_foreign` FOREIGN KEY (`result_id`) REFERENCES `Result_record`(`result_id`),
    CONSTRAINT `registration_deferral_id_foreign` FOREIGN KEY (`deferral_id`) REFERENCES `Deferral_record`(`deferral_id`)
) ENGINE=InnoDB;

CREATE TABLE `Group_membership` (
    `membership_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `registration_id` BIGINT UNSIGNED NOT NULL,
    `group_id`        BIGINT UNSIGNED NOT NULL,
    `joined_on`       DATETIME NOT NULL,
    `left_on`         DATETIME NULL COMMENT 'Empty if still in the group',
    `status`          VARCHAR(255) NOT NULL COMMENT 'Active or Left',
    CONSTRAINT `group_membership_registration_id_foreign` FOREIGN KEY (`registration_id`) REFERENCES `Registration`(`registration_id`),
    CONSTRAINT `group_membership_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`)
) ENGINE=InnoDB;

CREATE TABLE `Document_check` (
    `doc_check_id`  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `submission_id` BIGINT UNSIGNED NULL COMMENT 'Empty for industrial projects',
    `project_id`    BIGINT UNSIGNED NULL COMMENT 'Empty for own proposals',
    `document_type` VARCHAR(255) NOT NULL,
    `received_on`   DATE NOT NULL,
    `file_path`     VARCHAR(255) NOT NULL,
    `turnitin_pct`  DECIMAL(5,2) NOT NULL COMMENT 'Limit is 17',
    `status`        VARCHAR(255) NOT NULL COMMENT 'Pass or Fail',
    CONSTRAINT `document_check_one_target_check` CHECK ((`submission_id` IS NULL) <> (`project_id` IS NULL)),
    CONSTRAINT `document_check_submission_id_foreign` FOREIGN KEY (`submission_id`) REFERENCES `Submission`(`submission_id`),
    CONSTRAINT `document_check_project_id_foreign` FOREIGN KEY (`project_id`) REFERENCES `Industrial_project`(`project_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 5. Panels, group allocation, permissions
-- ---------------------------------------------------------------------
CREATE TABLE `Panel` (
    `panel_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `panel_name` VARCHAR(255) NOT NULL,
    `panel_type` VARCHAR(255) NOT NULL COMMENT 'defense, technical, poster or industrial',
    `eval_date`  DATE NULL
) ENGINE=InnoDB;

CREATE TABLE `Panel_assignment` (
    `assignment_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `panel_id`        BIGINT UNSIGNED NOT NULL,
    `panel_member_id` BIGINT UNSIGNED NOT NULL,
    `assigned_on`     DATETIME NOT NULL,
    UNIQUE KEY `panel_assignment_unique` (`panel_id`, `panel_member_id`),
    CONSTRAINT `panel_assignment_panel_id_foreign` FOREIGN KEY (`panel_id`) REFERENCES `Panel`(`panel_id`),
    CONSTRAINT `panel_assignment_panel_member_id_foreign` FOREIGN KEY (`panel_member_id`) REFERENCES `Panel_member`(`panel_member_id`)
) ENGINE=InnoDB;

-- Which groups a panel evaluates (a panel can have many groups)
CREATE TABLE `Group_panel` (
    `group_panel_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `group_id`       BIGINT UNSIGNED NOT NULL,
    `panel_id`       BIGINT UNSIGNED NOT NULL,
    `assigned_on`    DATETIME NOT NULL,
    UNIQUE KEY `group_panel_unique` (`group_id`, `panel_id`),
    CONSTRAINT `group_panel_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`),
    CONSTRAINT `group_panel_panel_id_foreign` FOREIGN KEY (`panel_id`) REFERENCES `Panel`(`panel_id`)
) ENGINE=InnoDB;

CREATE TABLE `Evaluation_permission` (
    `permission_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `panel_member_id` BIGINT UNSIGNED NOT NULL,
    `supervisor_id`   BIGINT UNSIGNED NULL COMMENT 'Filled only when a supervisor is given permission',
    `coordinator_id`  BIGINT UNSIGNED NOT NULL,
    `granted_on`      DATETIME NOT NULL,
    `status`          VARCHAR(255) NOT NULL COMMENT 'Active or Revoked',
    CONSTRAINT `evaluation_permission_panel_member_id_foreign` FOREIGN KEY (`panel_member_id`) REFERENCES `Panel_member`(`panel_member_id`),
    CONSTRAINT `evaluation_permission_supervisor_id_foreign` FOREIGN KEY (`supervisor_id`) REFERENCES `Supervisor`(`supervisor_id`),
    CONSTRAINT `evaluation_permission_coordinator_id_foreign` FOREIGN KEY (`coordinator_id`) REFERENCES `Coordinator`(`coordinator_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 6. Evaluation, enrollment, scores, results
-- ---------------------------------------------------------------------
CREATE TABLE `Evaluation` (
    `evaluation_id`  BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `group_panel_id` BIGINT UNSIGNED NOT NULL COMMENT 'Gives both the group and the panel',
    `permission_id`  BIGINT UNSIGNED NOT NULL,
    `doc_check_id`   BIGINT UNSIGNED NULL COMMENT 'Empty for phase 2',
    `phase`          TINYINT NOT NULL COMMENT '1 for FYP-I, 2 for FYP-II',
    `eval_date`      DATE NOT NULL,
    `state`          VARCHAR(255) NOT NULL COMMENT 'Draft, Submitted or Locked',
    `total_marks`    DECIMAL(6,2) NULL,
    `comments`       TEXT NULL,
    CONSTRAINT `evaluation_group_panel_id_foreign` FOREIGN KEY (`group_panel_id`) REFERENCES `Group_panel`(`group_panel_id`),
    CONSTRAINT `evaluation_permission_id_foreign` FOREIGN KEY (`permission_id`) REFERENCES `Evaluation_permission`(`permission_id`),
    CONSTRAINT `evaluation_doc_check_id_foreign` FOREIGN KEY (`doc_check_id`) REFERENCES `Document_check`(`doc_check_id`)
) ENGINE=InnoDB;

CREATE TABLE `FYP1_evaluation` (
    `fyp1_eval_id`         BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `evaluation_id`        BIGINT UNSIGNED NOT NULL,
    `evaluation_score_100` DECIMAL(5,2) NULL,
    `progress_decision`    VARCHAR(255) NULL COMMENT 'Progresses to FYP-II or not',
    `remarks`              TEXT NULL,
    CONSTRAINT `fyp1_evaluation_evaluation_id_foreign` FOREIGN KEY (`evaluation_id`) REFERENCES `Evaluation`(`evaluation_id`)
) ENGINE=InnoDB;

CREATE TABLE `FYP_enrollment_II` (
    `enrollment_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `group_id`      BIGINT UNSIGNED NOT NULL,
    `evaluation_id` BIGINT UNSIGNED NULL COMMENT 'Phase 2 evaluation',
    `fyp1_eval_id`  BIGINT UNSIGNED NOT NULL,
    `enrolled_on`   DATE NOT NULL,
    `status`        VARCHAR(255) NOT NULL COMMENT 'Ongoing or Completed',
    CONSTRAINT `fyp_enrollment_ii_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`),
    CONSTRAINT `fyp_enrollment_ii_evaluation_id_foreign` FOREIGN KEY (`evaluation_id`) REFERENCES `Evaluation`(`evaluation_id`),
    CONSTRAINT `fyp_enrollment_ii_fyp1_eval_id_foreign` FOREIGN KEY (`fyp1_eval_id`) REFERENCES `FYP1_evaluation`(`fyp1_eval_id`)
) ENGINE=InnoDB;

-- One final result per student (individual marking)
CREATE TABLE `Final_result` (
    `final_result_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `student_id`      BIGINT UNSIGNED NOT NULL,
    `fyp1_total`      DECIMAL(6,2) NULL,
    `fyp2_total`      DECIMAL(6,2) NULL,
    `final_total`     DECIMAL(6,2) NULL,
    `grade`           VARCHAR(5) NULL,
    `result_status`   VARCHAR(255) NULL COMMENT 'Pass or Fail',
    UNIQUE KEY `final_result_student_id_unique` (`student_id`),
    CONSTRAINT `final_result_student_id_foreign` FOREIGN KEY (`student_id`) REFERENCES `Student`(`student_id`)
) ENGINE=InnoDB;

CREATE TABLE `Phase_result` (
    `phase_result_id`      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `final_result_id`      BIGINT UNSIGNED NOT NULL,
    `phase`                VARCHAR(10) NOT NULL COMMENT 'FYP-I or FYP-II',
    `evaluation_total_100` DECIMAL(6,2) NULL,
    `supervisor_mark_40`   DECIMAL(6,2) NULL COMMENT 'Copied from Supervisor_mark',
    `phase_total`          DECIMAL(6,2) NULL,
    UNIQUE KEY `phase_result_final_phase_unique` (`final_result_id`, `phase`),
    CONSTRAINT `phase_result_final_result_id_foreign` FOREIGN KEY (`final_result_id`) REFERENCES `Final_result`(`final_result_id`)
) ENGINE=InnoDB;

CREATE TABLE `Evaluation_score` (
    `score_id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `rubric_component_id` BIGINT UNSIGNED NOT NULL,
    `fyp1_eval_id`        BIGINT UNSIGNED NULL COMMENT 'Empty in phase 2',
    `enrollment_id`       BIGINT UNSIGNED NULL COMMENT 'Empty in phase 1',
    `phase_result_id`     BIGINT UNSIGNED NOT NULL COMMENT 'Identifies the student (via Final_result)',
    `marks_obtained`      DECIMAL(6,2) NOT NULL,
    `comment`             VARCHAR(255) NULL,
    CONSTRAINT `evaluation_score_one_phase_check` CHECK ((`fyp1_eval_id` IS NULL) <> (`enrollment_id` IS NULL)),
    CONSTRAINT `evaluation_score_rubric_component_id_foreign` FOREIGN KEY (`rubric_component_id`) REFERENCES `Rubric_component`(`rubric_component_id`),
    CONSTRAINT `evaluation_score_fyp1_eval_id_foreign` FOREIGN KEY (`fyp1_eval_id`) REFERENCES `FYP1_evaluation`(`fyp1_eval_id`),
    CONSTRAINT `evaluation_score_enrollment_id_foreign` FOREIGN KEY (`enrollment_id`) REFERENCES `FYP_enrollment_II`(`enrollment_id`),
    CONSTRAINT `evaluation_score_phase_result_id_foreign` FOREIGN KEY (`phase_result_id`) REFERENCES `Phase_result`(`phase_result_id`)
) ENGINE=InnoDB;

CREATE TABLE `Marksheet_record` (
    `marksheet_id`    BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `student_id`      BIGINT UNSIGNED NOT NULL,
    `final_result_id` BIGINT UNSIGNED NOT NULL,
    `issued_on`       DATE NOT NULL,
    `file_path`       VARCHAR(255) NOT NULL,
    CONSTRAINT `marksheet_record_student_id_foreign` FOREIGN KEY (`student_id`) REFERENCES `Student`(`student_id`),
    CONSTRAINT `marksheet_record_final_result_id_foreign` FOREIGN KEY (`final_result_id`) REFERENCES `Final_result`(`final_result_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 7. Supervisor marks and progress reports
-- ---------------------------------------------------------------------
-- Supervisor's individual mark out of 40, per student per phase
CREATE TABLE `Supervisor_mark` (
    `supervisor_mark_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `supervisor_id`      BIGINT UNSIGNED NOT NULL,
    `student_id`         BIGINT UNSIGNED NOT NULL,
    `phase`              VARCHAR(10) NOT NULL COMMENT 'FYP-I or FYP-II',
    `marks_obtained`     DECIMAL(5,2) NOT NULL,
    `remarks`            TEXT NULL,
    `entered_on`         DATETIME NOT NULL,
    UNIQUE KEY `supervisor_mark_student_phase_unique` (`student_id`, `phase`),
    CONSTRAINT `supervisor_mark_range_check` CHECK (`marks_obtained` >= 0 AND `marks_obtained` <= 40),
    CONSTRAINT `supervisor_mark_supervisor_id_foreign` FOREIGN KEY (`supervisor_id`) REFERENCES `Supervisor`(`supervisor_id`),
    CONSTRAINT `supervisor_mark_student_id_foreign` FOREIGN KEY (`student_id`) REFERENCES `Student`(`student_id`)
) ENGINE=InnoDB;

-- Dated progress report submitted by a supervisor for a group
CREATE TABLE `Progress_report` (
    `report_id`            BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `group_id`             BIGINT UNSIGNED NOT NULL,
    `supervisor_id`        BIGINT UNSIGNED NOT NULL,
    `report_date`          DATE NOT NULL,
    `implementation_pct`   DECIMAL(5,2) NOT NULL,
    `completed_iterations` INT NOT NULL DEFAULT 0,
    `issues`               TEXT NULL,
    `next_steps`           TEXT NULL,
    `created_at`           DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT `progress_report_pct_check` CHECK (`implementation_pct` >= 0 AND `implementation_pct` <= 100),
    CONSTRAINT `progress_report_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`),
    CONSTRAINT `progress_report_supervisor_id_foreign` FOREIGN KEY (`supervisor_id`) REFERENCES `Supervisor`(`supervisor_id`)
) ENGINE=InnoDB;

-- ---------------------------------------------------------------------
-- 8. Milestones, feedback documents, email delivery
-- ---------------------------------------------------------------------
CREATE TABLE `Milestone` (
    `milestone_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `batch_id`       BIGINT UNSIGNED NOT NULL,
    `coordinator_id` BIGINT UNSIGNED NOT NULL,
    `title`          VARCHAR(255) NOT NULL,
    `description`    TEXT NULL,
    `phase`          VARCHAR(10) NOT NULL COMMENT 'FYP-I or FYP-II',
    `due_date`       DATETIME NOT NULL,
    CONSTRAINT `milestone_batch_id_foreign` FOREIGN KEY (`batch_id`) REFERENCES `Batch`(`batch_id`),
    CONSTRAINT `milestone_coordinator_id_foreign` FOREIGN KEY (`coordinator_id`) REFERENCES `Coordinator`(`coordinator_id`)
) ENGINE=InnoDB;

-- A group's submission against a milestone (tracks on-time / late / missing)
CREATE TABLE `Milestone_submission` (
    `milestone_submission_id` BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `milestone_id`  BIGINT UNSIGNED NOT NULL,
    `group_id`      BIGINT UNSIGNED NOT NULL,
    `file_path`     VARCHAR(255) NULL,
    `submitted_at`  DATETIME NULL,
    `status`        VARCHAR(255) NOT NULL DEFAULT 'Pending' COMMENT 'Pending, On time, Late or Missing',
    UNIQUE KEY `milestone_submission_unique` (`milestone_id`, `group_id`),
    CONSTRAINT `milestone_submission_milestone_id_foreign` FOREIGN KEY (`milestone_id`) REFERENCES `Milestone`(`milestone_id`),
    CONSTRAINT `milestone_submission_group_id_foreign` FOREIGN KEY (`group_id`) REFERENCES `fyp_group`(`group_id`)
) ENGINE=InnoDB;

-- Generated feedback document for an evaluation
CREATE TABLE `Feedback_document` (
    `feedback_id`   BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `evaluation_id` BIGINT UNSIGNED NOT NULL,
    `file_path`     VARCHAR(255) NOT NULL,
    `version_no`    INT NOT NULL DEFAULT 1,
    `generated_at`  DATETIME NOT NULL,
    CONSTRAINT `feedback_document_evaluation_id_foreign` FOREIGN KEY (`evaluation_id`) REFERENCES `Evaluation`(`evaluation_id`)
) ENGINE=InnoDB;

-- Delivery log for every email the system sends
CREATE TABLE `Email_log` (
    `email_log_id`      BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
    `recipient_user_id` BIGINT UNSIGNED NOT NULL,
    `feedback_id`       BIGINT UNSIGNED NULL COMMENT 'Set when a feedback document was sent',
    `milestone_id`      BIGINT UNSIGNED NULL COMMENT 'Set for milestone reminders',
    `recipient_email`   VARCHAR(255) NOT NULL,
    `subject`           VARCHAR(255) NOT NULL,
    `sent_at`           DATETIME NULL,
    `delivery_status`   VARCHAR(255) NOT NULL DEFAULT 'Pending' COMMENT 'Pending, Sent or Failed',
    `error_message`     VARCHAR(255) NULL,
    CONSTRAINT `email_log_recipient_user_id_foreign` FOREIGN KEY (`recipient_user_id`) REFERENCES `User`(`user_id`),
    CONSTRAINT `email_log_feedback_id_foreign` FOREIGN KEY (`feedback_id`) REFERENCES `Feedback_document`(`feedback_id`),
    CONSTRAINT `email_log_milestone_id_foreign` FOREIGN KEY (`milestone_id`) REFERENCES `Milestone`(`milestone_id`)
) ENGINE=InnoDB;

SET FOREIGN_KEY_CHECKS = 1;
