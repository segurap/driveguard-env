"""Complete-scope dashboard generation tests."""

from datetime import date
import unittest

from update_project_scope import generate, parse_tasks


class ProjectScopeTests(unittest.TestCase):
    def test_parses_every_phase_and_status_detail(self):
        text = "\n".join([
            "## Phase 1 — Live interfaces",
            "| P1-01 | Select host | DONE (qualified) | Host access |",
            "## Phase 2 — Contracts",
            "| P2-01 | Define schema | READY | Phase 0 |",
        ])
        tasks = parse_tasks(text)
        self.assertEqual([task.task_id for task in tasks], ["P1-01", "P2-01"])
        self.assertEqual(tasks[0].detail, "qualified")
        self.assertEqual(tasks[1].status, "READY")

    def test_html_contains_full_flow_and_filters(self):
        tracker = "\n".join(
            f"## Phase {phase} — Phase name\n| P{phase}-01 | Task {phase} | TODO | prior |"
            for phase in range(8)
        )
        html = generate(date(2026, 11, 3), tracker)
        self.assertEqual(html.count('class="flow-node todo"'), 8)
        self.assertEqual(html.count("<tr data-phase="), 8)
        self.assertIn('id="search"', html)
        self.assertIn("Runtime evidence and control flow", html)


if __name__ == "__main__":
    unittest.main()
