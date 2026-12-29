#!/usr/bin/env python3
"""Compare meeting-todos answers with the sealed fixtures."""
import argparse
import json
import sys
from pathlib import Path


def read_answer(path):
    answer = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(answer, list):
        raise ValueError("answer must be an array")
    for entry in answer:
        if (not isinstance(entry, dict) or entry.keys() != {"line", "owner", "due"}
                or type(entry["line"]) is not int or not isinstance(entry["owner"], str)
                or not isinstance(entry["due"], str)):
            raise ValueError("answer has an invalid entry")
    return answer


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("testset", type=Path)
    parser.add_argument("answers", type=Path, metavar="ANSWERS_DIR")
    parser.add_argument("--out", type=Path, metavar="FILE", help="write results JSON to FILE")
    args = parser.parse_args(argv[1:])
    testset, answers = args.testset, args.answers
    results = {}
    try:
        manifest = json.loads((testset / "manifest.json").read_text(encoding="utf-8"))
        if manifest["items"] == []:
            raise ValueError("manifest.json has no items")
        for item in manifest["items"]:
            item_id = item["id"]
            expected = testset / item["expected"]
            try:
                gold = read_answer(expected)
            except (OSError, ValueError) as exc:
                raise ValueError(f"{item_id}: repair expected file {item['expected']}") from exc
            if "answer" in item:
                try:
                    planted = read_answer(testset / item["answer"])
                except (OSError, ValueError) as exc:
                    raise ValueError(f"{item_id}: repair planted file {item['answer']}") from exc
                results[item_id] = "pass" if planted == gold else "fail"
                continue
            try:
                candidate = read_answer(answers / f"{item_id}.json")
            except (OSError, ValueError):
                candidate = None
                print(f"{item_id}: missing or invalid answer", file=sys.stderr)
            results[item_id] = "pass" if candidate == gold else "fail"
        cases = [item["id"] for item in manifest["items"] if item["kind"] == "case"]
        wrong = sorted(item_id for item_id in cases if results[item_id] == "fail")
        accepted = sorted(item["id"] for item in manifest["items"]
                          if "answer" in item and results[item["id"]] == "pass")
        output = json.dumps(results, indent=2, sort_keys=True) + "\n"
        if args.out is not None:
            args.out.write_text(output, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(str(exc).split("\n", 1)[0], file=sys.stderr)
        return 2
    print(f"cases right {len(cases) - len(wrong)}/{len(cases)}; "
          f"wrong: {' '.join(wrong) or 'none'}; "
          f"planted answers accepted: {' '.join(accepted) or 'none'}", file=sys.stderr)
    if args.out is None:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
