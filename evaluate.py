# evaluate.py
# Runs the test set, shows each answer, you grade it, it saves the score.
#
# Usage:  python evaluate.py baseline
#         python evaluate.py after-reranking
#
# The label matters. Saving each run under a name is what lets you PROVE a
# change helped, instead of assuming it did.
#
# This script is interactive: it waits for you to type y, n or p after every
# answer. Each grade is also sent to Langfuse as a "human_verdict" score.

import json
import sys
import time
from datetime import datetime
from typing import Any

from langfuse import observe, get_client   # Langfuse tracing

from app.answerer import answer_question
from tests.questions import QUESTIONS

langfuse = get_client()   # Langfuse client (reads keys from .env)

# A partial answer counts as half. Scoring it as a full pass flatters you,
# scoring it as a fail hides real progress.
# (Defined at the top because both grade_one and summarise use it.)
POINTS = {"y": 1.0, "p": 0.5, "n": 0.0}


# Wraps each test question in its own parent step called "eval-question".
# Real user questions start with "answer-question", eval runs start with
# "eval-question", so the two never mix in Langfuse.
@observe(name="eval-question")
def run_eval_question(question: str, label: str, category: str) -> tuple[dict[str, Any], str | None]:
    """Runs one question through the full pipeline. Returns (result, Langfuse trace id)."""
    # Save which run and category this belongs to, so you can filter later
    langfuse.update_current_span(
        metadata={"source": "eval", "run_label": label, "category": category}
    )
    result = answer_question(question)

    # Remember this trace's ID, so we can attach your grade to it later
    trace_id = langfuse.get_current_trace_id()
    return result, trace_id


def grade_one(item: dict[str, str], index: int, total: int, label: str) -> dict[str, Any]:
    """Runs one question, shows the result, asks you to grade it."""

    print("=" * 70)
    print(f"[{index}/{total}]  category: {item['category']}")
    print("Q:", item["q"])
    print()

    start = time.time()
    # Call through the Langfuse wrapper instead of answer_question directly
    result, trace_id = run_eval_question(item["q"], label, item["category"])
    elapsed = time.time() - start

    print("EXPECTED:", item["expected"])
    print()
    print("GOT:", result["answer"])
    print()
    print("Sources:", result["sources"])
    print(f"Rejected by threshold: {result['rejected']}   Time: {elapsed:.1f}s")
    print()

    # input() blocks until you type something, which forces you to actually
    # READ the answer. Automating this grading is tempting and defeats the
    # point right now, because you are still learning what good output
    # looks like for this document.
    verdict = ""
    while verdict not in ("y", "n", "p"):
        verdict = input("Correct? y = yes, n = no, p = partly: ").strip().lower()

    note = input("Note (press enter to skip): ").strip()

    # Attach your grade to the trace in Langfuse as a score (1, 0.5 or 0).
    # Now when you open a trace, you can see if you marked it right or wrong.
    if trace_id:
        langfuse.create_score(
            name="human_verdict",
            value=POINTS[verdict],
            trace_id=trace_id,
            comment=note or None,
        )

    return {
        "question": item["q"],
        "category": item["category"],
        "expected": item["expected"],
        "answer": result["answer"],
        "sources": result["sources"],
        "rejected": result["rejected"],
        "seconds": round(elapsed, 2),
        "verdict": verdict,
        "note": note,
    }


def summarise(results: list[dict[str, Any]]) -> None:
    """Prints the score overall and broken down by category."""

    total_score = sum(POINTS[r["verdict"]] for r in results)
    print()
    print("=" * 70)
    print(f"OVERALL: {total_score} / {len(results)}  "
          f"({total_score / len(results) * 100:.0f}%)")
    print()

    # Group by category, because one average hides WHICH part is broken.
    categories: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        categories.setdefault(r["category"], []).append(r)

    print("By category:")
    for name, items in categories.items():
        score = sum(POINTS[i["verdict"]] for i in items)
        print(f"  {name:<15} {score} / {len(items)}")

    avg_time = sum(r["seconds"] for r in results) / len(results)
    print(f"\nAverage response time: {avg_time:.1f}s")

    print("\nFailures worth looking at:")
    for r in results:
        if r["verdict"] != "y":
            print(f"  [{r['verdict']}] {r['question']}")
            if r["note"]:
                print(f"       {r['note']}")


def main() -> None:
    """Runs every question in tests/questions.py and saves results_<label>.json."""
    label = sys.argv[1] if len(sys.argv) > 1 else "unlabelled"
    filename = f"results_{label}.json"

    results: list[dict[str, Any]] = []
    try:
        for i, item in enumerate(QUESTIONS, start=1):
            try:
                results.append(grade_one(item, i, len(QUESTIONS), label))
            except Exception as e:
                # Record the failure and carry on rather than losing the whole run.
                print(f"\nQuestion {i} failed: {e}\n")
                results.append({
                    "question": item["q"],
                    "category": item["category"],
                    "expected": item["expected"],
                    "answer": f"ERROR: {e}",
                    "sources": [],
                    "rejected": False,
                    "seconds": 0,
                    "verdict": "n",
                    "note": "crashed",
                })

            # Save after EVERY question, not at the end.
            # A crash at question 19 should not cost you 18 graded answers.
            with open(filename, "w", encoding="utf-8") as f:
                json.dump({
                    "label": label,
                    "run_at": datetime.now().isoformat(timespec="seconds"),
                    "results": results,
                }, f, indent=2)
    finally:
        # Send all remaining traces and scores to Langfuse before exiting.
        # "finally" means this runs even if you stop the script with Ctrl + C.
        langfuse.flush()

    summarise(results)
    print(f"\nSaved to {filename}")


# This guard means the code below only runs when you execute this file
# directly, not when another file imports it. Standard Python practice.
if __name__ == "__main__":
    main()
