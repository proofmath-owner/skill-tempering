English | [한국어](README.ko.md)

# skill-tempering

**Temper your skills like a blade.**

Accuracy, speed, tokens, hardening. Each step has to pass before the next one starts.

This is an eight-step order for a skill you already have. Steps 1 to 4 set the criteria and fix what the checks find. Speed and tokens can be skipped with a written reason. Keep a copy from before each change, so a failed try never costs you the skill. One AI coding agent is enough.

| 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Criteria | First real run | Fix | Check | Accuracy | Speed, then tokens | Repeat | Harden |

- See on the same test set whether a change helped or broke something.
- Test the judge too, with wrong answers planted on purpose.
- Know when to stop.

The methods are not new, and other tools use them too. If you want a tool that edits the skill for you, see [Related tools](#related-tools).

The script uses Python 3.9+ and its standard library. It does not call a model or use a database, account, or network. Use fresh sessions of the same agent for the model work.

## Try it in five minutes

The shell commands are for macOS, Linux, and WSL. Run them from the repository root for this practice check with invented notes.
Use names that do not exist yet. If you rerun `cp -R` into an existing folder, it puts a copy inside that folder.

1. Check the bundled set, copy the example, and export the inputs.

   ```sh
   python3 scripts/temper.py check examples/meeting-todos/work
   cp -R examples/meeting-todos my-practice
   mkdir my-practice-session
   cp -R my-practice/skill my-practice-session/skill
   python3 scripts/temper.py export my-practice/work my-practice-session/my-practice-inputs
   ```

   Expect these lines. The fingerprint is the seal's SHA-256 hash.

   ```text
   ok meeting-todos@v1 <fingerprint>
   exported 8 inputs; 3 planted answers are for the grader
   ```

   The export leaves out the three traps, so there are gaps in the input IDs.

2. Open a fresh session of your agent in `my-practice-session` and paste this prompt.

   > Read only `skill/SKILL.md` and the notes under `my-practice-inputs/<id>/notes.txt`.
   > For each input id, write `my-practice-answers/<id>.json`. Each file holds only the JSON array.

3. Grade the answers from the repository root.

   ```sh
   python3 my-practice/grade.py my-practice/work/testset my-practice-session/my-practice-answers --out my-practice-results.json
   ```

   The grader prints the score and wrong IDs to the terminal. For example, `cases right 5/8; wrong: m01 m02 m06; planted answers accepted: none`.
   Replace `N` with the number of different problems you decide to fix. Several wrong items can come from one problem. If the goal allows a miss, add `--note 'allowed misses: <reason>'`.

   Before logging the fixed set, practice step 2 on a separate invented note. Ask the draft skill to answer “Meeting date: 2026-04-01. The team discussed colors and made no decisions.” Expect `[]`. Set `C` to 1 for a correct answer or 0 for a miss, and set `D` to the number of defects.

   ```sh
   python3 scripts/temper.py add my-practice/work --step 2 --skill my-practice/skill --defects D --real practice --correct C --total 1
   python3 scripts/temper.py add my-practice/work --step 4 --skill my-practice/skill --defects N --results my-practice-results.json
   python3 scripts/temper.py show my-practice/work
   ```

   The verdict `ok` only means nothing that was right before is wrong now, so the first row on the test set is always `ok`, even at 3/8.

4. Read the failed cases. Find one rule in `my-practice/work/CRITERIA.md` that the skill omits. Back up `my-practice/skill` to `my-practice-skill-before`, then write that one general rule into `my-practice/skill/SKILL.md`. Copy the edited file to `my-practice-session/skill/SKILL.md`. Repeat step 2 in a new session, changing `my-practice-answers` to `my-practice-answers-2` in the prompt. Grade and record the new results with `--step 4 --change "..."`, replacing `N` with the remaining problem count and `"..."` with the rule you added.

   ```sh
   python3 my-practice/grade.py my-practice/work/testset my-practice-session/my-practice-answers-2 --out my-practice-results-2.json
   ```

   ```sh
   python3 scripts/temper.py add my-practice/work --step 4 --skill my-practice/skill --defects N --results my-practice-results-2.json --change "..."
   python3 scripts/temper.py show my-practice/work
   ```

A strong or lucky first run can already get every case right. Then try your own skill.

After a `regressed` row, go back to step 3 (Fix) in the table below.

See what happened when we ran the example in the [meeting-todos README](examples/meeting-todos/README.md).

A `fail` on a trap is good. The grader rejected the planted wrong answer. The example grader compares answers exactly and rejects all three by construction. Traps test whether a model judge accepts wrong answers.

When finished, delete the `my-practice`, `my-practice-session`, and `my-practice-skill-before` folders and the `my-practice-results*.json` files you made. Git ignores these practice files.

## Use it on your own skill

Copy this folder to `~/.claude/skills/skill-tempering` for Claude Code or `~/.agents/skills/skill-tempering` for Codex. Ask the agent to use skill-tempering on your skill. See [SKILL.md](SKILL.md) for commands and [the manifest example](references/test-set.md) for the first seal.

Keep the work folder outside the skill folder. Here `temper` means `python3 <skill-folder>/scripts/temper.py`. Run `temper init WORK --set NAME`, fill the criteria and manifest, then run `temper seal WORK` before exporting inputs. Start with about five cases and one trap. Grow toward 10 to 50 items as real failures appear.

| Step | What to do |
| --- | --- |
| 1. Criteria | Pick items by file name or date before opening the material. Reserve one for step 2, one for the last run, and a spare if possible. Keep the last-run items unseen. Fill the seven sections of `CRITERIA.md`. |
| 2. First real run | Record loop 0 on real material, then go straight to step 4 with the skill unchanged. |
| 3. Fix | After the starting score, back up the skill and change one thing. |
| 4. Check | Record the unchanged skill's starting score in loop 1. Answer in a fresh session. Grade by script or in another fresh session. |
| 5. Accuracy | Record the clean check as the baseline. Reuse its results if the skill is unchanged. Record seconds and tokens here. |
| 6-1. Speed | Measure seconds on the fixed set, or give a reason to skip. |
| 6-2. Tokens | Measure tokens on the fixed set, or give a reason to skip. When speed matters, an untimed run or a run more than 10% slower than the previous clean speed run needs a new clean speed run. |
| 7. Repeat | With zero open defects and a stop condition, run the measured skill once on the real material set aside. Record why you stopped in `STOP.md`. If the budget runs out with defects open, list them there and stop as `not tempered`. |
| 8. Harden | Record how the next tool checks the skill fingerprint and run both proof trials. |

After loop 1, alternate steps 3 and 4 as needed. Go back to step 3 after a regression in step 5, 6, or 7. Each change is followed by a run on the same set.

The answering session sees only the skill and inputs. For exact comparisons, use a script. Otherwise use another fresh session of the same model as judge. Give it only the text of criteria section 2 and anonymous input-answer pairs with planted wrong answers mixed in. See [test-set.md](references/test-set.md) for shared inputs and real runs. The author session fixes the skill. For a fixed-set run, the grader produces one JSON map covering every item, with values `"pass"` or `"fail"`.

## Field record after +8

Put a plan in section 3 of `CRITERIA.md` before the first real use. Log each start and result, plus the planned masked comparisons with the old version. One model can do this in fresh sessions. See the [field record guide](references/field.md).

Run `temper field WORK` or look next to +8 in the tree. If the field record fails, add the missed flaws to the next test set and go back to step 3.

## Skill tree

Run `temper tree` or `temper tree --lang ko`. It shows the last step passed for each linked skill and what to do next. It only reads. Use `--dir DIR` to add a place to look, `--branch writing` to show one branch, or `--all` to open every branch and see where the skills are installed.

```text
├─ Data
│  ├─ kpi-summary      +3  [###.....]  needs a clean check (now 5/8, defects: 2)
│  └─ csv-cleanup      +8  [########]  passed all 8 steps
│                                      wizards 2/5 · summons 1
```

Choose jobs by ID from [jobs.json](jobs.json) in `my_jobs` in `~/.config/skill-tempering/tree.json`. Use `--map FILE` to read a different file. You can leave the list empty. Jobs put their branches first. Titles are for fun and count skills at +8. A +8? counts only after you measure again and pass.

To add a job, add its key to `jobs` and list it in `my_jobs`. Use an installed skill's folder name as the key in `skills`. Use its path if two skills share a name. A relative `work` path starts at the folder that holds this file. For example,

```json
{
  "my_jobs": ["scribe", "lawyer"],
  "jobs": {"lawyer": {"name": {"en": "Lawyer"}, "branches": ["writing"]}},
  "skills": {"weekly-report": {"branch": "writing", "work": "~/tempering/weekly-report"}}
}
```

To propose a built-in job, add the same `"lawyer"` entry under `jobs` in [jobs.json](jobs.json). Include both an English name and a Korean name.

If another model judged a run, record it with `temper add … --judge grok --judge gemini --judge muse-app`. These names go in `runs/` only. The tree counts each known name once for the current skill version. A grading script needs no judge entry.

## Five tempering wizards

One wizard is enough to temper a skill. Call in wizards of other elements and they can catch what the others miss, so the result is sturdier.

| Fire | Water | Wind | Earth | Lightning |
|---|---|---|---|---|
| Claude | Muse | Gemini | Grok | Codex |

Call them for the step 4 check and the last check. Give a model that did not fix the skill only the [judging material](references/second-model.md). The elements are for fun. They say nothing about order or strength, and you can change them in `jobs.json`.

While we built this repository, an old step 5 row could open later gates. The authors and the earlier checks missed it. A model from another company, seeing the repository for the first time, found it. That is one case, not a promise.

### Summons

Apps and bots can help judge too. A wizard reads the files itself in the terminal. A summon gets the material as text and sends back an answer. The way of working differs. Neither is better. One company can be both.

| Muse app | Grok Bot | Gemini app | dots |
|---|---|---|---|
| [Official page](https://ai.meta.com/muse/) | [Official page](https://x.ai/bot) | [Official page](https://gemini.google.com/app/download) | [Official page](https://chatgpt.com/dots/) |

Tell your agent "call in a summon". Before the first send, it tells you which material goes to which company and asks. If it cannot reach the app, you paste the text yourself. The steps are in [asking an app or bot to judge](references/asking-an-app.md).

**Note:** What you send to a summon goes to that company. Do not send material that others must not see.

To add another app or bot, add one line to `jobs.json`.

Each name is a trademark of its owner. This project is not affiliated with or endorsed by those companies.

## Files and limits

- `scripts/temper.py` keeps the gates, counts, fingerprints, sealed copies, and records.
- `scripts/skill_tree.py` reads installed skills and prints the tree.
- `references/` explains how to prepare the criteria, set, measurements, and handoff.
- `examples/meeting-todos/` shows how to extract to-dos from meeting notes.
- Small sets are noisy. Model answers can vary between runs. A score depends on the set behind it.
- For a single bug or a one-off task, do the work directly.

## Related tools

Several good tools already test skills. We read their public documentation on 2026-12-29 and did not run them.

| Tool | What it is good at | How this one differs |
|---|---|---|
| [skill-creator](https://github.com/anthropics/skills/tree/main/skills/skill-creator) (Anthropic) | Writing a skill, running it with and without the skill or against the old version, a results viewer, tuning the description | This one does not write skills for you or tune when they trigger. It keeps one sealed set, an append-only score file, and written stop conditions |
| [SkillCI](https://github.com/kabirnarang39/skillci) | Regression tests in CI across models, turning a failure into a new test case, security checks | This one has no CI integration, model matrix, or security scan |
| [Caliper](https://github.com/edonadei/caliper), [agent-skill-eval](https://pypi.org/project/agent-skill-eval/) | Running the real agents with and without a skill many times, and comparing success, tokens and time | This one does not run the agent. You or your agent start the sessions |
| [skillgrade](https://github.com/mgechev/skillgrade) | Repeated trials in Docker, scripted, model or human graders | This one has no isolation and no repeated-trial statistics |
| [promptfoo](https://www.promptfoo.dev/docs/guides/test-agent-skills/) | Running the same tasks against two versions of a skill side by side | This one is far smaller and has no web view |

If you want a tool that edits the skill for you, look at these first. [SkillOpt](https://github.com/microsoft/SkillOpt), [darwin-skill](https://github.com/alchaincyf/darwin-skill) and [hermes-agent-self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution) propose edits, test them and keep the better version. We read their documentation but did not run them. This project does not edit for you. You or your agent make each change. Fixed test sets and held-out checks are common in these tools, and the hermes documentation also describes giving known wrong answers to a grader.

What this project adds is mostly the procedure: an order of work, planted wrong answers to test the checker, a gate for each step, and a rule for when to stop. If you want automatic runs or statistics, use one of the tools above. For a run on the same sealed set, put its per-item verdicts in the results JSON and record them with `temper add`.

## License

MIT. See [LICENSE](LICENSE).
