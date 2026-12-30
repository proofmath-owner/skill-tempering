#!/usr/bin/env python3
"""Seal a test set, record its runs, and check the gates between steps."""
import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import TemporaryDirectory

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
VERSION = re.compile(r"v[0-9]+(?:\.[0-9]+)*")
HEADER = ("step loop skill set set_fingerprint correct total false_passes defects "
          "seconds tokens tokens_how calls cost_usd verdict regressed_items time change note").split()
CRITERIA = dict(zip(
    ("1. Request", "2. What counts as correct", "3. Measures", "4. Test set",
     "5. When to stop", "6. Do not touch", "7. Open questions"),
    ("Quote the request and list the alternatives you considered.",
     "Describe a correct answer and what would make it wrong.",
     "Name the measures and give a reason for any skipped part.",
     "Name the set and version and say where the cases come from.",
     "Give the goal and any budget.", "List what must stay unchanged.",
     "List unsettled questions, or say none.")))
HARDEN = ("Steps", "Gate", "Proof", "Way around", "Operation")
MEASURES = {"6-1": "Speed", "6-2": "Tokens"}
FIELD_LINE = re.compile(r" {0,3}Field (uses|line|fatal|compare):(.*)")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Remove duplicate JSON keys.")
    return result


def json_file(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_keys)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read {path.name}. Restore or repair it: {exc}") from exc

def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().encode("ascii")


def inventory(root, ignore=(".DS_Store",)):
    require(root.is_dir() and not root.is_symlink(), f"Use a real directory for {root.name}.")

    def raise_walk_error(exc):
        raise exc

    files = {}
    for folder, dirs, names in os.walk(root, onerror=raise_walk_error):
        for name in dirs + names:
            path = Path(folder, name)
            rel = path.relative_to(root).as_posix()
            if name in ignore:
                if name in dirs:
                    dirs.remove(name)
                continue
            require(not path.is_symlink(), f"Replace symlink {rel} with a regular file or directory.")
            if path.is_file():
                files[rel] = file_hash(path)
    return files


def listing(files):
    lines = []
    for path in sorted(files, key=os.fsencode):
        name = os.fsencode(path)
        escape = b"\\" in name or b"\n" in name
        if escape:
            name = name.replace(b"\\", b"\\\\").replace(b"\n", b"\\n")
        lines.append((b"\\" if escape else b"") + files[path] + b"  " + name + b"\n")
    return b"".join(lines)

def read_seal(path):
    return path.read_bytes().replace(b"\r\n", b"\n")


def seal_files(data):
    message = "SET.sha256 is malformed. Restore it from the matching archive."
    files = {}
    for line in data.split(b"\n")[:-1]:
        match = re.fullmatch(rb"(\\?)([a-f0-9]{64})  (.+)", line)
        require(match, message)
        escaped, digest, name = match.groups()
        if escaped:
            name = re.sub(rb"\\([\\n])", lambda m: b"\n" if m[1] == b"n" else b"\\", name)
        files[os.fsdecode(name)] = digest
    require("manifest.json" in files and listing(files) == data, message)
    return files


def set_id(manifest):
    return f'{manifest["set"]}@{manifest["version"]}'

def valid_name(value, pattern=NAME):
    return isinstance(value, str) and pattern.fullmatch(value) is not None

def item_path(value):
    require(isinstance(value, str) and value.strip() and "\0" not in value,
            "Give each manifest path a relative file name.")
    path = Path(value)
    require(not path.anchor and ".." not in path.parts and path.parts,
            f"Keep manifest path {value!r} inside testset/.")
    return path.as_posix()


def read_set(work):
    root = work / "testset"
    files = inventory(root)
    manifest = json_file(root / "manifest.json")
    require(isinstance(manifest, dict) and valid_name(manifest.get("set"))
            and valid_name(manifest.get("version"), VERSION), "Fix the manifest set name or version.")
    items = manifest.get("items")
    require(isinstance(items, list), "Put the manifest items in a list.")
    ids, protected, exported, missing = set(), {"manifest.json"}, set(), set()
    for item in items:
        require(isinstance(item, dict) and valid_name(item.get("id")), "Give each item a valid id.")
        item_id = item["id"]
        require(item_id not in ids, f"Give duplicate item {item_id} a unique id.")
        ids.add(item_id)
        require(item.get("kind") in ("case", "trap"), f"Set {item_id} kind to case or trap.")
        require(item.get("difficulty") in ("easy", "hard", "edge", "failed-before"),
                f"Set a valid difficulty for {item_id}.")
        require(isinstance(item.get("why"), str) and item["why"].strip(),
                f"Explain the expected answer for {item_id} in why.")
        require("answer" not in item or item["kind"] == "trap", f"Remove answer from case {item_id}.")
        for key in ("input", "expected") + (("answer",) if "answer" in item else ()):
            path = item[key] = item_path(item.get(key))
            if key != "input":
                protected.add(path)
            elif "answer" not in item:
                exported.add(path)
            if path not in files:
                missing.add(path)
    require(any(item["kind"] == "case" for item in items), "Add at least one case to the manifest.")
    require(any(item["kind"] == "trap" for item in items), "Add at least one trap to the manifest.")
    require(any(item["difficulty"] != "easy" for item in items), "Add at least one item that is not easy.")
    require(not exported & protected, "Use separate files for exported inputs and grading material.")
    return manifest, files, missing


def checked_set(work):
    manifest, files, missing = read_set(work)
    live = work / "SET.sha256"
    if not live.exists():
        return manifest, "", ["Set unsealed. Run seal WORK."]
    data = read_seal(live)
    old = seal_files(data)
    problems = []
    for name in sorted(old.keys() | files.keys() | missing, key=os.fsencode):
        display = repr(name) if "\n" in name or "\r" in name else name
        if name in missing or name not in files:
            problems.append(f"missing {display}")
        elif name not in old:
            problems.append(f"extra {display}")
        elif old[name] != files[name]:
            problems.append(f"changed {display}")
    return manifest, hashlib.sha256(data).hexdigest(), problems


def init(args):
    require(valid_name(args.set), "Use a lowercase set name with letters, digits, or hyphens.")
    work = args.work
    targets = [work / name for name in ("CRITERIA.md", "testset/manifest.json", "SCORE.tsv")]
    for path in targets:
        require(not os.path.lexists(path), f"{path.name} already exists. Use a new work folder.")
    (work / "testset").mkdir(parents=True, exist_ok=True)
    (work / "runs").mkdir(exist_ok=True)
    (work / "archive").mkdir(exist_ok=True)
    targets[0].write_text("".join(f"## {name}\nTODO: {hint}\n\n" for name, hint in CRITERIA.items()),
                          encoding="utf-8")
    targets[1].write_text(json.dumps({"set": args.set, "version": "v1", "items": []}, indent=2) + "\n",
                          encoding="utf-8")
    targets[2].write_text("\t".join(HEADER) + "\n", encoding="utf-8")
    print(f"made {work}")


def seal(args):
    work = args.work
    manifest, files, missing = read_set(work)
    require(not missing, f"Restore manifest files under testset/: {', '.join(sorted(missing))}.")
    data = listing(files)
    live = work / "SET.sha256"
    old = read_seal(live) if live.exists() else None
    archive = work / "archive"
    target = archive / set_id(manifest)
    if old is not None and old != data:
        seal_files(old)
        previous = next((path for path in archive.glob("*/SET.sha256") if read_seal(path) == old), None)
        require(previous is not None, "Restore the previous seal's archive before replacing it.")
        require(listing(inventory(previous.parent / "testset")) == old,
                "Restore the previous seal's archived files before replacing it.")
        require(previous.parent.name.rsplit("@", 1)[-1] != manifest["version"],
                "Set files changed. Bump the manifest version before sealing.")
    if target.exists():
        saved = target / "SET.sha256"
        require(saved.is_file() and read_seal(saved) == data
                and listing(inventory(target / "testset")) == data,
                f"Archive {target.name} differs or is incomplete. Restore it or use a new version.")
    if not target.exists() or old != data:
        archive.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=work) as staging:
            stage = Path(staging)
            new_seal = stage / "SET.sha256"
            new_seal.write_bytes(data)
            if not target.exists():
                snapshot = stage / "snapshot"
                for name in files:
                    dest = snapshot / "testset" / name
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(work / "testset" / name, dest)
                require(listing(inventory(snapshot / "testset")) == data,
                        "Test set changed during sealing. Check the files and retry seal.")
                shutil.copy2(new_seal, snapshot / "SET.sha256")
                snapshot.rename(target)
            if old != data:
                new_seal.replace(live)
    print(set_id(manifest), hashlib.sha256(data).hexdigest())


def inside(path, root):
    path = path.resolve()
    return root.exists() and any(p.exists() and p.samefile(root) for p in (path, *path.parents))


def check_or_export(args):
    out = getattr(args, "out", None)
    if out is not None:
        require(not inside(out, args.work), "Choose an OUT folder outside WORK.")
    manifest, fingerprint, problems = checked_set(args.work)
    if problems:
        print(*problems, sep="\n")
        return 1
    if out is None:
        print("ok", set_id(manifest), fingerprint)
        return
    require(not out.exists() or (out.is_dir() and not any(out.iterdir())),
            "Choose a fresh or empty OUT folder.")
    out.mkdir(parents=True, exist_ok=True)
    items = [item for item in manifest["items"] if "answer" not in item]
    for item in items:
        source = args.work / "testset" / item["input"]
        dest = out / item["id"]
        dest.mkdir()
        shutil.copy2(source, dest / source.name)
    planted = len(manifest["items"]) - len(items)
    planted_label = "answer is" if planted == 1 else "answers are"
    print(f"exported {len(items)} inputs; {planted} planted {planted_label} for the grader")


def score_rows(work):
    with (work / "SCORE.tsv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t", strict=True)
        require(reader.fieldnames == HEADER, "Restore the SCORE.tsv header.")
        rows = list(reader)
    require(all(None not in row and None not in row.values() and row["loop"].isdigit()
                and all(not re.search(r"[\t\r\n]", cell) for cell in row.values()) for row in rows),
            "Restore the complete rows in SCORE.tsv.")
    return rows


def latest(rows, **fields):
    return next((row for row in reversed(rows) if all(row[key] == value
                                                     for key, value in fields.items())), None)

def run_record(work, row):
    path = work / "runs" / f'loop-{int(row["loop"]):03}.json'
    try:
        require(path.is_file(), "Use a regular run record file.")
        record = json_file(path)
        require(isinstance(record, dict) and record.get("loop") == int(row["loop"])
                and record.get("set_fingerprint") == row["set_fingerprint"]
                and isinstance(record.get("skill_fingerprint"), str)
                and re.fullmatch(r"[a-f0-9]{64}", record["skill_fingerprint"])
                and record["skill_fingerprint"][:12] == row["skill"], "Run fingerprint mismatch.")
        return record
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f"Restore the matching run record {path.name}. {exc}") from exc


def notice_record(work, row):
    try:
        return run_record(work, row)
    except ValueError:
        return None


def verdicts(data, ids):
    require(isinstance(data, dict) and data.keys() == ids
            and all(value in ("pass", "fail") for value in data.values()),
            "Provide one pass or fail result for every manifest id.")
    return data

def note_reason(note, prefix):
    text = note.partition(" | ")[0]
    return text.startswith(prefix) and bool(text[len(prefix):].strip())

def explained_score(correct, total, false_passes, note):
    return (correct == total and false_passes == 0) or note_reason(note, "allowed misses: ")

def token_baseline(rows, args):
    accuracy = step_five(rows, latest(rows, step="4"))
    candidates = rows[rows.index(accuracy):] if accuracy else []
    base = next((row for row in reversed(candidates) if (row is accuracy or row["step"] == "6-1")
                 and clean(row) and row["tokens"]
                 and row["tokens_how"] == args.tokens_how), None)
    require(base, "Record tokens and matching --tokens-how on the current clean step 5 or a later clean 6-1 first.")
    if args.tokens >= int(base["tokens"]):
        note = args.note.partition(" | ")[2] if note_reason(args.note, "allowed misses: ") else args.note
        require(note_reason(note, "not reduced: "),
                "Give 'not reduced: ' with a reason at the start of --note or after 'allowed misses: <reason> | '.")


def add(args):
    work, skill = args.work, args.skill
    require(not inside(work, skill), "Put WORK outside SKILL_DIR.")
    require(not any(re.search(r"[\t\r\n]", text) for text in (args.real or "", args.change, args.note)),
            "Remove tabs and newlines from --real, --change, and --note.")
    rows = score_rows(work)
    first = latest(rows, step="2")
    if args.step == "2":
        require(not rows, "Step 2 must be loop 0. Use an empty score log.")
    else:
        require(first, "Record step 2 first.")
    loop = 0 if args.step == "2" else max((int(row["loop"]) for row in rows), default=0) + 1
    require((args.tokens is None) == (args.tokens_how is None),
            "Give --tokens and --tokens-how together.")
    criteria = sections(work / "CRITERIA.md")
    if args.step in MEASURES:
        flag = "seconds" if args.step == "6-1" else "tokens"
        require(getattr(args, flag) is not None, f"Supply --{flag} at step {args.step}.")
        measures = dict(criteria).get("3. Measures", "")
        require(not skipped(MEASURES[args.step], measures), f"Step {args.step} is marked as skipped in CRITERIA.md.")
    real = args.real is not None
    require((args.step != "2" or real) and (args.step in ("2", "7") or not real),
            "Use --real at step 2, --results at steps 4–6, or either at step 7.")
    correct, total = args.correct, args.total
    result, comparison, regressed, false_passes = None, None, [], ""
    criteria_sha256 = criteria_hash(criteria)
    previous_record = None
    if real:
        require(args.real.strip() and correct is not None and total is not None and total >= 1 and correct <= total,
                "Give --real a name and counts with --total >= 1 and 0 <= --correct <= --total.")
        name, fingerprint, verdict = f"real:{args.real}", "-", "-"
    else:
        require(correct is None and total is None, "Use --correct and --total only with --real.")
        manifest, fingerprint, problems = checked_set(work)
        require(not problems, "Check the set and restore or reseal it before adding results.")
        peers = [row for row in rows if row["set_fingerprint"] == fingerprint]
        records, problem = seal_records(work, peers, criteria_sha256)
        require(not problem, problem)
        name = set_id(manifest)
        items = manifest["items"]
        ids = {item["id"] for item in items}
        result = verdicts(json_file(args.results), ids)
        case_ids = {item["id"] for item in items if item["kind"] == "case"}
        passed = {key for key, value in result.items() if value == "pass"}
        correct, total, false_passes = len(case_ids & passed), len(case_ids), len(passed - case_ids)
        if args.step == "6-2":
            token_baseline(peers, args)
        comparison = latest(peers, verdict="ok")
        if comparison:
            prior = verdicts(records[comparison["loop"]].get("results"), ids)
            regressed = sorted(key for key in ids if prior[key] != result[key]
                               and (prior[key] == "pass") == (key in case_ids))
        verdict = "regressed" if regressed else "ok"
        previous = next((row for row in reversed(rows) if row["set_fingerprint"] != "-"), None)
        if previous:
            previous_record = records.get(previous["loop"]) or notice_record(work, previous)
    if args.step != "2" and args.defects == 0:
        require(explained_score(correct, total, false_passes or 0, args.note),
                "Count the defects with --defects or start --note with 'allowed misses: ' and give a reason.")
    skill_hash = skill_fingerprint(skill)
    first_check = args.step == "4" and not latest(rows, step="4")
    first_record = notice_record(work, first) if first_check else None
    row = dict(step=args.step, loop=loop, skill=skill_hash[:12], set=name, set_fingerprint=fingerprint,
               correct=correct, total=total, false_passes=false_passes, defects=args.defects,
               seconds=args.seconds, tokens=args.tokens, tokens_how=args.tokens_how, calls=args.calls,
               cost_usd=args.cost_usd, verdict=verdict, regressed_items=",".join(regressed),
               time=datetime.now(timezone.utc).isoformat(timespec="seconds"),
               change=args.change, note=args.note)
    runs = work / "runs"
    runs.mkdir(exist_ok=True)
    record = dict(row, skill_fingerprint=skill_hash, skill_name=skill.resolve().name,
                  results=result, criteria_sha256=criteria_sha256)
    if args.judge:
        record["judges"] = args.judge
    for field in ("seconds", "cost_usd"):
        if record[field] is not None:
            record[field] = str(record[field])
    if real:
        record["real"] = args.real
    (runs / f"loop-{loop:03}.json").write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    with (work / "SCORE.tsv").open("a", encoding="utf-8", newline="") as stream:
        csv.DictWriter(stream, fieldnames=HEADER, delimiter="\t", lineterminator="\n").writerow(row)
    print(f"score {correct}/{total}  false passes {false_passes if not real else '-'}"
          f"  defects {args.defects}  verdict {verdict}")
    if comparison:
        print(f'compared with loop {comparison["loop"]}: {comparison["correct"]}/{comparison["total"]}'
              f'  false passes {comparison["false_passes"]}')
    if (previous_record and previous_record["skill_fingerprint"] != skill_hash
            and previous_record.get("results") == result):
        print("The results are identical although the skill changed. Check that this is a new results file.")
    if first_check:
        if first_record is None:
            print("Could not compare the skill with step 2.")
        elif first_record["skill_fingerprint"] != skill_hash:
            print("The skill changed between step 2 and the first step 4.")
    if regressed:
        print(f"regressed {row['regressed_items']}")
        return 1


def skill_fingerprint(skill):
    return hashlib.sha256(listing(inventory(skill, (".DS_Store", ".git", "__pycache__")))).hexdigest()


def show(args):
    rows = score_rows(args.work)
    if not rows:
        print("no rows yet")
        return
    columns = "step loop set correct total false_passes defects seconds tokens tokens_how verdict".split()
    if any(row["regressed_items"] for row in rows):
        columns.append("regressed_items")
    columns.append("change")
    widths = {key: max(len(key), *(len(row[key]) for row in rows)) for key in columns}
    for row in [{key: key for key in columns}] + rows:
        print("  ".join(row[key].ljust(widths[key]) for key in columns).rstrip())
    last = rows[-1]
    print(f'latest: step {last["step"]}, loop {last["loop"]}, {last["correct"]}/{last["total"]} correct, '
          f'{last["defects"]} open defects, verdict {last["verdict"]}')


def fenced_lines(lines):
    fence = ""
    for raw in lines:
        marker = re.match(r" {0,3}(`{3,}|~{3,})(.*)", raw.rstrip("\r\n"))
        if marker and marker[1].startswith("`") and "`" in marker[2]:
            marker = None
        in_fence = bool(fence or marker)
        if marker and not fence:
            fence = marker[1]
        elif marker and marker[1].startswith(fence) and not marker[2].strip():
            fence = ""
        yield raw, in_fence

def sections(path):
    if not path.is_file():
        return []
    found = []
    for raw, in_fence in fenced_lines(path.read_text(encoding="utf-8").splitlines(keepends=True)):
        heading = re.match(r" {0,3}##[ \t]+(.+?)\s*$", raw.rstrip("\r\n"))
        if heading and not in_fence:
            found.append((heading[1], []))
            continue
        if found:
            found[-1][1].append(raw)
    return [(name, "".join(body)) for name, body in found]

def criteria_hash(criteria):
    body = dict(criteria).get("2. What counts as correct", "")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()

def field_plan_lines(work):
    return [(line, *match.groups())
            for name, body in sections(work / "CRITERIA.md") if name == "3. Measures"
            for line, fenced in fenced_lines(body.splitlines())
            if not fenced and (match := FIELD_LINE.fullmatch(line))]

def seal_records(work, peers, expected):
    records = {}
    for row in peers:
        record = run_record(work, row)
        saved = record.get("criteria_sha256")
        if saved != expected:
            reason = "A fixed-set run is missing criteria_sha256." if saved is None else "CRITERIA.md section 2 changed."
            return {}, f"{reason} Bump the manifest version, reseal, and run step 4 again."
        records[row["loop"]] = record
    return records, ""

def unfilled(body):
    return not body.strip() or "TODO" in body

def clean(row):
    return (row["verdict"] == "ok" and row["false_passes"] == "0" and row["defects"] == "0"
            and explained_score(int(row["correct"]), int(row["total"]), 0, row["note"]))

def step_five(rows, check):
    if check and clean(check):
        base = latest(rows[rows.index(check) + 1:], step="5")
        if base and clean(base):
            return base

def skipped(part, measures):
    prefix = part + " not needed:"
    return any(line.startswith(prefix) and line[len(prefix):].strip() for line, fenced in fenced_lines(measures.splitlines()) if not fenced)


def chain_problems(work, criteria, target, skill, skill_hash):
    rows = score_rows(work) if target >= 3 or skill else []
    last = rows[-1] if rows else None
    skill_problems = []
    if skill and (not last or run_record(work, last)["skill_fingerprint"]
                  != (skill_hash or skill_fingerprint(skill))):
        skill_problems.append("Record a new run of the current skill before using this gate.")
    if target == 2:
        return skill_problems
    problems = [] if latest(rows, step="2") else ["Record step 2 with a real run."]
    if not (work / "SET.sha256").exists():
        return problems + ["Set unsealed. Run seal WORK."]
    _, fingerprint, set_problems = checked_set(work)
    if set_problems:
        return problems + set_problems + skill_problems
    peers = [row for row in rows if row["set_fingerprint"] == fingerprint]
    check = latest(peers, step="4")
    if target == 3 and not check:
        return problems + ["Record step 4 on the current set before step 3."]
    if target >= 5 and (not check or not clean(check)):
        return problems + ["Record a clean step 4 on the current set."]
    expected = criteria_hash(criteria)
    records, problem = seal_records(work, peers, expected)
    if problem:
        problems.append(problem)
    if problems or target <= 5:
        return problems + skill_problems
    base = step_five(peers, check)
    if not base:
        return ["Record a clean step 5 after the latest step 4 on the current set."]
    if records[base["loop"]]["skill_fingerprint"] != records[check["loop"]]["skill_fingerprint"]:
        return ["Use the same skill at steps 4 and 5."]
    if target >= 7:
        measures = dict(criteria).get("3. Measures", "")
        kept = [row for row in peers[peers.index(base) + 1:] if row["step"] in MEASURES and clean(row)
                and row["total"] == base["total"] and int(row["correct"]) >= int(base["correct"])]
        problems, chosen = [], {}
        for step, part in MEASURES.items():
            if skipped(part, measures):
                if latest(peers, step=step):
                    problems.append(f"{part} is marked as skipped but step {step} has rows on the current set.")
            else:
                chosen[step] = latest(kept, step=step)
                if not chosen[step]:
                    problems.append(f"Record a clean {step} after step 5 without losing case score.")
        if problems:
            return problems
        speed, token = chosen.get("6-1"), chosen.get("6-2")
        if speed and token and peers.index(speed) < peers.index(token):
            if not token["seconds"]:
                return ["Record seconds at step 6-2 or record a later clean 6-1 without losing case score."]
            if Decimal(token["seconds"]) > Decimal("1.1") * Decimal(speed["seconds"]):
                return ["Tokens run is more than 10% slower. Record a later clean 6-1 without losing case score."]
    if not clean(peers[-1]):
        return ["Resolve defects, false passes, and regressions on the current set."]
    if target >= 8:
        last = rows[-1]
        if (last["step"] != "7" or not last["set"].startswith("real:")
                or last["set_fingerprint"] != "-" or last["defects"] != "0"):
            return ["Record a final real step 7 with zero defects."]
        if int(last["total"]) < 1:
            return ["Record a final real step 7 with at least one item."]
        if not explained_score(int(last["correct"]), int(last["total"]), 0, last["note"]):
            return ["Explain misses on the final real step 7 with 'allowed misses: ' and a reason."]
        final = run_record(work, last)
        if final.get("criteria_sha256") != expected:
            return ["Record a final real step 7 on the current CRITERIA.md section 2."]
        if final["skill_fingerprint"] != records[peers[-1]["loop"]]["skill_fingerprint"]:
            return ["Measure the same skill on the current set and on the final real run."]
    return skill_problems


def gate_problems(work, target, skill, *, skill_hash=None):
    criteria = sections(work / "CRITERIA.md")
    problems = []
    if [name for name, _ in criteria] != list(CRITERIA):
        problems.append("Fill CRITERIA.md with the seven level-2 headings in order.")
    for name, body in criteria:
        if name in CRITERIA and unfilled(body):
            problems.append(f"Fill CRITERIA.md section {name}.")
    problems.extend(chain_problems(work, criteria, target, skill, skill_hash))
    stop = work / "STOP.md"
    if target >= 8 and (not stop.is_file() or unfilled(stop.read_text(encoding="utf-8"))):
        problems.append("Fill STOP.md before step 8.")
    if target == 9:
        hardened = sections(work / "HARDEN.md")
        for name in HARDEN:
            bodies = [body for key, body in hardened if key == name]
            if len(bodies) != 1 or unfilled(bodies[0]):
                problems.append(f"Fill one HARDEN.md section named {name}.")
    return problems


def gate(args):
    target = 9 if args.to == "done" else int(args.to)
    require(target < 8 or args.skill, f"Supply --skill SKILL_DIR for gate --to {args.to}.")
    problems = gate_problems(args.work, target, args.skill)
    if problems:
        print(*problems, sep="\n")
        return 1
    print("ready")


def tree(args):
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        try:
            from skill_tree import show_tree
        except ModuleNotFoundError as exc:
            if exc.name != "skill_tree":
                raise
            raise ValueError("Restore scripts/skill_tree.py.") from exc
        return show_tree(args)
    finally:
        sys.dont_write_bytecode = previous


def field_command(args):
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        from field_record import run_field
        return run_field(args)
    finally:
        sys.dont_write_bytecode = previous


def count(value):
    if not re.fullmatch(r"[0-9]+", value):
        raise argparse.ArgumentTypeError("give a nonnegative integer")
    return int(value)

def measurement(value):
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError("give a finite nonnegative number") from exc
    if not number.is_finite() or number < 0 or re.search(r"[\t\r\n]", value):
        raise argparse.ArgumentTypeError("give a finite nonnegative number")
    return number

class UsageError(ValueError):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(f"{message}. See {self.prog} --help.")


def parser(field_ko=False):
    root = Parser(prog="temper.py")
    commands = root.add_subparsers(required=True)
    for name, command in (("init", init), ("seal", seal), ("check", check_or_export),
                          ("export", check_or_export), ("add", add), ("show", show), ("gate", gate)):
        sub = commands.add_parser(name)
        sub.add_argument("work", type=Path)
        sub.set_defaults(run=command)
        if command is init:
            sub.add_argument("--set", required=True)
        elif name == "export":
            sub.add_argument("out", type=Path)
        elif command is add:
            sub.add_argument("--step", choices=("2", "4", "5", "6-1", "6-2", "7"), required=True)
            sub.add_argument("--skill", type=Path, required=True)
            sub.add_argument("--defects", type=count, required=True)
            source = sub.add_mutually_exclusive_group(required=True)
            source.add_argument("--results", type=Path)
            source.add_argument("--real")
            for fields, convert in (("correct total tokens calls", count), ("seconds cost-usd", measurement)):
                for field in fields.split():
                    sub.add_argument("--" + field, type=convert)
            sub.add_argument("--tokens-how", choices=("measured", "estimate"))
            sub.add_argument("--judge", action="append", help="record a judge name in the run")
            for name in ("change", "note"):
                sub.add_argument("--" + name, default="")
        elif command is gate:
            sub.add_argument("--to", choices=tuple("2345678") + ("done",), required=True)
            sub.add_argument("--skill", type=Path, help="required for --to 8 and --to done")
    sub = commands.add_parser("tree")
    sub.add_argument("--lang", choices=("ko", "en"), default="en")
    sub.add_argument("--map", type=Path)
    sub.add_argument("--dir", action="append", type=Path, default=[])
    sub.add_argument("--branch")
    sub.add_argument("--all", action="store_true")
    sub.set_defaults(run=tree)
    help_args = (dict(add_help=False, usage=argparse.SUPPRESS,
                      description="temper.py field WORK [옵션]") if field_ko else {})
    sub = commands.add_parser("field", allow_abbrev=False, **help_args,
                              formatter_class=lambda prog: argparse.HelpFormatter(prog, width=80))
    options = sub
    if field_ko:
        options = sub.add_argument_group("실전 기록 옵션")
        options.add_argument("-h", "--help", action="help", help="도움말 보기")
    options.add_argument("work", type=Path, metavar="WORK")
    options.add_argument("--lang", choices=("ko", "en"), default="en")
    options.add_argument("--skill", type=Path)
    options.add_argument("--model")
    action = options.add_mutually_exclusive_group()
    for name in ("start", "result", "compare"):
        action.add_argument("--" + name)
    for name in ("fixed", "must-fix", "fatal", "judge", "produced", "seconds",
                 "tokens", "winner", "note"):
        options.add_argument("--" + name)
    options.add_argument("--judge-made-skill", action="store_true")
    options.add_argument("--correct", nargs="?", const="", metavar="USE")
    sub.set_defaults(run=field_command)
    return root


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    is_field = argv[:1] == ["field"]
    field_ko = is_field and ("--lang=ko" in argv or ("--lang", "ko") in zip(argv, argv[1:]))
    try:
        args = parser(field_ko).parse_args(argv)
        result = args.run(args)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, InvalidOperation) as exc:
        message = str(exc).split("\n", 1)[0]
        if is_field and isinstance(exc, UsageError):
            message = ("실전 명령과 값을 확인하세요. temper.py field --lang ko --help"
                       if field_ko else "Check the field flags and values. See temper.py field --help.")
        print(message, file=sys.stderr)
        result = 2
    sys.exit(result)


if __name__ == "__main__":
    main()
