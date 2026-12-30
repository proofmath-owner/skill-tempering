# Field record

After the done gate, measure the skill on real work. Put these lines in section 3 of `CRITERIA.md`, outside code blocks, before the first use.

```text
Field uses: 10
Field line: 1
Field fatal: wrong answer sent out
Field compare: 2, 6
```

- Plan at least five uses. For fewer than ten, give a reason, as in `Field uses: 5 - <reason>`.
- `Field line` is the most uses that may need a fix. If you leave it out, the limit is one for ten uses and zero for fewer. Set it when you plan more than ten.
- List the flaws that fail on the first hit under `Field fatal`. Write `none` if there are none.
- Pick at least two distinct use numbers within the plan for `Field compare`.

## Log the work

Start each use before you know the result. Keep all planned uses in order. The tool gives each use its number and checks the done gate.

```text
temper field WORK --skill SKILL_DIR --model NAME --start USE_NAME
temper field WORK --skill SKILL_DIR --result USE --fixed N --must-fix N --fatal N --judge NAME
```

Count all fixes, then the fixes the work needed, then the fatal flaws among those. Add `--produced N` if you know how many items came out. The number of fixes can be at most the number of items if you give it. Add `--seconds S` and `--tokens T` when known. Leave them out when you do not know them. Use `--judge-made-skill` if the person or session that counted the fixes made the skill. This only adds a mark to the record.

On the planned uses, also do the same work with the version from before tempering. If there is no old version, do it without the skill. Hide which answer is which and shuffle the pair before judging. With one model, use a fresh session to judge. Match the judgment to the versions after judging.

```text
temper field WORK --compare USE --winner new|old|tie --judge NAME
```

## Read or fix the record

Run `temper field WORK` for status or add `--lang ko` for Korean. The tree also shows the record next to +8. Progress counts uses with results in order. Fill any gaps and record every planned comparison to pass. A fatal flaw or too many uses that need a fix fails right away. Comparisons fail when the old version's lead exceeds the number of comparisons still to record in the saved plan. All planned comparisons must go to the new version to call it better. A pass with any other mix of comparisons meets the limit. On failure, add the missed flaws to the next test set and go back to step 3.

The first start in each batch records the plan and skill fingerprints, the planned uses, the fix limit, the comparison uses, the model name, and the skill folder. A fresh batch starts at use 1. Old rows stay in `WORK/FIELD.tsv`. Use `--skill SKILL_DIR` if the skill folder moved and `--model NAME` to check a model change.

The tool judges each batch against its saved plan after applying all its corrections, and a failed batch blocks further starts with the same skill fingerprint and model even if the plan changes. The status counts a plan change when a new batch starts with the same skill fingerprint and model as the previous batch, even if the previous batch has only a start. It shows how many earlier batches there are and how many failed when the skill or model changes. It also counts corrections that reduce must-fix or fatal counts or change a comparison winner.

To fix a result or comparison in the current record, repeat its command with the same use number, the full corrected values, `--correct`, and `--note "reason for the correction"`. For a typo in a use name, use `temper field WORK --start USE_NAME --correct USE --note REASON`. The tool adds a new line for each correction.
