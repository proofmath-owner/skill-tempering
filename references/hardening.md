# Hardening

Keep order, conditions, counts, fingerprints, and records in code. The final real run uses material set aside before fixing, the current criteria section 2, and the same skill fingerprint as the latest run on the current set. Record it as step 7 with `--real` and zero defects.

In `STOP.md`, give the stop reason, the last score row, and the remaining risks. Run `gate WORK --to 8 --skill SKILL_DIR`. Fill the five level-2 sections of `HARDEN.md` before running the done gate.

## Steps

List each step and say whether code, a model, or a person performs it. For a model or person, explain why.

## Gate

Have the next tool run `gate WORK --to done --skill SKILL_DIR` and stop if it fails. This checks the current fingerprint against the last record. If there is no next tool, write `Not needed: <reason>`.

## Proof

Use a copy of the work folder with a temporary Proof entry such as `Proof trial in progress.` Remove the trailing real step 7 rows from `SCORE.tsv` in the copy. Use the spare held-out item, or the last-run item if there is no spare. Have the user review its output or judge it as in step 2. Record it as the final real run in the copy and update the last score row in the copy's `STOP.md`. Run the next tool and its done gate. If there is no next tool, run the gate directly. Delete the proof run's row in the copy and run the same check again to confirm it stops. Write both observed results in the original `HARDEN.md` before running the final done gate.

## Way around

Say how an emergency bypass works and where the operator writes who used it and why.

## Operation

Say when this runs, who owns it, what to do on failure, and what to watch. Measure again after changing the model or the skill. Add new real failures to the next set version.

For a [field record](field.md), make the skill's entry command call `temper field WORK --skill SKILL_DIR --model NAME --start USE_NAME` before each use in the plan. The tool sees only uses that call `--start`.
