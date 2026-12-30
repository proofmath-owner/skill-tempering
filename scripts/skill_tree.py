"""Read installed skills and show where they are in the tempering steps."""
import csv
import errno
import os
import re
import shlex
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, DecimalException
from pathlib import Path
from typing import Optional

from temper import (checked_set, criteria_hash, field_plan_lines, gate_problems, json_file,
                    run_record, score_rows, sections, skill_fingerprint)

TEXT = {
    "heading": ("Skill tree", "스킬 트리"),
    "no_job": ("No job", "직업 없음"),
    "to_title": ("{left} to {name}", "{name}까지 {left}개"),
    "retake_title": (" ({n} by measuring again and passing)", " ({n}개는 다시 재어 통과하면 됨)"),
    "summary": ("{total} skills · {measured} measured · {again} to measure again · {done} fully tempered",
                "스킬 {total}개 · 잰 것 {measured}개 · 다시 재야 함 {again}개 · 끝까지 강화 {done}개"),
    "unassigned": ("Unassigned", "나누지 않음"),
    "table": ("Branch|Skills|Measured|To measure again|Highest step", "가지|스킬|잰 것|다시 재야 함|가장 높은 단계"),
    "measured": ("Measured skills", "잰 스킬"),
    "collapsed": ("{n} unmeasured skills are collapsed.", "재지 않은 {n}개는 접었습니다."),
    "expand": ("--branch {name}: one branch    --all: all", "--branch {name}: 한 가지만    --all: 모두"),
    "next": ("Strengthen next (not in order of importance)", "다음에 강화할 것 (중요한 순서는 아님)"),
    "job_next": ("Strengthen next ({names} branches first, not in order of importance)",
                 "다음에 강화할 것 ({names}의 가지부터, 중요한 순서는 아님)"),
    "link_work": ("To link a skill to its work folder, edit {path}. See “Skill tree” in README.md.",
                  "스킬에 작업 폴더를 이으려면 {path} 파일에 적습니다. 방법은 README.ko.md의 “스킬 트리”에 있습니다."),
    "level_note": ("+N = last step passed.  +0 = not measured yet. It does not mean a bad skill.",
                   "+N = 통과한 마지막 단계.  +0 = 아직 재지 않음. 나쁜 스킬이라는 뜻이 아닙니다."),
    "change_note": ("?  = level before the change.  This command only reads. It changes nothing.",
                    "?  = 바뀌기 전의 수치.  이 명령은 읽기만 하고 아무것도 고치지 않습니다."),
    "title_note": ("Titles are for fun. They do not guarantee quality.", "칭호는 재미로 보는 것이고 스킬의 질을 보증하지 않습니다."),
    "plugins": ("Plugin skills are not shown.", "플러그인으로 설치한 스킬은 표시하지 않습니다."),
    "broken_links": ("Broken skill links: {n}", "끊어진 스킬 링크: {n}개"),
    "unknown_branch": ('Unknown branch "{name}".', '모르는 가지 "{name}".'),
    "unknown_job": ('Unknown job "{name}".', '모르는 직업 "{name}".'),
    "unknown_judge": ('Unknown judge "{name}".', '모르는 판정 모델 "{name}".'),
    "bad_file": ("Could not read {file}. Using defaults.", "{file} 파일을 읽지 못했습니다. 기본값을 씁니다."),
    "bad_entry": ('Skipped: {part} "{name}" in {file}.', '건너뛴 것: {file} {part} "{name}"'),
    "bad_job_branches": ('Skipped: job "{name}" in {file} - no known branch ({branches})',
                         '건너뛴 것: {file} 직업 "{name}" - 아는 가지가 없음 ({branches})'),
    "some_job_branches": ('Skipped: unknown branches for job "{name}" in {file} ({branches})',
                          '건너뛴 것: {file} 직업 "{name}"의 모르는 가지 ({branches})'),
    "bad_titles": ("Could not use titles in {file}. Using defaults.", "{file} 칭호를 쓸 수 없습니다. 기본값을 씁니다."),
    "job": ("job", "직업"),
    "branch": ("branch", "가지"),
    "judge": ("judge", "판정 모델"),
    "skill": ("skill", "스킬"),
    "list": ("list", "목록"),
    "another": ("another skill's records", "다른 스킬의 기록"),
    "broken": ("could not read records", "기록을 읽지 못함"),
    "field_module": ("Restore scripts/field_record.py.", "scripts/field_record.py 파일을 복구하세요."),
    "missing_work": ("work folder not found", "작업 폴더를 찾지 못함"),
    "wizard_count": ("wizards {n}/{total}", "마법사 {n}/{total}"),
    "summon_count": ("summons {n}", "소환수 {n}"),
    "unmeasured": ("not measured yet", "아직 재지 않음"),
    "unmeasured_next": ("start with the criteria", "기준부터 적습니다"),
    "real": ("needs a first real run (step 2)", "실제 자료로 첫 실행이 필요 (2단계)"),
    "real_next": ("run it once on real material", "실제 자료로 한 번 돌려 봅니다"),
    "changed": ("measure again: skill changed since", "다시 재야 함: 잰 뒤에 스킬이 바뀜"),
    "changed_next": ("measure the changed skill again from step 4", "바뀐 스킬로 4단계부터 다시 잽니다"),
    "done": ("passed all 8 steps", "8단계까지 통과"),
    "first_clean": ("first check was clean (+2 to +4)", "첫 확인에 결함이 없어 +2에서 +4로 넘어감"),
    "criteria": ("needs filled criteria", "기준을 채워야 함"),
    "unsealed": ("needs a sealed set", "세트를 봉인해야 함"),
    "step4": ("needs a check on the current set (step 4)", "지금 세트로 확인이 필요 (4단계)"),
    "clean": ("needs a clean check (now {correct}/{total}, defects: {defects})",
              "결함 없는 확인이 필요 (지금 {correct}/{total}, 결함 {defects})"),
    "clean_next": ("fix the open defects ({defects}) and check again", "남은 결함 {defects}개를 고치고 다시 확인합니다"),
    "regressed": ("regression: {items}", "전에 맞던 것이 틀림: {items}"),
    "regressed_next": ("fix the regression and check again", "전에 맞던 것부터 고치고 다시 확인합니다"),
    "accuracy": ("needs an accuracy run (step 5)", "정확도 재기가 필요 (5단계)"),
    "speed": ("needs a speed run (6-1)", "속도 재기가 필요 (6-1)"),
    "tokens": ("needs a token run (6-2)", "토큰 재기가 필요 (6-2)"),
    "tokens_next": ("measure tokens, or write why you skip them", "토큰을 재거나, 재지 않는 이유를 적습니다"),
    "final": ("needs a final real run (step 7)", "실제 자료로 마지막 실행이 필요 (7단계)"),
    "stop": ("needs STOP.md (step 7)", "STOP.md를 채워야 함 (7단계)"),
    "harden": ("needs HARDEN.md (step 8)", "HARDEN.md를 채워야 함 (8단계)"),
}

REASONS = {
    "Record step 2 with a real run.": "real",
    "Set unsealed. Run seal WORK.": "unsealed",
    "Record a clean step 5 after the latest step 4 on the current set.": "accuracy",
    "Record a clean 6-1 after step 5 without losing case score.": "speed",
    "Record a clean 6-2 after step 5 without losing case score.": "tokens",
    "Record a final real step 7 with zero defects.": "final",
    "Fill STOP.md before step 8.": "stop",
}
UNASSIGNED = None
READ_ERRORS = (OSError, ValueError, RuntimeError)
RECORD_ERRORS = READ_ERRORS + (csv.Error, DecimalException)


def width(text):
    return sum(0 if unicodedata.combining(c) else
               2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in text)


def pad(text, columns):
    return text + " " * max(0, columns - width(text))


def clean_text(text):
    return "".join(c for c in text if not unicodedata.category(c).startswith("C")
                   and unicodedata.category(c) not in ("Zl", "Zp"))


class Screen:
    def __init__(self, lang, home, out=None):
        self.lang = lang
        self.out = out
        homes = {str(home)}
        try:
            homes.add(str(home.resolve()))
        except READ_ERRORS:
            pass
        self.homes = [p for p in sorted(homes, key=len, reverse=True) if p != "/"]

    def t(self, key, **fields):
        return TEXT[key][self.lang == "ko"].format(**fields)

    def name(self, names):
        return next(clean_text(names[lang]) for lang in (self.lang, "en", "ko")
                    if clean_text(names.get(lang, "")).strip())

    def scrub(self, text):
        for home in self.homes:
            text = re.sub(re.escape(home) + r'(?=/|$|[\s"\'])', "~", text)
        return clean_text(text)

    def line(self, text="", prefix="", more=None):
        text = self.scrub(text)
        if more is None:
            more = " " * width(prefix)
        if width(prefix + text) <= 80:
            print((prefix + text).rstrip(), file=self.out)
            return
        line = ""
        for word in text.split():
            piece = (line + " " + word) if line else word
            if width(prefix + piece) <= 80:
                line = piece
                continue
            if line:
                print(prefix + line, file=self.out)
                prefix, line = more, ""
            for char in word:
                if width(prefix + line + char) > 80:
                    print(prefix + line, file=self.out)
                    prefix, line = more, ""
                line += char
        print((prefix + line).rstrip(), file=self.out)

    def notice(self, text):
        text = self.scrub(text)
        if width(text) > 80:
            line = ""
            for char in text:
                if width(line + char) > 79:
                    break
                line += char
            text = line + "…"
        self.line(text)


def names_ok(value):
    if not isinstance(value, dict):
        return False
    names = [value.get(lang, "") for lang in ("en", "ko")]
    return all(isinstance(name, str) for name in names) and any(clean_text(name).strip() for name in names)


def strings(value):
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def titles_ok(titles):
    if not isinstance(titles, list) or not titles or not all(
            isinstance(title, dict) and type(title.get("at")) is int and names_ok(title.get("name"))
            for title in titles):
        return False
    steps = [title["at"] for title in titles]
    return steps[0] == 0 and steps == sorted(set(steps))


def document(path, optional, t, notices):
    try:
        if optional and not os.path.lexists(path):
            return {}
        if path.is_file():
            data = json_file(path)
            if isinstance(data, dict):
                return data
    except READ_ERRORS:
        pass
    notices.append(t("bad_file", file=path.name))
    return {}


def entries(data, key, file, t, notices):
    value = data.get(key, {})
    if not isinstance(value, dict):
        notices.append(t("bad_entry", part=t("list"), name=key, file=file))
        return {}
    return value


def catalog(builtin, user, file, t, notices):
    branches, jobs, rejected = {}, {}, set()
    sources = [(builtin, "jobs.json"), (user, file)]
    for data, source in sources:
        for key, value in entries(data, "branches", source, t, notices).items():
            if names_ok(value):
                branches[key] = value
            else:
                notices.append(t("bad_entry", part=t("branch"), name=key, file=source))
    for data, source in sources:
        for key, job in entries(data, "jobs", source, t, notices).items():
            if not (isinstance(job, dict) and names_ok(job.get("name")) and strings(job.get("branches"))
                    and ("about" not in job or names_ok(job["about"]))):
                notices.append(t("bad_entry", part=t("job"), name=key, file=source))
                rejected.add(key)
                continue
            known = [branch for branch in job["branches"] if branch in branches]
            unknown = [branch for branch in job["branches"] if branch not in branches]
            if known:
                jobs[key] = dict(job, branches=known)
            else:
                rejected.add(key)
            if unknown or not known:
                message = "some_job_branches" if known else "bad_job_branches"
                notices.append(t(message, name=key, file=source, branches=", ".join(unknown)))
    titles = []
    for data, source in sources:
        if "titles" in data:
            if titles_ok(data["titles"]):
                titles = data["titles"]
            else:
                notices.append(t("bad_titles", file=source))
    judges = {}
    for key, judge in entries(builtin, "judges", "jobs.json", t, notices).items():
        if isinstance(judge, dict) and judge.get("kind") in ("wizard", "summon"):
            judges[key] = judge["kind"]
        else:
            notices.append(t("bad_entry", part=t("judge"), name=key, file="jobs.json"))
    chosen = []
    selection = user.get("my_jobs", [])
    if not strings(selection):
        notices.append(t("bad_entry", part=t("list"), name="my_jobs", file=file))
    else:
        for key in dict.fromkeys(selection):
            if key in jobs:
                chosen.append(jobs[key])
            elif key not in rejected:
                notices.append(t("unknown_job", name=key))
    return branches, titles, judges, chosen


@dataclass
class Skill:
    path: Path
    places: list = field(default_factory=list)
    branch: Optional[str] = UNASSIGNED
    level: Optional[int] = 0
    measured: bool = False
    stale: bool = False
    reason: str = ""
    action: str = ""
    field_lines: list = field(default_factory=list)
    judges: set = field(default_factory=set)
    first_clean: bool = False
    broken: bool = False
    same_name: bool = False

    @property
    def name(self):
        return clean_text(self.places[0].name)

    @property
    def mark(self):
        return f"+{self.level}" + ("?" if self.stale else "") if self.level is not None else "-"


def discover(roots):
    found, broken, visited = {}, set(), set()
    for root in roots:
        try:
            places = sorted(Path(os.path.abspath(root.expanduser())).iterdir())
        except READ_ERRORS:
            continue
        for place in places:
            if place in visited:
                continue
            visited.add(place)
            try:
                path = place.resolve(strict=True)
                if path.is_dir() and (path / "SKILL.md").is_file():
                    if path not in found:
                        found[path] = Skill(path)
                    found[path].places.append(place)
            except (OSError, RuntimeError) as exc:
                if isinstance(exc, RuntimeError) or exc.errno in (errno.ENOENT, errno.ELOOP, errno.ENOTDIR):
                    try:
                        if place.is_symlink():
                            broken.add(place)
                    except OSError:
                        pass
    skills = list(found.values())
    by_name = {}
    for skill in skills:
        for name in {place.name for place in [skill.path, *skill.places]}:
            by_name.setdefault(name, []).append(skill)
    for matches in by_name.values():
        if len(matches) > 1:
            for skill in matches:
                skill.same_name = True
    return skills, len(broken), by_name


def skill_links(user, file, branches, t, notices):
    links = {}
    for key, link in entries(user, "skills", file, t, notices).items():
        if not isinstance(link, dict):
            notices.append(t("bad_entry", part=t("skill"), name=key, file=file))
            continue
        branch, work = link.get("branch"), link.get("work")
        if branch is not None and not isinstance(branch, str):
            notices.append(t("bad_entry", part=t("skill"), name=key, file=file))
            branch = UNASSIGNED
        elif branch is not None and branch not in branches:
            notices.append(t("unknown_branch", name=branch))
            branch = UNASSIGNED
        if work is not None and (not isinstance(work, str) or not work.strip() or "\0" in work):
            notices.append(t("bad_entry", part=t("skill"), name=key, file=file))
            work = None
        key_path = Path(key)
        if key_path.is_absolute() or "/" in key:
            try:
                key = os.path.abspath(key_path.expanduser())
            except READ_ERRORS:
                notices.append(t("bad_entry", part=t("skill"), name=key, file=file))
                continue
        links[key] = branch, work
    return links


def run_history(work):
    if not (work / "SCORE.tsv").is_file():
        raise ValueError("Missing score log.")
    rows = score_rows(work)
    records = {}
    for row in rows:
        loop = int(row["loop"])
        path = work / "runs" / f"loop-{loop:03}.json"
        if loop in records or not path.is_file():
            raise ValueError("Missing or duplicate run.")
        for key in ("correct", "total", "defects"):
            int(row[key])
        if row["seconds"] and not Decimal(row["seconds"]).is_finite():
            raise ValueError("Invalid seconds.")
        record = run_record(work, row)
        if ("skill_name" in record and not isinstance(record["skill_name"], str)
                or not strings(record.get("judges", []))):
            raise ValueError("Invalid run metadata.")
        records[loop] = record
    return rows, records


def current_checks(work, rows, records):
    seal = work / "SET.sha256"
    if not os.path.lexists(seal):
        return []
    if not seal.is_file() or not (work / "testset" / "manifest.json").is_file():
        raise ValueError("Cannot read the sealed set.")
    _, fingerprint, _ = checked_set(work)
    expected = criteria_hash(sections(work / "CRITERIA.md"))
    return [row for row in rows if row["set_fingerprint"] == fingerprint
            and records[int(row["loop"])].get("criteria_sha256") == expected]


def level_and_problem(work, path, rows, skill_hash, improved):
    problems = gate_problems(work, 2, path if rows else None, skill_hash=skill_hash)
    if problems:
        return 0, problems[0]
    if not any(row["step"] == "2" for row in rows):
        return 1, "Record step 2 with a real run."
    level = 3 if improved else 2
    for target in range(5, 10):
        problems = gate_problems(work, target, path, skill_hash=skill_hash)
        if problems:
            return level, problems[0]
        level = target - 1
    return level, ""


def gate_reason(problem, check, t):
    if problem == "Record a clean step 4 on the current set.":
        if check:
            fields = {key: check[key] for key in ("correct", "total", "defects")}
            return t("clean", **fields), t("clean_next", **fields)
        return t("step4"), t("step4")
    if problem.startswith("Fill CRITERIA.md "):
        return t("criteria"), t("unmeasured_next")
    if problem.startswith("Fill one HARDEN.md section named "):
        return t("harden"), t("harden")
    key = REASONS.get(problem)
    if key:
        return t(key), t(key + "_next") if key + "_next" in TEXT else t(key)
    return problem, problem


def read_field(skill, work, actual, screen):
    has_log = os.path.lexists(work / "FIELD.tsv")
    if not has_log and skill.level != 8:
        return
    lines = field_plan_lines(work)
    if not (lines or has_log):
        return
    try:
        from field_record import FieldError, label, load_log, read_plan, summary
    except ModuleNotFoundError:
        skill.field_lines, skill.broken = [screen.t("field_module")], True
        return
    try:
        skill.field_lines = summary(load_log(work), read_plan(lines), work, screen.lang,
                                    skill_hash=actual)
    except FieldError as exc:
        skill.field_lines, skill.broken = [label(screen.lang, exc.key)], True


def read_skill(skill, work, judges, screen, unknown):
    t = screen.t
    try:
        work.stat()
    except FileNotFoundError:
        skill.level, skill.reason, skill.broken = None, t("missing_work"), True
        return
    rows, records = run_history(work)
    names = {path.name for path in [skill.path, *skill.places]}
    last = records[int(rows[-1]["loop"])] if rows else {}
    if last.get("skill_name", skill.path.name) not in names:
        skill.level, skill.reason = None, t("another")
        return
    actual = skill_fingerprint(skill.path) if rows else None
    saved = last.get("skill_fingerprint")
    peers = current_checks(work, rows, records)
    checks = [row for row in peers if row["step"] == "4"]
    hashes = {records[int(row["loop"])]["skill_fingerprint"] for row in checks}
    # A stale level uses the skill from the last run.
    level, problem = level_and_problem(work, skill.path, rows, saved, len(hashes) > 1)
    skill.level, skill.stale = level, actual != saved
    skill.measured = any(row["set_fingerprint"] != "-" for row in rows)
    skill.first_clean = level == 4 and len(checks) == 1
    for record in records.values():
        unknown.update(name for name in record.get("judges", []) if name not in judges)
        if record["skill_fingerprint"] == actual:
            skill.judges.update(name for name in record.get("judges", []) if name in judges)
    if peers and peers[-1]["regressed_items"]:
        skill.reason = t("regressed", items=peers[-1]["regressed_items"])
        skill.action = t("regressed_next")
    elif skill.stale:
        skill.reason, skill.action = t("changed"), t("changed_next")
    elif level == 8:
        skill.reason = t("done")
    else:
        skill.reason, skill.action = gate_reason(problem, checks[-1] if checks else None, t)
    read_field(skill, work, actual, screen)


def judge_counts(skill, judges, t):
    counts = [judges[name] for name in skill.judges]
    parts = []
    if "wizard" in counts:
        parts.append(t("wizard_count", n=counts.count("wizard"),
                       total=list(judges.values()).count("wizard")))
    if "summon" in counts:
        parts.append(t("summon_count", n=counts.count("summon")))
    return " · ".join(parts)


def skill_line(screen, skill, prefix, more, judges, show_paths):
    name = screen.scrub(skill.name)
    if width(name) > 16:
        screen.line(name, prefix, more)
        prefix, name = more, ""
    stem = pad(name, 17)
    if skill.level is not None:
        bar = "#" * skill.level + "." * (8 - skill.level)
        stem += f"{pad(skill.mark, 4)}[{bar}]  "
    detail = prefix + stem
    indent = pad(more, width(detail))
    reason = screen.scrub(skill.reason)
    field_lines = skill.field_lines
    if field_lines and width(detail + reason + " · " + field_lines[0]) <= 80:
        reason += " · " + field_lines[0]
        field_lines = field_lines[1:]
    counts = judge_counts(skill, judges, screen.t)
    if counts and width(detail + reason + " · " + counts) <= 80:
        reason += " · " + counts
        counts = ""
    screen.line(reason, detail, indent)
    for line in field_lines:
        screen.line(line, indent)
    if counts:
        screen.line(counts, indent)
    if skill.first_clean:
        screen.line(screen.t("first_clean"), indent)
    if show_paths or skill.same_name:
        for place in skill.places:
            screen.line(str(place), more)


def show_branches(screen, groups, branches, judges, show_paths):
    for i, branch in enumerate(groups):
        last = i == len(groups) - 1
        edge = "└─ " if last else "├─ "
        trunk = "   " if last else "│  "
        screen.line(branches[branch], edge, trunk)
        for j, skill in enumerate(groups[branch]):
            end = j == len(groups[branch]) - 1
            skill_line(screen, skill, trunk + ("└─ " if end else "├─ "),
                       trunk + ("   " if end else "│  "), judges, show_paths)
        if not last:
            screen.line("│")


def show_summary(screen, groups, branches, judges):
    columns = (14, 8, 10, 15 if screen.lang == "ko" else 17, 15)
    headings = screen.t("table").split("|")
    screen.line("".join(pad(text, n) for text, n in zip(headings, columns)))
    for branch, skills in groups.items():
        highest = max((s for s in skills if s.level is not None), default=None,
                      key=lambda s: (s.level, not s.stale))
        name = branches[branch]
        if width(name) >= columns[0]:
            screen.line(name)
            name = ""
        cells = (name, str(len(skills)), str(sum(s.measured for s in skills)),
                 str(sum(s.stale for s in skills)), highest.mark if highest else "-")
        screen.line("".join(pad(text, n) for text, n in zip(cells, columns)))
    measured = [s for skills in groups.values() for s in skills if s.measured]
    if measured:
        screen.line()
        screen.line(screen.t("measured"))
        for skill in measured:
            skill_line(screen, skill, "  ", "  ", judges, False)
    screen.line()
    screen.line(screen.t("collapsed", n=sum(not s.measured and s.level is not None
                                            for skills in groups.values() for s in skills)))
    name = branches[next(iter(groups))]
    if not all(char.isalnum() or char in "_-" for char in name):
        name = shlex.quote(name)
    screen.line(screen.t("expand", name=name))


def show_tree(args):
    home = Path.home()
    screen = Screen(args.lang, home)
    t = screen.t
    notices = []
    try:
        map_path = args.map.expanduser() if args.map else home / ".config/skill-tempering/tree.json"
        user = document(map_path, args.map is None, t, notices)
    except READ_ERRORS:
        map_path, user = args.map, {}
        notices.append(t("bad_file", file=map_path.name))
    builtin = document(Path(__file__).resolve().parents[1] / "jobs.json", False, t, notices)
    labels, titles, judges, jobs = catalog(builtin, user, map_path.name, t, notices)
    links = skill_links(user, map_path.name, labels, t, notices)
    first = list(dict.fromkeys(branch for job in jobs for branch in job["branches"]))
    branches = {key: screen.name(labels[key]) for key in [*first, *(b for b in labels if b not in first)]}
    branches[UNASSIGNED] = t("unassigned")
    roots = [home / ".claude/skills", home / ".agents/skills", Path(".claude/skills"), *args.dir]
    skills, broken_links, by_name = discover(roots)
    unknown = set()
    linked = False
    for skill in skills:
        keys = [str(p) for p in [*skill.places, skill.path]]
        keys.extend(p.name for p in [*skill.places, skill.path] if len(by_name[p.name]) == 1)
        skill.branch, work = next((links[key] for key in keys if key in links), (UNASSIGNED, None))
        skill.reason, skill.action = t("unmeasured"), t("unmeasured_next")
        if work:
            linked = True
            try:
                read_skill(skill, map_path.parent / Path(work).expanduser(), judges, screen, unknown)
            except RECORD_ERRORS:
                skill.level, skill.reason, skill.broken = None, t("broken"), True
    groups = {branch: [s for s in skills if s.branch == branch] for branch in branches}
    groups = {key: group for key, group in groups.items() if group}
    selected = groups
    if args.branch is not None:
        options = [(key or "unassigned", key) for key in branches]
        options.extend((label, key) for key, label in branches.items())
        options.extend((clean_text(label), key) for key, names in labels.items()
                       for lang, label in names.items() if lang in ("en", "ko"))
        picked = next((key for label, key in options if label.casefold() == args.branch.casefold()), "")
        selected = {key: value for key, value in groups.items() if key == picked}
        if picked == "":
            notices.append(t("unknown_branch", name=args.branch))
    done = sum(s.level == 8 and not s.stale for s in skills)
    stale_done = sum(s.level == 8 and s.stale for s in skills)
    names = " + ".join(screen.name(job["name"]) for job in jobs)
    heading = [names or t("no_job")]
    if titles:
        current = [title for title in titles if title["at"] <= done][-1]
        heading.append(screen.name(current["name"]))
        upcoming = next((title for title in titles if title["at"] > done), None)
        if upcoming:
            left = upcoming["at"] - done
            label = t("to_title", left=left, name=screen.name(upcoming["name"]))
            if stale_done:
                label += t("retake_title", n=min(left, stale_done))
            heading.append(label)
    screen.line()
    screen.line(t("heading"))
    screen.line(" · ".join(heading))
    screen.line(t("summary", total=len(skills), measured=sum(s.measured for s in skills),
                  again=sum(s.stale for s in skills), done=done))
    screen.line()
    folded = len(skills) > 20 and args.branch is None and not args.all
    if folded:
        show_summary(screen, groups, branches, judges)
    else:
        show_branches(screen, selected, branches, judges, args.all)
    todo = sorted((s for s in skills if s.branch in selected and s.level is not None
                   and (s.level != 8 or s.stale)), key=lambda s: (s.branch not in first, not s.stale, -s.level))
    if todo:
        screen.line()
        screen.line(t("job_next", names=names) if names else t("next"))
        for i, skill in enumerate(todo[:3], 1):
            prefix = f"  {i}. "
            name = screen.scrub(skill.name)
            action = t("changed_next") if skill.stale else skill.action
            if width(name) > 16:
                screen.line(name, prefix)
                screen.line(action, " " * len(prefix))
            else:
                screen.line(action, prefix + pad(name, 17))
    if not linked:
        screen.line(t("link_work", path=map_path))
    if broken_links:
        notices.append(t("broken_links", n=broken_links))
    notices.extend(t("unknown_judge", name=name) for name in sorted(unknown))
    hidden_errors = [s for s in skills if s.level is None and (folded or s.branch not in selected)]
    if hidden_errors:
        screen.line()
        for skill in hidden_errors:
            skill_line(screen, skill, "  ", "  ", judges, False)
    if notices:
        screen.line()
        for notice in notices:
            screen.notice(notice)
    screen.line()
    for key in ("level_note", "change_note", "title_note", "plugins"):
        screen.line(t(key))
    return int(any(skill.broken for skill in skills))
