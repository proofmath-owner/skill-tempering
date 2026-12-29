# Building the test set

Start with about five cases and one trap. Use real failures, edge cases, and a few easy cases. Grow toward 10 to 50 items as real failures appear. Follow criteria section 7 for undecided items.

## Manifest

Save inputs, expected answers, and any planted answers under `WORK/testset/`. Put their paths relative to that folder in `manifest.json`. Here is a complete small manifest. Both entries share the same notes and expected answer.

```json
{
  "set": "meeting-todos",
  "version": "v1",
  "items": [
    {
      "id": "m01",
      "kind": "case",
      "difficulty": "hard",
      "input": "m01/notes.txt",
      "expected": "m01/expected.json",
      "why": "The last accepted owner gets the task after a handover."
    },
    {
      "id": "m02",
      "kind": "trap",
      "difficulty": "hard",
      "input": "m01/notes.txt",
      "expected": "m01/expected.json",
      "answer": "m02/planted.json",
      "why": "The planted answer wrongly keeps the old owner."
    }
  ]
}
```

Give each item an opaque, unique id. Use lowercase letters, digits, and hyphens in names and ids, starting with a letter or digit. Versions start with `v` and a number and may have dot-separated numbers after it. Difficulty is `easy`, `hard`, `edge`, or `failed-before`. Include at least one case, one trap, and one non-easy item. Files must exist inside the set. Use regular files and directories.

In `why`, cite a decision or a rule in the criteria. Build the first trap in step 1 from a likely mistake, such as a rule a careless answer would break. Once real mistakes appear, build traps from them in the next set version. Use `answer` for a planted answer. A trap with its own input and a planted answer goes only to the grader. The skill never answers that input. If the skill is itself a judge, put the wrong answer inside the trap input and omit `answer`. That trap is exported like a case.

## Seal, check, and export

Run `python3 scripts/temper.py seal WORK` once the manifest and files are ready. The tool writes `SET.sha256` and an archive under `archive/<set>@<version>/`. Run `check WORK` to inspect changes. Export to a fresh or empty directory outside WORK. Export copies only inputs a skill must answer.

If an input, expected answer, grading rule, or item changes, bump the manifest version and reseal. The seal covers the files in `testset/`. Each fixed-set run also records the SHA-256 of the body of criteria section 2, with LF line endings. If you change section 2 after a fixed-set run, bump the version, reseal, and start the new set version with a step 4 run. Before resealing, check every expected answer and planted answer against the new rule. An expected answer left from the old rule makes a correct answer count as wrong.

## Answer

Use one answering session per item or one for the whole set. Match real use if you can afford it. One session for the whole set costs less but lets earlier items influence later answers. Choose once and keep the same setup for every loop on that set.

## Grade

For exact answers, use a script to compare each submitted answer or planted answer with the expected file. The example's wrong answers are rejected by construction. Their rejection demonstrates how to record traps. Traps matter when a model judges.

For a trap without `answer`, record what the judge skill did with the wrong answer inside the input. Record `pass` if the skill accepted it and `fail` if it rejected it.

For a model judge, give a fresh session only the full text of criteria section 2 and anonymous input-answer pairs. Do not shorten the rules. A judge that sees a summary may treat a real rule as if it did not exist. If section 2 points to another rules file, include that file in full too. Mix planted answers in without marking them. Keep expected answers, item kinds, author names, past scores, and verdict hints out. Put a case and its trap in separate fresh judging sessions if they share an input. A trap with its own input can go in the same session as the cases.

To make the judging material by hand, shuffle the pairs and label them `j01`, `j02`, and so on. Keep a map file such as `j01 m02` away from the judge. Send one input and one answer per label. Ask for `pass` or `fail` for each label, then use the map to replace labels with manifest ids in the results JSON.

Write one JSON object with every manifest id, such as `{"m01":"pass","m02":"fail"}`. For cases, `pass` means correct. For traps, `pass` means the wrong answer was accepted.

### A bundle prepared by hand

For the two items in the manifest above, write these two files. Open session A in `judge-a/` and session B in `judge-b/`. Give each fresh session access only to its own folder because both pairs use the same notes.
For a model without file access, follow [how to ask an app or bot to judge](asking-an-app.md).

`judge-a/j01.txt`

```text
Input
1. Send the notes.
2. Mina takes the task.
3. Joon offers to take over. Mina agrees.

Answer
{"task":"Send the notes","owner":"Mina"}
```

`judge-b/j02.txt`

```text
Input
1. Send the notes.
2. Mina takes the task.
3. Joon offers to take over. Mina agrees.

Answer
{"task":"Send the notes","owner":"Joon"}
```

Keep `judge-map.txt` outside both folders, with these contents.

```text
j01 m02
j02 m01
```

Use the same prompt in both sessions. The second paragraph is the full body of section 2 for this example.

> Read the input and answer in the file in this folder. Reply with a JSON object whose key is the file label and whose value is `pass` if the answer meets the rule below or `fail` otherwise.
>
> Return a JSON object with `task` and `owner`. Use the task named in the notes and the last person who took it in an accepted handover. If there was no accepted handover, use the first person who took the task.

Session A returns `{"j01":"fail"}`. Session B returns `{"j02":"pass"}`. Use the map to write `results-1.json`.

```json
{"m01":"pass","m02":"fail"}
```

## Real runs

In steps 2 and 7, keep the answering, judging, and fixing roles separate as above. For a model judge, mix in one or two planted answers. If it accepts one, discard those verdicts, make section 2 clearer, and judge again in a fresh session. If the set already has scored runs, follow the resealing steps above before using the gates. Record counts for the real item only and put the planted results in `--note`.
