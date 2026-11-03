"""Generated planner must preserve the supplied schedule and derive honest status."""

from datetime import date
import unittest

from update_project_planner import ITEMS, TRACKER, aggregate, generate, generate_html, tracker_statuses


class ProjectPlannerTests(unittest.TestCase):
    def test_spreadsheet_schedule_has_all_rows_and_fixed_milestones(self):
        self.assertEqual(len(ITEMS), 30)
        self.assertEqual(ITEMS[0].wbs, "1.1")
        self.assertEqual(ITEMS[-1].wbs, "6.1")
        self.assertEqual(ITEMS[-2].finish, date(2026, 11, 23))
        self.assertEqual(ITEMS[-1].finish, date(2026, 12, 4))

    def test_status_aggregation_does_not_hide_unfinished_work(self):
        item = ITEMS[0]
        statuses = {task_id: "DONE" for task_id in item.tracker_ids}
        self.assertEqual(aggregate(item, statuses), "DONE")
        statuses[item.tracker_ids[-1]] = "TODO"
        self.assertEqual(aggregate(item, statuses), "PARTIAL")

    def test_tracker_parser_and_generated_snapshot(self):
        statuses = tracker_statuses("| P1-06 | task | ACTIVE (detail) | P1-05 |\n")
        self.assertEqual(statuses["P1-06"], "ACTIVE")
        text = generate(date(2026, 11, 3))
        self.assertIn("20 calendar days to the November 23 target", text)
        self.assertIn("| 4.1 | Integrate and qualify |", text)
        self.assertEqual(sum(line.startswith("| ") for line in text.splitlines()), 32)

    def test_every_tracker_task_maps_to_at_least_one_planner_row(self):
        tracker_ids = set(tracker_statuses(TRACKER.read_text(encoding="utf-8")))
        planner_ids = {task_id for item in ITEMS for task_id in item.tracker_ids}
        self.assertTrue(tracker_ids, "tracker status tables must parse")
        self.assertEqual(tracker_ids - planner_ids, set(),
                         "tracker tasks missing from every planner WBS row")
        self.assertEqual(planner_ids - tracker_ids, set(),
                         "planner references tracker IDs that have no tracker table row")

    def test_html_has_all_tasks_filters_and_gantt(self):
        text = generate_html(date(2026, 11, 3))
        self.assertEqual(text.count('class="task-row"'), 30)
        self.assertIn('id="search"', text)
        self.assertIn('data-filter="ACTIVE"', text)
        self.assertIn("20 calendar days to target", text)
        self.assertIn("■ scheduled work · ◆ milestone", text)


if __name__ == "__main__":
    unittest.main()
