# compare_results.py
# Compares two saved eval runs, so you can see whether a change helped.
# It only reads the results_<label>.json files that evaluate.py wrote.
# It makes no API calls and needs no keys.
#
# Usage:  python compare_results.py baseline after-reranking
#   (you can pass a label, or a full file name like results_baseline.json)

import json
import sys
from typing import Any

# Same scoring as evaluate.py: a partial answer counts as half.
POINTS = {"y": 1.0, "p": 0.5, "n": 0.0}


def load(name: str) -> dict[str, Any]:
    """Loads a results file given either a label or a file name."""
    path = name if name.endswith(".json") else f"results_{name}.json"
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def score(results: list[dict[str, Any]]) -> float:
    """Total points for a list of graded results."""
    return sum(POINTS[r["verdict"]] for r in results)


def by_category(results: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Groups results by their category."""
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        groups.setdefault(r["category"], []).append(r)
    return groups


def print_scores(old: dict[str, Any], new: dict[str, Any]) -> None:
    """Prints overall and per category scores for both runs."""
    old_r, new_r = old["results"], new["results"]
    print(f"{'':<18}{old['label']:>20}{new['label']:>20}")
    print(f"{'OVERALL':<18}{score(old_r):>14} / {len(old_r):<3}{score(new_r):>14} / {len(new_r):<3}")

    old_groups, new_groups = by_category(old_r), by_category(new_r)
    for name in sorted(set(old_groups) | set(new_groups)):
        o, n = old_groups.get(name, []), new_groups.get(name, [])
        print(f"  {name:<16}{score(o):>14} / {len(o):<3}{score(n):>14} / {len(n):<3}")

    old_time = sum(r["seconds"] for r in old_r) / len(old_r)
    new_time = sum(r["seconds"] for r in new_r) / len(new_r)
    print(f"\nAverage time: {old_time:.1f}s -> {new_time:.1f}s")


def print_changes(old: dict[str, Any], new: dict[str, Any]) -> None:
    """Lists the questions whose grade changed between the two runs."""
    old_by_q = {r["question"]: r for r in old["results"]}
    print("\nQuestions whose grade changed:")
    changed = False
    for r in new["results"]:
        before = old_by_q.get(r["question"])
        if before and before["verdict"] != r["verdict"]:
            changed = True
            arrow = "better" if POINTS[r["verdict"]] > POINTS[before["verdict"]] else "worse"
            print(f"  [{before['verdict']} -> {r['verdict']}] ({arrow}) {r['question']}")
    if not changed:
        print("  none")


def main() -> None:
    """Reads two labels from the command line and prints the comparison."""
    if len(sys.argv) != 3:
        sys.exit("Usage: python compare_results.py <old_label> <new_label>")
    old, new = load(sys.argv[1]), load(sys.argv[2])
    print_scores(old, new)
    print_changes(old, new)


if __name__ == "__main__":
    main()
