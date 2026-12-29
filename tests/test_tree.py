import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
import unittest
from pathlib import Path

from test_temper import CRITERIA_FILLED, HEADER, make_minimal_set


ROOT = Path(__file__).resolve().parents[1]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def dump(path, data):
    write(path, json.dumps(data))


def snapshot(root):
    listing = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            entry = ("link", hashlib.sha256(os.fsencode(os.readlink(path))).hexdigest())
        elif path.is_dir():
            entry = ("dir",)
        else:
            entry = ("file", hashlib.sha256(path.read_bytes()).hexdigest())
        listing[str(path.relative_to(root))] = entry
    return listing


class TreeTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "home"
        self.home.mkdir()
        self.cwd = self.root / "project"
        self.cwd.mkdir()
        self.map = self.home / ".config/skill-tempering/tree.json"
        self.env = {key: value for key, value in os.environ.items()
                    if key not in ("PYTHONPATH", "PYTHONHOME", "PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        self.env.update(HOME=str(self.home), PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        self.script = ROOT / "scripts/temper.py"

    def run_temper(self, *args, code=0):
        result = subprocess.run([sys.executable, str(self.script), *map(str, args)],
                                cwd=self.cwd, env=self.env, capture_output=True,
                                encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def screen(self, *args, code=0):
        output = self.run_temper("tree", *args, code=code)
        for line in output.splitlines():
            width = sum(2 if unicodedata.east_asian_width(char) in ("W", "F") else 1 for char in line)
            self.assertLessEqual(width, 80, line)
        self.assertNotIn(str(self.home), output)
        return output

    def skill(self, name, base=None):
        path = (base or self.home / ".agents/skills") / name
        write(path / "SKILL.md", "# Test skill\n")
        return path

    def work(self, name="work"):
        work = self.root / name
        self.run_temper("init", work, "--set", "example")
        write(work / "CRITERIA.md", CRITERIA_FILLED)
        make_minimal_set(work)
        self.run_temper("seal", work)
        return work

    def link(self, skill, work):
        dump(self.map, {"skills": {skill.name: {"work": str(work)}}})

    def add(self, work, skill, step, *options, case="pass", trap="fail", defects=0, code=0):
        if step in (2, 7):
            result = ["--real", "practice", "--correct", 1, "--total", 1]
        else:
            path = self.root / "results.json"
            dump(path, {"c1": case, "t1": trap})
            result = ["--results", path]
        self.run_temper("add", work, "--skill", skill, "--step", step, "--defects", defects,
                        *result, *options, code=code)

    def assert_level(self, name, mark, *options):
        output = self.screen(*options)
        self.assertRegex(output, rf"{re.escape(name)} +{re.escape(mark)} +\[")
        return output

    def record(self, work, loop):
        return work / "runs" / f"loop-{loop:03}.json"

    def test_all_levels_and_stale_done(self):
        skill = self.skill("trial")
        self.assertIn("not measured yet", self.assert_level("trial", "+0"))
        work = self.work()
        self.link(skill, work)
        write(work / "CRITERIA.md", CRITERIA_FILLED.replace("done request", "TODO"))
        self.assertIn("needs filled criteria", self.assert_level("trial", "+0"))
        write(work / "CRITERIA.md", CRITERIA_FILLED)
        self.assertIn("needs a first real run (step 2)", self.assert_level("trial", "+1"))
        self.add(work, skill, 2)
        self.assertIn("0 measured", self.assert_level("trial", "+2"))
        self.add(work, skill, 4, case="fail", defects=2)
        self.assertIn("1 measured", self.assert_level("trial", "+2"))
        write(skill / "SKILL.md", "# Changed skill\n")
        self.assertIn("measure again: skill changed since", self.assert_level("trial", "+2?"))
        self.add(work, skill, 4, case="fail", defects=2)
        output = self.assert_level("trial", "+3")
        self.assertIn("needs a clean check (now 0/1, defects: 2)", output)
        self.assertIn("fix the open defects (2) and check again", output)
        self.add(work, skill, 4)
        self.assertIn("needs an accuracy run (step 5)", self.assert_level("trial", "+4"))
        self.add(work, skill, 5, "--tokens", 100, "--tokens-how", "measured")
        self.assertIn("needs a speed run (6-1)", self.assert_level("trial", "+5"))
        self.add(work, skill, "6-1", "--seconds", 1)
        self.assertIn("needs a token run (6-2)", self.assert_level("trial", "+5"))
        self.add(work, skill, "6-2", "--seconds", 1, "--tokens", 70, "--tokens-how", "measured")
        self.assertIn("needs a final real run (step 7)", self.assert_level("trial", "+6"))
        self.add(work, skill, 7)
        self.assertIn("needs STOP.md (step 7)", self.assert_level("trial", "+6"))
        write(work / "STOP.md", "Targets met.\n")
        self.assertIn("needs HARDEN.md (step 8)", self.assert_level("trial", "+7"))
        write(work / "HARDEN.md", "".join(f"## {name}\nDone.\n" for name in
                                        ("Steps", "Gate", "Proof", "Way around", "Operation")))
        self.assertIn("Journeyman · 2 to Artisan", self.assert_level("trial", "+8"))
        self.run_temper("gate", work, "--to", "done", "--skill", skill)
        write(skill / "SKILL.md", "# Changed again\n")
        output = self.assert_level("trial", "+8?")
        self.assertIn("Apprentice · 1 to Journeyman (1 by measuring again and passing)", output)
        self.assertIn("0 fully tempered", output)
        self.run_temper("gate", work, "--to", "done", "--skill", skill, code=1)

    def test_missing_tree_module_gives_restore_message(self):
        self.script = self.root / "scripts/temper.py"
        self.script.parent.mkdir()
        shutil.copyfile(ROOT / "scripts/temper.py", self.script)
        result = subprocess.run([sys.executable, str(self.script), "tree"],
                                cwd=self.cwd, env=self.env, capture_output=True,
                                encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr.splitlines(), ["Restore scripts/skill_tree.py."])
        write(self.script.with_name("skill_tree.py"), "import missing_tree_dependency\n")
        result = subprocess.run([sys.executable, str(self.script), "tree"],
                                cwd=self.cwd, env=self.env, capture_output=True,
                                encoding="utf-8", timeout=60)
        self.assertEqual(result.returncode, 1)
        self.assertIn("No module named 'missing_tree_dependency'", result.stderr)

    def test_relative_work_uses_map_folder_from_two_calling_folders(self):
        skill, work = self.skill("trial"), self.work()
        self.add(work, skill, 2)
        alternate = self.root / "maps/custom/tree.json"
        other = self.root / "other/deep/nested/project"
        other.mkdir(parents=True)
        project = self.cwd
        for map_path in (self.map, alternate):
            dump(map_path, {"skills": {skill.name: {"work": os.path.relpath(work, map_path.parent)}}})
            for cwd in (project, other):
                with self.subTest(map=map_path, cwd=cwd):
                    self.cwd = cwd
                    flags = ("--map", os.path.relpath(map_path, cwd)) if map_path == alternate else ()
                    self.assert_level("trial", "+2", *flags)

    def test_missing_work_folder_has_own_message(self):
        self.link(self.skill("trial"), self.root / "missing")
        self.assertIn("work folder not found", self.screen(code=1))
        self.assertIn("작업 폴더를 찾지 못함", self.screen("--lang", "ko", code=1))

    def test_two_failing_checks_with_same_skill_stay_at_two(self):
        skill, work = self.skill("trial"), self.work()
        self.link(skill, work)
        self.add(work, skill, 2)
        self.add(work, skill, 4, case="fail", defects=1)
        self.add(work, skill, 4, case="fail", defects=1)
        self.assert_level("trial", "+2")

    def test_clean_first_check_and_regression(self):
        skill, work = self.skill("trial"), self.work()
        self.link(skill, work)
        self.add(work, skill, 2)
        self.assert_level("trial", "+2")
        self.add(work, skill, 4)
        self.assertIn("first check was clean (+2 to +4)", self.assert_level("trial", "+4"))
        self.add(work, skill, 4)
        self.assertNotIn("first check was clean", self.assert_level("trial", "+4"))
        write(skill / "SKILL.md", "# Fix that regressed\n")
        self.add(work, skill, 4, case="fail", defects=1, code=1)
        output = self.assert_level("trial", "+3")
        self.assertIn("regression: c1", output)
        self.assertNotIn("needs a clean check", output)
        korean = self.screen("--lang", "ko")
        self.assertIn("전에 맞던 것이 틀림: c1", korean)
        self.assertIn("전에 맞던 것부터 고치고 다시 확인합니다", korean)

    def test_step_four_comparison_uses_current_seal_and_criteria(self):
        skill, work = self.skill("trial"), self.work()
        self.link(skill, work)
        self.add(work, skill, 2)
        self.add(work, skill, 4, case="fail", defects=1)
        write(skill / "SKILL.md", "# Changed skill\n")
        self.add(work, skill, 4, case="fail", defects=1)
        self.assert_level("trial", "+3")
        write(work / "CRITERIA.md", CRITERIA_FILLED.replace("done correct", "new rule"))
        self.assert_level("trial", "+2")
        make_minimal_set(work, version="v2")
        self.run_temper("seal", work)
        self.add(work, skill, 4, case="fail", defects=1)
        self.assert_level("trial", "+2")
        write(skill / "SKILL.md", "# Changed for v2\n")
        self.add(work, skill, 4, case="fail", defects=1)
        self.assert_level("trial", "+3")
        self.add(work, skill, 4)
        write(work / "CRITERIA.md", CRITERIA_FILLED.replace("done correct", "one more rule"))
        problem = self.run_temper("gate", work, "--to", "5", code=1).strip()
        tree = self.assert_level("trial", "+2")
        self.assertIn(problem, " ".join(tree.split()))

    def test_wrong_folder_name_and_legacy_records(self):
        skill, work = self.skill("original"), self.work()
        self.add(work, skill, 2)
        stored = self.record(work, 0)
        row = json.loads(stored.read_text())
        self.assertEqual(row.pop("skill_name"), "original")
        self.assertNotIn("judges", row)
        wrong = self.skill("wrong")
        self.link(wrong, work)
        output = self.screen()
        self.assertIn("wrong            another skill's records", output)
        self.assertNotIn("+2 ", output)
        dump(stored, row)
        self.assert_level("wrong", "+2")

    def test_only_latest_record_decides_folder_name(self):
        original, renamed, work = self.skill("original"), self.skill("renamed"), self.work()
        self.add(work, original, 2)
        self.link(renamed, work)
        self.add(work, renamed, 4)
        self.assert_level("renamed", "+4")
        self.add(work, original, 4)
        output = self.screen()
        self.assertIn("renamed          another skill's records", output)
        self.assertNotRegex(output, r"renamed +\+")

    def test_link_hint_uses_the_selected_map_path(self):
        skill = self.skill("trial")
        output = self.screen()
        self.assertIn("To link a skill to its work folder, edit ~/.config/skill-tempering/tree.json.", output)
        self.assertLess(output.index("  1. trial"), output.index("To link a skill to its work folder"))
        alternate = self.home / "custom.json"
        dump(alternate, {})
        output = self.screen("--map", alternate, "--lang", "ko")
        self.assertIn("~/custom.json", output)
        self.assertIn("README", output)
        self.link(skill, self.work())
        self.assertNotIn("To link a skill to its work folder", self.screen())

    def test_links_and_duplicate_folder_names(self):
        real = self.skill("repeat", self.root / "real")
        extra = self.home / "extra"
        extra.mkdir()
        alias = extra / "linked"
        alias.symlink_to(real, target_is_directory=True)
        (extra / "broken").symlink_to(extra / "missing")
        (extra / "loop").symlink_to(extra / "loop")
        agents = self.home / ".agents/skills"
        other = self.skill("repeat", agents)
        first = agents / "first"
        first.symlink_to(real, target_is_directory=True)
        work = self.work()
        self.add(work, real, 2)
        dump(self.map, {"skills": {str(alias): {"branch": "data", "work": str(work)},
                                  str(other): {"branch": "code"}, "repeat": {"branch": "design"}}})
        output = self.screen("--dir", extra, "--dir", extra, "--all")
        self.assertIn("2 skills", output)
        self.assertIn("Broken skill links: 2", output)
        self.assertIn("first            +2", output)
        self.assertIn("repeat           +0", output)
        self.assertIn("~/extra/linked", output)
        self.assertIn("~/.agents/skills/first", output)
        self.assertIn("~/.agents/skills/repeat", output)
        self.assertNotIn("Design", output)

    def test_jobs_overrides_new_unknown_broken_and_no_job(self):
        self.skill("notes", self.cwd / ".claude/skills")
        self.skill("metrics")
        links = {"notes": {"branch": "writing"}, "metrics": {"branch": "data"}}
        dump(self.map, {"skills": links})
        self.assertIn("No job · Apprentice", self.screen())
        user = {
            "my_jobs": ["lawyer", "scribe", "lost", "broken"],
            "jobs": {"lawyer": {"name": {"en": "Lawyer"}, "branches": ["law", "writing"]},
                     "scribe": {"name": {"ko": "편집자"}, "branches": ["data", "missing"]},
                     "lost": {"name": {"en": "Lost"}, "branches": ["nowhere"]},
                     "broken": {"name": 4, "branches": ["writing"]}},
            "branches": {"law": {"en": "Law"}, "data": {"en": "Metrics"}},
            "skills": links,
        }
        dump(self.map, user)
        output = self.screen()
        self.assertIn("Lawyer + 편집자 · Apprentice", output)
        self.assertLess(output.index("Writing"), output.index("Metrics"))
        self.assertIn('unknown branches for job "scribe" in tree.json (missing)', output)
        self.assertIn('Skipped: job "lost" in tree.json - no known branch (nowhere)', output)
        self.assertIn('Skipped: job "broken" in tree.json.', output)
        self.assertIn("Strengthen next (Lawyer + 편집자 branches first,", output)
        user["my_jobs"] = ["ceo", "teacher"]
        user["titles"] = [{"at": 0, "name": {"ko": "첫 단계"}}]
        dump(self.map, user)
        self.assertIn("CEO + 교사 · 첫 단계", self.screen("--lang", "ko"))
        user["titles"] = [{"at": 1, "name": {"en": "Invalid"}}]
        dump(self.map, user)
        self.assertIn("견습", self.screen("--lang", "ko"))
        write(self.map, "not JSON")
        output = self.screen()
        self.assertIn("Could not read tree.json. Using defaults.", output)
        self.assertIn("No job · Apprentice", output)
        self.assertIn("Unassigned", output)
        alternate = self.root / "alternate.json"
        dump(alternate, {"my_jobs": ["smith"]})
        self.assertIn("Smith · Apprentice", self.screen("--map", alternate))

    def test_many_skills_branch_all_and_width(self):
        for i in range(21):
            self.skill(f"plain-{i:02}")
        skill, work = self.skill("checked"), self.work()
        self.add(work, skill, 2)
        self.add(work, skill, 4)
        long_name = "wide-" + "한글" * 28
        self.skill(long_name + "\x1b")
        dump(self.map, {"skills": {"checked": {"work": str(work), "branch": "writing"},
                                  "plain-00": {"branch": "writing"}}})
        output = self.screen()
        self.assertIn("23 skills · 1 measured", output)
        self.assertIn("Measured skills", output)
        self.assertIn("22 unmeasured skills are collapsed.", output)
        self.assertIn("checked", output)
        self.assertNotRegex(output, r"plain-01 +\+0")
        output = self.screen("--lang", "ko", "--branch", "글쓰기")
        self.assertIn("└─ 글쓰기", output)
        self.assertIn("plain-00", output)
        self.assertNotIn("plain-01", output)
        for lang in ("en", "ko"):
            output = self.screen("--all", "--lang", lang)
            self.assertIn("plain-20", output)
            self.assertIn("wide-한글", output)
            self.assertNotIn("\x1b", output)
            self.assertIn("~/.agents/skills/", output)

    def test_judges_recorded_and_counted_once_for_current_skill(self):
        skill, work = self.skill("trial"), self.work()
        self.link(skill, work)
        self.add(work, skill, 2)
        self.assertNotIn("wizards", self.screen())
        self.add(work, skill, 4, "--judge", "grok", "--judge", "grok",
                 "--judge", "muse-app", "--judge", "unknown")
        self.add(work, skill, 5, "--judge", "gemini", "--judge", "unknown")
        saved = json.loads(self.record(work, 1).read_text())
        self.assertEqual(saved["judges"], ["grok", "grok", "muse-app", "unknown"])
        with (work / "SCORE.tsv").open(newline="") as stream:
            rows = list(csv.reader(stream, delimiter="\t"))
        self.assertEqual(rows[0], HEADER)
        self.assertTrue(all(len(row) == len(HEADER) for row in rows))
        self.assertNotIn("grok", (work / "SCORE.tsv").read_text())
        en = self.assert_level("trial", "+5")
        self.assertEqual(en.count('Unknown judge "unknown".'), 1)
        self.assertRegex(en, r"needs a speed run \(6-1\)\n {39}wizards 2/5 · summons 1")
        self.assertRegex(self.screen("--lang", "ko"), r"속도 재기가 필요 \(6-1\)\n {39}마법사 2/5 · 소환수 1")
        write(work / "CRITERIA.md", CRITERIA_FILLED.replace("done measures", "Speed not needed: small test\n"
                                                                            "Tokens not needed: small test"))
        self.add(work, skill, 7)
        write(work / "STOP.md", "Targets met.\n")
        write(work / "HARDEN.md", "".join(f"## {name}\nDone.\n" for name in
                                        ("Steps", "Gate", "Proof", "Way around", "Operation")))
        self.assertIn("8단계까지 통과 · 마법사 2/5 · 소환수 1", self.assert_level("trial", "+8", "--lang", "ko"))
        self.assertRegex(self.screen(), r"passed all 8 steps\n {39}wizards 2/5 · summons 1")
        write(skill / "SKILL.md", "# Changed\n")
        self.assertNotIn("wizards", self.assert_level("trial", "+8?"))
        self.add(work, skill, 4, "--judge", "grok")
        self.assertIn("wizards 1/5", self.screen())

    def test_broken_records_are_local_to_one_skill(self):
        self.skill("good")
        bad = self.skill("bad")
        work = self.work()
        self.add(work, bad, 2)
        dump(self.map, {"skills": {bad.name: {"work": str(work)}}})
        for content in ("[", "{}", '{"judges":[{}]}', "[" * 1500):
            with self.subTest(content=content[:20]):
                write(self.record(work, 0), content)
                output = self.screen(code=1)
                self.assertIn("bad              could not read records", output)
                self.assertIn("good             +0", output)
        self.assertIn("기록을 읽지 못함", self.screen("--lang", "ko", code=1))
        self.record(work, 0).unlink()
        self.record(work, 0).symlink_to(self.record(work, 0))
        self.assertIn("could not read records", self.screen(code=1))
        self.assertIn("could not read records", self.screen("--branch", "writing", code=1))

    def test_work_without_score_is_broken_and_other_skills_are_shown(self):
        work = self.work()
        (work / "SCORE.tsv").unlink()
        self.link(self.skill("bad"), work)
        self.skill("good")
        output = self.screen(code=1)
        self.assertIn("bad              could not read records", output)
        self.assertIn("good             +0", output)

    def test_broken_record_is_shown_on_folded_screen(self):
        work = self.work()
        skill = self.skill("broken-run")
        self.link(skill, work)
        self.add(work, skill, 2)
        self.record(work, 0).unlink()
        for i in range(21):
            self.skill(f"plain-{i:02}")
        output = self.screen(code=1)
        self.assertIn("unmeasured skills are collapsed", output)
        self.assertIn("broken-run       could not read records", output)

    def test_read_only_through_symlinked_install_and_bad_catalog(self):
        copy = self.root / "package"
        for rel in ("scripts/temper.py", "scripts/skill_tree.py", "jobs.json"):
            dest = copy / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, dest)
        link = self.home / ".claude/skills/skill-tempering"
        link.parent.mkdir(parents=True)
        link.symlink_to(copy, target_is_directory=True)
        write(copy / "SKILL.md", "# Test install\n")
        self.script = link / "scripts/temper.py"
        work = self.work()
        self.add(work, copy, 2, "--judge", "claude")
        dump(self.map, {"skills": {link.name: {"work": str(work)}}, "my_jobs": ["scribe"]})
        before = snapshot(self.root)
        output = self.screen("--all", "--lang", "ko")
        self.assertIn("기록관", output)
        self.assertIn("마법사 1/5", output)
        self.assertEqual(before, snapshot(self.root))
        for content in ("[]", "{" * 1500, '{"judges":{"x":{"kind":[]}},"titles":[{}]}'):
            write(copy / "jobs.json", content)
            before = snapshot(self.root)
            self.assertIn("Skill tree", self.screen())
            self.assertEqual(before, snapshot(self.root))


if __name__ == "__main__":
    unittest.main()
