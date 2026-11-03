# DriveGuard Fall 2026 project planner

Team: Lazaro Segura-Pruna, Subha Ghoshal, and Sanketh Kantumuchu

Target completion: **November 23, 2026**. Protected buffer: **November 24–December 4, 2026**.

Lazaro pioneers GitHub, pinned environment, base-package build, and CI runner setup. From team onboarding onward, all three members collaborate on every task.

Scope: semester MVP delivery and qualification. Production customer CI, canary deployment, and fleet rollout remain future work.

## Live status

Last generated: **2026-11-03** from `docs/project-tracker.md`.

- Schedule: **20 calendar days to the November 23 target**
- WBS rollup: **4 done, 0 active, 5 partial, 1 ready, 20 todo**
- `Status` is derived from the listed tracker IDs. `Schedule` is derived from today and the original dates.
- `■` is scheduled work, `◆` is the completion milestone, and the November 24–December 4 rows are protected buffer.

## Gantt and status

| WBS | Phase | Task | Primary lead | Start | Finish | Calendar days | Depends on | Status | Schedule | Tracker IDs | 10/05 | 10/12 | 10/19 | 10/26 | 11/02 | 11/09 | 11/16 | 11/23 | 11/30 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1.1 | Foundation | Create GitHub repository, Project board, branch protections, issue and PR templates, and CI skeleton | Lazaro Segura-Pruna | 2026-10-06 | 2026-10-08 | 3 | — | PARTIAL | Overdue | P0-01, P0-02, P0-03, P0-04, P0-05, P7-01 | ■ |  |  |  |  |  |  |  |  |
| 1.2 | Foundation | Document host prerequisites: NVIDIA driver, Docker, NVIDIA Container Toolkit, RAM, disk, and Ubuntu | Lazaro Segura-Pruna | 2026-10-06 | 2026-10-09 | 4 | 1.1 | DONE | Complete | P1-01 | ■ |  |  |  |  |  |  |  |  |
| 1.3 | Foundation | Pin ROS 2 Humble, Autoware, AWSIM, map, models, and base package versions | Lazaro Segura-Pruna | 2026-10-07 | 2026-10-12 | 6 | 1.1 | DONE | Complete | P1-02 | ■ | ■ |  |  |  |  |  |  |  |
| 1.4 | Foundation | Validate clean host/build.sh build plus base AWSIM and Autoware launch | Lazaro Segura-Pruna | 2026-10-10 | 2026-10-14 | 5 | 1.2, 1.3 | DONE | Complete | P1-02 | ■ | ■ |  |  |  |  |  |  |  |
| 1.5 | Foundation | Onboard Subha and Sanketh; reproduce the build and launch flow on team systems | Lazaro Segura-Pruna | 2026-10-14 | 2026-10-17 | 4 | 1.4 | TODO | Overdue | P7-05 |  | ■ |  |  |  |  |  |  |  |
| 1.6 | Foundation | Establish self-hosted GPU runner baseline for build, unit-test, and lint jobs | Lazaro Segura-Pruna | 2026-10-13 | 2026-10-19 | 7 | 1.1, 1.4 | TODO | Overdue | P7-02 |  | ■ | ■ |  |  |  |  |  |  |
| 2.1 | Plan and design | Freeze semester MVP scope, non-functional requirements, and two Autoware configurations | Subha Ghoshal | 2026-10-13 | 2026-10-17 | 5 | 1.1 | DONE | Complete | P1-03 |  | ■ |  |  |  |  |  |  |  |
| 2.2 | Plan and design | Define scenario, fault, monitoring, evaluation, and result-schema contracts | Subha Ghoshal | 2026-10-15 | 2026-10-20 | 6 | 2.1 | READY | Overdue | P2-01, P2-02 |  | ■ | ■ |  |  |  |  |  |  |
| 2.3 | Plan and design | Define layered test strategy and measurable safe-state acceptance criteria | Sanketh Kantumuchu | 2026-10-17 | 2026-10-21 | 5 | 2.1, 2.2 | TODO | Overdue | P2-03, P5-01 |  | ■ | ■ |  |  |  |  |  |  |
| 2.4 | Plan and design | Create sprint backlog and trace every requirement to GitHub Issues and milestones | Sanketh Kantumuchu | 2026-10-16 | 2026-10-21 | 6 | 1.1, 2.1 | TODO | Overdue | P7-06 |  | ■ | ■ |  |  |  |  |  |  |
| 3.1 | Build | Implement scenario manager and repeatable automated runner | Lazaro Segura-Pruna | 2026-10-18 | 2026-10-29 | 12 | 1.5, 2.2 | TODO | Overdue | P3-01, P3-02, P3-03, P3-04, P3-05 |  | ■ | ■ | ■ |  |  |  |  |  |
| 3.2 | Build | Implement fault injection for LiDAR dropout, GNSS loss, and communication delay | Subha Ghoshal | 2026-10-19 | 2026-11-02 | 15 | 2.2, 3.1 | PARTIAL | Overdue | P1-07, P4-01, P4-02, P4-03, P4-04 |  |  | ■ | ■ | ■ |  |  |  |  |
| 3.3 | Build | Implement monitoring and safety-supervisor observations for fallback and safe stop | Subha Ghoshal | 2026-10-22 | 2026-11-05 | 15 | 2.2, 3.1 | TODO | Due now | P3-03, P5-03, P5-04 |  |  | ■ | ■ | ■ |  |  |  |  |
| 3.4 | Build | Implement evaluator for detection time, fallback command, safe-state criteria, and simulator-derived metrics | Sanketh Kantumuchu | 2026-10-22 | 2026-11-04 | 14 | 2.2, 2.3 | TODO | Due now | P2-03, P5-01, P5-02 |  |  | ■ | ■ | ■ |  |  |  |  |
| 3.5 | Build | Implement scorecard, structured results storage, CLI, and report generator | Sanketh Kantumuchu | 2026-10-28 | 2026-11-08 | 12 | 3.4 | TODO | Due now | P2-02, P2-04, P2-05, P2-06, P5-05 |  |  |  | ■ | ■ |  |  |  |  |
| 3.6 | Build | Add unit and integration tests plus clang-format, clang-tidy, cppcheck, Ruff, and mypy checks | Lazaro Segura-Pruna | 2026-10-18 | 2026-11-10 | 24 | 1.6, 2.3 | PARTIAL | Due now | P0-04, P7-01 |  | ■ | ■ | ■ | ■ | ■ |  |  |  |
| 4.1 | Integrate and qualify | Run and stabilize the normal end-to-end scenario | Lazaro Segura-Pruna | 2026-10-29 | 2026-11-03 | 6 | 3.1, 3.4 | PARTIAL | Due now | P1-04, P1-05, P1-06, P3-05 |  |  |  | ■ | ■ |  |  |  |  |
| 4.2 | Integrate and qualify | Integrate fault scenarios and verify detection, fallback, and safe-state behavior | Subha Ghoshal | 2026-11-03 | 2026-11-09 | 7 | 3.2, 3.3, 4.1 | TODO | Due now | P4-02, P4-03, P4-04, P4-05, P4-06, P5-02 |  |  |  |  | ■ | ■ |  |  |  |
| 4.3 | Integrate and qualify | Execute and compare the two selected Autoware configurations | Sanketh Kantumuchu | 2026-11-07 | 2026-11-12 | 6 | 3.4, 4.2 | TODO | Planned | P6-01, P6-02, P6-03 |  |  |  |  | ■ | ■ |  |  |  |
| 4.4 | Integrate and qualify | Add PR CI with colcon build, automated checks, and a headless GPU smoke scenario | Lazaro Segura-Pruna | 2026-11-05 | 2026-11-12 | 8 | 1.6, 3.6, 4.1 | TODO | Planned | P7-01, P7-02 |  |  |  |  | ■ | ■ |  |  |  |
| 4.5 | Integrate and qualify | Add nightly fault matrix, retained logs, metrics, seeds, versions, and timing evidence | Lazaro Segura-Pruna | 2026-11-10 | 2026-11-15 | 6 | 4.2, 4.4 | TODO | Planned | P7-03 |  |  |  |  |  | ■ |  |  |  |
| 4.6 | Integrate and qualify | Package deployable runner container, ROS 2 packages, and versioned scenario bundle | Lazaro Segura-Pruna | 2026-11-11 | 2026-11-16 | 6 | 3.5, 4.4 | TODO | Planned | P3-04, P7-06 |  |  |  |  |  | ■ | ■ |  |  |
| 4.7 | Integrate and qualify | Qualify repeatability, timing, traceability, and release-candidate evidence | Sanketh Kantumuchu | 2026-11-13 | 2026-11-18 | 6 | 4.3, 4.5, 4.6 | TODO | Planned | P6-04, P6-05, P7-03 |  |  |  |  |  | ■ | ■ |  |  |
| 4.8 | Integrate and qualify | Resolve priority defects, harden scope, and rerun regression tests | Subha Ghoshal | 2026-11-17 | 2026-11-20 | 4 | 4.7 | TODO | Planned | P5-06, P6-05 |  |  |  |  |  |  | ■ |  |  |
| 5.1 | Document and submit | Complete README, setup guide, operating instructions, and architecture notes | Lazaro Segura-Pruna | 2026-11-10 | 2026-11-18 | 9 | 4.1, 4.4 | PARTIAL | Planned | P0-05, P7-04 |  |  |  |  |  | ■ | ■ |  |  |
| 5.2 | Document and submit | Draft the final report with methodology, results, limitations, and evidence | Sanketh Kantumuchu | 2026-11-08 | 2026-11-18 | 11 | 3.5, 4.2 | TODO | Planned | P5-05, P6-03 |  |  |  |  | ■ | ■ | ■ |  |  |
| 5.3 | Document and submit | Review report, verify evidence and screenshots, and close documentation gaps | Subha Ghoshal | 2026-11-18 | 2026-11-21 | 4 | 4.7, 5.1, 5.2 | TODO | Planned | P6-05, P7-04 |  |  |  |  |  |  | ■ |  |  |
| 5.4 | Document and submit | Run final demo rehearsal and assemble the submission package | Sanketh Kantumuchu | 2026-11-20 | 2026-11-23 | 4 | 4.8, 5.3 | TODO | Planned | P7-05, P7-06 |  |  |  |  |  |  | ■ | ■ |  |
| 5.5 | Document and submit | MILESTONE: Code, deployable artifact, evidence, demo, and final report complete | All team | 2026-11-23 | 2026-11-23 | 1 | 5.4 | TODO | Planned | P7-06 |  |  |  |  |  |  |  | ◆ |  |
| 6.1 | Protected buffer | Contingency only: resolve submission or critical-regression issues; no planned new scope | All team | 2026-11-24 | 2026-12-04 | 11 | 5.5 | TODO | Planned | P7-06 |  |  |  |  |  |  |  | ■ | ■ |

## Updating

Run this after changing task statuses in `docs/project-tracker.md`:

```powershell
.\.venv\Scripts\python.exe scripts\update_project_planner.py
```

`setup.py` also refreshes this file after every completed setup stage. The spreadsheet dates, ownership, dependencies, scope and Gantt markers are intentionally fixed; only repository-derived status and schedule labels change.
