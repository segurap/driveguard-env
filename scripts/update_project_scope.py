"""Generate a self-contained complete-scope dashboard from the execution tracker."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
TRACKER = ROOT / "docs/project-tracker.md"
OUTPUT = ROOT / "docs/project-scope.html"


@dataclass(frozen=True)
class Task:
    phase: int
    phase_name: str
    task_id: str
    description: str
    status: str
    detail: str
    depends: str


PHASE_COPY = {
    0: ("Foundation", "Reproducible local package, tests, lint and installation baseline."),
    1: ("Live interfaces", "Qualify the host, simulator, Autoware, truth and relay boundary."),
    2: ("Contracts", "Version scenarios, results, evaluator semantics and offline fixtures."),
    3: ("Automated baseline", "Turn the guarded baseline into a repeatable one-command run."),
    4: ("Fault relay", "Inject GNSS loss, delay and LiDAR dropout without hidden bypass paths."),
    5: ("Safety scoring", "Measure detection, fallback, safe stop, abort and recovery evidence."),
    6: ("A/B qualification", "Compare the two pinned Autoware configurations and repeatability."),
    7: ("Release", "Automate CI, artifact retention, documentation and reproducible handoff."),
}


def parse_tasks(text: str) -> list[Task]:
    phase = None
    phase_name = ""
    tasks = []
    heading = re.compile(r"^## Phase ([0-7])\s+[^—-]*[—-]\s*(.+)$")
    row = re.compile(
        r"^\| (P([0-7])-\d{2}) \| (.*?) \| "
        r"(DONE|ACTIVE|READY|TODO)(?: \((.*?)\))? \| (.*?) \|$"
    )
    for line in text.splitlines():
        match = heading.match(line)
        if match:
            phase = int(match.group(1))
            phase_name = match.group(2).strip()
            continue
        match = row.match(line)
        if match and phase is not None:
            task_id, task_phase, description, status, detail, depends = match.groups()
            if int(task_phase) == phase:
                tasks.append(Task(phase, phase_name, task_id, description, status,
                                  detail or "", depends))
    return tasks


def generate(today: date | None = None, tracker_text: str | None = None) -> str:
    today = today or date.today()
    tracker_text = tracker_text if tracker_text is not None else TRACKER.read_text(encoding="utf-8")
    tasks = parse_tasks(tracker_text)
    counts = Counter(task.status for task in tasks)
    total = len(tasks)
    completed = counts["DONE"]
    percent = round(100 * completed / total) if total else 0

    phase_cards = []
    phase_flow = []
    task_rows = []
    for phase in range(8):
        subset = [task for task in tasks if task.phase == phase]
        done = sum(task.status == "DONE" for task in subset)
        active = sum(task.status == "ACTIVE" for task in subset)
        readiness = "done" if subset and done == len(subset) else "active" if active else "ready" if any(
            task.status == "READY" for task in subset) else "todo"
        title, summary = PHASE_COPY[phase]
        phase_cards.append(
            f'<button class="phase-card {readiness}" data-phase="{phase}"><span>Phase {phase}</span>'
            f'<strong>{escape(title)}</strong><small>{done}/{len(subset)} done</small>'
            f'<i style="--p:{(100 * done / len(subset)) if subset else 0:.1f}%"></i></button>'
        )
        phase_flow.append(
            f'<button class="flow-node {readiness}" data-phase="{phase}"><b>P{phase}</b>'
            f'<span>{escape(title)}</span><small>{escape(summary)}</small></button>'
        )
        for task in subset:
            searchable = " ".join((task.task_id, task.description, task.status, task.depends)).lower()
            detail = f'<div class="detail">{escape(task.detail)}</div>' if task.detail else ""
            task_rows.append(
                f'<tr data-phase="{phase}" data-status="{task.status}" data-search="{escape(searchable)}">'
                f'<td><code>{task.task_id}</code></td><td><strong>{escape(task.description)}</strong>{detail}</td>'
                f'<td><span class="badge {task.status.lower()}">{task.status}</span></td>'
                f'<td>{escape(task.depends)}</td></tr>'
            )

    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DriveGuard Complete Project Scope</title>
<style>
:root{{--bg:#07111f;--panel:#0e1c2d;--panel2:#13263b;--ink:#f4f8ff;--muted:#9bb0c9;--line:#29435f;--green:#43d6aa;--blue:#62a9ff;--amber:#ffc86b;--violet:#b69cff;--red:#ff7f91}}
*{{box-sizing:border-box}}html{{scroll-behavior:smooth}}body{{margin:0;background:radial-gradient(circle at 15% 0,#143052 0,transparent 35%),var(--bg);color:var(--ink);font:14px/1.55 Inter,Segoe UI,system-ui,sans-serif}}
a{{color:var(--blue)}}button,input,select{{font:inherit}}button{{color:inherit}}.wrap{{max-width:1500px;margin:auto;padding:0 28px}}header{{padding:48px 0 30px;border-bottom:1px solid var(--line)}}
.eyebrow{{color:var(--green);font-weight:800;letter-spacing:.16em;text-transform:uppercase;font-size:11px}}h1{{font-size:clamp(34px,5vw,64px);line-height:1;margin:12px 0 16px;letter-spacing:-.04em;max-width:900px}}header p{{max-width:790px;color:var(--muted);font-size:16px}}.links{{display:flex;gap:10px;flex-wrap:wrap;margin-top:22px}}.links a{{text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:8px 13px;background:#10233a}}
.metrics{{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:22px 0}}.metric{{background:linear-gradient(145deg,#13273d,#0d1b2c);border:1px solid var(--line);border-radius:14px;padding:17px}}.metric b{{display:block;font-size:28px;line-height:1.1}}.metric span{{color:var(--muted);font-size:12px}}
section{{padding:28px 0}}h2{{font-size:25px;margin:0 0 5px}}.lede{{color:var(--muted);margin:0 0 18px}}.phase-grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.phase-card{{text-align:left;background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;cursor:pointer;min-height:135px}}.phase-card:hover,.phase-card.selected{{transform:translateY(-2px);border-color:var(--blue)}}.phase-card span,.phase-card small{{display:block;color:var(--muted)}}.phase-card strong{{display:block;font-size:17px;margin:8px 0}}.phase-card i{{display:block;height:4px;background:linear-gradient(90deg,var(--green) var(--p),#263a50 var(--p));border-radius:4px;margin-top:13px}}
.flow-shell{{border:1px solid var(--line);border-radius:18px;background:linear-gradient(150deg,#0f2238,#091522);padding:22px;overflow:auto}}.phase-flow{{display:flex;align-items:stretch;min-width:1120px}}.flow-node{{position:relative;flex:1;min-width:125px;text-align:left;background:#11263b;border:1px solid var(--line);border-radius:12px;padding:13px;cursor:pointer}}.flow-node:not(:last-child){{margin-right:24px}}.flow-node:not(:last-child)::after{{content:'→';position:absolute;right:-22px;top:43%;color:var(--muted);font-size:19px}}.flow-node b,.flow-node span,.flow-node small{{display:block}}.flow-node b{{color:var(--green)}}.flow-node span{{font-weight:800;margin:5px 0}}.flow-node small{{color:var(--muted)}}.done{{border-color:#277c69!important}}.active{{border-color:var(--blue)!important}}.ready{{border-color:var(--violet)!important}}
.runtime{{display:grid;grid-template-columns:repeat(7,1fr);gap:22px;min-width:1120px;align-items:center}}.runtime .box{{position:relative;padding:15px 12px;background:#11263b;border:1px solid var(--line);border-radius:12px;text-align:center;min-height:94px}}.runtime .box:not(:last-child)::after{{content:'›';position:absolute;right:-17px;top:29px;font-size:30px;color:var(--green)}}.box b,.box small{{display:block}}.box small{{color:var(--muted);margin-top:5px}}.return{{margin-top:14px;color:var(--amber);text-align:center;border-top:1px dashed #815f28;padding-top:10px}}
.controls{{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}}input,select{{background:#0c1b2c;color:var(--ink);border:1px solid var(--line);border-radius:9px;padding:10px 12px}}input{{min-width:320px;flex:1}}.table-shell{{border:1px solid var(--line);border-radius:14px;overflow:auto;background:var(--panel)}}table{{width:100%;border-collapse:collapse;min-width:900px}}th{{text-align:left;background:#152b43;position:sticky;top:0;padding:11px}}td{{padding:11px;border-top:1px solid #20384f;vertical-align:top}}tr:hover td{{background:#10243a}}td:first-child{{width:85px}}td:nth-child(3){{width:100px}}td:last-child{{width:190px;color:var(--muted)}}.detail{{color:var(--muted);font-size:12px;margin-top:4px}}.badge{{display:inline-block;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:800}}.badge.done{{background:#153f37;color:#79ebcb}}.badge.active{{background:#173a63;color:#92c4ff}}.badge.ready{{background:#392d60;color:#cdbfff}}.badge.todo{{background:#293545;color:#b4c0cf}}.hidden{{display:none}}
.legend{{display:flex;gap:16px;flex-wrap:wrap;color:var(--muted);font-size:12px}}.legend i{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}}footer{{border-top:1px solid var(--line);margin-top:20px;padding:26px 0 40px;color:var(--muted)}}
@media(max-width:900px){{.phase-grid{{grid-template-columns:repeat(2,1fr)}}.metrics{{grid-template-columns:repeat(2,1fr)}}.wrap{{padding:0 16px}}}}@media(max-width:520px){{.phase-grid{{grid-template-columns:1fr}}input{{min-width:100%}}}}
</style></head><body>
<header><div class="wrap"><div class="eyebrow">DriveGuard · complete execution map</div><h1>From verified simulation to fault-qualified release.</h1><p>This is the complete repository scope: every tracker task, its dependency direction, the live runtime flow, verified boundaries, and the remaining path to the November 23 milestone.</p>
<div class="links"><a href="project-tracker.md">Detailed tracker</a><a href="project-planner.html">Schedule planner</a><a href="flow.html">Animated transport view</a><a href="implementation-plan.md">Implementation plan</a></div></div></header>
<main class="wrap"><section class="metrics"><div class="metric"><b>{total}</b><span>Total tracker tasks</span></div><div class="metric"><b>{completed}</b><span>Completed</span></div><div class="metric"><b>{counts['ACTIVE']}</b><span>Active</span></div><div class="metric"><b>{counts['READY']}</b><span>Ready</span></div><div class="metric"><b>{percent}%</b><span>Task completion</span></div></section>
<section><h2>Phase portfolio</h2><p class="lede">Select a phase to filter the complete task register.</p><div class="phase-grid">{''.join(phase_cards)}</div></section>
<section><h2>Delivery dependency flow</h2><p class="lede">The project advances left to right. Phase 1 supplies the verified live boundary used by automation and fault work.</p><div class="flow-shell"><div class="phase-flow">{''.join(phase_flow)}</div></div></section>
<section><h2>Runtime evidence and control flow</h2><p class="lede">The target end-to-end system, with independent truth kept separate from Autoware's own state.</p><div class="flow-shell"><div class="runtime"><div class="box done"><b>AWSIM</b><small>Sensors + independent truth</small></div><div class="box done"><b>DDS bridge</b><small>Windows TCP 42 ↔ WSL UDP 43</small></div><div class="box ready"><b>Fault relay · next</b><small>Allowlist, delay, dropout, no bypass</small></div><div class="box done"><b>Autoware</b><small>Localization, route, planning, control</small></div><div class="box todo"><b>Monitor</b><small>Freshness, detection, fallback</small></div><div class="box todo"><b>Evaluator</b><small>Safe state + evidence quality</small></div><div class="box todo"><b>Results</b><small>Scorecard, A/B, artifacts</small></div></div><div class="return">Control commands return to AWSIM · independent truth flows directly to evidence validation · no scoring from stack self-report alone</div></div></section>
<section id="tasks"><h2>Complete scope register</h2><p class="lede">Generated {today.isoformat()} from <code>docs/project-tracker.md</code>. Descriptions, status details and dependencies are preserved.</p><div class="controls"><input id="search" type="search" placeholder="Search ID, task, status or dependency…"><select id="status"><option value="ALL">All statuses</option><option>DONE</option><option>ACTIVE</option><option>READY</option><option>TODO</option></select><select id="phase"><option value="ALL">All phases</option>{''.join(f'<option value="{p}">Phase {p}</option>' for p in range(8))}</select></div><div class="legend"><span><i style="background:var(--green)"></i>Done</span><span><i style="background:var(--blue)"></i>Active</span><span><i style="background:var(--violet)"></i>Ready</span><span><i style="background:#65758a"></i>Todo</span><span id="visible"></span></div><div class="table-shell"><table><thead><tr><th>ID</th><th>Task and acceptance condition</th><th>Status</th><th>Depends on</th></tr></thead><tbody>{''.join(task_rows)}</tbody></table></div></section></main>
<footer><div class="wrap">Local, read-only project view. It starts no services and sends no ROS commands. Regenerate with <code>python scripts/update_project_scope.py</code>.</div></footer>
<script>
const rows=[...document.querySelectorAll('tbody tr')],search=document.querySelector('#search'),status=document.querySelector('#status'),phase=document.querySelector('#phase'),visible=document.querySelector('#visible');
function apply(){{let n=0;rows.forEach(r=>{{const show=(!search.value||r.dataset.search.includes(search.value.toLowerCase()))&&(status.value==='ALL'||r.dataset.status===status.value)&&(phase.value==='ALL'||r.dataset.phase===phase.value);r.classList.toggle('hidden',!show);if(show)n++;}});visible.textContent=`${{n}} of ${{rows.length}} tasks shown`;}}
document.querySelectorAll('[data-phase]').forEach(b=>b.addEventListener('click',()=>{{phase.value=phase.value===b.dataset.phase?'ALL':b.dataset.phase;document.querySelectorAll('.phase-card').forEach(c=>c.classList.toggle('selected',phase.value===c.dataset.phase));document.querySelector('#tasks').scrollIntoView();apply();}}));
[search,status,phase].forEach(x=>x.addEventListener(x===search?'input':'change',apply));apply();
</script></body></html>'''


def main() -> int:
    OUTPUT.write_text(generate(), encoding="utf-8")
    print(f"PROJECT SCOPE: updated {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
