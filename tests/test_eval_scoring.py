# tests/test_eval_scoring.py
# Offline checks for the scoring code in evaluate_auto.py (no API calls), because the
# evaluation numbers are only as trustworthy as the code that computes them.
# Run from the project root:   python -m tests.test_eval_scoring

import json

import evaluate_auto as ev


def test_eval_set_is_well_formed() -> None:
    data = json.loads(ev.EVAL_SET.read_text(encoding="utf-8"))
    questions = data["questions"]
    kinds = [q["kind"] for q in questions]
    assert len(questions) == 30
    assert (kinds.count("normal"), kinds.count("multilingual"), kinds.count("not_in_source")) == (20, 5, 5)
    assert len({q["id"] for q in questions}) == 30
    assert {q["source"] for q in questions} == {"pdf", "youtube", "article"}
    for q in questions:
        if q["kind"] == "not_in_source":
            assert q["expected_location"] is None
        else:
            assert q["expected_location"]["type"] in ("page", "section", "time")


def test_page_and_section_matching() -> None:
    page = {"type": "page", "pages": [2, 6]}
    assert ev.location_matches(["Page 6"], page)
    assert ev.location_matches(["Page 30", "Page 2"], page)       # one match is enough
    assert not ev.location_matches(["Page 3"], page)
    assert not ev.location_matches(["summary"], page)
    assert not ev.location_matches(["Section 2"], page)           # right number, wrong kind of location
    section = {"type": "section", "sections": [1, 4]}
    assert ev.location_matches(["Section 4"], section)
    assert not ev.location_matches(["Section 2", "Page 4"], section)
    assert not ev.location_matches([], page)
    assert not ev.location_matches(["Page 2"], None)


def test_time_window_is_75_seconds_before_and_15_after() -> None:
    at = {"type": "time", "seconds": [600]}                       # 10:00
    assert ev.location_matches(["10:00"], at)
    assert ev.location_matches(["08:45"], at)                     # exactly 75 s before: matches
    assert not ev.location_matches(["08:44"], at)                 # 76 s before: no
    assert ev.location_matches(["10:15"], at)                     # exactly 15 s after: matches
    assert not ev.location_matches(["10:16"], at)
    assert ev.location_matches(["1:00:00"], {"type": "time", "seconds": [3600]})   # hour format
    assert ev.location_matches(["20:00", "09:30"], at)            # any one citation is enough


def _row(kind: str, **over: object) -> dict:
    base = {"kind": kind, "error": None, "refused": False, "seconds": 2.0, "accuracy": None,
            "faithfulness": None, "citation_match": None, "refusal_correct": None}
    base.update(over)
    return base


def test_summary_counts_and_denominators() -> None:
    rows = [
        _row("normal", accuracy="correct", faithfulness="supported", citation_match=True),
        _row("normal", accuracy="partial", faithfulness="partial", citation_match=False),
        _row("multilingual", accuracy="wrong", refused=True, citation_match=False),            # refused an answerable question
        _row("normal", accuracy="correct", faithfulness="supported", citation_match=True),
        _row("not_in_source", refused=True, refusal_correct=True),
        _row("not_in_source", faithfulness="unsupported", refusal_correct=False),               # answered a trap question
    ]
    s = ev.summarise(rows)
    assert s["answerable_questions"] == 4 and s["not_in_source_questions"] == 2
    assert s["accuracy_counts"] == {"correct": 2, "partial": 1, "wrong": 1}
    assert s["accuracy_correct_pct"] == 50.0 and s["accuracy_partial_pct"] == 25.0 and s["accuracy_wrong_pct"] == 25.0
    # faithfulness is judged on answers that were given: 3 normal + 1 wrongly answered trap question
    assert s["answers_judged_for_faithfulness"] == 4
    assert s["faithfulness_supported_pct"] == 50.0
    assert s["citation_accuracy_pct"] == 50.0           # 2 of 4 answerable questions
    assert s["refusal_accuracy_pct"] == 50.0            # 1 of 2 trap questions
    assert s["refused_answerable_questions"] == 1
    assert s["avg_seconds"] == 2.0


def test_errored_questions_are_not_scored() -> None:
    s = ev.summarise([_row("normal", accuracy="correct", faithfulness="supported"), _row("normal", error="boom")])
    assert s["questions"] == 1 and s["errors"] == 1 and s["accuracy_correct_pct"] == 100.0


def test_three_configurations() -> None:
    assert ev.CONFIGS["baseline"] == {"use_rerank": False, "use_guardrails": False}
    assert ev.CONFIGS["with-rerank"] == {"use_rerank": True, "use_guardrails": False}
    assert ev.CONFIGS["full"] == {"use_rerank": True, "use_guardrails": True}   # production


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for name, fn in tests:
        fn()
        print(f"ok  {name}")
    print(f"\n{len(tests)} checks passed")
