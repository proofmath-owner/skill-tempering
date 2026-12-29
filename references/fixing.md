# Fixing

Step 2 is loop 0 on real material. Then run step 4 with the skill unchanged to get the starting score in loop 1. After that, alternate steps 3 and 4, one change followed by the same set. When you reseal, score the new version at step 4 before using the step 3 gate again. Loop numbers keep increasing.

1. Read the judged results and identify what must be fixed.
2. Find the cause. Before each change, keep a copy of the skill folder outside `SKILL_DIR` and `WORK/testset`, or commit it so you can undo the change. The score file holds only a fingerprint of the skill. Then make one change.
3. Have a fresh session answer using only the skill and exported inputs. Use a script or a different fresh session to judge. Keep the author session out of both jobs.
4. Record the results. Use `--change` to say what changed. For misses the goal allows, start `--note` with `allowed misses: ` and give the reason.

Keep the sealed cases and expected answers fixed during the loop. State the rules in the skill. Keep the examples used for scoring in the set.

At the first fix, put any rule the user asked for that no case tests into the skill and mention it in `--change`. You can instead list the rule in `STOP.md` as a remaining risk. Do the same for a user rule the model follows without being told.

When the same kind of defect returns twice, change the design. For example, split a step or move fixed work into code. The stop conditions still apply.

After a regression at step 5, 6, or 7, return to step 3. The script gives the regressed ids for fixed-set runs. Repair or undo the change and measure again.
If a rerun scores lower, run the previous version of the skill again at the same time, with the same model and settings. If it drops too, the cause may be the model or chance, not your change. Keep this check out of `SCORE.tsv` and describe it in the `--note` of the next row.
