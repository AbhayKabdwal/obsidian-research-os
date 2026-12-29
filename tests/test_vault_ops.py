from __future__ import annotations

from contextlib import redirect_stdout
import csv
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import vault_ops


DAILY = """# Daily

## Tasks

- [ ] First task
- [ ] ! Important task

## Research

- Read a useful paper

## Skill Log

### Chess

### Typing

### Other Skills

## End of Day

### Carry Forward

-
"""


class VaultOpsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = TemporaryDirectory()
        self.vault = Path(self.temp.name)
        (self.vault / "Daily").mkdir()
        self.note = self.vault / "Daily" / f"{date.today():%Y-%m-%d}.md"
        self.note.write_text(DAILY)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_tasks_prioritize_important_and_can_be_completed(self) -> None:
        stream = StringIO()
        with redirect_stdout(stream):
            vault_ops.list_tasks(self.note)
        self.assertIn("1. ! Important task", stream.getvalue())

        vault_ops.done_task(self.note, 1)
        self.assertIn("- [x] ! Important task", self.note.read_text())

    def test_next_task_uses_task_priority(self) -> None:
        stream = StringIO()
        with redirect_stdout(stream):
            vault_ops.next_task(self.note)
        self.assertEqual(stream.getvalue().strip(), "Next task: ! Important task")

    def test_indexes_preserve_surrounding_text(self) -> None:
        index = self.vault / "Daily Notes.md"
        index.write_text("# My notes\n\nA personal introduction.\n")
        vault_ops.refresh_index(self.vault, "daily")
        text = index.read_text()
        self.assertIn("A personal introduction.", text)
        self.assertIn(f"[[Daily/{date.today():%Y-%m-%d}]]", text)

    def test_streak_reports_today(self) -> None:
        stream = StringIO()
        with redirect_stdout(stream):
            vault_ops.daily_streak(self.vault)
        self.assertIn("1 day(s) current", stream.getvalue())

    def test_due_task_and_focus_session_are_logged(self) -> None:
        vault_ops.add_due_task(self.note, date.today(), "Send the draft")
        vault_ops.append_focus(self.note, 25, "Write the draft")
        text = self.note.read_text()
        self.assertIn("Send the draft 📅", text)
        self.assertIn("## Focus", text)
        self.assertIn("25 min · Write the draft", text)

    def test_task_csv_limits_notes_and_classifies_due_dates(self) -> None:
        today = date(2026, 9, 10)
        daily = self.vault / "Daily"
        self.note.unlink()
        (daily / "2026-09-03.md").write_text(DAILY)
        (daily / "2026-09-04.md").write_text("## Tasks\n- [ ] Earlier\n")
        (daily / "2026-09-08.md").write_text("## Research\n- [ ] Not a task\n")
        current = daily / "2026-09-10.md"
        text = """## Tasks
- [x] Finished 📅 2026-09-01
- [ ] Late 📅 2026-09-09
- [ ] Send "résumé", draft 📅 2026-09-10
- [ ] Upcoming 📅 2026-09-16
- [ ] Later 📅 2026-09-17
- [ ] Typo 📅 2026-13-15

## Research
- [ ] Outside the section
"""
        current.write_text(text, encoding="utf-8")
        stream = StringIO()
        with redirect_stdout(stream):
            vault_ops.export_tasks(self.vault, "csv", today)
        rows = list(csv.reader(StringIO(stream.getvalue())))
        self.assertEqual(rows, [
            ["date", "status", "due", "task"],
            ["2026-09-04", "open", "", "Earlier"],
            ["2026-09-10", "completed", "2026-09-01", "Finished"],
            ["2026-09-10", "overdue", "2026-09-09", "Late"],
            ["2026-09-10", "due soon", "2026-09-10", 'Send "résumé", draft'],
            ["2026-09-10", "due soon", "2026-09-16", "Upcoming"],
            ["2026-09-10", "open", "2026-09-17", "Later"],
            ["2026-09-10", "open", "", "Typo 📅 2026-13-15"],
        ])
        self.assertEqual(current.read_text(encoding="utf-8"), text)

    def test_task_export_escapes_cells(self) -> None:
        self.note.write_text("## Tasks\n- [X] One | <two>\n- [ ] =1+1\n")
        stream = StringIO()
        with redirect_stdout(stream):
            vault_ops.export_tasks(self.vault, "markdown", date.today())
        self.assertIn(r"| completed |  | One \| &lt;two&gt; |", stream.getvalue())
        stream = StringIO()
        with redirect_stdout(stream):
            vault_ops.export_tasks(self.vault, "csv", date.today())
        self.assertEqual(list(csv.reader(StringIO(stream.getvalue())))[-1][-1], "'=1+1")

    def test_weekly_export_writes_markdown(self) -> None:
        output = self.vault / "Exports" / "week.md"
        vault_ops.export_week(self.vault, output)
        self.assertIn("# Weekly review", output.read_text())
        self.assertIn("## Next week", output.read_text())


if __name__ == "__main__":
    unittest.main()
