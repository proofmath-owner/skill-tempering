import contextlib
import csv
import hashlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPER = os.path.join(ROOT, "scripts", "temper.py")
_spec = importlib.util.spec_from_file_location("temper_mod", TEMPER)
_temper = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_temper)
HEADER = ["step", "loop", "skill", "set", "set_fingerprint",
          "correct", "total", "false_passes", "defects",
          "seconds", "tokens", "tokens_how", "calls", "cost_usd",
          "verdict", "regressed_items", "time", "change", "note"]


def run(*args):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            _temper.main(list(args))
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else 0
    return types.SimpleNamespace(returncode=code, stdout=out.getvalue(),
                                 stderr=err.getvalue())


def write(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)


def read_score(work):
    with open(os.path.join(work, "SCORE.tsv"), encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


CRITERIA_FILLED = """## 1. Request
done request
## 2. What counts as correct
done correct
## 3. Measures
done measures
## 4. Test set
done set
## 5. When to stop
done stop
## 6. Do not touch
done keep
## 7. Open questions
none
"""


def make_skill(base):
    d = os.path.join(base, "skill")
    write(os.path.join(d, "SKILL.md"), "# skill\n")
    return d


def make_minimal_set(work, version="v1", set_name="t"):
    ts = os.path.join(work, "testset")
    write(os.path.join(ts, "c1", "notes.txt"), "notes one\n")
    write(os.path.join(ts, "c1", "expected.json"), "[]\n")
    write(os.path.join(ts, "t1", "notes.txt"), "notes two\n")
    write(os.path.join(ts, "t1", "expected.json"), "[]\n")
    write(os.path.join(ts, "t1", "planted.json"), "[1]\n")
    manifest = {
        "set": set_name, "version": version,
        "items": [
            {"id": "c1", "kind": "case", "difficulty": "easy",
             "input": "c1/notes.txt", "expected": "c1/expected.json",
             "why": "why one"},
            {"id": "t1", "kind": "trap", "difficulty": "hard",
             "input": "t1/notes.txt", "expected": "t1/expected.json",
             "answer": "t1/planted.json", "why": "why two"},
        ],
    }
    write(os.path.join(ts, "manifest.json"), json.dumps(manifest, indent=2) + "\n")


def results_file(base, mapping):
    p = os.path.join(base, "res.json")
    write(p, json.dumps(mapping))
    return p


class TemperTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.work = os.path.join(self.tmp, "work")
        self.skill = make_skill(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def init_work(self, set_name="t"):
        r = run("init", self.work, "--set", set_name)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r

    def test_init_bad_set_name(self):
        r = run("init", os.path.join(self.tmp, "w2"), "--set", "Bad_Name!")
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr.strip())

    def test_init_never_overwrites(self):
        self.init_work()
        r = run("init", self.work, "--set", "t")
        self.assertEqual(r.returncode, 2)

    def test_init_layout(self):
        self.init_work()
        crit = Path(self.work, "CRITERIA.md").read_text(encoding="utf-8")
        for h in ["## 1. Request", "## 2. What counts as correct",
                  "## 3. Measures", "## 4. Test set",
                  "## 5. When to stop", "## 6. Do not touch",
                  "## 7. Open questions"]:
            self.assertIn(h, crit)
        self.assertIn("TODO", crit)
        man = json.loads(Path(self.work, "testset", "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(man["version"], "v1")
        self.assertEqual(man["items"], [])
        with open(os.path.join(self.work, "SCORE.tsv"), encoding="utf-8") as f:
            self.assertEqual(f.readline().rstrip("\n").split("\t"), HEADER)

    def test_seal_needs_trap(self):
        self.init_work()
        ts = os.path.join(self.work, "testset")
        write(os.path.join(ts, "c1", "notes.txt"), "x\n")
        write(os.path.join(ts, "c1", "expected.json"), "[]\n")
        write(os.path.join(ts, "manifest.json"), json.dumps({
            "set": "t", "version": "v1",
            "items": [{"id": "c1", "kind": "case", "difficulty": "hard",
                       "input": "c1/notes.txt", "expected": "c1/expected.json",
                       "why": "w"}]}) + "\n")
        r = run("seal", self.work)
        self.assertEqual(r.returncode, 2)

    def test_seal_needs_non_easy(self):
        self.init_work()
        make_minimal_set(self.work)
        man_path = os.path.join(self.work, "testset", "manifest.json")
        man = json.loads(Path(man_path).read_text(encoding="utf-8"))
        for it in man["items"]:
            it["difficulty"] = "easy"
        write(man_path, json.dumps(man, indent=2))
        r = run("seal", self.work)
        self.assertEqual(r.returncode, 2)

    def test_seal_duplicate_id_missing_file_escape_answer(self):
        self.init_work()
        make_minimal_set(self.work)
        man_path = os.path.join(self.work, "testset", "manifest.json")
        base = json.loads(Path(man_path).read_text(encoding="utf-8"))
        # duplicate id
        dup = dict(base)
        dup["items"] = base["items"] + [dict(base["items"][0])]
        write(man_path, json.dumps(dup, indent=2))
        self.assertEqual(run("seal", self.work).returncode, 2)
        # missing file
        miss = dict(base)
        miss["items"] = [dict(base["items"][0], input="nope.txt")] + base["items"][1:]
        write(man_path, json.dumps(miss, indent=2))
        self.assertEqual(run("seal", self.work).returncode, 2)
        # path escape
        esc = dict(base)
        esc["items"] = [dict(base["items"][0], input="../out.txt")] + base["items"][1:]
        write(man_path, json.dumps(esc, indent=2))
        self.assertEqual(run("seal", self.work).returncode, 2)
        # answer on a case
        ans = dict(base)
        ans["items"] = [dict(base["items"][0], answer="c1/expected.json")] + base["items"][1:]
        write(man_path, json.dumps(ans, indent=2))
        self.assertEqual(run("seal", self.work).returncode, 2)

    def test_seal_check_roundtrip_and_noop(self):
        self.init_work()
        make_minimal_set(self.work)
        r = run("seal", self.work)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("t@v1", r.stdout)
        r2 = run("seal", self.work)
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(r.stdout, r2.stdout)
        r3 = run("check", self.work)
        self.assertEqual(r3.returncode, 0)
        self.assertTrue(os.path.isdir(
            os.path.join(self.work, "archive", "t@v1")))

    def test_trailing_newline_in_set_name_version_or_id(self):
        self.assertEqual(run("init", self.work, "--set", "t\n").returncode, 2)
        self.sealed()
        for field, value in (("set", "t"), ("version", "v2"), ("id", "c1")):
            with self.subTest(field=field):
                make_minimal_set(self.work, version="v2")
                def add_newline(doc):
                    target = doc["items"][0] if field == "id" else doc
                    target[field] = value + "\n"
                self.edit_manifest(add_newline)
                result = run("seal", self.work)
                self.assertEqual(result.returncode, 2)
                self.assertIn("valid id" if field == "id" else "set name or version", result.stderr)

    def test_seal_changed_without_bump_refused_then_bump_archives(self):
        self.init_work()
        make_minimal_set(self.work)
        self.assertEqual(run("seal", self.work).returncode, 0)
        with open(os.path.join(self.work, "testset", "c1", "notes.txt"), "a",
                  encoding="utf-8") as f:
            f.write("more\n")
        r = run("seal", self.work)
        self.assertEqual(r.returncode, 2)
        self.assertEqual(run("check", self.work).returncode, 1)
        man_path = os.path.join(self.work, "testset", "manifest.json")
        man = json.loads(Path(man_path).read_text(encoding="utf-8"))
        man["version"] = "v2"
        write(man_path, json.dumps(man, indent=2))
        r2 = run("seal", self.work)
        self.assertEqual(r2.returncode, 0, r2.stderr)
        self.assertIn("t@v2", r2.stdout)
        self.assertTrue(os.path.isdir(os.path.join(self.work, "archive", "t@v1")))
        self.assertTrue(os.path.isdir(os.path.join(self.work, "archive", "t@v2")))
        self.assertEqual(run("check", self.work).returncode, 0)

    def test_check_missing_and_extra(self):
        self.init_work()
        make_minimal_set(self.work)
        self.assertEqual(run("seal", self.work).returncode, 0)
        os.remove(os.path.join(self.work, "testset", "c1", "notes.txt"))
        r = run("check", self.work)
        self.assertEqual(r.returncode, 1)
        write(os.path.join(self.work, "testset", "c1", "notes.txt"), "notes one\n")
        write(os.path.join(self.work, "testset", "extra.txt"), "junk\n")
        r2 = run("check", self.work)
        self.assertEqual(r2.returncode, 1)

    def test_check_unsealed(self):
        self.init_work()
        make_minimal_set(self.work)
        self.assertEqual(run("check", self.work).returncode, 1)

    def test_export_leak_and_gates(self):
        self.init_work()
        make_minimal_set(self.work)
        self.assertEqual(run("seal", self.work).returncode, 0)
        out = os.path.join(self.tmp, "out")
        self.assertEqual(run("export", self.work, out).returncode, 0)
        self.assertEqual(Path(out, "c1/notes.txt").read_bytes(),
                         Path(self.work, "testset/c1/notes.txt").read_bytes())
        # trap with planted answer is not exported
        self.assertFalse(os.path.exists(os.path.join(out, "t1")))
        blob = ""
        for dirpath, _, files in os.walk(out):
            for fn in files:
                blob += Path(dirpath, fn).read_text(encoding="utf-8")
        self.assertNotIn("expected", blob)
        self.assertNotIn("planted", blob)
        # non-empty OUT refused
        self.assertEqual(run("export", self.work, out).returncode, 2)
        # OUT inside WORK refused
        self.assertEqual(
            run("export", self.work, os.path.join(self.work, "o")).returncode, 2)

    def test_export_runs_check_first(self):
        self.init_work()
        make_minimal_set(self.work)
        self.assertEqual(run("seal", self.work).returncode, 0)
        with open(os.path.join(self.work, "testset", "c1", "notes.txt"), "a",
                  encoding="utf-8") as f:
            f.write("x\n")
        out = os.path.join(self.tmp, "o2")
        r = run("export", self.work, out)
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(out))

    def test_export_refuses_out_with_only_junk(self):
        self.sealed()
        out = Path(self.tmp, "out")
        write(out / "junk", "keep\n")
        result = run("export", self.work, str(out))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stderr.strip(), "Choose a fresh or empty OUT folder.")
        self.assertEqual(list(out.iterdir()), [out / "junk"])

    def test_path_guards_reject_case_aliases(self):
        self.sealed()
        work_alias = os.path.join(self.tmp, "WORK")
        if not os.path.exists(work_alias):
            self.skipTest("filesystem is case-sensitive")
        result = run("export", self.work, os.path.join(work_alias, "out"))
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside WORK", result.stderr)

        # The work folder is a child of the skill directory under either spelling.
        outer = Path(self.tmp, "parent")
        outer.mkdir()
        nested_work = shutil.move(self.work, outer)
        result = run("add", nested_work, "--step", "2", "--skill", str(outer.with_name("PARENT")),
                     "--defects", "0", "--real", "first", "--correct", "1", "--total", "1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside SKILL_DIR", result.stderr)

    def sealed(self):
        self.init_work()
        make_minimal_set(self.work)
        write(os.path.join(self.work, "CRITERIA.md"), CRITERIA_FILLED)
        self.assertEqual(run("seal", self.work).returncode, 0)
        return run("check", self.work)

    def test_add_refuses_work_inside_skill_dir(self):
        inner = os.path.join(self.skill, "inner")
        self.assertEqual(run("init", inner, "--set", "t").returncode, 0)
        result = run("add", inner, "--step", "2", "--skill", self.skill,
                     "--defects", "0", "--real", "first", "--correct", "1", "--total", "1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("outside SKILL_DIR", result.stderr)

    def test_add_refusals(self):
        self.sealed()
        res = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        # step 2 needs --real
        self.assertEqual(
            run("add", self.work, "--step", "2", "--skill", self.skill,
                "--defects", "0", "--results", res).returncode, 2)
        self.assertEqual(self.record("2", real="first").returncode, 0)
        # step 4 needs --results
        self.assertEqual(
            run("add", self.work, "--step", "4", "--skill", self.skill,
                "--defects", "0", "--real", "n",
                "--correct", "1", "--total", "1").returncode, 2)
        # 6-1 needs seconds
        self.assertEqual(
            run("add", self.work, "--step", "6-1", "--skill", self.skill,
                "--defects", "0", "--results", res).returncode, 2)
        # 6-2 needs tokens
        self.assertEqual(self.record("5", results=res, tokens=100, tokens_how="measured").returncode, 0)
        missing_tokens = self.record("6-2", results=res)
        self.assertEqual(missing_tokens.returncode, 2)
        self.assertIn("Supply --tokens at step 6-2", missing_tokens.stderr)
        # tokens and tokens-how come together
        self.assertEqual(
            run("add", self.work, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", res,
                "--tokens", "10").returncode, 2)
        # results must cover all ids
        bad = results_file(self.tmp, {"c1": "pass"})
        self.assertEqual(
            run("add", self.work, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", bad).returncode, 2)
        # tabs refused
        self.assertEqual(
            run("add", self.work, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", res,
                "--note", "a\tb").returncode, 2)
        # WORK inside SKILL_DIR refused
        inner = os.path.join(self.skill, "inner")
        os.makedirs(inner, exist_ok=True)
        self.assertEqual(
            run("add", inner, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", res).returncode, 2)
        # steps 1,3,8 refused by argparse
        self.assertEqual(
            run("add", self.work, "--step", "3", "--skill", self.skill,
                "--defects", "0", "--results", res).returncode, 2)

    def test_add_step2_once_and_real_verdict(self):
        self.sealed()
        r = run("add", self.work, "--step", "2", "--skill", self.skill,
                "--defects", "1", "--real", "shop",
                "--correct", "1", "--total", "2")
        self.assertEqual(r.returncode, 0)
        rows = read_score(self.work)
        self.assertEqual(rows[-1]["loop"], "0")
        self.assertEqual(rows[-1]["set"], "real:shop")
        self.assertEqual(rows[-1]["set_fingerprint"], "-")
        self.assertEqual(rows[-1]["verdict"], "-")
        self.assertEqual(rows[-1]["defects"], "1")
        self.assertEqual(rows[-1]["false_passes"], "")
        r2 = run("add", self.work, "--step", "2", "--skill", self.skill,
                 "--defects", "0", "--real", "shop2",
                 "--correct", "2", "--total", "2")
        self.assertEqual(r2.returncode, 2)  # step 2 exists once

    def test_add_scores_and_regression_by_item(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "base", "--correct", "1", "--total", "1")
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        r = run("add", self.work, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", good,
                "--tokens", "100", "--tokens-how", "measured")
        self.assertEqual(r.returncode, 0)
        rows = read_score(self.work)
        self.assertEqual(rows[-1]["correct"], "1")
        self.assertEqual(rows[-1]["set"], "t@v1")
        self.assertEqual(rows[-1]["false_passes"], "0")
        self.assertEqual(rows[-1]["verdict"], "ok")
        # same score total but the good item broke is not possible with one
        # case; use changed-set variant below with two cases instead
        bad = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        r2 = run("add", self.work, "--step", "5", "--skill", self.skill,
                 "--defects", "1", "--results", bad)
        self.assertEqual(r2.returncode, 1)
        self.assertIn("compared with loop 1: 1/1", r2.stdout)
        rows2 = read_score(self.work)
        self.assertEqual(rows2[-1]["verdict"], "regressed")
        self.assertIn("c1", rows2[-1]["regressed_items"])

    def test_regression_same_score_different_item(self):
        self.init_work()
        ts = os.path.join(self.work, "testset")
        for cid in ("c1", "c2"):
            write(os.path.join(ts, cid, "notes.txt"), "n\n")
            write(os.path.join(ts, cid, "expected.json"), "[]\n")
        write(os.path.join(ts, "t1", "notes.txt"), "n\n")
        write(os.path.join(ts, "t1", "expected.json"), "[]\n")
        write(os.path.join(ts, "t1", "planted.json"), "[1]\n")
        write(os.path.join(ts, "manifest.json"), json.dumps({
            "set": "t", "version": "v1",
            "items": [
                {"id": "c1", "kind": "case", "difficulty": "easy",
                 "input": "c1/notes.txt", "expected": "c1/expected.json", "why": "w"},
                {"id": "c2", "kind": "case", "difficulty": "hard",
                 "input": "c2/notes.txt", "expected": "c2/expected.json", "why": "w"},
                {"id": "t1", "kind": "trap", "difficulty": "hard",
                 "input": "t1/notes.txt", "expected": "t1/expected.json",
                 "answer": "t1/planted.json", "why": "w"}]}) + "\n")
        write(os.path.join(self.work, "CRITERIA.md"), CRITERIA_FILLED)
        self.assertEqual(run("seal", self.work).returncode, 0)
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        first = results_file(self.tmp, {"c1": "pass", "c2": "fail", "t1": "fail"})
        self.assertEqual(run(
            "add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "0", "--results", first, "--note", "allowed misses: one case").returncode, 0)
        second = results_file(self.tmp, {"c1": "fail", "c2": "pass", "t1": "fail"})
        r = run("add", self.work, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", second, "--note", "allowed misses: one case")
        self.assertEqual(r.returncode, 1)  # 1/2 both times, but c1 broke
        rows = read_score(self.work)
        self.assertEqual(rows[-1]["verdict"], "regressed")
        self.assertIn("c1", rows[-1]["regressed_items"])

    def test_add_changed_set_refused(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        with open(os.path.join(self.work, "testset", "c1", "notes.txt"), "a",
                  encoding="utf-8") as f:
            f.write("drift\n")
        r = run("add", self.work, "--step", "5", "--skill", self.skill,
                "--defects", "0", "--results", good)
        self.assertEqual(r.returncode, 2)

    def test_add_refuses_duplicate_results_keys(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        results = Path(self.tmp, "results.json")
        write(results, '{"c1":"fail","c1":"pass","t1":"fail"}')
        result = self.record("4", results=results)
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate JSON keys", result.stderr)
        self.assertEqual([row["step"] for row in read_score(self.work)], ["2"])

    def test_add_62_baseline_and_note(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        self.assertEqual(self.record("4").returncode, 0)
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace(
            "done measures", "Speed not needed: practice"))
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        # no baseline yet
        r = run("add", self.work, "--step", "6-2", "--skill", self.skill,
                "--defects", "0", "--results", good,
                "--tokens", "50", "--tokens-how", "measured")
        self.assertEqual(r.returncode, 2)
        self.assertEqual(run(
            "add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "0", "--results", good,
            "--tokens", "100", "--tokens-how", "measured").returncode, 0)
        # lower is fine without note
        good2 = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        self.assertEqual(run(
            "add", self.work, "--step", "6-2", "--skill", self.skill,
            "--defects", "0", "--results", good2,
            "--tokens", "90", "--tokens-how", "measured").returncode, 0)
        # not lower needs proper note
        good3 = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        r2 = run("add", self.work, "--step", "6-2", "--skill", self.skill,
                 "--defects", "0", "--results", good3,
                 "--tokens", "120", "--tokens-how", "measured")
        self.assertEqual(r2.returncode, 2)
        r3 = run("add", self.work, "--step", "6-2", "--skill", self.skill,
                 "--defects", "0", "--results", good3,
                 "--tokens", "120", "--tokens-how", "measured",
                 "--note", "not reduced: tried batching and it failed because x")
        self.assertEqual(r3.returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def gate_ready(self, target, skill=False):
        args = ["gate", self.work, "--to", target]
        if skill:
            args += ["--skill", self.skill]
        return run(*args)

    def test_zero_of_eight_needs_defects_or_a_reason_at_add_and_gate(self):
        self.sealed()
        self.edit_manifest(lambda doc: doc.update(version="v2", items=doc["items"] + [
            dict(doc["items"][0], id=f"c{i}") for i in range(2, 9)
        ]))
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(self.record("2", real="first").returncode, 0)
        bad = results_file(self.tmp, dict(t1="fail", **{f"c{i}": "fail" for i in range(1, 9)}))
        refused = self.record("4", results=bad)
        self.assertEqual(refused.returncode, 2)
        self.assertIn("--defects", refused.stderr)
        self.assertIn("allowed misses: ", refused.stderr)
        self.assertEqual(len(read_score(self.work)), 1)

        self.assertEqual(self.record("4", results=bad, defects=1).returncode, 0)
        score = Path(self.work, "SCORE.tsv")
        rows = read_score(self.work)
        self.assertEqual((rows[-1]["correct"], rows[-1]["total"]), ("0", "8"))
        rows[-1]["defects"] = "0"
        with score.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=HEADER, delimiter="\t")
            writer.writeheader()
            writer.writerows(rows)
        self.assertEqual(self.gate_ready("5").returncode, 1)
        self.assertEqual(self.record("4", results=bad, note="allowed misses: trial goal").returncode, 0)
        self.assertEqual(self.gate_ready("5").returncode, 0)

    def test_fixed_set_notes_and_noisy_measurements(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        false_pass = results_file(self.tmp, {"c1": "pass", "t1": "pass"})
        self.assertEqual(self.record("4", results=false_pass).returncode, 2)
        self.assertEqual(self.record("4", results=false_pass, note="allowed misses: noise").returncode, 0)
        self.assertEqual(self.gate_ready("5").returncode, 1)
        self.assertEqual(self.record("4").returncode, 0)

        miss = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        self.assertEqual(self.record("5", results=miss, tokens=100, tokens_how="estimate").returncode, 2)
        self.assertEqual(self.record("5", tokens=100, tokens_how="estimate").returncode, 0)
        miss = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        self.assertEqual(self.record("6-1", results=miss, seconds=10).returncode, 2)
        self.assertEqual(self.record("6-1", results=miss, seconds=10, defects=1).returncode, 1)
        options = dict(results=miss, tokens=100, tokens_how="estimate")
        for note in ("", "not reduced: same overhead", "allowed misses: noise",
                     "allowed misses: | not reduced: same overhead",
                     "allowed misses: noise | not reduced: "):
            with self.subTest(note=note):
                self.assertEqual(self.record("6-2", note=note, **options).returncode, 2)
        self.assertEqual(self.record("6-2", defects=1, note="not reduced: same overhead",
                                     **options).returncode, 1)
        both = "allowed misses: noise | not reduced: same overhead"
        self.assertEqual(self.record("6-2", note=both, **options).returncode, 1)
        rows = read_score(self.work)
        self.assertEqual([row["defects"] for row in rows[-3:]], ["1", "1", "0"])
        self.assertEqual(rows[-1]["note"], both)
        self.assertEqual(rows[-1]["verdict"], "regressed")

    def test_gate_checks_section_two_of_latest_fixed_set_run(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        self.assertEqual(self.record("7", real="aside").returncode, 0)
        work = Path(self.work)
        latest = work / "runs/loop-002.json"
        record = json.loads(latest.read_text(encoding="utf-8"))
        self.assertEqual(record["criteria_sha256"], hashlib.sha256(b"done correct\n").hexdigest())
        self.assertEqual(self.gate_ready("6").returncode, 0)

        criteria = work / "CRITERIA.md"
        outside = CRITERIA_FILLED.replace("done set", "more about the set")
        write(criteria, outside)
        self.assertEqual(self.gate_ready("6").returncode, 0)
        write(criteria, outside.replace("done correct", "new rule"))
        self.assertEqual(run("check", self.work).returncode, 0)
        for target in ("5", "6", "7", "8", "done"):
            with self.subTest(target=target):
                changed = self.gate_ready(target, skill=target in ("8", "done"))
                self.assertEqual(changed.returncode, 1)
                self.assertIn("section 2 changed", changed.stdout)
                self.assertIn("Bump the manifest version, reseal, and run step 4 again.", changed.stdout)

        write(criteria, outside)
        del record["criteria_sha256"]
        write(latest, json.dumps(record))
        missing = self.gate_ready("5")
        self.assertEqual(missing.returncode, 1)
        self.assertIn("missing criteria_sha256", missing.stdout)
        self.assertIn("run step 4 again", missing.stdout)

        write(criteria, outside.replace("done correct", "new rule"))
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(self.gate_ready("5").returncode, 1)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.gate_ready("5").returncode, 0)

    def test_add_refuses_changed_section_two_until_resealed(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace("done correct", "new rule"))
        result = self.record("4")
        self.assertEqual(result.returncode, 2)
        self.assertIn("section 2 changed", result.stderr)
        self.assertIn("Bump the manifest version, reseal, and run step 4 again.", result.stderr)
        self.assertEqual(len(read_score(self.work)), 2)
        self.assertFalse(Path(self.work, "runs/loop-002.json").exists())
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)

    def test_chain_and_add_check_an_older_section_two(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        old = Path(self.work, "runs/loop-001.json")
        record = json.loads(old.read_text(encoding="utf-8"))
        record["criteria_sha256"] = hashlib.sha256(b"old rule\n").hexdigest()
        write(old, json.dumps(record))
        for target in ("5", "6"):
            with self.subTest(target=target):
                result = self.gate_ready(target)
                self.assertEqual(result.returncode, 1)
                self.assertIn("section 2 changed", result.stdout)
        self.assertEqual(self.record("4").returncode, 2)

    def test_section_two_line_endings_do_not_change_hash(self):
        self.sealed()
        criteria = Path(self.work, "CRITERIA.md")
        criteria.write_bytes(CRITERIA_FILLED.encode("utf-8"))
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        criteria.write_bytes(CRITERIA_FILLED.replace("\n", "\r\n").encode("utf-8"))
        self.assertEqual(self.gate_ready("5").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        hashes = [json.loads(path.read_text(encoding="utf-8"))["criteria_sha256"]
                  for path in Path(self.work, "runs").glob("loop-00[12].json")]
        self.assertEqual(hashes, [hashlib.sha256(b"done correct\n").hexdigest()] * 2)

    def test_gate_accepts_both_notes_on_a_clean_token_row(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        miss = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        allowed = dict(results=miss, note="allowed misses: trial goal")
        self.assertEqual(self.record("4", **allowed).returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="estimate", **allowed).returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10, **allowed).returncode, 0)
        both = "allowed misses: trial goal | not reduced: fixed overhead"
        self.assertEqual(self.record("6-2", results=miss, seconds=10, tokens=100, tokens_how="estimate",
                                     note=both).returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def test_gate_to2(self):
        self.init_work()
        make_minimal_set(self.work)
        self.assertEqual(self.gate_ready("2").returncode, 1)
        write(os.path.join(self.work, "CRITERIA.md"), CRITERIA_FILLED)
        self.assertEqual(self.gate_ready("2").returncode, 0)

    def test_gate_to3_to4_need_step2(self):
        self.sealed()
        self.assertEqual(self.gate_ready("3").returncode, 1)
        self.assertEqual(self.gate_ready("4").returncode, 1)
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.gate_ready("3").returncode, 0)
        self.assertEqual(self.gate_ready("4").returncode, 0)

    def test_gate_to5(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        self.assertEqual(self.gate_ready("5").returncode, 1)
        bad = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        run("add", self.work, "--step", "4", "--skill", self.skill,
            "--defects", "1", "--results", bad)
        self.assertEqual(self.gate_ready("5").returncode, 1)
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        self.assertEqual(run(
            "add", self.work, "--step", "4", "--skill", self.skill,
            "--defects", "0", "--results", good).returncode, 0)
        self.assertEqual(self.gate_ready("5").returncode, 0)

    def test_gate_to4_requires_an_intact_seal(self):
        self.init_work()
        make_minimal_set(self.work)
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED)
        self.assertEqual(self.record("2", real="first").returncode, 0)
        unsealed = self.gate_ready("4")
        self.assertEqual(unsealed.returncode, 1)
        self.assertIn("Set unsealed", unsealed.stdout)
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(self.gate_ready("4").returncode, 0)
        write(Path(self.work, "testset/c1/notes.txt"), "changed notes\n")
        broken = self.gate_ready("4")
        self.assertEqual(broken.returncode, 1)
        self.assertIn("changed c1/notes.txt", broken.stdout)

    def test_gate_to6(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        run("add", self.work, "--step", "4", "--skill", self.skill,
            "--defects", "0", "--results", good)
        self.assertEqual(self.gate_ready("6").returncode, 1)
        run("add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "0", "--results", good)
        self.assertEqual(self.gate_ready("6").returncode, 0)
        bad = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        run("add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "1", "--results", bad)
        self.assertEqual(self.gate_ready("6").returncode, 1)

    def test_gate_to6_needs_same_skill_at_steps_four_and_five(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        write(Path(self.skill, "SKILL.md"), "# Changed skill\n")
        self.assertEqual(self.record("5").returncode, 0)
        result = self.gate_ready("6")
        self.assertEqual(result.returncode, 1)
        self.assertIn("same skill", result.stdout)

    def test_gate_to7_skip_and_rows(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        run("add", self.work, "--step", "4", "--skill", self.skill,
            "--defects", "0", "--results", good)
        run("add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "0", "--results", good,
            "--tokens", "100", "--tokens-how", "measured")
        self.assertEqual(self.gate_ready("7").returncode, 1)
        # skip lines satisfy the gate
        crit = Path(self.work, "CRITERIA.md").read_text(encoding="utf-8")
        crit = crit.replace("done measures",
                            "done measures\nSpeed not needed: single user\nTokens not needed: tiny")
        write(os.path.join(self.work, "CRITERIA.md"), crit)
        self.assertEqual(self.gate_ready("7").returncode, 0)
        self.assertIn("marked as skipped", self.record("6-1", seconds=10).stderr)
        self.assertIn("marked as skipped", self.record("6-2", tokens=90, tokens_how="measured").stderr)

    def test_gate_to7_rows_and_slower_rule(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        run("add", self.work, "--step", "4", "--skill", self.skill,
            "--defects", "0", "--results", good)
        run("add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "0", "--results", good,
            "--tokens", "100", "--tokens-how", "measured")
        self.assertEqual(self.gate_ready("7").returncode, 1)
        run("add", self.work, "--step", "6-1", "--skill", self.skill,
            "--defects", "0", "--results", good, "--seconds", "10")
        self.assertEqual(self.gate_ready("7").returncode, 1)
        run("add", self.work, "--step", "6-2", "--skill", self.skill,
            "--defects", "0", "--results", good,
            "--tokens", "5", "--tokens-how", "measured",
            "--seconds", "12")
        # 12s is 20% slower than 10s, so a later 6-1 is needed
        self.assertEqual(self.gate_ready("7").returncode, 1)
        run("add", self.work, "--step", "6-1", "--skill", self.skill,
            "--defects", "0", "--results", good, "--seconds", "9")
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def test_gate_rejects_skipped_parts_with_rows(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="measured").returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.record("6-2", seconds=10, tokens=90, tokens_how="measured").returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

        criteria = Path(self.work, "CRITERIA.md")
        write(criteria, CRITERIA_FILLED.replace(
            "done measures", "Speed not needed: single user\nTokens not needed: tiny task"))
        result = self.gate_ready("7")
        self.assertEqual(result.returncode, 1)
        for step in ("6-1", "6-2"):
            self.assertIn(f"step {step} has rows on the current set", result.stdout)

    def test_gate_to8_and_done_and_skill(self):
        self.sealed()
        run("add", self.work, "--step", "2", "--skill", self.skill,
            "--defects", "0", "--real", "b", "--correct", "1", "--total", "1")
        good = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        run("add", self.work, "--step", "4", "--skill", self.skill,
            "--defects", "0", "--results", good)
        run("add", self.work, "--step", "5", "--skill", self.skill,
            "--defects", "0", "--results", good)
        crit = Path(self.work, "CRITERIA.md").read_text(encoding="utf-8")
        crit = crit.replace("done measures",
                            "done measures\nSpeed not needed: x\nTokens not needed: y")
        write(os.path.join(self.work, "CRITERIA.md"), crit)
        run("add", self.work, "--step", "7", "--skill", self.skill,
            "--defects", "0", "--results", good)
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 1)  # not a real run
        run("add", self.work, "--step", "7", "--skill", self.skill,
            "--defects", "0", "--real", "field",
            "--correct", "2", "--total", "2")
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 1)  # STOP.md missing
        write(os.path.join(self.work, "STOP.md"), "stopped: goal reached\n")
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 0)
        self.assertEqual(self.gate_ready("done", skill=True).returncode, 1)
        write(os.path.join(self.work, "HARDEN.md"),
              "## Steps\ns\n## Gate\ng\n## Proof\np\n## Way around\nw\n## Operation\no\n")
        self.assertEqual(self.gate_ready("done", skill=True).returncode, 0)
        with open(os.path.join(self.skill, "SKILL.md"), "a",
                  encoding="utf-8") as f:
            f.write("change\n")
        for target in ("8", "done"):
            with self.subTest(target=target):
                omitted = self.gate_ready(target)
                self.assertEqual(omitted.returncode, 2)
                self.assertIn("--skill", omitted.stderr)
                checked = self.gate_ready(target, skill=True)
                self.assertEqual(checked.returncode, 1)
                self.assertIn("current skill", checked.stdout)

    def test_show_readable(self):
        self.sealed()
        r = run("show", self.work)
        self.assertEqual(r.returncode, 0)
        self.assertIn("no rows", r.stdout)
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4", change="Record baseline").returncode, 0)
        r2 = run("show", self.work)
        self.assertEqual(r2.returncode, 0)
        self.assertIn("latest", r2.stdout)
        self.assertNotIn("regressed_items", r2.stdout)
        self.assertTrue(r2.stdout.splitlines()[2].endswith("  Record baseline"))

        bad = results_file(self.tmp, {"c1": "fail", "t1": "pass"})
        self.assertEqual(self.record("4", defects=2, results=bad, change="Revise rule").returncode, 1)
        r3 = run("show", self.work)
        self.assertEqual(r3.returncode, 0)
        header, _, baseline, regression, _ = r3.stdout.splitlines()
        self.assertRegex(header, r"regressed_items\s+change$")
        self.assertTrue(baseline.endswith("  Record baseline"))
        self.assertRegex(regression, r"regressed\s+c1,t1\s+Revise rule$")

    def test_gate_eight_checks_each_final_real_run_field(self):
        self.sealed()
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace(
            "done measures", "Speed not needed: x\nTokens not needed: y"))
        write(Path(self.work, "STOP.md"), "Goal reached.\n")
        for step, options in (("2", {"real": "first"}), ("4", {}), ("5", {}), ("7", {"real": "last"})):
            result = self.record(step, **options)
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 0)

        score = Path(self.work, "SCORE.tsv")
        record = Path(self.work, "runs/loop-003.json")
        lines = score.read_text().splitlines()
        saved = json.loads(record.read_text())
        for field, value in (("step", "5"), ("set", "t@v1"), ("set_fingerprint", "a" * 64)):
            with self.subTest(field=field):
                last = lines[-1].split("\t")
                last[HEADER.index(field)] = value
                write(score, "\n".join([*lines[:-1], "\t".join(last)]) + "\n")
                write(record, json.dumps(dict(saved, **{field: value})))
                result = self.gate_ready("8", skill=True)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn("Record a final real step 7", result.stdout)

    def test_gate_rejects_zero_defect_regression_with_allowed_miss(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        wrong = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        result = self.record("4", results=wrong, note="allowed misses: known bad input")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("regressed c1", result.stdout)
        gate = self.gate_ready("5")
        self.assertEqual(gate.returncode, 1)
        self.assertIn("Record a clean step 4", gate.stdout)

    def test_token_baseline_requires_matching_measurement_method(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="estimate").returncode, 0)
        result = self.record("6-2", tokens=80, tokens_how="measured")
        self.assertEqual(result.returncode, 2)
        self.assertIn("matching --tokens-how", result.stderr)

    def test_show_refuses_wrong_score_header(self):
        self.init_work()
        score = Path(self.work, "SCORE.tsv")
        write(score, score.read_text().replace("step\t", "phase\t", 1))
        result = run("show", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Restore the SCORE.tsv header", result.stderr)

    def test_gate_refuses_run_fingerprint_that_differs_from_score(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        record = Path(self.work, "runs/loop-001.json")
        saved = json.loads(record.read_text())
        fingerprint = saved["skill_fingerprint"]
        saved["skill_fingerprint"] = ("1" if fingerprint[0] == "0" else "0") + fingerprint[1:]
        write(record, json.dumps(saved))
        result = self.gate_ready("5")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Run fingerprint mismatch", result.stderr)

    def record(self, step, **options):
        arguments = ["add", self.work, "--step", step, "--skill", self.skill]
        options.setdefault("defects", 0)
        if "real" in options:
            options.setdefault("correct", 1)
            options.setdefault("total", 1)
        elif "results" not in options:
            options["results"] = results_file(self.tmp, {"c1": "pass", "t1": "fail"})
        for key, value in options.items():
            arguments.extend(["--" + key.replace("_", "-"), str(value)])
        return run(*arguments)

    def edit_manifest(self, edit):
        path = os.path.join(self.work, "testset", "manifest.json")
        with open(path, encoding="utf-8") as stream:
            manifest = json.load(stream)
        edit(manifest)
        write(path, json.dumps(manifest))

    def test_gates_include_earlier_conditions(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        stop = os.path.join(self.work, "STOP.md")
        harden = os.path.join(self.work, "HARDEN.md")
        write(stop, "Goal reached.\n")
        write(harden, "\n".join(f"## {name}\nA record." for name in
                              ("Steps", "Gate", "Proof", "Way around", "Operation")))
        self.assertEqual(self.record("7", real="aside").returncode, 0)
        self.remove_step_two()
        for target in ("5", "6", "7", "8", "done"):
            with self.subTest(target=target):
                result = self.gate_ready(target, skill=target in ("8", "done"))
                self.assertEqual(result.returncode, 1)
                self.assertIn("step 2", result.stdout)
                self.assertIn("step 4", result.stdout)

    def test_gates_keep_accuracy_and_measurement_prerequisites(self):
        self.sealed()
        self.record("2", real="first")
        self.record("5")
        self.assertIn("step 4", self.gate_ready("6").stdout)
        self.record("4")
        self.assertIn("step 5", self.gate_ready("6").stdout)
        self.assertEqual(self.record("5").returncode, 0)
        self.record("7", real="aside")
        write(os.path.join(self.work, "STOP.md"), "Goal reached.\n")
        self.assertIn("6-1", self.gate_ready("8", skill=True).stdout)
        self.assertIn("6-2", self.gate_ready("8", skill=True).stdout)
        write(os.path.join(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace(
            "done measures", "Speed not needed: tiny task\nTokens not needed: tiny task"))
        wrong = results_file(self.tmp, {"c1": "fail", "t1": "pass"})
        self.assertEqual(self.record("7", results=wrong, defects=2).returncode, 1)
        self.record("7", real="aside")
        self.assertIn("regressions", self.gate_ready("7").stdout)
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 1)

    def test_final_real_run_needs_same_skill_and_zero_defects(self):
        self.sealed()
        write(os.path.join(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace(
            "done measures", "Speed not needed: tiny task\nTokens not needed: tiny task"))
        write(os.path.join(self.work, "STOP.md"), "Goal reached.\n")
        self.record("2", real="first")
        self.record("4")
        self.record("5")
        self.assertEqual(self.record("7", real="aside", defects=1).returncode, 0)
        self.assertIn("zero defects", self.gate_ready("8", skill=True).stdout)
        write(os.path.join(self.skill, "SKILL.md"), "# Changed skill\n")
        self.assertEqual(self.record("7", real="aside").returncode, 0)
        self.assertIn("same skill", self.gate_ready("8", skill=True).stdout)
        self.record("7")
        self.record("7", real="aside")
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 0)
        final = Path(self.work, "runs/loop-006.json")
        record = json.loads(final.read_text(encoding="utf-8"))
        record["criteria_sha256"] = hashlib.sha256(b"old rule\n").hexdigest()
        write(final, json.dumps(record))
        result = self.gate_ready("8", skill=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("final real step 7 on the current CRITERIA.md section 2", result.stdout)

    def test_new_step_four_after_step_seven_restarts_chain(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="measured").returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.record("6-2", seconds=11, tokens=90, tokens_how="measured").returncode, 0)
        self.assertEqual(self.record("7", real="aside").returncode, 0)
        write(Path(self.work, "STOP.md"), "Goal reached.\n")
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 0)
        write(Path(self.skill, "SKILL.md"), "# Changed skill\n")
        self.assertEqual(self.record("4").returncode, 0)
        for target in ("6", "7", "8", "done"):
            with self.subTest(target=target):
                result = self.gate_ready(target, skill=target in ("8", "done"))
                self.assertEqual(result.returncode, 1)
                self.assertIn("step 5", result.stdout.splitlines()[0])

    def test_step_seven_fixed_set_misses_need_a_reason(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        miss = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        allowed = dict(results=miss, note="allowed misses: trial goal")
        self.assertEqual(self.record("4", **allowed).returncode, 0)
        self.assertEqual(self.record("5", **allowed).returncode, 0)
        result = self.record("7", results=miss)
        self.assertEqual(result.returncode, 2)
        self.assertIn("allowed misses: ", result.stderr)
        self.assertEqual(self.record("7", **allowed).returncode, 0)
        self.assertEqual(self.gate_ready("6").returncode, 0)
        score = Path(self.work, "SCORE.tsv")
        original = score.read_text(encoding="utf-8")
        before, _, after = original.rpartition("allowed misses: trial goal")
        write(score, before + after)
        self.assertEqual(self.gate_ready("6").returncode, 1)
        write(score, original)
        self.assertEqual(self.record("7", real="aside", correct=0, note="allowed misses: practice").returncode, 0)

    def test_add_warns_on_identical_results_after_a_skill_change(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        miss = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        self.assertEqual(self.record("4", results=miss, defects=1).returncode, 1)
        self.assertEqual(self.record("7", real="aside").returncode, 0)
        write(Path(self.skill, "SKILL.md"), "# Changed skill\n")
        result = self.record("4", results=miss, defects=1)
        warning = "The results are identical although the skill changed. Check that this is a new results file."
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines().count(warning), 1)
        self.assertNotIn(warning, self.record("4", results=miss, defects=1).stdout)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        write(Path(self.skill, "SKILL.md"), "# Changed again\n")
        result = self.record("4", results=miss, defects=1)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.splitlines().count(warning), 1)

    def remove_step_two(self):
        score = Path(self.work, "SCORE.tsv")
        rows = score.read_text(encoding="utf-8").splitlines(keepends=True)
        write(score, "".join(line for line in rows if not line.startswith("2\t")))

    def test_step2_cannot_follow_another_row(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.remove_step_two()
        self.assertEqual(self.record("2", real="late").returncode, 2)
        self.assertEqual([row["loop"] for row in read_score(self.work)], ["1"])

    def test_missing_or_incomplete_baseline_stops_add(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.record("4")
        baseline = os.path.join(self.work, "runs", "loop-001.json")
        with open(baseline, encoding="utf-8") as stream:
            doc = json.load(stream)
        doc["results"].pop("c1")
        wrong = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        write(baseline, json.dumps(doc))
        self.assertEqual(self.record("5", results=wrong, defects=1).returncode, 2)
        os.unlink(baseline)
        missing = self.record("5", results=wrong, defects=1)
        self.assertEqual(missing.returncode, 2)
        self.assertIn("loop-001.json", missing.stderr)
        self.assertEqual(len(read_score(self.work)), 2)

    def record_slow_token_run(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="measured").returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.record("6-2", seconds=12, tokens=70, tokens_how="measured").returncode, 0)

    def test_latest_untimed_token_row_does_not_inherit_old_time(self):
        self.record_slow_token_run()
        self.assertEqual(self.gate_ready("7").returncode, 1)
        self.assertEqual(self.record("6-2", tokens=65, tokens_how="measured").returncode, 0)
        result = self.gate_ready("7")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Record seconds at step 6-2", result.stdout)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def test_failed_reruns_do_not_clear_slow_token_run(self):
        self.record_slow_token_run()
        self.assertEqual(self.record("6-1", seconds=10, defects=1).returncode, 0)
        self.assert_slow_gate_problem()

    def test_defective_untimed_token_run_does_not_clear_slow_token_run(self):
        self.record_slow_token_run()
        self.assertEqual(self.record("6-2", tokens=65, tokens_how="measured", defects=1).returncode, 0)
        self.assert_slow_gate_problem()

    def assert_slow_gate_problem(self):
        # Clear the last-row check so it cannot mask the speed check.
        self.assertEqual(self.record("7").returncode, 0)
        result = self.gate_ready("7")
        self.assertEqual(result.returncode, 1)
        self.assertIn("more than 10% slower", result.stdout)

    def test_speed_and_token_rows_can_improve_the_step_five_score(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        miss = results_file(self.tmp, {"c1": "fail", "t1": "fail"})
        allowed = dict(results=miss, note="allowed misses: trial goal")
        self.assertEqual(self.record("4", **allowed).returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="measured", **allowed).returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.record("6-2", seconds=10, tokens=90, tokens_how="measured").returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def test_speed_and_token_rows_cannot_lose_case_score(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5", tokens=100, tokens_how="measured").returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.record("6-2", seconds=10, tokens=90, tokens_how="measured").returncode, 0)
        rows = read_score(self.work)
        # Keep the rows clean to test the case score check independently of regression detection.
        for row in rows[-2:]:
            row.update(correct="0", note="allowed misses: trial goal")
        with patch.object(_temper, "score_rows", return_value=rows):
            result = self.gate_ready("7")
        self.assertEqual(result.returncode, 1)
        self.assertIn("clean 6-1", result.stdout)
        self.assertIn("clean 6-2", result.stdout)

    def test_gate_to3_refuses_other_rows_without_step_four(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.record("7", real="aside").returncode, 0)
        result = self.gate_ready("3")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Record step 4 on the current set", result.stdout)

    def test_tokens_ignore_earlier_rounds_and_rows_with_defects(self):
        self.sealed()
        measured = dict(tokens_how="measured")
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5", tokens=200, **measured).returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        attempt = self.record("6-2", tokens=180, seconds=10, **measured)
        self.assertEqual(attempt.returncode, 2)
        self.assertIn("Record tokens and matching --tokens-how", attempt.stderr)

        self.assertEqual(self.record("6-1", tokens=100, seconds=10, **measured).returncode, 0)
        self.assertEqual(self.record("6-1", tokens=500, seconds=10, defects=1, **measured).returncode, 0)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        skill = Path(self.skill, "SKILL.md")
        original = skill.read_bytes()
        write(skill, "# Attempted token change\n")
        attempt = self.record("6-2", tokens=400, seconds=10, **measured)
        self.assertEqual(attempt.returncode, 2)
        self.assertIn("not reduced: ", attempt.stderr)
        skill.write_bytes(original)
        restored = self.record("6-2", tokens=100, seconds=10, note="not reduced: tried batching", **measured)
        self.assertEqual(restored.returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def test_gate_to4_checks_criteria_after_a_run_on_that_seal(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.gate_ready("4").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace("done correct", "new rule"))
        result = self.gate_ready("4")
        self.assertEqual(result.returncode, 1)
        self.assertIn("section 2 changed", result.stdout)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(self.gate_ready("4").returncode, 0)

    def test_inline_backticks_at_line_start_do_not_open_a_fence(self):
        self.sealed()
        criteria = CRITERIA_FILLED.replace("done correct", "done correct\n"
            "```foo``` must not appear.\n"
            "~~~`example`\n## ignored heading\n~~~")
        write(Path(self.work, "CRITERIA.md"), criteria)
        self.assertEqual(self.gate_ready("2").returncode, 0)

    def test_fenced_and_duplicate_headings_do_not_pass(self):
        self.sealed()
        path = os.path.join(self.work, "CRITERIA.md")
        write(path, "```markdown\n" + CRITERIA_FILLED + "```\n")
        self.assertEqual(self.gate_ready("2").returncode, 1)
        write(path, CRITERIA_FILLED + "## 1. Request\nAnother request.\n")
        self.assertEqual(self.gate_ready("2").returncode, 1)
        write(path, CRITERIA_FILLED.replace("done request", "done request\n~~~\n## example\n~~~"))
        self.assertEqual(self.gate_ready("2").returncode, 0)
        write(os.path.join(self.work, "HARDEN.md"), "~~~\n## Steps\nFilled.\n~~~\n")
        self.assertIn("HARDEN.md section named Steps", self.gate_ready("done", skill=True).stdout)

    def test_export_refuses_grading_material_as_input(self):
        self.sealed()
        out = os.path.join(self.tmp, "out")
        for path in ("manifest.json", "c1/./expected.json", "t1/planted.json"):
            with self.subTest(path=path):
                self.edit_manifest(lambda doc: doc["items"][0].update(input=path))
                self.assertIn("grading material", run("seal", self.work).stderr)
                self.assertEqual(run("export", self.work, out).returncode, 2)
                self.assertFalse(os.path.exists(out))

    def test_trap_without_answer_is_exported(self):
        self.sealed()
        def judge_skill_manifest(doc):
            del doc["items"][1]["answer"]
            doc["version"] = "v2"
        self.edit_manifest(judge_skill_manifest)
        self.assertEqual(run("seal", self.work).returncode, 0)
        out = os.path.join(self.tmp, "out")
        self.assertEqual(run("export", self.work, out).returncode, 0)
        self.assertEqual(os.listdir(os.path.join(out, "t1")), ["notes.txt"])

    def test_planted_answer_must_be_inside_the_set(self):
        self.sealed()
        write(os.path.join(self.work, "planted.json"), "[]")
        self.edit_manifest(lambda doc: doc["items"][1].update(answer="../planted.json"))
        result = run("seal", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("inside testset", result.stderr)

    def test_worktree_marker_does_not_change_skill_fingerprint(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        write(os.path.join(self.skill, ".git"), "gitdir: worktree-marker")
        self.assertEqual(self.gate_ready("2", skill=True).returncode, 0)

    def test_directory_links_are_refused(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        outside = os.path.join(self.tmp, "private")
        write(os.path.join(outside, "notes.txt"), "local data")
        try:
            os.symlink(outside, os.path.join(self.work, "testset", "shortcut"), target_is_directory=True)
            os.symlink(outside, os.path.join(self.skill, "references"), target_is_directory=True)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Cannot create a directory symlink: {exc}")
        self.assertEqual(run("check", self.work).returncode, 2)
        self.assertEqual(run("seal", self.work).returncode, 2)
        self.assertEqual(self.gate_ready("2", skill=True).returncode, 2)

    def test_check_refuses_symlinked_testset_root(self):
        self.sealed()
        testset = Path(self.work, "testset")
        original = testset.rename(Path(self.tmp, "original"))
        testset.symlink_to(original, target_is_directory=True)
        result = run("check", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Use a real directory for testset", result.stderr)

    def test_reseal_refuses_changed_files_in_previous_archive(self):
        self.sealed()
        live = Path(self.work, "SET.sha256")
        previous = live.read_bytes()
        write(Path(self.work, "archive/t@v1/testset/c1/notes.txt"), "changed archive\n")
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        result = run("seal", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Restore the previous seal's archived files", result.stderr)
        self.assertEqual(live.read_bytes(), previous)
        self.assertFalse(Path(self.work, "archive/t@v2").exists())

    def test_rename_requires_version_bump(self):
        self.sealed()
        self.edit_manifest(lambda doc: doc.update(set="renamed"))
        self.assertIn("Bump", run("seal", self.work).stderr)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertIn("renamed@v2", run("seal", self.work).stdout)
        self.assertTrue(os.path.isfile(os.path.join(self.work, "archive", "t@v1", "SET.sha256")))

    def test_failed_archive_copy_leaves_old_seal_and_can_retry(self):
        self.sealed()
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        live = os.path.join(self.work, "SET.sha256")
        with open(live, "rb") as stream:
            old = stream.read()
        with patch.object(_temper.shutil, "copy2", side_effect=OSError("copy interrupted")):
            self.assertEqual(run("seal", self.work).returncode, 2)
        with open(live, "rb") as stream:
            self.assertEqual(stream.read(), old)
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(run("check", self.work).returncode, 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work, "archive", "t@v2", "SET.sha256")))

    def test_missing_live_seal_cannot_reuse_mismatched_archive(self):
        self.sealed()
        os.unlink(os.path.join(self.work, "SET.sha256"))
        write(os.path.join(self.work, "testset", "c1", "notes.txt"), "different notes")
        self.assertIn("differs", run("seal", self.work).stderr)
        self.assertFalse(os.path.exists(os.path.join(self.work, "SET.sha256")))

    def test_malformed_listing_has_an_error(self):
        self.sealed()
        with open(os.path.join(self.work, "SET.sha256"), "ab") as stream:
            stream.write(b"\n")
        result = run("check", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("malformed", result.stderr)
        self.assertEqual(len(result.stderr.splitlines()), 1)

    def test_add_requires_step_two_first(self):
        self.sealed()
        score = Path(self.work, "SCORE.tsv")
        original = score.read_bytes()
        for step in ("4", "5", "6-1", "6-2", "7"):
            with self.subTest(step=step):
                result = self.record(step)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stderr.splitlines(), ["Record step 2 first."])
                self.assertEqual(score.read_bytes(), original)
                self.assertEqual(list(Path(self.work, "runs").iterdir()), [])
        self.assertEqual(self.record("2", real="first").returncode, 0)

    def test_add_warns_only_on_first_step_four_after_skill_change(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        write(Path(self.skill, "SKILL.md"), "# Changed skill\n")
        warning = "The skill changed between step 2 and the first step 4."
        first = self.record("4")
        self.assertEqual(first.returncode, 0)
        self.assertEqual(first.stdout.splitlines().count(warning), 1)
        self.assertNotIn(warning, self.record("4").stdout)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertNotIn(warning, self.record("4").stdout)

    def test_first_step_four_can_skip_unreadable_step_two_record(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        score = Path(self.work, "SCORE.tsv")
        record = Path(self.work, "runs/loop-000.json")
        original = score.read_bytes()
        for content in (None, b"{", b"[" * 1500):
            with self.subTest(content=content and content[:8]):
                if content is None:
                    record.unlink()
                else:
                    record.write_bytes(content)
                self.assertEqual(self.gate_ready("4").returncode, 0)
                result = self.record("4")
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines().count("Could not compare the skill with step 2."), 1)
                self.assertEqual(read_score(self.work)[-1]["step"], "4")
                repeat = self.record("4")
                self.assertEqual(repeat.returncode, 0, repeat.stderr)
                self.assertNotIn("Could not compare", repeat.stdout)
                score.write_bytes(original)

    def test_broken_fixed_set_record_blocks_only_while_needed(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        Path(self.work, "runs/loop-001.json").write_bytes(b"[" * 1500)
        self.assertEqual(self.gate_ready("5").returncode, 2)
        self.assertEqual(self.record("4").returncode, 2)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        result = self.record("4")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_crlf_seals_keep_fingerprint_and_allow_resealing(self):
        original = self.sealed().stdout
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        live = Path(self.work, "SET.sha256")
        archived = Path(self.work, "archive/t@v1/SET.sha256")
        lf = live.read_bytes()
        crlf = lf.replace(b"\n", b"\r\n")
        fingerprint = read_score(self.work)[-1]["set_fingerprint"]
        for current, saved in ((crlf, lf), (lf, crlf), (crlf, crlf)):
            with self.subTest(live=current == crlf, archive=saved == crlf):
                live.write_bytes(current)
                archived.write_bytes(saved)
                checked = run("check", self.work)
                self.assertEqual(checked.returncode, 0, checked.stderr)
                self.assertEqual(checked.stdout, original)
                self.assertEqual(run("seal", self.work).stdout, original.removeprefix("ok "))
                self.assertEqual(self.gate_ready("5").returncode, 0)
                added = self.record("4")
                self.assertEqual(added.returncode, 0, added.stderr)
                self.assertEqual(read_score(self.work)[-1]["set_fingerprint"], fingerprint)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)

    def test_crlf_seal_with_changed_digest_is_refused(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        live = Path(self.work, "SET.sha256")
        lf = live.read_bytes()
        changed = (b"0" if lf[:1] != b"0" else b"1") + lf[1:].replace(b"\n", b"\r\n")
        live.write_bytes(changed)
        self.assertEqual(run("check", self.work).returncode, 1)
        self.assertEqual(run("seal", self.work).returncode, 2)
        self.assertEqual(self.record("4").returncode, 2)
        self.assertEqual(self.gate_ready("4").returncode, 1)
        live.write_bytes(lf)
        Path(self.work, "archive/t@v1/SET.sha256").write_bytes(changed)
        self.assertEqual(run("seal", self.work).returncode, 2)

    def test_gate_to3_needs_a_run_on_the_current_seal_and_criteria(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.gate_ready("3").returncode, 1)
        self.assertEqual(self.gate_ready("4").returncode, 0)
        wrong = results_file(self.tmp, {"c1": "fail", "t1": "pass"})
        self.assertEqual(self.record("4", results=wrong, defects=2).returncode, 0)
        self.assertEqual(self.gate_ready("3").returncode, 0)
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace("done correct", "new rule"))
        self.assertEqual(self.gate_ready("3").returncode, 1)
        self.edit_manifest(lambda doc: doc.update(version="v2"))
        self.assertEqual(run("seal", self.work).returncode, 0)
        self.assertEqual(self.gate_ready("3").returncode, 1)
        self.assertEqual(self.gate_ready("4").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.gate_ready("3").returncode, 0)

    def test_seal_needs_a_case(self):
        self.init_work()
        make_minimal_set(self.work)
        self.edit_manifest(lambda doc: doc["items"].pop(0))
        result = run("seal", self.work)
        self.assertEqual(result.returncode, 2)
        self.assertIn("at least one case", result.stderr)

    def test_real_runs_need_items_and_final_misses_need_a_reason(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first", correct=0, total=0).returncode, 2)
        self.assertEqual(self.record("2", real="first", correct=0).returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        write(Path(self.work, "CRITERIA.md"), CRITERIA_FILLED.replace(
            "done measures", "Speed not needed: practice\nTokens not needed: practice"))
        write(Path(self.work, "STOP.md"), "Goal reached.\n")
        self.assertEqual(self.record("7", real="aside", correct=0, total=0).returncode, 2)
        self.assertEqual(self.record("7", real="aside", correct=0).returncode, 2)
        self.assertEqual(self.record("7", real="aside", correct=0,
                                     note="allowed misses: practice").returncode, 0)
        self.assertEqual(self.gate_ready("8", skill=True).returncode, 0)
        rows = read_score(self.work)
        for total in ("0", "1"):
            with self.subTest(total=total):
                rows[-1].update(total=total, note="")
                with patch.object(_temper, "score_rows", return_value=rows):
                    self.assertEqual(self.gate_ready("8", skill=True).returncode, 1)

    def test_fenced_skip_examples_do_not_skip_measurements(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        self.assertEqual(self.record("4").returncode, 0)
        self.assertEqual(self.record("5").returncode, 0)
        criteria = CRITERIA_FILLED.replace(
            "done measures", "done measures\n````text\n```\nSpeed not needed: example\n````\n"
            "~~~text\nTokens not needed: example\n~~~\nTokens not needed: practice")
        write(Path(self.work, "CRITERIA.md"), criteria)
        self.assertEqual(self.gate_ready("7").returncode, 1)
        self.assertEqual(self.record("6-1", seconds=10).returncode, 0)
        self.assertEqual(self.gate_ready("7").returncode, 0)

    def test_invalid_measurements_and_multiline_ids_are_refused(self):
        self.sealed()
        self.assertEqual(self.record("2", real="first").returncode, 0)
        for options in ({"seconds": "nan"}, {"seconds": "inf"}, {"calls": "two"},
                        {"calls": "-1"}, {"cost_usd": "1\n2"}, {"cost_usd": "-0.1"}):
            with self.subTest(options=options):
                result = self.record("4", **options)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(len(result.stderr.splitlines()), 1)
        self.edit_manifest(lambda doc: doc["items"][0].update(id="c1\n"))
        self.assertEqual(run("seal", self.work).returncode, 2)
        self.assertEqual([row["step"] for row in read_score(self.work)], ["2"])


if __name__ == "__main__":
    unittest.main()

