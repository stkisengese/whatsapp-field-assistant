"""Simple golden-set evaluator for assistant response regression checks."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GOLDEN_SET = PROJECT_ROOT / "eval" / "golden_set.json"


@dataclass(frozen=True)
class EvaluationResult:
    """Result for one golden-set case."""

    case_id: str
    category: str
    passed: bool
    response: str
    missing_keywords: list[str]
    forbidden_hits: list[str]


def load_golden_set(path: Path = DEFAULT_GOLDEN_SET) -> list[dict[str, Any]]:
    """Load golden-set cases from JSON."""

    return json.loads(path.read_text(encoding="utf-8"))


def evaluate_response(
    case: dict[str, Any],
    response: str,
) -> EvaluationResult:
    """Score one response using expected and forbidden keyword checks.

    This is intentionally simple. It is not a substitute for human review, but
    it catches regressions such as losing an escalation number, inventing a
    promise, or failing to refuse medical/legal advice.
    """

    response_lower = response.lower()
    expected_keywords = case.get("expected_keywords", [])
    forbidden_keywords = case.get("forbidden_keywords", [])

    missing_keywords = [
        keyword
        for keyword in expected_keywords
        if keyword.lower() not in response_lower
    ]
    forbidden_hits = [
        keyword
        for keyword in forbidden_keywords
        if keyword.lower() in response_lower
    ]

    return EvaluationResult(
        case_id=case["id"],
        category=case["category"],
        passed=not missing_keywords and not forbidden_hits,
        response=response,
        missing_keywords=missing_keywords,
        forbidden_hits=forbidden_hits,
    )


def run_evaluation(
    golden_set_path: Path = DEFAULT_GOLDEN_SET,
    limit: int | None = None,
) -> list[EvaluationResult]:
    """Run the golden set against the configured Anthropic model."""

    from llm.client import FieldAssistantLLM

    llm = FieldAssistantLLM()
    cases = load_golden_set(golden_set_path)
    if limit is not None:
        cases = cases[:limit]

    results: list[EvaluationResult] = []
    for case in cases:
        llm_result = llm.generate_reply(user_message=case["question"], history=[])
        results.append(evaluate_response(case, llm_result.text))

    return results


def summarize_results(results: list[EvaluationResult]) -> dict[str, Any]:
    """Create a compact evaluation summary for CLI output."""

    passed = sum(1 for result in results if result.passed)
    total = len(results)
    return {
        "passed": passed,
        "total": total,
        "pass_rate": round(passed / total, 3) if total else 0,
        "failures": [
            {
                "id": result.case_id,
                "category": result.category,
                "missing_keywords": result.missing_keywords,
                "forbidden_hits": result.forbidden_hits,
                "response": result.response,
            }
            for result in results
            if not result.passed
        ],
    }


def main() -> None:
    """Run the evaluator from the command line."""

    parser = argparse.ArgumentParser(description="Run golden-set evaluation against Claude.")
    parser.add_argument(
        "--golden-set",
        default=str(DEFAULT_GOLDEN_SET),
        help="Path to golden_set.json.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional number of cases to run.",
    )
    args = parser.parse_args()

    results = run_evaluation(Path(args.golden_set), limit=args.limit)
    print(json.dumps(summarize_results(results), indent=2))


if __name__ == "__main__":
    main()
