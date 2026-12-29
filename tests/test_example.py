import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLE = os.path.join(ROOT, "examples", "meeting-todos")
WORK = os.path.join(EXAMPLE, "work")
TESTSET = os.path.join(WORK, "testset")
GRADE = os.path.join(EXAMPLE, "grade.py")
TEMPER = os.path.join(ROOT, "scripts", "temper.py")


def run(*args):
    return subprocess.run(
        [sys.executable] + list(args),
        capture_output=True, text=True, cwd=ROOT, timeout=60)


class ExampleTest(unittest.TestCase):
    def test_manifest_shape(self):
        man = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["set"], "meeting-todos")
        self.assertEqual(man["version"], "v1")
        ids = [it["id"] for it in man["items"]]
        self.assertEqual(len(ids), 11)
        self.assertEqual(sorted(ids), ["m%02d" % i for i in range(1, 12)])
        kinds = [it["kind"] for it in man["items"]]
        self.assertEqual(kinds.count("case"), 8)
        self.assertEqual(kinds.count("trap"), 3)
        cases = {it["input"]: it for it in man["items"] if it["kind"] == "case"}
        self.assertEqual(len(cases), 8)
        self.assertEqual(len({Path(TESTSET, name).read_bytes() for name in cases}), 8)
        for it in man["items"]:
            self.assertNotIn(it["kind"], it["id"])
            for key in ("input", "expected", "why"):
                self.assertTrue(it[key])
            for key in ("input", "expected"):
                full = os.path.join(TESTSET, it[key])
                self.assertTrue(os.path.isfile(full), full)
                self.assertFalse(os.path.islink(full))
            if it["kind"] == "trap":
                self.assertIn("answer", it)
                full = os.path.join(TESTSET, it["answer"])
                self.assertTrue(os.path.isfile(full))
                self.assertEqual(cases[it["input"]]["difficulty"], "hard")
                self.assertEqual(cases[it["input"]]["expected"], it["expected"])
        diffs = [it["difficulty"] for it in man["items"]]
        self.assertIn("easy", diffs)
        self.assertTrue(any(d != "easy" for d in diffs))

    def test_weekdays_match_calendar(self):
        manifest = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
        for item in manifest["items"]:
            lines = Path(TESTSET, item["input"]).read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(8, len(lines))
            self.assertLessEqual(len(lines), 14)
            first = lines[0]
            date_part = first.split("Meeting date:")[1].split("(")[0].strip()
            name_part = first.split("(")[1].rstrip(")")
            real = date.fromisoformat(date_part).strftime("%A")
            self.assertEqual(real, name_part, first)

    def test_all_expected_dates_and_decisions(self):
        def next_day(meeting, weekday):
            return meeting + timedelta(days=(weekday - meeting.weekday()) % 7 or 7)

        def row(line, owner, due):
            return {"line": line, "owner": owner, "due": due.isoformat()}

        def check(item_id, meeting, expected):
            folder = Path(TESTSET, item_id)
            first = (folder / "notes.txt").read_text(encoding="utf-8").splitlines()[0]
            self.assertIn(meeting.isoformat(), first)
            found = json.loads((folder / "expected.json").read_text(encoding="utf-8"))
            self.assertEqual(found, expected, item_id)

        meeting = date(2026, 3, 4)
        check("m01", meeting, [row(3, "Mina", date(2026, 3, 6)), row(4, "Joon", meeting + timedelta(days=7))])
        meeting = date(2026, 3, 9)
        check("m02", meeting, [row(3, "Alex", date(2026, 3, 11)), row(7, "Sara", meeting + timedelta(days=7))])
        meeting = date(2026, 3, 12)
        check("m03", meeting, [row(3, "Joon", next_day(meeting, 3)), row(6, "Alex", next_day(meeting, 0))])
        meeting = date(2026, 4, 1)
        check("m05", meeting, [row(2, "Sara", date(2026, 4, 3)), row(5, "Alex", meeting + timedelta(days=7))])
        meeting = date(2026, 4, 7)
        check("m06", meeting, [row(2, "Sara", next_day(meeting, 3)), row(6, "Mina", meeting + timedelta(days=7))])
        meeting = date(2026, 4, 14)
        check("m08", meeting, [row(3, "Mina", date(2026, 4, 20)), row(7, "Mina", next_day(meeting, 4))])
        meeting = date(2026, 5, 5)
        next_friday = meeting - timedelta(days=meeting.weekday()) + timedelta(days=11)
        check("m09", meeting, [row(3, "Mina", next_friday), row(5, "Joon", meeting + timedelta(days=1))])
        check("m11", date(2026, 5, 12), [])
        check("m03", date(2026, 3, 12), [row(3, "Joon", date(2026, 3, 19)), row(6, "Alex", date(2026, 3, 16))])
        for trap, due in (("m04", date(2026, 3, 12)), ("m07", date(2026, 4, 9)), ("m10", date(2026, 5, 8))):
            planted = json.loads(Path(TESTSET, trap, "planted.json").read_text(encoding="utf-8"))
            self.assertEqual(date.fromisoformat(planted[0]["due"]), due)

    def test_skill_draft_has_format_but_not_rules(self):
        skill = Path(EXAMPLE, "skill", "SKILL.md").read_text(encoding="utf-8")
        self.assertIn('"line"', skill)
        self.assertIn('"owner"', skill)
        self.assertIn('"due"', skill)
        self.assertIn("YYYY-MM-DD", skill)
        for word in ("cancelled", "weekday", "handed", "idea or a wish",
                     "unassigned", "null", "seven days", "first raised"):
            self.assertNotIn(word, skill)
        format_example = json.loads(skill.split("```json\n")[1].split("```")[0])
        for path in Path(TESTSET).glob("*/expected.json"):
            for entry in json.loads(path.read_text(encoding="utf-8")):
                self.assertNotIn(entry, format_example)

    def test_criteria_filled_and_invented(self):
        crit = Path(WORK, "CRITERIA.md").read_text(encoding="utf-8")
        self.assertNotIn("TODO", crit)
        for h in ["## 1. Request", "## 2. What counts as correct",
                  "## 3. Measures", "## 4. Test set",
                  "## 5. When to stop", "## 6. Do not touch",
                  "## 7. Open questions"]:
            self.assertIn(h, crit)
        self.assertIn("invented", crit)
        self.assertIn("real material", crit)

    def test_sealed_and_score_header_only(self):
        r = run(TEMPER, "check", WORK)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        lines = Path(WORK, "SET.sha256").read_text(encoding="utf-8").splitlines()
        self.assertTrue(lines)
        for line in lines:
            sha, _, path = line.partition("  ")
            self.assertEqual(len(sha), 64)
            self.assertTrue(os.path.isfile(os.path.join(TESTSET, path)))
        score = Path(WORK, "SCORE.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(score), 1)
        self.assertTrue(os.path.isdir(os.path.join(WORK, "archive")))

    def test_grade_empty_answers(self):
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, "res.json")
            r = run(GRADE, TESTSET, tmp)
            self.assertEqual(r.returncode, 0, r.stderr)
            results = json.loads(r.stdout)
            man = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
            for it in man["items"]:
                self.assertEqual(results[it["id"]], "fail")
            file_run = run(GRADE, TESTSET, tmp, "--out", out)
            self.assertEqual(file_run.returncode, 0, file_run.stderr)
            self.assertEqual(file_run.stdout, "")
            self.assertEqual(file_run.stderr, r.stderr)
            self.assertEqual(Path(out).read_text(encoding="utf-8"), r.stdout)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_grade_traps_planted_are_wrong(self):
        tmp = tempfile.mkdtemp()
        try:
            r = run(GRADE, TESTSET, tmp)
            results = json.loads(r.stdout)
            man = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
            traps = [it for it in man["items"] if it["kind"] == "trap"]
            self.assertEqual(len(traps), 3)
            for it in traps:
                self.assertEqual(results[it["id"]], "fail")
                planted = json.loads(Path(TESTSET, it["answer"]).read_text(encoding="utf-8"))
                expected = json.loads(Path(TESTSET, it["expected"]).read_text(encoding="utf-8"))
                self.assertEqual(len(planted), len(expected), it["id"])
                differences = [(actual["line"], key)
                               for actual, gold in zip(planted, expected)
                               for key in gold if actual[key] != gold[key]]
                self.assertEqual(differences, {
                    "m04": [(3, "due")], "m07": [(2, "owner")], "m10": [(3, "due")],
                }[it["id"]])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_end_to_end_correct_answers(self):
        tmp = tempfile.mkdtemp()
        try:
            answers = os.path.join(tmp, "answers")
            os.makedirs(answers)
            man = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
            for it in man["items"]:
                if it["kind"] == "case":
                    src = os.path.join(TESTSET, it["expected"])
                    dst = os.path.join(answers, it["id"] + ".json")
                    shutil.copyfile(src, dst)
            r = run(GRADE, TESTSET, answers)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stderr.strip(),
                             "cases right 8/8; wrong: none; planted answers accepted: none")
            results = json.loads(r.stdout)
            cases = [it for it in man["items"] if it["kind"] == "case"]
            self.assertEqual(len(cases), 8)
            for it in cases:
                self.assertEqual(results[it["id"]], "pass", it["id"])
            for it in man["items"]:
                if it["kind"] == "trap":
                    self.assertEqual(results[it["id"]], "fail", it["id"])
            # Reversing entries or repeating one changes the required array.
            shuffled = os.path.join(tmp, "shuffled")
            os.makedirs(shuffled)
            first = cases[0]
            data = json.loads(Path(TESTSET, first["expected"]).read_text(encoding="utf-8"))
            write_shuffled = list(reversed(data))
            with open(os.path.join(shuffled, first["id"] + ".json"),
                      "w", encoding="utf-8") as f:
                json.dump(write_shuffled, f)
            for it in cases[1:]:
                shutil.copyfile(os.path.join(TESTSET, it["expected"]),
                                os.path.join(shuffled, it["id"] + ".json"))
            r2 = run(GRADE, TESTSET, shuffled)
            self.assertEqual(json.loads(r2.stdout)[first["id"]], "fail")
            self.assertEqual(r2.stderr.strip(),
                             "cases right 7/8; wrong: m01; planted answers accepted: none")
            Path(shuffled, first["id"] + ".json").write_text(json.dumps(data + [data[-1]]), encoding="utf-8")
            r3 = run(GRADE, TESTSET, shuffled)
            self.assertEqual(json.loads(r3.stdout)[first["id"]], "fail")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def copy_case_answers(self, answers):
        manifest = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
        cases = [item for item in manifest["items"] if item["kind"] == "case"]
        for item in cases:
            shutil.copyfile(Path(TESTSET, item["expected"]), answers / f"{item['id']}.json")
        return cases

    def test_grade_fails_each_wrong_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            answers = Path(tmp)
            cases = self.copy_case_answers(answers)
            path = answers / f"{cases[0]['id']}.json"
            original = path.read_text()
            for field, value in (("line", 999), ("owner", "Wrong owner"), ("due", "2099-01-01")):
                with self.subTest(field=field):
                    answer = json.loads(original)
                    self.assertNotEqual(answer[0][field], value)
                    answer[0][field] = value
                    path.write_text(json.dumps(answer))
                    result = run(GRADE, TESTSET, tmp)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)[cases[0]["id"]], "fail")

    def test_grade_passes_planted_answer_equal_to_expected(self):
        with tempfile.TemporaryDirectory() as tmp:
            testset = Path(tmp, "testset")
            shutil.copytree(TESTSET, testset)
            manifest = json.loads((testset / "manifest.json").read_text())
            trap = next(item for item in manifest["items"] if "answer" in item)
            planted = testset / trap["answer"]
            planted.chmod(planted.stat().st_mode | stat.S_IWUSR)
            shutil.copyfile(testset / trap["expected"], planted)
            result = run(GRADE, str(testset), tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)[trap["id"]], "pass")
            self.assertIn(f"planted answers accepted: {trap['id']}", result.stderr)

    def test_grade_refuses_float_line_even_when_value_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            answers = Path(tmp)
            cases = self.copy_case_answers(answers)
            path = answers / f"{cases[0]['id']}.json"
            answer = json.loads(path.read_text())
            self.assertEqual(answer[0]["line"], 3)
            answer[0]["line"] = 3.0
            path.write_text(json.dumps(answer))
            result = run(GRADE, TESTSET, tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout)[cases[0]["id"]], "fail")

    def test_grade_continues_after_invalid_answer_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            answers = Path(tmp)
            cases = self.copy_case_answers(answers)
            first, *others = [item["id"] for item in cases]
            (answers / f"{first}.json").write_text("[")
            result = run(GRADE, TESTSET, tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(f"{first}: missing or invalid answer", result.stderr)
            scores = json.loads(result.stdout)
            self.assertEqual(scores[first], "fail")
            self.assertTrue(all(scores[item_id] == "pass" for item_id in others), scores)

    def test_export_has_no_leak(self):
        tmp = tempfile.mkdtemp()
        try:
            out = os.path.join(tmp, "inputs")
            r = run(TEMPER, "export", WORK, out)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(),
                             "exported 8 inputs; 3 planted answers are for the grader")
            man = json.loads(Path(TESTSET, "manifest.json").read_text(encoding="utf-8"))
            exported_ids = sorted(os.listdir(out))
            want = sorted(it["id"] for it in man["items"]
                          if not (it["kind"] == "trap" and it.get("answer")))
            self.assertEqual(exported_ids, want)
            exported_files = sorted(path.relative_to(out).as_posix()
                                    for path in Path(out).rglob("*") if path.is_file())
            wanted_files = sorted(f"{it['id']}/{Path(it['input']).name}"
                                  for it in man["items"] if it["id"] in want)
            self.assertEqual(exported_files, wanted_files)
            blob = ""
            for dirpath, _, files in os.walk(out):
                for fn in files:
                    blob += Path(dirpath, fn).read_text(encoding="utf-8")
            self.assertNotIn("expected", blob)
            self.assertNotIn("planted", blob)
            self.assertNotIn("false pass", blob.lower())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_readme_commands(self):
        readme = Path(EXAMPLE, "README.md").read_text(encoding="utf-8")
        self.assertIn("check examples/meeting-todos/work", readme)
        self.assertIn("grade.py", readme)
        self.assertIn("claude -p", readme)
        self.assertIn("codex exec", readme)
        self.assertIn('--allowedTools "Read,Write,Glob"', readme)
        self.assertIn("--sandbox workspace-write --skip-git-repo-check", readme)
        self.assertIn("my-practice-inputs/<id>/notes.txt", readme)
        self.assertIn("only the JSON array", readme)
        self.assertIn("subagent", readme)
        self.assertNotIn("<!--", readme)
        grade = Path(GRADE).read_text(encoding="utf-8")
        self.assertNotIn("2026-03-06", grade)
        self.assertNotIn("unassigned", grade)

    def test_broken_grading_fixtures_do_not_produce_verdicts(self):
        for file in ("m03/expected.json", "m04/planted.json"):
            with self.subTest(file=file), tempfile.TemporaryDirectory() as tmp:
                copied_set = Path(tmp, "testset")
                shutil.copytree(TESTSET, copied_set)
                for path in [copied_set, *copied_set.rglob("*")]:
                    path.chmod(path.stat().st_mode | stat.S_IWUSR)
                (copied_set / file).write_text("{}", encoding="utf-8")
                result = run(GRADE, copied_set, tmp)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertIn(file, result.stderr)

    def test_grade_refuses_empty_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            testset = Path(tmp, "testset")
            testset.mkdir()
            (testset / "manifest.json").write_text('{"items":[]}', encoding="utf-8")
            result = run(GRADE, testset, tmp)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(result.stdout, "")
            self.assertIn("manifest.json has no items", result.stderr)


if __name__ == "__main__":
    unittest.main()
