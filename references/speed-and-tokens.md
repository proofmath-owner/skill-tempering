# Speed, then tokens

Pass the step 6 gate before measuring. Record step 5 after the latest clean step 4, with the same skill, seal, criteria section 2, and results. Record seconds and token counts on that row. If tokens are measured later, collect them at step 6-1 before starting step 6-2. When speed is skipped, step 5 supplies the token baseline.

For each change, run the same set again and compare with step 5. Record each required measure without losing case score or adding false passes. The gate takes the latest clean row for each measure that meets those conditions after step 5. Go back to step 3 after a regression.

## 6-1 Speed

Record `--seconds` and, where known, `--calls`. Use the same timing method each time. Try one change, such as simplifying a fixed step or running independent items in parallel.

`temper add WORK --step 6-1 --skill SKILL_DIR --defects N --results FILE --seconds S`

If speed does not matter, write `Speed not needed: <reason>` in criteria section 3 and leave out the 6-1 rows.

## 6-2 Tokens

Count the answering sessions only, including their retries and failures. If the tool reports a breakdown, sum uncached input, cached input, and output, including thinking tokens. Use `measured` when the tool reports all counts. If it reports only one total, use it as `estimate` and say in `--note` what it covers. Use `estimate` whenever any count is estimated. Keep the same method every time.

Try moving fixed work to code, shortening prompts, or requesting less output. When the skill changes, rerun the set on the changed skill. If you use a cache in normal operation, key it on the input and the effective skill and model settings. Keep the measurement conditions comparable.

`temper add WORK --step 6-2 --skill SKILL_DIR --defects N --results FILE --tokens T --tokens-how measured`

The baseline is the latest clean row with a token count of the same kind, either the current step 5 after the latest step 4 or a later 6-1 on that seal. If a change does not reduce tokens, undo it by default. Run the set once more on the restored skill and record that run at step 6-2 with `--note 'not reduced: <what was tried>'`. If both score and token notes are needed, use `allowed misses: <reason> | not reduced: <reason>`. Record cost where known. Moving work to a more expensive model does not count as a token reduction.

When speed matters, include `--seconds` on the token row. Compare the chosen token run with the latest clean speed run between step 5 and the token run that meets the step 5 case score or improves it. If the token run has no seconds or is more than 10% slower, record a later clean 6-1 without losing case score from step 5.

If tokens do not matter, write `Tokens not needed: <reason>` in criteria section 3 and leave out the 6-2 rows. If nearly all tokens come from the agent's fixed overhead, a shorter skill will make little difference in the count. Skipping tokens with that reason is the honest choice.
