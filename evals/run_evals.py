"""Run the evaluation cases against the LLM and report on them.

Examples:
    python evals/run_evals.py --label baseline
    python evals/run_evals.py --label effort-medium --effort medium
    python evals/run_evals.py --label small --model openai/gpt-oss-20b --tuning-only
    python evals/run_evals.py --report baseline

Each case is saved as soon as it finishes, so a stopped run carries on where it left off when it
is run again with the same label. The result cache is never used.
"""

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path

from recommender.config import get_settings
from recommender.llm.client import LLMClient, LLMUnavailable
from recommender.llm.prompts import PROMPT_VERSION, SYSTEM_PROMPT, build_user_message
from recommender.llm.validate import check_answer
from recommender.models import UserPreferences
from recommender.retrieval.repository import RestaurantRepository
from recommender.retrieval.search import find_candidates
from recommender.service import normalise

EVALS = Path(__file__).resolve().parent
CASES = EVALS / "cases.jsonl"
RUNS = EVALS / "runs"
# Dollars per million tokens. Cached input costs half.
PRICES = {
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.17, 0.36),
    "qwen/qwen3.8-27b": (0.80, 4.00),
}
TOKENS_PER_MINUTE = 8000
LONGEST_WAIT = 120  # Seconds. A longer wait means the daily limit is used up


def read_jsonl(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def seconds(text: str | None) -> float:
    """Read a wait such as '7.66s', '1m2.5s' or '30'."""
    if not text:
        return 0.0
    if re.fullmatch(r"[\d.]+", text):
        return float(text)
    units = {"h": 3600, "m": 60, "s": 1, "ms": 0.001}
    return sum(float(n) * units[u] for n, u in re.findall(r"([\d.]+)(ms|h|m|s)", text))


def cost(model: str, details: dict) -> float | None:
    if model not in PRICES or details.get("input_tokens") is None:
        return None
    price_in, price_out = PRICES[model]
    cached = details.get("cached_tokens") or 0
    fresh = details["input_tokens"] - cached
    return (fresh * price_in + cached * price_in / 2 + details["output_tokens"] * price_out) / 1e6


def run_case(case, repository, settings, client) -> dict:
    preferences = normalise(UserPreferences(**case["preferences"]))
    found = find_candidates(repository, preferences, settings)
    rule_order = [c.restaurant for c in found.candidates[: settings.result_count]]
    row = {
        "case": case["id"],
        "candidates": len(found.candidates),
        "relaxations": found.relaxations,
        "rule_order": [{"id": r.restaurant_id, "name": r.name} for r in rule_order],
    }
    if not found.candidates:
        return row | {"source": "none"}

    message = build_user_message(preferences, found.candidates, found.relaxations, settings)
    while True:
        started = time.perf_counter()
        try:
            reply = client.rank(SYSTEM_PROMPT, message)
            break
        except LLMUnavailable as error:
            wait = seconds(error.details.get("retry_after"))
            if error.reason != "rate_limit" or wait > LONGEST_WAIT:
                return row | {"source": "fallback", "reason": error.reason, **error.details}
            print(f"  rate limited, waiting {wait:.0f} s", flush=True)
            time.sleep(wait + 1)
    latency = time.perf_counter() - started

    ids = {c.restaurant.restaurant_id for c in found.candidates}
    raw = [pick.restaurant_id for pick in reply.ranking.picks]
    wanted = min(settings.result_count, len(found.candidates))
    try:
        answer = check_answer(reply.ranking, found.candidates, preferences, settings)
    except LLMUnavailable as error:
        return row | {"source": "fallback", "reason": error.reason, "raw_ids": raw}
    llm_text = {pick.restaurant_id: pick.explanation for pick in reply.ranking.picks}
    return row | {
        "source": "llm",
        "seconds": round(latency, 2),
        **reply.details,
        "cost": cost(settings.llm_model, reply.details),
        "raw_ids": raw,
        "raw_ids_valid": all(i in ids for i in raw) and len(set(raw)) == len(raw) == wanted,
        **answer.details,
        "summary": answer.summary,
        "raw_summary": reply.ranking.summary,
        "picks": [
            {
                "id": c.restaurant.restaurant_id,
                "name": c.restaurant.name,
                "rating": c.restaurant.rating,
                "votes": c.restaurant.votes,
                "cost_for_two": c.restaurant.cost_for_two,
                "area": c.restaurant.area,
                "delivery_only": c.restaurant.delivery_only,
                "explanation": text,
                "llm_text": llm_text.get(c.restaurant.restaurant_id),
            }
            for c, text in answer.picks
        ],
    }


def run(args) -> None:
    settings = get_settings()
    changes = {k: v for k, v in (("llm_model", args.model), ("llm_effort", args.effort)) if v}
    settings = settings.model_copy(update=changes)
    if settings.groq_api_key is None:
        sys.exit("GROQ_API_KEY is not set in .env")
    repository, client = RestaurantRepository.load(), LLMClient(settings)

    path = RUNS / f"{args.label}.jsonl"
    path.parent.mkdir(exist_ok=True)
    done = {row["case"] for row in read_jsonl(path) if row["source"] in ("llm", "none")}
    cases = [c for c in read_jsonl(CASES) if not (args.tuning_only and c["holdout"])]
    if args.cases:
        cases = [c for c in cases if c["id"] in args.cases]
    todo = [c for c in cases if c["id"] not in done]
    # Rows that failed last time are retried, so drop them first.
    kept = [row for row in read_jsonl(path) if row["case"] in done]
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in kept), "utf-8")

    print(f"{len(todo)} cases to run, {len(done)} already done", flush=True)
    for number, case in enumerate(todo, start=1):
        row = run_case(case, repository, settings, client)
        row = {
            "label": args.label,
            "prompt_version": PROMPT_VERSION,
            "model": settings.llm_model,
            "effort": settings.llm_effort,
            **row,
        }
        with path.open("a", encoding="utf-8", newline="\n") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(
            f"{number}/{len(todo)} {case['id']} {row['source']} {row.get('reason', '')}", flush=True
        )
        if row.get("reason") == "rate_limit":
            sys.exit("Stopped: the daily limit is used up. Run the same command later to resume.")
        if row["source"] == "llm" and number < len(todo):
            # Stay under the per-minute token limit.
            used = row["input_tokens"] - (row["cached_tokens"] or 0) + row["output_tokens"]
            time.sleep(max(0.0, 60 * used / TOKENS_PER_MINUTE - row["seconds"]))
    report(args.label)


def percentile(values: list[float], share: float) -> float:
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def report(label: str) -> None:
    rows = read_jsonl(RUNS / f"{label}.jsonl")
    llm = [r for r in rows if r["source"] == "llm"]
    fallback = [r for r in rows if r["source"] == "fallback"]
    print(f"\n{label}: {len(rows)} cases, {len(llm)} answered, {len(fallback)} fallbacks")
    for r in fallback:
        print(f"  fallback {r['case']}: {r.get('reason')}")
    if not llm:
        return
    picks = sum(len(r["picks"]) for r in llm)
    latency = [r["seconds"] for r in llm]
    input_tokens = sum(r["input_tokens"] for r in llm)
    lines = {
        "Valid IDs before validation": f"{sum(r['raw_ids_valid'] for r in llm)}/{len(llm)}",
        "Explanations replaced by the checks": f"{sum(r['replaced_explanations'] for r in llm)}"
        f"/{picks}",
        "Picks filled from score order": sum(r["filled_picks"] for r in llm),
        "Summaries hidden": f"{sum(r['summary_hidden'] for r in llm)}/{len(llm)}",
        "Latency, median and 95th percentile": f"{percentile(latency, 0.5):.2f} s, "
        f"{percentile(latency, 0.95):.2f} s",
        "Tokens per case, in and out": f"{input_tokens / len(llm):.0f}, "
        f"{sum(r['output_tokens'] for r in llm) / len(llm):.0f}",
        "Cached share of input": f"{sum(r['cached_tokens'] or 0 for r in llm) / input_tokens:.0%}",
        "Cost per case": f"${sum(r['cost'] or 0 for r in llm) / len(llm):.5f}",
    }
    for name, value in lines.items():
        print(f"  {name}: {value}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--label", help="Name for this run; also the output file name")
    parser.add_argument("--model")
    parser.add_argument("--effort", choices=["low", "medium", "high"])
    parser.add_argument("--cases", nargs="+", help="Only these case IDs")
    parser.add_argument("--tuning-only", action="store_true", help="Leave out held-back cases")
    parser.add_argument("--report", metavar="LABEL", help="Report on a finished run")
    args = parser.parse_args()
    if args.report:
        report(args.report)
    elif args.label:
        run(args)
    else:
        parser.error("give --label to run, or --report to report")


if __name__ == "__main__":
    main()
