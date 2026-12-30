"""Keep an append-only record of work after the done gate."""
import csv
import hashlib
import io
import json
import os
import re
import stat
import sys
from argparse import ArgumentTypeError
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from temper import count, field_plan_lines, gate_problems, inside, measurement, skill_fingerprint

HEADER = ("use event time name skill_fingerprint model plan plan_uses plan_line plan_compare "
          "produced fixed must_fix fatal "
          "seconds tokens judge made_by_judge winner note").split()
IDENTITY = ("plan", "skill_fingerprint", "model")
PLAN_FIELDS = ("plan_uses", "plan_line", "plan_compare")
RESULT = ("produced", "fixed", "must_fix", "fatal", "seconds", "tokens", "made_by_judge")
WINNERS = ("new", "old", "tie")
DIGEST = re.compile(r"[0-9a-f]{64}")
TEXT = {
    "progress": ("field {done}/{uses}", "실전 재는 중 {done}/{uses}"),
    "passed": ("field passed {done}/{uses}", "실전 통과 {done}/{uses}"),
    "failed": ("field failed", "실전 실패"),
    "failed_start": ("Fix the skill before starting again after a field failure.",
                     "실전 실패 기록이 있습니다. 스킬을 고친 뒤 다시 시작하세요."),
    "again": ("measure again in the field", "실전 다시 재야 함"),
    "back": ("Go back to step 3", "3단계로 돌아갑니다"),
    "missing": ("missing record {uses}", "기록 빠짐 {uses}"),
    "fatal": ("a fatal flaw was found", "치명적인 흠이 나옴"),
    "over": ("too many uses needed fixes", "꼭 고칠 흠이 있는 번이 너무 많음"),
    "lost": ("the old version won more often", "앞 판이 더 많이 이김"),
    "turns": ("compare at uses {uses}", "비교할 차례 {uses}"),
    "compare": ("won {wins} of {total} against the old version", "앞 판과 {total}번 비교해 {wins}번 이김"),
    "better": ("better in all {total} comparisons, {wins} wins", "앞 판과 {total}번 비교해 {wins}번 나음"),
    "met": ("met the limit", "선을 지킴"),
    "self": ("skill maker judged {n}", "스킬을 만든 쪽이 판정한 기록 {n}개"),
    "corrections": ("corrections {n}", "바로잡음 {n}개"),
    "improved": ("corrections that improved results {n}", "결과를 좋게 바꾼 바로잡음 {n}개"),
    "plan_changes": ("plan changed {n} time{plural} after starting", "계획을 바꿔 다시 셈 {n}번"),
    "previous": ("previous batches {n}, failed {failed}", "앞 실전 {n}묶음 · 실패 {failed}묶음"),
    "start_ok": ("started use {n}", "{n}번 사용 시작"),
    "no_plan": ("No field plan yet", "실전 계획이 없습니다"),
    "bad_plan": ("Check the Field lines in CRITERIA.md section 3.",
                 "CRITERIA.md 3절의 Field 줄을 확인하세요."),
    "short_plan": ("Plan at least five uses and give a reason for fewer than ten.",
                   "다섯 번 이상으로 잡고, 열 번보다 적으면 이유를 적으세요."),
    "bad_log": ("Could not read FIELD.tsv.", "FIELD.tsv 기록을 읽지 못함"),
    "bad_work": ("Check WORK and SKILL_DIR.", "작업 폴더와 스킬 폴더를 확인하세요."),
    "outside": ("Put WORK outside SKILL_DIR.", "작업 폴더를 스킬 폴더 밖에 두세요."),
    "done_gate": ("Pass the done gate before starting.", "시작하기 전에 done 관문을 통과하세요."),
    "start_args": ("Give --start a name, with --skill and --model.",
                   "--start에 이름을 적고 --skill과 --model을 넣으세요."),
    "result_args": ("Give --result a use number and supply --skill.",
                    "--result에 번호를 적고 --skill을 넣으세요."),
    "use": ("Give a positive use number.", "사용 번호는 1 이상으로 적으세요."),
    "planned": ("Compare a use listed in Field compare.", "Field compare에 적은 번호를 비교하세요."),
    "full": ("All planned uses have started.", "계획에 적은 사용을 모두 시작했습니다."),
    "unstarted": ("Start this use first.", "이 번호의 사용을 먼저 시작하세요."),
    "duplicate": ("This use already has that entry. Use --correct to fix it.",
                  "이미 기록이 있습니다. 고치려면 --correct를 쓰세요."),
    "no_entry": ("There is no entry to correct.", "바로잡을 기록이 없습니다."),
    "need_note": ("Give the reason for --correct in --note.", "--note에 바로잡는 이유를 적으세요."),
    "options": ("Check which flags go with this field command.", "이 명령에 맞는 옵션을 확인하세요."),
    "counts": ("Use whole numbers with produced ≥ fixed ≥ must-fix ≥ fatal ≥ 0.",
               "흠의 수는 0 이상의 정수로 적고 각 수의 크기를 확인하세요."),
    "measure": ("Give valid seconds or tokens, or leave them out.",
                "초와 토큰 수에는 잰 값을 적으세요. 모르면 비워 두세요."),
    "judge": ("Give a judge name.", "판정한 쪽의 이름을 적으세요."),
    "winner": ("Give --winner new, old, or tie.", "--winner에 new, old, tie 중 하나를 적으세요."),
    "one_line": ("Use short, single-line names and notes.", "이름과 메모는 짧게 한 줄로 적으세요."),
}


def label(lang, key, **values):
    return TEXT[key][lang == "ko"].format(**values)


class FieldError(ValueError):
    def __init__(self, key):
        self.key = key
        super().__init__(TEXT[key][0])


def check(condition, key):
    if not condition:
        raise FieldError(key)


def whole(value, key):
    try:
        return count(value)
    except (ArgumentTypeError, ValueError) as exc:
        raise FieldError(key) from exc


@dataclass(frozen=True)
class Plan:
    uses: int
    line: int
    compare: frozenset
    fingerprint: str


def comparison_uses(value, uses, error):
    picks = [whole(part.strip(), error) for part in value.split(",")]
    check(len(set(picks)) == len(picks) >= 2 and all(1 <= use <= uses for use in picks), error)
    return frozenset(picks)


def use_list(uses):
    return ", ".join(str(use) for use in sorted(uses))


def read_plan(lines):
    if not lines:
        return None
    values = {key: value.strip() for _, key, value in lines}
    check(len(values) == len(lines) and {"uses", "fatal", "compare"} <= values.keys()
          and values["fatal"], "bad_plan")
    amount, sep, reason = values["uses"].partition(" - ")
    uses = whole(amount.strip(), "bad_plan")
    check(uses >= 5 and (uses >= 10 or sep and reason.strip()), "short_plan")
    if "line" not in values and uses <= 10:
        values["line"] = "1" if uses == 10 else "0"
    limit = whole(values.get("line", ""), "bad_plan")
    picks = comparison_uses(values["compare"], uses, "bad_plan")
    fingerprint = hashlib.sha256("\n".join(line for line, _, _ in lines).encode("utf-8")).hexdigest()
    return Plan(uses, limit, picks, fingerprint)


def saved_plan(row):
    uses = whole(row["plan_uses"], "bad_log")
    check(uses >= 5, "bad_log")
    limit = whole(row["plan_line"], "bad_log")
    picks = comparison_uses(row["plan_compare"], uses, "bad_log")
    return Plan(uses, limit, picks, row["plan"])


def check_cells(cells):
    check(all(len(cell) <= csv.field_size_limit() and not re.search(r"[\0\t\r\n]", cell)
              for cell in cells), "one_line")


def check_result(row):
    fixed, must_fix, fatal = (whole(row[key], "counts") for key in ("fixed", "must_fix", "fatal"))
    check(fatal <= must_fix <= fixed
          and (not row["produced"] or fixed <= whole(row["produced"], "counts")), "counts")
    if row["seconds"]:
        try:
            measurement(row["seconds"])
        except ArgumentTypeError as exc:
            raise FieldError("measure") from exc
    if row["tokens"]:
        whole(row["tokens"], "measure")
    check(row["made_by_judge"] in ("0", "1"), "bad_log")


@dataclass
class Batch:
    plan: Plan
    skill_hash: str
    model: str
    skill_path: str
    starts: dict = field(default_factory=dict)
    results: dict = field(default_factory=dict)
    comparisons: dict = field(default_factory=dict)

    @property
    def skill_and_model(self):
        return self.skill_hash, self.model

    @property
    def scope(self):
        return self.plan.fingerprint, *self.skill_and_model

    def failure_reasons(self):
        reasons = []
        if any(int(row["fatal"]) for row in self.results.values()):
            reasons.append("fatal")
        if sum(int(row["must_fix"]) > 0 for row in self.results.values()) > self.plan.line:
            reasons.append("over")
        winners = [row["winner"] for row in self.comparisons.values()]
        remaining = len(self.plan.compare) - len(winners)
        if winners.count("old") - winners.count("new") > remaining:
            reasons.append("lost")
        return reasons


@dataclass
class History:
    batches: list[Batch] = field(default_factory=list)
    corrections: int = 0
    improving_corrections: int = 0

    @property
    def latest(self):
        return self.batches[-1] if self.batches else None

    def failed_batch(self, skill_hash, model):
        return next((batch for batch in reversed(self.batches)
                     if batch.skill_and_model == (skill_hash, model) and batch.failure_reasons()), None)

    def plan_changes(self):
        # A new batch already implies a change in plan, skill, or model.
        return sum(before.skill_and_model == after.skill_and_model
                   for before, after in zip(self.batches, self.batches[1:]))

    def apply(self, row):
        check_cells(row.values())
        use = whole(row["use"], "use")
        check(use > 0, "use")
        scope = tuple(row[key] for key in IDENTITY)
        check(row["time"].strip() and row["model"].strip()
              and DIGEST.fullmatch(row["skill_fingerprint"]) and DIGEST.fullmatch(row["plan"]), "bad_log")
        event = row["event"]
        if event == "start":
            self.start(row, use, scope)
            return
        batch = self.latest
        check(batch and use in batch.starts, "unstarted")
        check(scope == batch.scope and not any(row[key] for key in PLAN_FIELDS), "bad_log")
        if event == "correct-start":
            check(row["name"].strip() and row["note"].strip()
                  and not any(row[key] for key in (*RESULT, "judge", "winner")), "bad_log")
            batch.starts[use] = row["name"]
            self.corrections += 1
            return
        check(row["name"] == batch.starts[use], "bad_log")
        check(event in ("result", "compare", "correct"), "bad_log")
        check(row["judge"].strip(), "judge")
        if event == "compare" or event == "correct" and row["winner"]:
            check(row["winner"] in WINNERS, "winner")
            check(use in batch.plan.compare and not any(row[key] for key in RESULT), "bad_log")
            entries = batch.comparisons
        else:
            check(not row["winner"], "bad_log")
            check_result(row)
            entries = batch.results
        if event == "correct":
            check(use in entries, "no_entry")
            check(row["note"].strip(), "need_note")
            self.corrections += 1
            previous = entries[use]
            if row["winner"]:
                self.improving_corrections += previous["winner"] != row["winner"]
            else:
                self.improving_corrections += any(int(row[key]) < int(previous[key]) for key in ("must_fix", "fatal"))
        else:
            check(use not in entries, "duplicate")
        entries[use] = row

    def start(self, row, use, scope):
        check(row["name"].strip() and not any(row[key] for key in (*RESULT, "judge", "winner")), "bad_log")
        batch = self.latest
        if batch is None or scope != batch.scope:
            path = json.loads(row["note"])
            check(isinstance(path, str) and path and "\0" not in path, "bad_log")
            batch = Batch(saved_plan(row), row["skill_fingerprint"], row["model"], path)
            self.batches.append(batch)
        else:
            check(not any(row[key] for key in (*PLAN_FIELDS, "note")), "bad_log")
        check(use == len(batch.starts) + 1 and use <= batch.plan.uses, "bad_log")
        batch.starts[use] = row["name"]


@contextmanager
def open_log(path, *, write=False, create=False):
    check(not os.path.lexists(path) or path.is_file() and not path.is_symlink(), "bad_log")
    flags = (os.O_RDWR | os.O_APPEND) if write else os.O_RDONLY
    if create:
        flags |= os.O_CREAT
    fd = os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0), 0o666)
    with os.fdopen(fd, "a+b" if write else "rb") as stream:
        check(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), "bad_log")
        if os.name == "nt":
            import msvcrt
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK if write else msvcrt.LK_RLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        yield stream


def read_log(stream):
    stream.seek(0)
    data = stream.read()
    log = History()
    if data:
        try:
            check(data.endswith(b"\n"), "bad_log")
            rows = csv.reader(io.StringIO(data.decode("utf-8"), newline=""), delimiter="\t", strict=True)
            check(next(rows, None) == HEADER, "bad_log")
            for cells in rows:
                check(len(cells) == len(HEADER), "bad_log")
                log.apply(dict(zip(HEADER, cells)))
        except (ValueError, csv.Error, RecursionError) as exc:
            raise FieldError("bad_log") from exc
    return log, not data


def load_log(work):
    try:
        with open_log(work / "FIELD.tsv") as stream:
            return read_log(stream)[0]
    except FileNotFoundError:
        return History()
    except OSError as exc:
        raise FieldError("bad_log") from exc


def current(batch, plan, skill_hash, model):
    if plan is None or plan.fingerprint != batch.plan.fingerprint:
        return False
    check(plan == batch.plan, "bad_log")
    return (skill_hash, model) == batch.skill_and_model


def actual_skill_hash(batch, work, skill_hash):
    if skill_hash is not None:
        return skill_hash
    try:
        return skill_fingerprint(work / batch.skill_path)
    except (OSError, ValueError, RuntimeError):
        return None


def batch_summary(batch, lang):
    def show(key, **values):
        return label(lang, key, **values)

    plan = batch.plan
    done = 0
    while done + 1 in batch.results:
        done += 1
    missing = [use for use in range(done + 1, max(batch.results, default=0)) if use not in batch.results]
    total = len(batch.comparisons)
    wins = sum(row["winner"] == "new" for row in batch.comparisons.values())
    reasons = batch.failure_reasons()
    complete = done == plan.uses and total == len(plan.compare)
    state = "failed" if reasons else "passed" if complete else "progress"
    lines = [show(state, done=done, uses=plan.uses)]
    if reasons:
        lines.extend(show(reason) for reason in reasons)
        lines.append(show("back"))
    if missing:
        lines.append(show("missing", uses=use_list(missing)))
    better = total == len(plan.compare) and wins == total
    if total:
        lines.append(show("better" if better else "compare", wins=wins, total=total))
    else:
        lines.append(show("turns", uses=use_list(plan.compare)))
    if state == "passed" and not better:
        lines.append(show("met"))
    made_by_judge = sum(row["made_by_judge"] == "1" for row in batch.results.values())
    if made_by_judge:
        lines.append(show("self", n=made_by_judge))
    return lines


def summary(log, plan, work, lang, *, skill_hash=None, model=None):
    def show(key, **values):
        return label(lang, key, **values)

    latest = log.latest
    batch = None
    if latest is not None:
        skill_hash = actual_skill_hash(latest, work, skill_hash)
        model = latest.model if model is None else model
        is_current = current(latest, plan, skill_hash, model)
        batch = log.failed_batch(skill_hash, model) or (latest if is_current else None)
    if batch is not None:
        lines = batch_summary(batch, lang)
    elif latest is not None:
        lines = [show("again")]
    elif plan is None:
        lines = [show("no_plan")]
    else:
        lines = [show("progress", done=0, uses=plan.uses), show("turns", uses=use_list(plan.compare))]
    changes = log.plan_changes()
    if changes:
        lines.append(show("plan_changes", n=changes, plural="" if changes == 1 else "s"))
    include_latest = (batch is None and latest is not None
                      and latest.skill_and_model != (skill_hash, model))
    previous = log.batches if include_latest else log.batches[:-1]
    if include_latest or any(batch.skill_and_model != latest.skill_and_model for batch in previous):
        failed = sum(bool(batch.failure_reasons()) for batch in previous)
        lines.append(show("previous", n=len(previous), failed=failed))
    if log.corrections:
        lines.append(show("corrections", n=log.corrections))
    if log.improving_corrections:
        lines.append(show("improved", n=log.improving_corrections))
    return lines


def get_action(args):
    result_options = args.judge_made_skill or any(getattr(args, key) is not None for key in RESULT[:-1])
    if args.result is not None:
        check(args.skill, "result_args")
        check(args.winner is None and not args.correct, "options")
        return "result"
    check(not result_options, "options")
    if args.compare is not None:
        check(not args.correct, "options")
        return "compare"
    check(args.winner is None and args.judge is None, "options")
    if args.start is not None:
        if args.correct is not None:
            check(args.start.strip(), "start_args")
            return "correct-start"
        check(args.note is None, "options")
        check(args.start.strip() and args.skill and args.model and args.model.strip(), "start_args")
        return "start"
    check(args.note is None and args.correct is None, "options")
    return None


def new_row(args, action, log, plan, skill_hash):
    row = dict.fromkeys(HEADER, "")
    row.update(event=action, time=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    batch = log.latest
    if action == "start":
        check(log.failed_batch(skill_hash, args.model) is None, "failed_start")
        scope = (plan.fingerprint, skill_hash, args.model)
        use = 1
        if batch is not None and current(batch, plan, skill_hash, args.model):
            use = len(batch.starts) + 1
            check(use <= plan.uses, "full")
        else:
            skill, work = args.skill.resolve(), args.work.resolve()
            try:
                path = os.path.relpath(skill, work)
            except ValueError:
                path = str(skill)
            row.update(note=json.dumps(path), plan_uses=str(plan.uses), plan_line=str(plan.line),
                       plan_compare=use_list(plan.compare))
        row.update(use=str(use), name=args.start)
    else:
        check(batch is not None, "unstarted")
        model = batch.model if args.model is None else args.model
        check(current(batch, plan, actual_skill_hash(batch, args.work, skill_hash), model), "again")
        use = whole(args.correct if action == "correct-start" else getattr(args, action), "use")
        check(use > 0, "use")
        scope = batch.scope
        row.update(use=str(use), name=batch.starts.get(use, ""), judge=args.judge or "",
                   note=args.note or "")
        if action == "compare":
            check(use in plan.compare, "planned")
            check(args.winner in WINNERS, "winner")
            row["winner"] = args.winner
        elif action == "result":
            row.update({key: getattr(args, key) or "" for key in RESULT[:-1]})
            row["made_by_judge"] = "1" if args.judge_made_skill else "0"
        else:
            row["name"] = args.start
        if args.correct is not None:
            check(row["note"].strip(), "need_note")
            if action != "correct-start":
                row["event"] = "correct"
    row.update(zip(IDENTITY, scope))
    return row


def append(args, action, plan, skill_hash):
    try:
        with open_log(args.work / "FIELD.tsv", write=True, create=action == "start") as stream:
            log, empty = read_log(stream)
            row = new_row(args, action, log, plan, skill_hash)
            log.apply(row)
            buffer = io.StringIO(newline="")
            writer = csv.writer(buffer, delimiter="\t", lineterminator="\n")
            if empty:
                writer.writerow(HEADER)
            writer.writerow(row[key] for key in HEADER)
            stream.write(buffer.getvalue().encode("utf-8"))
            stream.flush()
    except FileNotFoundError as exc:
        raise FieldError("unstarted" if action != "start" else "bad_work") from exc
    except OSError as exc:
        raise FieldError("bad_log") from exc
    return log, row


def run_field(args):
    from skill_tree import Screen

    screen = Screen(args.lang, Path.home())
    errors = Screen(args.lang, Path.home(), out=sys.stderr)
    try:
        action = get_action(args)
        check(args.work.is_dir(), "bad_work")
        plan = read_plan(field_plan_lines(args.work))
        skill_hash = None
        if args.skill:
            if action:
                check(not inside(args.work, args.skill), "outside")
            skill_hash = skill_fingerprint(args.skill)
        if action == "start":
            check_cells((args.start, args.model))
            if plan is None or gate_problems(args.work, 9, args.skill, skill_hash=skill_hash):
                check(load_log(args.work).failed_batch(skill_hash, args.model) is None, "failed_start")
                raise FieldError("no_plan" if plan is None else "done_gate")
        if action:
            check(plan is not None, "no_plan")
            log, row = append(args, action, plan, skill_hash)
            if action == "start":
                screen.line(label(args.lang, "start_ok", n=row["use"]))
        else:
            log = load_log(args.work)
        for line in summary(log, plan, args.work, args.lang, skill_hash=skill_hash, model=args.model):
            screen.line(line)
    except FieldError as exc:
        errors.line(label(args.lang, exc.key))
        return 2
    except (OSError, ValueError, RuntimeError, csv.Error) as exc:
        errors.line(label(args.lang, "bad_work") if args.lang == "ko" else str(exc))
        return 2
