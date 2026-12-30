---
name: skill-tempering
description: Use to improve a skill or repeatable process by measuring it on a fixed set of real cases. Do not use for a single bug or a one-off task.
---

# skill-tempering

Use one model. Make one change at a time after the starting score. In the commands below, `temper` means `python3 <skill-folder>/scripts/temper.py`.

Keep `WORK`, exports, and answers outside `SKILL_DIR`. If an existing skill already fits, use it. Otherwise record what you considered and why it did not fit. Use real cases. The bundled example uses invented notes.

Run `temper tree` to see the steps passed by installed skills.
If a model judged a run, record it with `temper add … --judge NAME`.
See [how to ask an app or bot to judge](references/asking-an-app.md).

## 1. Criteria

First, pick held-out items by file name or date before opening the material. Set aside at least two, one for step 2 and one for the last run, plus a spare if possible. No one who writes or fixes the skill, including you, and no agent working for the user opens a last-run item before that run.

Run `temper init WORK --set NAME`. Fill the seven sections in [criteria.md](references/criteria.md). Use the [manifest example](references/test-set.md) to prepare about five cases and one trap in `WORK/testset`. Build the first trap around a rule a careless answer would break. Add traps from real mistakes in the next set version. Seal the set before step 4. Run `temper gate WORK --to 2`.

## 2. First real run

Use the same separation as step 4. For a model judge, follow the [real-run check](references/test-set.md#real-runs) with one or two planted answers. Record only the real item in loop 0 and put the planted result in `--note`.

`temper add WORK --step 2 --skill SKILL_DIR --defects N --real NAME --correct C --total T`

Record step 2 before any other row. Real runs need at least one item and have verdict `-`. Count defects as problems you decided must be fixed. If the goal allows a miss, say so in `--note`.

Go straight to step 4 with the skill unchanged. Loop 1 is the starting score on the set.

## 3. Fix

Pass `temper gate WORK --to 3` before fixing. It needs a step 4 run on the current seal and criteria section 2. Defects and false passes can still be open. Back up the skill, make one change, and keep the set fixed. Describe the change with `--change` in the next row. Use [fixing.md](references/fixing.md).

## 4. Check

For loop 1, use the unchanged skill from step 2. The first step 4 warns if the skill changed. Run `temper seal WORK` if needed, then `temper gate WORK --to 4`. If section 2 changes after a scored run, reseal with a new version before using this gate. After a reseal, use this gate and run step 4 on the new version before returning to step 3. Run `temper export WORK OUT` into a fresh or empty folder, or reuse the export of the same seal.

- **Answering.** Start a fresh session of the same model in a folder without the criteria or expected answers. Give it only the skill and inputs. Choose one session for the set or one per item and keep that choice for each loop.
- **Judging.** Use a script for exact comparisons. Otherwise give a different fresh session of the same model only the text of criteria section 2 and anonymous input-answer pairs with the planted answers mixed in. Keep a case and its trap in separate judging sessions if they share an input.

The author or fixer session does neither job. The script or judge gives one JSON object covering every manifest id, such as `{"m01":"pass","m02":"fail"}`. A case passes if its answer is correct. A trap passes if its wrong answer is accepted. That is a false pass. Write a fresh results file for every loop. Never reuse a file name. Use [test-set.md](references/test-set.md) and [scoring.md](references/scoring.md).

`temper add WORK --step 4 --skill SKILL_DIR --defects N --results FILE`

After loop 1, alternate steps 3 and 4 as needed. Fix any remaining open defects before step 5. With zero defects, explain any misses in `--note` starting with `allowed misses: `. `temper gate WORK --to 5` needs the latest step 4 to be clean on the current seal and criteria section 2. If section 2 changes after a scored run, bump the manifest version, reseal, and run step 4 again.

## 5. Accuracy

Keep the latest clean step 4 measurement as the baseline. If the skill or set changed, return to step 4. Otherwise copy the results to a new file and record them at step 5. Carry over any `allowed misses: ` note and the seconds and tokens of that run. Step 6-2 uses a token count from the current clean step 5 or a later clean 6-1. Follow the [token counting rules](references/speed-and-tokens.md#6-2-tokens).

`temper add WORK --step 5 --skill SKILL_DIR --defects 0 --results FILE --seconds S --tokens T --tokens-how measured`

Omit unavailable measures or use `--tokens-how estimate` with an estimate. If only tokens matter, step 5 supplies the token baseline.

## 6. Speed, then tokens

Pass `temper gate WORK --to 6`. Measure seconds with step `6-1` and tokens with step `6-2`. Do both without losing case score from step 5 and with zero false passes. When speed matters, time the token run. An untimed token run or one more than 10% slower than the previous clean speed run needs a later clean speed run. See [speed-and-tokens.md](references/speed-and-tokens.md) for commands and skip reasons.

## 7. Repeat

Pass `temper gate WORK --to 7`. Keep loop numbers increasing. A regression at step 5, 6, or 7 sends you back to step 3. If the same kind of defect returns twice, change the design.

With zero open defects, stop when you reach the goal, two loops in a row show no improvement after trying a different method, or the user's budget runs out. If the budget runs out with defects open, stop as `not tempered`. List the open defects in `STOP.md` and leave the gates closed.

Use the same skill fingerprint as the latest fixed-set run on the real material set aside in step 1. Judge as in step 2, and record the real item as the last row. If there is a miss with zero defects, start `--note` with `allowed misses: ` and give the reason.

`temper add WORK --step 7 --skill SKILL_DIR --defects N --real NAME --correct C --total T`

If this run has defects, return to step 3 and reserve fresh real material for the next final run. Keep it unseen while fixing. When the run is clean, record the stop reason, last score row, and remaining risks in `STOP.md`. Run `temper gate WORK --to 8 --skill SKILL_DIR`.

## 8. Harden

Keep step order, conditions, counts, fingerprints, and records in code. Fill `HARDEN.md` and run both proof trials as described in [hardening.md](references/hardening.md). Run `temper gate WORK --to done --skill SKILL_DIR` after recording the proof. Have the next tool run that same command. If there is no next tool, give the reason in `## Gate`.

[An optional second model](references/second-model.md) can review as a judge. This works with fresh sessions of one model.

## After +8: field record

```text
temper field WORK --skill SKILL_DIR --model NAME --start USE_NAME
temper field WORK --skill SKILL_DIR --result USE --fixed N --must-fix N --fatal N --judge NAME
temper field WORK --compare USE --winner new|old|tie --judge NAME
```

Write the plan before the first use. Start each record before you see the result. Use a fresh session of the same model to judge hidden, shuffled comparisons. See the [field record guide](references/field.md) for the plan, fixes to the log, and `temper field WORK` status. If it fails, add the missed flaws to the next test set and go back to step 3.
