"""Regenerate docs/project-planner.md from the Fall 2026 Gantt and tracker statuses."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
TRACKER = ROOT / "docs/project-tracker.md"
OUTPUT = ROOT / "docs/project-planner.md"
HTML_OUTPUT = ROOT / "docs/project-planner.html"
TARGET = date(2026, 11, 23)
BUFFER_END = date(2026, 12, 4)
WEEKS = ("10/05", "10/12", "10/19", "10/26", "11/02", "11/09", "11/16", "11/23", "11/30")


@dataclass(frozen=True)
class Item:
    wbs: str
    phase: str
    task: str
    lead: str
    start: date
    finish: date
    days: int
    depends: str
    markers: tuple[str, ...]
    tracker_ids: tuple[str, ...]


def d(month: int, day: int) -> date:
    return date(2026, month, day)


ITEMS = (
    Item("1.1", "Foundation", "Create GitHub repository, Project board, branch protections, issue and PR templates, and CI skeleton", "Lazaro Segura-Pruna", d(10, 6), d(10, 8), 3, "—", ("■", "", "", "", "", "", "", "", ""), ("P0-01", "P0-02", "P0-03", "P0-04", "P0-05", "P7-01")),
    Item("1.2", "Foundation", "Document host prerequisites: NVIDIA driver, Docker, NVIDIA Container Toolkit, RAM, disk, and Ubuntu", "Lazaro Segura-Pruna", d(10, 6), d(10, 9), 4, "1.1", ("■", "", "", "", "", "", "", "", ""), ("P1-01",)),
    Item("1.3", "Foundation", "Pin ROS 2 Humble, Autoware, AWSIM, map, models, and base package versions", "Lazaro Segura-Pruna", d(10, 7), d(10, 12), 6, "1.1", ("■", "■", "", "", "", "", "", "", ""), ("P1-02",)),
    Item("1.4", "Foundation", "Validate clean host/build.sh build plus base AWSIM and Autoware launch", "Lazaro Segura-Pruna", d(10, 10), d(10, 14), 5, "1.2, 1.3", ("■", "■", "", "", "", "", "", "", ""), ("P1-02",)),
    Item("1.5", "Foundation", "Onboard Subha and Sanketh; reproduce the build and launch flow on team systems", "Lazaro Segura-Pruna", d(10, 14), d(10, 17), 4, "1.4", ("", "■", "", "", "", "", "", "", ""), ("P7-05",)),
    Item("1.6", "Foundation", "Establish self-hosted GPU runner baseline for build, unit-test, and lint jobs", "Lazaro Segura-Pruna", d(10, 13), d(10, 19), 7, "1.1, 1.4", ("", "■", "■", "", "", "", "", "", ""), ("P7-02",)),
    Item("2.1", "Plan and design", "Freeze semester MVP scope, non-functional requirements, and two Autoware configurations", "Subha Ghoshal", d(10, 13), d(10, 17), 5, "1.1", ("", "■", "", "", "", "", "", "", ""), ("P1-03",)),
    Item("2.2", "Plan and design", "Define scenario, fault, monitoring, evaluation, and result-schema contracts", "Subha Ghoshal", d(10, 15), d(10, 20), 6, "2.1", ("", "■", "■", "", "", "", "", "", ""), ("P2-01", "P2-02")),
    Item("2.3", "Plan and design", "Define layered test strategy and measurable safe-state acceptance criteria", "Sanketh Kantumuchu", d(10, 17), d(10, 21), 5, "2.1, 2.2", ("", "■", "■", "", "", "", "", "", ""), ("P2-03", "P5-01")),
    Item("2.4", "Plan and design", "Create sprint backlog and trace every requirement to GitHub Issues and milestones", "Sanketh Kantumuchu", d(10, 16), d(10, 21), 6, "1.1, 2.1", ("", "■", "■", "", "", "", "", "", ""), ("P7-06",)),
    Item("3.1", "Build", "Implement scenario manager and repeatable automated runner", "Lazaro Segura-Pruna", d(10, 18), d(10, 29), 12, "1.5, 2.2", ("", "■", "■", "■", "", "", "", "", ""), ("P3-01", "P3-02", "P3-03", "P3-04", "P3-05")),
    Item("3.2", "Build", "Implement fault injection for LiDAR dropout, GNSS loss, and communication delay", "Subha Ghoshal", d(10, 19), d(11, 2), 15, "2.2, 3.1", ("", "", "■", "■", "■", "", "", "", ""), ("P1-07", "P4-01", "P4-02", "P4-03", "P4-04")),
    Item("3.3", "Build", "Implement monitoring and safety-supervisor observations for fallback and safe stop", "Subha Ghoshal", d(10, 22), d(11, 5), 15, "2.2, 3.1", ("", "", "■", "■", "■", "", "", "", ""), ("P3-03", "P5-03", "P5-04")),
    Item("3.4", "Build", "Implement evaluator for detection time, fallback command, safe-state criteria, and simulator-derived metrics", "Sanketh Kantumuchu", d(10, 22), d(11, 4), 14, "2.2, 2.3", ("", "", "■", "■", "■", "", "", "", ""), ("P2-03", "P5-01", "P5-02")),
    Item("3.5", "Build", "Implement scorecard, structured results storage, CLI, and report generator", "Sanketh Kantumuchu", d(10, 28), d(11, 8), 12, "3.4", ("", "", "", "■", "■", "", "", "", ""), ("P2-02", "P2-04", "P2-05", "P2-06", "P5-05")),
    Item("3.6", "Build", "Add unit and integration tests plus clang-format, clang-tidy, cppcheck, Ruff, and mypy checks", "Lazaro Segura-Pruna", d(10, 18), d(11, 10), 24, "1.6, 2.3", ("", "■", "■", "■", "■", "■", "", "", ""), ("P0-04", "P7-01")),
    Item("4.1", "Integrate and qualify", "Run and stabilize the normal end-to-end scenario", "Lazaro Segura-Pruna", d(10, 29), d(11, 3), 6, "3.1, 3.4", ("", "", "", "■", "■", "", "", "", ""), ("P1-04", "P1-05", "P1-06", "P3-05")),
    Item("4.2", "Integrate and qualify", "Integrate fault scenarios and verify detection, fallback, and safe-state behavior", "Subha Ghoshal", d(11, 3), d(11, 9), 7, "3.2, 3.3, 4.1", ("", "", "", "", "■", "■", "", "", ""), ("P4-02", "P4-03", "P4-04", "P4-05", "P4-06", "P5-02")),
    Item("4.3", "Integrate and qualify", "Execute and compare the two selected Autoware configurations", "Sanketh Kantumuchu", d(11, 7), d(11, 12), 6, "3.4, 4.2", ("", "", "", "", "■", "■", "", "", ""), ("P6-01", "P6-02", "P6-03")),
    Item("4.4", "Integrate and qualify", "Add PR CI with colcon build, automated checks, and a headless GPU smoke scenario", "Lazaro Segura-Pruna", d(11, 5), d(11, 12), 8, "1.6, 3.6, 4.1", ("", "", "", "", "■", "■", "", "", ""), ("P7-01", "P7-02")),
    Item("4.5", "Integrate and qualify", "Add nightly fault matrix, retained logs, metrics, seeds, versions, and timing evidence", "Lazaro Segura-Pruna", d(11, 10), d(11, 15), 6, "4.2, 4.4", ("", "", "", "", "", "■", "", "", ""), ("P7-03",)),
    Item("4.6", "Integrate and qualify", "Package deployable runner container, ROS 2 packages, and versioned scenario bundle", "Lazaro Segura-Pruna", d(11, 11), d(11, 16), 6, "3.5, 4.4", ("", "", "", "", "", "■", "■", "", ""), ("P3-04", "P7-06")),
    Item("4.7", "Integrate and qualify", "Qualify repeatability, timing, traceability, and release-candidate evidence", "Sanketh Kantumuchu", d(11, 13), d(11, 18), 6, "4.3, 4.5, 4.6", ("", "", "", "", "", "■", "■", "", ""), ("P6-04", "P6-05", "P7-03")),
    Item("4.8", "Integrate and qualify", "Resolve priority defects, harden scope, and rerun regression tests", "Subha Ghoshal", d(11, 17), d(11, 20), 4, "4.7", ("", "", "", "", "", "", "■", "", ""), ("P5-06", "P6-05")),
    Item("5.1", "Document and submit", "Complete README, setup guide, operating instructions, and architecture notes", "Lazaro Segura-Pruna", d(11, 10), d(11, 18), 9, "4.1, 4.4", ("", "", "", "", "", "■", "■", "", ""), ("P0-05", "P7-04")),
    Item("5.2", "Document and submit", "Draft the final report with methodology, results, limitations, and evidence", "Sanketh Kantumuchu", d(11, 8), d(11, 18), 11, "3.5, 4.2", ("", "", "", "", "■", "■", "■", "", ""), ("P5-05", "P6-03")),
    Item("5.3", "Document and submit", "Review report, verify evidence and screenshots, and close documentation gaps", "Subha Ghoshal", d(11, 18), d(11, 21), 4, "4.7, 5.1, 5.2", ("", "", "", "", "", "", "■", "", ""), ("P6-05", "P7-04")),
    Item("5.4", "Document and submit", "Run final demo rehearsal and assemble the submission package", "Sanketh Kantumuchu", d(11, 20), d(11, 23), 4, "4.8, 5.3", ("", "", "", "", "", "", "■", "■", ""), ("P7-05", "P7-06")),
    Item("5.5", "Document and submit", "MILESTONE: Code, deployable artifact, evidence, demo, and final report complete", "All team", d(11, 23), d(11, 23), 1, "5.4", ("", "", "", "", "", "", "", "◆", ""), ("P7-06",)),
    Item("6.1", "Protected buffer", "Contingency only: resolve submission or critical-regression issues; no planned new scope", "All team", d(11, 24), d(12, 4), 11, "5.5", ("", "", "", "", "", "", "", "■", "■"), ("P7-06",)),
)


def tracker_statuses(text: str) -> dict[str, str]:
    result = {}
    pattern = re.compile(r"^\| (P[0-7]-\d{2}) \|.*?\|\s*(DONE|ACTIVE|READY|TODO)\b", re.MULTILINE)
    for task_id, status in pattern.findall(text):
        result[task_id] = status
    return result


def aggregate(item: Item, statuses: dict[str, str]) -> str:
    values = [statuses.get(task_id, "TODO") for task_id in item.tracker_ids]
    if values and all(value == "DONE" for value in values):
        return "DONE"
    if "ACTIVE" in values:
        return "ACTIVE"
    if "DONE" in values:
        return "PARTIAL"
    if "READY" in values:
        return "READY"
    return "TODO"


def schedule_label(item: Item, status: str, today: date) -> str:
    if status == "DONE":
        return "Complete"
    if item.finish < today:
        return "Overdue"
    if item.start <= today <= item.finish:
        return "Due now"
    return "Planned"


def generate(today: date | None = None) -> str:
    today = today or date.today()
    statuses = tracker_statuses(TRACKER.read_text(encoding="utf-8"))
    rows = []
    counts = {key: 0 for key in ("DONE", "ACTIVE", "PARTIAL", "READY", "TODO")}
    for item in ITEMS:
        status = aggregate(item, statuses)
        counts[status] += 1
        cells = [item.wbs, item.phase, item.task, item.lead, item.start.isoformat(), item.finish.isoformat(),
                 str(item.days), item.depends, status, schedule_label(item, status, today),
                 ", ".join(item.tracker_ids), *item.markers]
        rows.append("| " + " | ".join(cells) + " |")
    header = ["WBS", "Phase", "Task", "Primary lead", "Start", "Finish", "Calendar days", "Depends on",
              "Status", "Schedule", "Tracker IDs", *WEEKS]
    separator = ["---"] * len(header)
    remaining = (TARGET - today).days
    return "\n".join([
        "# DriveGuard Fall 2026 project planner", "",
        "Team: Lazaro Segura-Pruna, Subha Ghoshal, and Sanketh Kantumuchu", "",
        "Target completion: **November 23, 2026**. Protected buffer: **November 24–December 4, 2026**.", "",
        "Lazaro pioneers GitHub, pinned environment, base-package build, and CI runner setup. "
        "From team onboarding onward, all three members collaborate on every task.", "",
        "Scope: semester MVP delivery and qualification. Production customer CI, canary deployment, "
        "and fleet rollout remain future work.", "",
        "## Live status", "",
        f"Last generated: **{today.isoformat()}** from `docs/project-tracker.md`.", "",
        f"- Schedule: **{remaining} calendar days to the November 23 target**",
        f"- WBS rollup: **{counts['DONE']} done, {counts['ACTIVE']} active, {counts['PARTIAL']} partial, "
        f"{counts['READY']} ready, {counts['TODO']} todo**",
        "- `Status` is derived from the listed tracker IDs. `Schedule` is derived from today and the original dates.",
        "- `■` is scheduled work, `◆` is the completion milestone, and the November 24–December 4 rows are protected buffer.",
        "", "## Gantt and status", "",
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(separator) + " |",
        *rows, "", "## Updating", "",
        "Run this after changing task statuses in `docs/project-tracker.md`:", "",
        "```powershell", ".\\.venv\\Scripts\\python.exe scripts\\update_project_planner.py", "```", "",
        "`setup.py` also refreshes this file after every completed setup stage. The spreadsheet dates, ownership, "
        "dependencies, scope and Gantt markers are intentionally fixed; only repository-derived status and schedule labels change.", "",
    ])


def generate_html(today: date | None = None) -> str:
    today = today or date.today()
    statuses = tracker_statuses(TRACKER.read_text(encoding="utf-8"))
    records = []
    counts = {key: 0 for key in ("DONE", "ACTIVE", "PARTIAL", "READY", "TODO")}
    schedule_counts = {key: 0 for key in ("Complete", "Overdue", "Due now", "Planned")}
    for item in ITEMS:
        status = aggregate(item, statuses)
        schedule = schedule_label(item, status, today)
        counts[status] += 1
        schedule_counts[schedule] += 1
        records.append((item, status, schedule))
    remaining = (TARGET - today).days
    rows = []
    previous_phase = None
    for item, status, schedule in records:
        if item.phase != previous_phase:
            rows.append(
                f'<tr class="phase-row"><th colspan="20">{escape(item.phase)}</th></tr>'
            )
            previous_phase = item.phase
        gantt = "".join(
            f'<td class="week {"marked" if marker else ""}" aria-label="{escape(week)}">'
            f'{escape(marker)}</td>' for week, marker in zip(WEEKS, item.markers)
        )
        searchable = " ".join((item.wbs, item.phase, item.task, item.lead, status, schedule)).lower()
        rows.append(
            f'<tr class="task-row" data-status="{status}" data-schedule="{schedule}" '
            f'data-search="{escape(searchable)}">'
            f'<td class="wbs">{escape(item.wbs)}</td><td class="task"><strong>{escape(item.task)}</strong>'
            f'<span class="mobile-meta">{escape(item.lead)} · {item.start:%b %d}–{item.finish:%b %d}</span></td>'
            f'<td class="lead">{escape(item.lead)}</td><td class="date">{item.start:%b %d}</td>'
            f'<td class="date">{item.finish:%b %d}</td><td class="days">{item.days}</td>'
            f'<td class="depends">{escape(item.depends)}</td>'
            f'<td><span class="badge status-{status.lower()}">{status}</span></td>'
            f'<td><span class="schedule schedule-{schedule.lower().replace(" ", "-")}">{schedule}</span></td>'
            f'<td class="tracker-ids">{escape(", ".join(item.tracker_ids))}</td>{gantt}</tr>'
        )
    cards = "".join(
        f'<button class="metric metric-{key.lower()}" data-filter="{key}"><span>{value}</span>{key.title()}</button>'
        for key, value in counts.items()
    )
    week_headers = "".join(f'<th class="week">{week}</th>' for week in WEEKS)
    return f'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>DriveGuard Fall 2026 Live Planner</title>
<style>
:root {{ --ink:#172033; --muted:#667085; --line:#dce2ea; --panel:#fff; --bg:#f4f6f9;
  --navy:#172b4d; --blue:#2166d1; --green:#177245; --amber:#a15c00; --red:#b42318; --violet:#6941c6; }}
* {{ box-sizing:border-box; }} body {{ margin:0; color:var(--ink); background:var(--bg);
  font:14px/1.45 Inter,Segoe UI,Arial,sans-serif; }}
header {{ color:#fff; background:linear-gradient(125deg,#14284a,#234f83); padding:28px max(24px,4vw) 32px; }}
header h1 {{ margin:0 0 7px; font-size:clamp(25px,3vw,38px); letter-spacing:-.025em; }}
header p {{ margin:3px 0; color:#dce8f8; }} header a {{ color:#fff; }}
.layout {{ max-width:1800px; margin:auto; padding:22px max(16px,3vw) 48px; }}
.summary {{ display:grid; grid-template-columns:repeat(5,minmax(110px,1fr)); gap:10px; margin-top:-43px; }}
.metric {{ appearance:none; text-align:left; border:1px solid var(--line); background:var(--panel); border-radius:12px;
  padding:15px 16px; color:var(--muted); cursor:pointer; box-shadow:0 6px 18px #17203312; }}
.metric span {{ display:block; color:var(--ink); font-size:25px; font-weight:750; line-height:1; margin-bottom:7px; }}
.metric.active {{ outline:3px solid #2166d133; border-color:var(--blue); }}
.schedule-strip {{ display:flex; flex-wrap:wrap; gap:16px; align-items:center; margin:18px 0; padding:13px 16px;
  background:#eef4fb; border:1px solid #d6e4f4; border-radius:10px; }}
.schedule-strip strong {{ font-size:16px; }} .schedule-strip .risk {{ color:var(--red); font-weight:700; }}
.controls {{ display:flex; gap:10px; align-items:center; margin:16px 0 10px; }}
.controls input,.controls select {{ border:1px solid #c9d1dd; border-radius:8px; padding:10px 12px; background:#fff; color:var(--ink); }}
.controls input {{ width:min(420px,60vw); }} .controls .count {{ margin-left:auto; color:var(--muted); }}
.table-shell {{ background:#fff; border:1px solid var(--line); border-radius:12px; overflow:auto; box-shadow:0 3px 14px #1720330a; }}
table {{ width:100%; min-width:1580px; border-collapse:separate; border-spacing:0; }}
thead th {{ position:sticky; top:0; z-index:4; background:#1d3557; color:#fff; padding:10px 8px; text-align:center;
  font-size:12px; white-space:nowrap; border-right:1px solid #ffffff24; }}
tbody td {{ padding:10px 8px; border-bottom:1px solid #e7ebf0; vertical-align:middle; background:#fff; }}
tbody tr.task-row:hover td {{ background:#f7faff; }} .phase-row th {{ position:sticky; left:0; text-align:left;
  padding:9px 12px; background:#e7eef8; color:#264469; font-size:13px; letter-spacing:.03em; text-transform:uppercase; }}
.wbs {{ width:55px; font-weight:750; text-align:center; }} .task {{ min-width:330px; max-width:440px; }}
.lead {{ min-width:150px; }} .date {{ white-space:nowrap; text-align:center; }} .days,.week {{ text-align:center; }}
.depends {{ min-width:95px; }} .tracker-ids {{ color:var(--muted); font-size:11px; min-width:155px; }}
.week {{ min-width:54px; }} td.week {{ color:#93a4ba; font-size:16px; padding-left:4px; padding-right:4px; }}
td.week.marked {{ color:#2764aa; background:#edf5ff; font-weight:800; }}
.badge,.schedule {{ display:inline-block; white-space:nowrap; border-radius:999px; padding:4px 8px; font-size:11px; font-weight:750; }}
.status-done {{ color:var(--green); background:#e9f7ef; }} .status-active {{ color:#1457a6; background:#e8f2ff; }}
.status-partial {{ color:var(--amber); background:#fff3d6; }} .status-ready {{ color:var(--violet); background:#f0ebff; }}
.status-todo {{ color:#596579; background:#edf0f4; }} .schedule-complete {{ color:var(--green); }}
.schedule-overdue {{ color:var(--red); background:#ffebe9; }} .schedule-due-now {{ color:var(--amber); background:#fff3d6; }}
.schedule-planned {{ color:#596579; }} .mobile-meta {{ display:none; }}
.empty {{ display:none; padding:32px; text-align:center; color:var(--muted); }}
footer {{ margin-top:18px; color:var(--muted); font-size:12px; }}
@media (max-width:800px) {{ .summary {{ grid-template-columns:repeat(2,1fr); margin-top:-28px; }}
  .controls {{ align-items:stretch; flex-wrap:wrap; }} .controls input {{ width:100%; }}
  .lead,.date,.days,.depends,.tracker-ids {{ display:none; }} .mobile-meta {{ display:block; color:var(--muted); font-size:12px; margin-top:4px; }}
  table {{ min-width:920px; }} header {{ padding-bottom:25px; }} }}
</style>
</head>
<body>
<header><h1>DriveGuard Fall 2026 Live Planner</h1>
<p>Target completion: <strong>November 23, 2026</strong> · Protected buffer: November 24–December 4</p>
<p>Generated {today.isoformat()} from <a href="project-tracker.md">project-tracker.md</a>. Spreadsheet scope and dates remain fixed.</p></header>
<main class="layout">
<section class="summary" aria-label="Status summary">{cards}</section>
<section class="schedule-strip"><strong>{remaining} calendar days to target</strong>
<span class="risk">{schedule_counts['Overdue']} overdue</span><span>{schedule_counts['Due now']} due now</span>
<span>{schedule_counts['Planned']} planned</span><span>■ scheduled work · ◆ milestone</span></section>
<section class="controls"><input id="search" type="search" placeholder="Search task, owner, phase, WBS…" aria-label="Search tasks">
<select id="schedule"><option value="ALL">All schedule states</option><option>Overdue</option><option>Due now</option>
<option>Planned</option><option>Complete</option></select><button id="clear" class="metric">Clear filters</button>
<span class="count" id="visible-count"></span></section>
<div class="table-shell"><table><thead><tr><th>WBS</th><th>Task</th><th>Primary lead</th><th>Start</th><th>Finish</th>
<th>Days</th><th>Depends</th><th>Status</th><th>Schedule</th><th>Tracker IDs</th>{week_headers}</tr></thead>
<tbody>{''.join(rows)}</tbody></table><div class="empty" id="empty">No tasks match the current filters.</div></div>
<footer>Status is derived from repository tracker IDs. Update with <code>python scripts/update_project_planner.py</code>.
This view does not change the original spreadsheet schedule.</footer>
</main>
<script>
const rows=[...document.querySelectorAll('.task-row')], phases=[...document.querySelectorAll('.phase-row')];
const search=document.querySelector('#search'), schedule=document.querySelector('#schedule'), count=document.querySelector('#visible-count');
let statusFilter='ALL';
function applyFilters() {{
  const q=search.value.trim().toLowerCase(); let visible=0;
  rows.forEach(row=>{{ const show=(statusFilter==='ALL'||row.dataset.status===statusFilter)&&
    (schedule.value==='ALL'||row.dataset.schedule===schedule.value)&&(!q||row.dataset.search.includes(q));
    row.hidden=!show; if(show) visible++; }});
  phases.forEach(phase=>{{ let node=phase.nextElementSibling, any=false; while(node&&!node.classList.contains('phase-row')){{
    if(node.classList.contains('task-row')&&!node.hidden) any=true; node=node.nextElementSibling; }} phase.hidden=!any; }});
  count.textContent=`${{visible}} of ${{rows.length}} tasks`; document.querySelector('#empty').style.display=visible?'none':'block';
}}
document.querySelectorAll('[data-filter]').forEach(button=>button.addEventListener('click',()=>{{
  statusFilter=statusFilter===button.dataset.filter?'ALL':button.dataset.filter;
  document.querySelectorAll('[data-filter]').forEach(b=>b.classList.toggle('active',b.dataset.filter===statusFilter)); applyFilters(); }}));
search.addEventListener('input',applyFilters); schedule.addEventListener('change',applyFilters);
document.querySelector('#clear').addEventListener('click',()=>{{ statusFilter='ALL'; search.value=''; schedule.value='ALL';
  document.querySelectorAll('[data-filter]').forEach(b=>b.classList.remove('active')); applyFilters(); }});
applyFilters();
</script>
</body></html>'''


def main() -> int:
    OUTPUT.write_text(generate(), encoding="utf-8")
    HTML_OUTPUT.write_text(generate_html(), encoding="utf-8")
    from update_project_scope import main as update_scope
    update_scope()
    print(f"PROJECT PLANNER: updated {OUTPUT}, {HTML_OUTPUT}, and the complete scope view")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
