# Scoring

`SCORE.tsv` is an append-only UTF-8 file with these tab-separated columns.

```text
step loop skill set set_fingerprint correct total false_passes defects seconds tokens tokens_how calls cost_usd verdict regressed_items time change note
```

- `skill` is the first 12 hex digits of the skill fingerprint. `set` is `<set>@<version>`.
- `correct` and `total` count cases. `false_passes` counts traps accepted by the judge.
- `defects` counts problems you decided must be fixed. On any fixed-set run, a missed case or false pass with zero defects needs a note starting with `allowed misses: ` followed by a reason. A false pass still blocks a gate.
- Leave unknown measures empty. Zero means a real zero.
- Count tokens from answering sessions only, using the same method every time. See [speed-and-tokens.md](speed-and-tokens.md) for totals and estimates. Compare `measured` counts with measured counts and `estimate` with estimates. Record cost where known.
- `add` compares each item with the latest `ok` row on the same set fingerprint. The first row for that fingerprint is `ok`. A row is `regressed` if a previously correct case fails or a previously rejected trap is accepted. Open defects are tracked separately by the gates.
- `add` warns if the skill changed since the previous fixed-set run and all item results are identical. Check that you used a fresh results file.
- A real run uses `real:<name>`, fingerprint `-`, empty false passes, and verdict `-`. Record at least one item. A real step 7 with a miss and zero defects needs an `allowed misses: ` note.

Use a new run and a new results file to record a repeat or correction. Keep the earlier row. If noise introduces defects, count them and repeat the full set so the results file still covers every id. Step 2 is the first row and is recorded once. The first step 4 warns if its skill fingerprint differs from step 2.

Keep criteria section 2 fixed for each seal. Run records hash its text with line endings normalized to LF. If section 2 changes, `add --results` refuses to use the old seal. Bump the manifest version, reseal, and run step 4 again. A new step 4 also means recording a new step 5 and any required measurements after it.

Example row with tabs between fields.

```text
4	2	a1b2c3d4e5f6	meeting-todos@v1	0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef	7	8	0	1						ok		2026-03-04T10:00:00+00:00	owner rule added	one owner still wrong
```
