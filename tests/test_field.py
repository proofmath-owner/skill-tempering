import csv
import hashlib
import subprocess
import sys
import unicodedata
import unittest
from concurrent.futures import ThreadPoolExecutor

import test_tree


PLAN = ("Field uses: 10\nField line: 1\nField fatal: wrong answer sent out\n"
        "Field compare: 2, 6\n")
SMALL = ("Field uses: 5 - few uses this week\nField fatal: none\nField compare: 2, 5\n")
HEADER = ("use event time name skill_fingerprint model plan plan_uses plan_line plan_compare "
          "produced fixed must_fix fatal "
          "seconds tokens judge made_by_judge winner note").split()


class FieldTest(unittest.TestCase):
    def setUp(self):
        self.tree = test_tree.TreeTest()
        self.tree.setUp()
        self.addCleanup(self.tree.doCleanups)
        self.skill = self.tree.skill("field-skill")
        self.work = self.tree.work()
        self.path = self.work / "FIELD.tsv"
        self.tree.link(self.skill, self.work)
        self.skip_measures = "Speed not needed: short test\nTokens not needed: short test\n"
        self.write_plan()

    def write_plan(self, plan=PLAN, work=None):
        work = work or self.work
        test_tree.write(work / "CRITERIA.md", test_tree.CRITERIA_FILLED.replace(
            "done measures\n", self.skip_measures + plan))

    def harden(self, work=None, skill=None, first=True, check_options=()):
        work, skill = work or self.work, skill or self.skill
        if first:
            self.tree.add(work, skill, 2)
        self.tree.add(work, skill, 4, *check_options)
        for step in (5, 7):
            self.tree.add(work, skill, step)
        test_tree.write(work / "STOP.md", "Goal met.\n")
        test_tree.write(work / "HARDEN.md", "".join(f"## {heading}\nChecked.\n" for heading in
                        ("Steps", "Gate", "Proof", "Way around", "Operation")))

    def field(self, *args, code=0):
        result = subprocess.run([sys.executable, str(self.tree.script), "field", str(self.work),
                                 *map(str, args)], cwd=self.tree.cwd, env=self.tree.env,
                                capture_output=True, encoding="utf-8", timeout=30)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        for line in (result.stdout + result.stderr).splitlines():
            width = sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in line)
            self.assertLessEqual(width, 80, line)
        return result.stderr if code else result.stdout

    def start(self, name="next work", model="model-a", extra=(), code=0):
        return self.field("--skill", self.skill, "--model", model, "--start", name, *extra, code=code)

    def result(self, use, fixed=0, must_fix=0, fatal=0, extra=(), code=0):
        return self.field("--skill", self.skill, "--result", use, "--fixed", fixed,
                          "--must-fix", must_fix, "--fatal", fatal, "--judge", "fresh session",
                          *extra, code=code)

    def compare(self, use, winner, extra=(), code=0):
        return self.field("--compare", use, "--winner", winner, "--judge", "fresh session",
                          *extra, code=code)

    def rows(self):
        with self.path.open(encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            self.assertEqual(reader.fieldnames, HEADER)
            return list(reader)

    def test_start_checks_done_gate_and_logs_plan(self):
        self.assertIn("done gate", self.start(code=2))
        self.assertFalse(self.path.exists())
        self.harden()
        files = {path: path.read_bytes() for path in [self.work / "SCORE.tsv",
                 *self.work.joinpath("runs").iterdir()]}
        output = self.start()
        self.assertIn("started use 1", output)
        self.assertIn("field 0/10", output)
        self.assertEqual(output.splitlines(), ["started use 1", "field 0/10", "compare at uses 2, 6"])
        self.assertEqual(self.field("--lang", "ko").splitlines(), ["실전 재는 중 0/10", "비교할 차례 2, 6"])
        row, = self.rows()
        self.assertEqual((row["use"], row["event"], row["name"], row["model"]),
                         ("1", "start", "next work", "model-a"))
        self.assertRegex(row["skill_fingerprint"], r"^[0-9a-f]{64}$")
        self.assertEqual(row["plan"], hashlib.sha256(PLAN.rstrip("\n").encode()).hexdigest())
        self.assertEqual((row["plan_uses"], row["plan_line"], row["plan_compare"]), ("10", "1", "2, 6"))
        self.result(1)
        for path, content in files.items():
            self.assertEqual(path.read_bytes(), content)

    def test_result_requires_start_and_duplicates_need_correction(self):
        self.harden()
        self.assertIn("Start this use first.", self.result(1, code=2))
        self.assertFalse(self.path.exists())
        self.start()
        before = self.path.read_bytes()
        self.assertIn("Start this use first.", self.result(2, code=2))
        self.assertEqual(self.path.read_bytes(), before)
        self.result(1)
        before = self.path.read_bytes()
        self.assertIn("already has that entry", self.result(1, code=2))
        self.assertEqual(self.path.read_bytes(), before)

    def test_count_checks_and_optional_measurements(self):
        self.harden()
        self.start()
        for options in ({"fixed": -1}, {"fixed": "1.5"}, {"must_fix": 1}, {"fatal": 1},
                        {"fixed": 2, "extra": ("--produced", 1)},
                        {"extra": ("--seconds", "NaN")}, {"extra": ("--seconds", "-0.1")},
                        {"extra": ("--tokens", "-1")}, {"extra": ("--note", "two\nlines")}):
            with self.subTest(options=options):
                self.result(1, code=2, **options)
        self.assertEqual(len(self.rows()), 1)
        self.result(1)
        self.assertTrue(all(self.rows()[-1][key] == "" for key in ("seconds", "tokens", "produced")))
        self.start()
        output = self.result(2, extra=("--seconds", "1.25", "--tokens", 0,
                                       "--produced", 0, "--judge-made-skill"))
        self.assertIn("skill maker judged 1", output)
        row = self.rows()[-1]
        self.assertEqual((row["seconds"], row["tokens"], row["produced"], row["made_by_judge"]),
                         ("1.25", "0", "0", "1"))
        screen = self.tree.screen("--lang", "ko")
        self.assertIn("스킬을 만든 쪽이 판정한 기록 1개", screen)
        self.assertNotIn("모르는 판정 모델", screen)

    def test_progress_only_counts_through_the_first_gap(self):
        self.harden()
        for _ in range(4):
            self.start()
        self.result(1)
        output = self.result(4, extra=("--lang", "ko"))
        self.assertIn("실전 재는 중 1/10", output)
        self.assertIn("기록 빠짐 2, 3", output)
        self.result(2)
        self.assertIn("기록 빠짐 3", self.tree.screen("--lang", "ko"))
        output = self.result(3, extra=("--lang", "ko"))
        self.assertIn("실전 재는 중 4/10", output)
        self.assertNotIn("기록 빠짐", output)

    def test_limit_counts_uses_and_fails_early_even_after_a_gap(self):
        self.write_plan(PLAN.replace("Field line: 1\n", ""))
        self.harden()
        for _ in range(3):
            self.start()
        output = self.result(1, fixed=3, must_fix=2)
        self.assertIn("field 1/10", output)
        output = self.result(3, fixed=1, must_fix=1)
        self.assertIn("field failed", output)
        self.assertIn("missing record 2", output)
        self.assertIn("too many uses needed fixes", output)
        self.assertIn("Go back to step 3", output)
        screen = self.tree.assert_level("field-skill", "+8", "--lang", "ko")
        self.assertIn("실전 실패", screen)
        self.assertIn("3단계로 돌아갑니다", screen)
        self.assertIn("끝까지 강화 1개", screen)
        self.tree.run_temper("gate", self.work, "--to", "done", "--skill", self.skill)

    def test_first_fatal_fails_even_with_one_use_allowed(self):
        self.harden()
        self.start()
        self.start()
        output = self.result(2, fixed=1, must_fix=1, fatal=1)
        self.assertIn("field failed", output)
        self.assertIn("a fatal flaw", output)
        self.assertIn("missing record 1", output)
        self.assertNotIn("too many uses", output)

    def test_less_than_ten_defaults_to_zero(self):
        self.write_plan(SMALL)
        self.harden()
        self.start()
        self.assertEqual(self.rows()[0]["plan_line"], "0")
        self.assertIn("field failed", self.result(1, fixed=1, must_fix=1))

    def test_bad_plans_leave_no_file(self):
        self.harden()
        for plan in (SMALL.replace("5 - few", "4 - few"), SMALL.replace("5 - few uses this week", "5"),
                     PLAN.replace("2, 6", "1, 1"), PLAN.replace("2, 6", "2"),
                     PLAN.replace("2, 6", "0, 6"), PLAN.replace("2, 6", "2, 11"),
                     PLAN.replace("Field fatal: wrong answer sent out\n", ""),
                     PLAN.replace("Field fatal: wrong answer sent out", "Field fatal:"),
                     PLAN.replace("Field line: 1", "Field line: -1"),
                     PLAN + "Field uses: 10\n",
                     PLAN.replace("10\nField line: 1\n", "11\n")):
            with self.subTest(plan=plan):
                self.write_plan(plan)
                self.assertIn("세요", self.start(extra=("--lang", "ko"), code=2))
                self.assertFalse(self.path.exists())
        self.write_plan(PLAN.replace("uses: 10", "uses: 11"))
        self.assertIn("field 0/11", self.start())

    def test_no_field_lines_or_file_keeps_legacy_tree_output(self):
        self.write_plan("")
        self.harden()
        en = self.tree.screen().encode()
        ko = self.tree.screen("--lang", "ko").encode()
        self.assertNotIn(b"field 0/", en)
        self.assertEqual(self.field(), "No field plan yet\n")
        self.assertFalse(self.path.exists())
        self.write_plan("~~~text\n" + PLAN + "~~~\n" + "\n".join("    " + line for line in PLAN.splitlines()) + "\n")
        with (self.work / "CRITERIA.md").open("a", encoding="utf-8") as stream:
            stream.write(PLAN)  # Outside section 3.
        self.assertEqual(self.tree.screen().encode(), en)
        self.assertEqual(self.tree.screen("--lang", "ko").encode(), ko)
        self.assertFalse(self.path.exists())

    def test_change_to_plan_starts_a_new_record_and_keeps_rows(self):
        self.harden()
        self.start()
        self.start()
        self.result(1)
        before = self.path.read_bytes()
        self.write_plan(PLAN.replace("2, 6", "1, 6"))
        tree_output = self.tree.assert_level("field-skill", "+8", "--lang", "ko")
        self.assertIn("실전 다시 재야 함", tree_output)
        self.assertNotIn("앞 실전", tree_output)
        self.assertEqual(self.field().splitlines(), ["measure again in the field"])
        self.result(2, code=2)
        self.compare(1, "new", code=2)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("started use 1", self.start())
        self.assertTrue(self.path.read_bytes().startswith(before))
        self.assertNotEqual(self.rows()[0]["plan"], self.rows()[-1]["plan"])
        self.assertIn("field 0/10", self.field())
        self.assertIn("plan changed 1 time after starting", self.field().splitlines())
        self.assertIn("계획을 바꿔 다시 셈 1번", self.tree.screen("--lang", "ko"))
        self.compare(2, "new", code=2)
        self.write_plan()
        self.assertIn("started use 1", self.start())
        self.assertEqual(self.rows()[0]["plan"], self.rows()[-1]["plan"])
        self.assertIn("field 0/10", self.field())
        self.assertIn("plan changed 2 times after starting", self.field().splitlines())
        self.result(1)
        self.write_plan(PLAN.replace("2, 6", "1, 6"))
        self.assertIn("plan changed 3 times after starting", self.start().splitlines())

    def test_plan_change_notice_after_a_comparison_without_a_result(self):
        self.write_plan(PLAN.replace("2, 6", "1, 6"))
        self.harden()
        self.start()
        self.assertIn("won 0 of 1 against the old version", self.compare(1, "old"))
        self.write_plan()
        output = self.start()
        self.assertIn("계획을 바꿔 다시 셈 1번", self.field("--lang", "ko").splitlines())
        self.assertIn("plan changed 1 time after starting", output.splitlines())

    def test_failed_record_blocks_new_starts_when_plan_changes_and_returns(self):
        self.harden()
        self.start()
        self.result(1, fixed=1, must_fix=1, fatal=1)
        before = self.path.read_bytes()
        for plan in (PLAN.replace("2, 6", "3, 6"), PLAN, ""):
            with self.subTest(plan=plan):
                self.write_plan(plan)
                output = self.field("--lang", "ko")
                self.assertEqual(output.splitlines()[:2], ["실전 실패", "치명적인 흠이 나옴"])
                self.assertIn("비교할 차례 2, 6", output)
                self.assertNotIn("실전 재는 중", output)
                self.assertNotIn("계획을 바꿔 다시 셈", output)
                self.assertNotIn("바로잡음", output)
                self.assertRegex(self.tree.screen("--lang", "ko"), r"실전 실패\n +치명적인 흠이 나옴")
                self.assertIn("스킬을 고친 뒤 다시 시작하세요", self.start(extra=("--lang", "ko"), code=2))
                self.assertEqual(self.path.read_bytes(), before)

    def test_plan_change_notice_survives_a_pass(self):
        self.write_plan(SMALL.replace("2, 5", "1, 5"))
        self.harden()
        self.start()
        self.result(1)
        self.write_plan(SMALL)
        for use in range(1, 6):
            self.start()
            self.result(use)
        self.compare(2, "new")
        self.assertIn("field passed 5/5", self.compare(5, "new"))
        for output in (self.field("--lang", "ko"), self.tree.screen("--lang", "ko")):
            self.assertIn("실전 통과 5/5", output)
            self.assertIn("계획을 바꿔 다시 셈 1번", output)

    def test_change_to_skill_requires_done_again_and_restarts(self):
        self.harden()
        self.start()
        self.assertIn("field failed", self.result(1, fixed=1, must_fix=1, fatal=1))
        before = self.path.read_bytes()
        test_tree.write(self.skill / "SKILL.md", "# Revised skill\n")
        tree_output = self.tree.assert_level("field-skill", "+8?", "--lang", "ko")
        self.assertRegex(tree_output, r"실전 다시 재야 함\n +앞 실전 1묶음 · 실패 1묶음")
        self.assertEqual(self.field().splitlines(),
                         ["measure again in the field", "previous batches 1, failed 1"])
        self.start(code=2)
        self.assertEqual(self.path.read_bytes(), before)
        self.harden(first=False)
        self.assertIn("started use 1", self.start())
        self.assertTrue(self.path.read_bytes().startswith(before))
        self.assertNotEqual(self.rows()[0]["skill_fingerprint"], self.rows()[-1]["skill_fingerprint"])
        self.assertIn("field 0/10", self.field())
        self.assertIn("앞 실전 1묶음 · 실패 1묶음", self.tree.screen("--lang", "ko"))

    def test_change_to_model_restarts_without_a_new_gate(self):
        tighter = PLAN.replace("Field line: 1", "Field line: 0")
        self.write_plan(tighter)
        self.harden()
        self.start()
        self.assertIn("field failed", self.result(1, fixed=1, must_fix=1))
        before = self.path.read_bytes()
        self.assertEqual(self.field("--model", "model-b", "--lang", "ko").splitlines(),
                         ["실전 다시 재야 함", "앞 실전 1묶음 · 실패 1묶음"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertIn("started use 1", self.start(model="model-b"))
        self.assertTrue(self.path.read_bytes().startswith(before))
        self.assertEqual(self.rows()[-1]["model"], "model-b")
        self.assertIn("field 0/10", self.field())
        self.assertIn("앞 실전 1묶음 · 실패 1묶음", self.tree.screen("--lang", "ko"))
        self.assertNotIn("plan changed", self.field())
        self.write_plan(PLAN)
        self.assertIn("previous batches 2, failed 1", self.start(model="model-b"))
        output = self.field("--model", "model-a")
        self.assertEqual(output.splitlines()[:2], ["field failed", "too many uses needed fixes"])
        before = self.path.read_bytes()
        self.assertIn("Fix the skill", self.start(code=2))
        self.assertEqual(self.path.read_bytes(), before)

    def test_model_change_counts_passed_batch_and_latest_comparison_failure(self):
        self.write_plan(SMALL)
        self.harden()
        for use in range(1, 6):
            self.start()
            self.result(use)
        self.compare(2, "new")
        self.assertIn("field passed 5/5", self.compare(5, "new"))

        for use in range(1, 6):
            self.start(model="model-b")
            self.result(use)
        self.compare(2, "old")
        output = self.compare(5, "old")
        self.assertIn("the old version won more often", output.splitlines())
        self.assertIn("previous batches 1, failed 0", output.splitlines())

        self.assertEqual(self.field("--model", "model-c").splitlines(),
                         ["measure again in the field", "previous batches 2, failed 1"])
        self.assertEqual(self.start(model="model-c").splitlines(),
                         ["started use 1", "field 0/5", "compare at uses 2, 5",
                          "previous batches 2, failed 1"])

    def test_plan_changes_during_skill_or_model_changes_do_not_count(self):
        self.harden()
        self.start()
        self.result(1)
        self.write_plan(PLAN.replace("2, 6", "1, 6"))
        self.assertNotIn("plan changed", self.start(model="model-b"))
        self.result(1)

        test_tree.write(self.skill / "SKILL.md", "# Revised skill\n")
        self.harden(first=False)
        self.write_plan()
        self.assertNotIn("plan changed", self.start(model="model-b"))

    def test_requires_every_planned_comparison_and_disallows_picking(self):
        self.write_plan(SMALL)
        self.harden()
        for use in range(1, 6):
            self.start()
            self.result(use)
        self.assertIn("All planned uses", self.start(code=2))
        self.assertIn("Field compare", self.compare(1, "new", code=2))
        self.assertIn("Field compare", self.compare(3, "new", code=2))
        self.assertIn("field 5/5", self.field())
        output = self.compare(2, "new", extra=("--lang", "ko"))
        self.assertIn("실전 재는 중 5/5", output)
        self.assertIn("앞 판과 1번 비교해 1번 이김", output)
        self.assertNotIn("나음", output)
        self.compare(2, "tie", code=2)
        output = self.compare(5, "new", extra=("--lang", "ko"))
        self.assertIn("실전 통과 5/5", output)
        self.assertIn("앞 판과 2번 비교해 2번 나음", output)

    def test_split_comparisons_pass_in_either_order(self):
        self.harden()
        for model, first, second in (("model-a", "old", "new"), ("model-b", "new", "old")):
            with self.subTest(first=first):
                for use in range(1, 11):
                    self.start(model=model)
                    self.result(use)
                    if use == 2:
                        output = self.compare(use, first)
                        wins = int(first == "new")
                        self.assertEqual(output.splitlines()[:2],
                                         ["field 2/10", f"won {wins} of 1 against the old version"])
                    elif use == 6:
                        self.compare(use, second)
                self.assertEqual(self.field().splitlines()[:3],
                                 ["field passed 10/10", "won 1 of 2 against the old version", "met the limit"])

    def test_three_comparisons_can_recover_from_a_loss(self):
        self.write_plan(SMALL.replace("2, 5", "1, 2, 5"))
        self.harden()
        self.start()
        self.result(1)
        self.assertIn("field 1/5", self.compare(1, "old"))
        self.start()
        self.result(2)
        self.assertIn("field 2/5", self.compare(2, "new"))
        for use in range(3, 6):
            self.start()
            self.result(use)
        output = self.compare(5, "new")
        self.assertIn("field passed 5/5", output)
        self.assertIn("won 2 of 3 against the old version", output)

    def test_comparisons_fail_when_the_old_lead_cannot_be_matched(self):
        self.harden()
        for model, picks, first in (("model-a", "1, 2, 5", "old"), ("model-b", "1, 2", "tie")):
            with self.subTest(picks=picks, first=first):
                self.write_plan(SMALL.replace("2, 5", picks))
                self.start(model=model)
                self.result(1)
                self.assertIn("field 1/5", self.compare(1, first))
                self.start(model=model)
                self.result(2)
                output = self.compare(2, "old")
                self.assertEqual(output.splitlines()[:4],
                                 ["field failed", "the old version won more often", "Go back to step 3",
                                  "won 0 of 2 against the old version"])
                before = self.path.read_bytes()
                self.assertIn("Fix the skill", self.start(model=model, code=2))
                self.assertEqual(self.path.read_bytes(), before)

    def test_previous_comparison_failures_use_the_saved_plan(self):
        self.harden()
        for model, picks in (("model-a", "1, 2, 5"), ("model-b", "1, 2, 3, 5")):
            self.write_plan(SMALL.replace("2, 5", picks))
            for use in (1, 2):
                self.start(model=model)
                self.compare(use, "old")
        self.assertIn("previous batches 1, failed 1", self.field())
        self.write_plan(SMALL)
        self.assertIn("Fix the skill", self.start(code=2))
        self.assertIn("previous batches 2, failed 1", self.start(model="model-c"))

    def test_comparison_wins_ties_and_losses(self):
        self.write_plan(SMALL)
        self.harden()
        for use in range(1, 6):
            self.start()
            self.result(use)
        self.compare(2, "new")
        self.assertIn("field passed", self.compare(5, "new"))
        correction = ("--correct", "--note", "the result was entered in the wrong order", "--lang", "ko")
        output = self.compare(5, "tie", extra=correction)
        self.assertIn("선을 지킴", output)
        self.assertIn("앞 판과 2번 비교해 1번 이김", output)
        output = self.compare(5, "old", extra=correction)
        self.assertIn("선을 지킴", output)
        self.assertIn("앞 판과 2번 비교해 1번 이김", output)
        self.compare(5, "tie", extra=correction)
        output = self.compare(2, "tie", extra=correction)
        self.assertIn("선을 지킴", output)
        self.assertIn("앞 판과 2번 비교해 0번 이김", output)
        output = self.compare(5, "old", extra=correction)
        self.assertIn("실전 실패", output)
        self.assertIn("앞 판이 더 많이 이김", output)
        self.assertIn("앞 판과 2번 비교해 0번 이김", output)
        self.assertIn("바로잡음 5개", output.splitlines())
        self.assertIn("결과를 좋게 바꾼 바로잡음 5개", output)
        self.compare(5, "old", extra=correction)
        self.assertIn("결과를 좋게 바꾼 바로잡음 5개", self.field("--lang", "ko"))
        self.write_plan(SMALL.replace("2, 5", "1, 3"))
        self.assertEqual(self.field("--lang", "ko").splitlines()[:2], ["실전 실패", "앞 판이 더 많이 이김"])

    def test_correction_needs_existing_entry_and_reason_and_keeps_original(self):
        self.harden()
        self.start()
        reason = ("--correct", "--note", "counted one entry twice")
        self.assertIn("no entry to correct", self.result(1, extra=reason, code=2))
        self.assertIn("field failed", self.result(1, 1, 1, 1))
        before = self.path.read_bytes()
        self.assertIn("reason for --correct", self.result(1, extra=("--correct",), code=2))
        self.result(1, extra=("--correct", "--note", " "), code=2)
        self.assertEqual(self.path.read_bytes(), before)
        output = self.result(1, extra=reason)
        self.assertIn("field 1/10", output)
        self.assertIn("corrections 1", output)
        self.assertNotIn("field failed", output)
        self.assertTrue(self.path.read_bytes().startswith(before))
        old, new = self.rows()[-2:]
        self.assertEqual((old["use"], new["use"], new["event"], new["note"]),
                         ("1", "1", "correct", reason[-1]))
        lines = [line.strip() for line in self.tree.screen("--lang", "ko").splitlines()]
        self.assertIn("바로잡음 1개", lines)
        self.assertIn("결과를 좋게 바꾼 바로잡음 1개", lines)
        self.write_plan(PLAN.replace("2, 6", "3, 6"))
        self.assertIn("field 0/10", self.start())
        self.assertIn("계획을 바꿔 다시 셈 1번", self.field("--lang", "ko"))
        self.assertIn("previous batches 2, failed 0", self.start(model="model-b"))

    def test_result_corrections_count_only_reductions_in_must_fix_or_fatal(self):
        self.harden()
        self.start()
        self.result(1, fixed=3, must_fix=2, fatal=1)
        reason = ("--correct", "--note", "reviewed the counts", "--lang", "ko")
        output = self.result(1, fixed=2, must_fix=2, fatal=1, extra=reason)
        self.assertIn("바로잡음 1개", output)
        self.assertNotIn("결과를 좋게 바꾼 바로잡음", output)
        output = self.result(1, fixed=2, must_fix=2, fatal=0, extra=reason)
        self.assertIn("결과를 좋게 바꾼 바로잡음 1개", output)
        output = self.result(1, fixed=2, must_fix=1, fatal=0, extra=reason)
        self.assertIn("결과를 좋게 바꾼 바로잡음 2개", output)
        output = self.result(1, fixed=2, must_fix=2, fatal=0, extra=reason)
        self.assertIn("바로잡음 4개", output)
        self.assertIn("결과를 좋게 바꾼 바로잡음 2개", output)

    def test_bad_log_is_local_and_keeps_levels(self):
        self.harden()
        peer = self.tree.skill("other-skill")
        peer_work = self.tree.work("other-work")
        self.write_plan("", peer_work)
        self.harden(peer_work, peer)
        test_tree.dump(self.tree.map, {"skills": {self.skill.name: {"work": str(self.work)},
                                             peer.name: {"work": str(peer_work)}}})
        self.start()
        self.result(1)
        data = self.path.read_bytes()
        for content in (b"not a header\n", data + b"1\tresult\t", data + b"\xff\n",
                        data + data.splitlines(keepends=True)[-1]):
            with self.subTest(content=content[:20]):
                self.path.write_bytes(content)
                self.assertIn("Could not read FIELD.tsv", self.field(code=2))
                output = self.tree.screen("--lang", "ko", code=1)
                self.assertIn("FIELD.tsv 기록을 읽지 못함", output)
                self.assertRegex(output, r"field-skill +\+8 +\[")
                self.assertRegex(output, r"other-skill +\+8 +\[")
                self.assertIn("끝까지 강화 2개", output)

    def test_start_name_correction_keeps_the_use_number(self):
        self.harden()
        self.start("typo")
        before = self.path.read_bytes()
        self.field("--start", "fixed name", "--correct", 1, "--note", "fix a typo")
        self.result(1)
        self.assertTrue(self.path.read_bytes().startswith(before))
        first, correction, result = self.rows()
        self.assertEqual((first["name"], correction["name"], result["name"]),
                         ("typo", "fixed name", "fixed name"))
        self.assertEqual({row["use"] for row in (first, correction, result)}, {"1"})
        self.assertIn("started use 2", self.start())
        self.assertIn("corrections 1", self.field())
        self.assertNotIn("corrections that improved results", self.field())

    def test_tree_shows_failure_reason_before_judge_counts(self):
        self.harden(check_options=("--judge", "grok", "--judge", "muse-app"))
        self.start()
        self.result(1, fixed=1, must_fix=1, fatal=1)
        output = self.tree.screen("--lang", "ko")
        self.assertIn("마법사 1/5 · 소환수 1", output)
        self.assertRegex(output, r"실전 실패\n +치명적인 흠이 나옴")

    def test_korean_help_and_syntax_error(self):
        self.assertIn("실전 기록 옵션", self.field("--lang=ko", "--help"))
        self.assertIn("실전 명령과 값을 확인하세요", self.field("--lang", "ko", "--start", code=2))

    def test_concurrent_starts_get_distinct_numbers(self):
        self.harden()
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(self.start, ("first", "second", "third", "fourth")))
        self.assertEqual([row["use"] for row in self.rows()], ["1", "2", "3", "4"])
