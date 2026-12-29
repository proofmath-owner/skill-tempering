# Meeting to-dos example

Pick out to-dos from short, invented meeting notes. The sample skill is a first draft. The criteria describe what the set is designed to check.

## Check without a model

From the repository root, run the seal check. Then grade against a fresh empty answers folder. All cases fail because nobody answered them, and no trap is accepted.

```sh
python3 scripts/temper.py check examples/meeting-todos/work
empty_answers=$(mktemp -d ./empty-answers.XXXXXX)
python3 examples/meeting-todos/grade.py examples/meeting-todos/work/testset "$empty_answers" --out "$empty_answers/results.json"
cat "$empty_answers/results.json"
rm -r "$empty_answers"
```

The example has eight cases and three traps. Each trap uses the notes and expected file of a hard case and supplies a deliberately wrong answer to the grader. The exact grader rejects all three by construction. A `fail` on a trap is the desired result. Traps matter when a model judges and may accept a wrong answer.

## Run with your agent

Copy and export from the repository root. Use names that do not exist yet. If you rerun `cp -R` into an existing folder, it puts a copy inside that folder.

```sh
cp -R examples/meeting-todos my-practice
mkdir my-practice-session
cp -R my-practice/skill my-practice-session/skill
python3 scripts/temper.py export my-practice/work my-practice-session/my-practice-inputs
```

The export prints `exported 8 inputs; 3 planted answers are for the grader`. The traps stay out of the export, leaving gaps in the input IDs.

In `my-practice-session`, open a fresh session or start a subagent of the same model with no inherited conversation. Give it this prompt.

> Read only `skill/SKILL.md` and the notes under `my-practice-inputs/<id>/notes.txt`.
> For each input id, write `my-practice-answers/<id>.json`. Each file holds only the JSON array.

For a fresh command-line session with Claude Code:

```sh
claude -p --allowedTools "Read,Write,Glob" 'Read only skill/SKILL.md and the notes under my-practice-inputs/<id>/notes.txt. For each input id, write my-practice-answers/<id>.json. Each file holds only the JSON array.'
```

For a fresh command-line session with Codex:

```sh
codex exec --sandbox workspace-write --skip-git-repo-check 'Read only skill/SKILL.md and the notes under my-practice-inputs/<id>/notes.txt. For each input id, write my-practice-answers/<id>.json. Each file holds only the JSON array.'
```

Grade the answers from the repository root. The grader prints the score and wrong IDs to the terminal.

```sh
python3 my-practice/grade.py my-practice/work/testset my-practice-session/my-practice-answers --out my-practice-results.json
```

Replace `N` with the number of different problems you decide to fix. Several wrong items can come from one problem. If the goal allows a miss, add `--note 'allowed misses: <reason>'`.

Before logging the fixed set, use the separate invented note in step 3 of the [quick try](../../README.md#try-it-in-five-minutes) to practice step 2. Set `C` to 1 for a correct answer or 0 for a miss, and set `D` to the number of defects.

```sh
python3 scripts/temper.py add my-practice/work --step 2 --skill my-practice/skill --defects D --real practice --correct C --total 1
python3 scripts/temper.py add my-practice/work --step 4 --skill my-practice/skill --defects N --results my-practice-results.json
python3 scripts/temper.py show my-practice/work
```

## What happened when we ran it

On 2026-12-29 we ran three loops once with each of two agents. Every answer came from a new session. Loop 1 is the draft as shipped. Loop 2 adds the rule about tasks without a deadline. Loop 3 also adds the rule about tasks nobody takes.

| Agent | Loop 1 | Loop 2 | Loop 3 |
| --- | --- | --- | --- |
| Claude Code 2.1.358, Claude Opus 5.6 | 3/8, 26 s | 7/8, 39 s | 8/8, 39 s |
| Codex CLI 0.180.0, gpt-6.2-sol, medium effort | 1/8, 30 s | 5/8, 28 s | 7/8, 29 s |

The seconds are the answering sessions only. Codex still missed m03 after loop 3. The next step would be to write the weekday rule from `CRITERIA.md` into the skill and check again.

We had run the same three loops once before, when line 2 of m09 was worded differently. The totals were the same for both agents. In that run Codex got m03 right in loop 2 and wrong in loop 3, so the script marked loop 3 `regressed` although the total had gone up from 5 to 7. The added rule has nothing to do with m03, so this may be ordinary variation between runs.

These are very few runs on a small invented set. Your numbers may differ. They say nothing about other skills or about which agent is better.

Follow step 4 of the [quick try](../../README.md#try-it-in-five-minutes) to fix one rule, run the check again, and clean up.
