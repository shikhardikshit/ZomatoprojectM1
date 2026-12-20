"""Write a page for comparing LLM order with rule-based order, without showing which is which.

Run with: python evals/compare.py baseline
Open evals/compare_baseline.html, choose for each case, then press "Copy answers" and save what
it copies as evals/runs/baseline.answers.json. Then run: python evals/compare.py baseline --score
Which side is which is kept in evals/runs/baseline.key.json, so do not open that first.
"""

import html
import json
import random
import sys

from recommender.retrieval.repository import RestaurantRepository
from run_evals import CASES, EVALS, RUNS, read_jsonl


def describe(preferences: dict) -> str:
    parts = [
        preferences.get("area") or "Anywhere",
        preferences.get("budget") and f"{preferences['budget']} budget",
        ", ".join(preferences.get("cuisines", [])),
        preferences.get("min_rating") and f"{preferences['min_rating']}+",
        ", ".join(t.replace("_", " ") for t in preferences.get("tags", [])),
        preferences.get("notes") and f"“{preferences['notes']}”",
    ]
    return " · ".join(p for p in parts if p)


def card_list(ids: list[str], repository: RestaurantRepository) -> str:
    items = []
    for restaurant_id in ids:
        r = repository.get(restaurant_id)
        rating = f"★ {r.rating:.1f} ({r.votes:,})" if r.rating is not None else "Not rated"
        cost = f"₹{r.cost_for_two:,}" if r.cost_for_two else "cost not listed"
        tags = ", ".join(t.replace("_", " ") for t in r.tags)
        extra = " · delivery only" if r.delivery_only else ""
        items.append(
            f"<li><b>{html.escape(r.name)}</b><br><small>{html.escape(r.area)} · {rating} · "
            f"{cost}{extra}<br>{html.escape(', '.join(r.cuisines))}"
            f"{'<br><i>' + html.escape(tags) + '</i>' if tags else ''}</small></li>"
        )
    return "<ol>" + "".join(items) + "</ol>"


def write_page(label: str) -> None:
    rows = [r for r in read_jsonl(RUNS / f"{label}.jsonl") if r["source"] == "llm"]
    cases = {c["id"]: c for c in read_jsonl(CASES)}
    repository = RestaurantRepository.load()
    shuffle = random.Random(label)
    key, sections = {}, []
    for row in rows:
        llm = [p["id"] for p in row["picks"]]
        rule = [p["id"] for p in row["rule_order"]]
        llm_side = shuffle.choice("AB")
        key[row["case"]] = llm_side
        sides = {"A": llm, "B": rule} if llm_side == "A" else {"A": rule, "B": llm}
        same = " (identical lists)" if llm == rule else ""
        choices = "".join(
            f'<label><input type="radio" name="{row["case"]}" value="{v}"> {t}</label> '
            for v, t in (("A", "A is better"), ("B", "B is better"), ("same", "No real difference"))
        )
        sections.append(
            f"<section><h2>{row['case']}{same}</h2>"
            f"<p>{html.escape(describe(cases[row['case']]['preferences']))}</p>"
            f'<div class="pair"><div><h3>A</h3>{card_list(sides["A"], repository)}</div>'
            f"<div><h3>B</h3>{card_list(sides['B'], repository)}</div></div>"
            f"<p>{choices}</p></section>"
        )
    (RUNS / f"{label}.key.json").write_text(json.dumps(key, indent=1), "utf-8")
    page = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>Which list is better? ({html.escape(label)})</title><style>
body{{font:15px/1.45 system-ui,sans-serif;max-width:980px;margin:2em auto;padding:0 1em;color:#222}}
section{{border-top:1px solid #ccc;padding:.6em 0 1em}}.pair{{display:flex;gap:2em}}
.pair>div{{flex:1}}h2{{margin:.2em 0;font-size:1.1em}}h3{{margin:.3em 0}}li{{margin:.4em 0}}
small{{color:#555}}label{{margin-right:1.2em;cursor:pointer}}
button{{font:inherit;padding:.5em 1em;margin-top:1em}}</style></head><body>
<h1>Which list is better?</h1>
<p>For each search, choose the list you would rather be given. The lists come from two ranking
methods in a random order. Judge the choice and order of places, not the wording.</p>
{"".join(sections)}
<button id="copy">Copy answers</button> <span id="status"></span>
<script>
const store = "compare-{label}";
const saved = JSON.parse(localStorage.getItem(store) || "{{}}");
for (const input of document.querySelectorAll("input[type=radio]")) {{
  input.checked = saved[input.name] === input.value;
  input.addEventListener("change", () => {{
    saved[input.name] = input.value;
    localStorage.setItem(store, JSON.stringify(saved));
  }});
}}
document.getElementById("copy").addEventListener("click", async () => {{
  const total = new Set([...document.querySelectorAll("input[type=radio]")].map(i => i.name)).size;
  await navigator.clipboard.writeText(JSON.stringify(saved, null, 1));
  document.getElementById("status").textContent =
    `Copied ${{Object.keys(saved).length}} of ${{total}} answers.`;
}});
</script></body></html>"""
    out = EVALS / f"compare_{label}.html"
    out.write_text(page, "utf-8")
    print(f"Wrote {out} with {len(rows)} cases")


def score(label: str) -> None:
    key = json.loads((RUNS / f"{label}.key.json").read_text("utf-8"))
    answers = json.loads((RUNS / f"{label}.answers.json").read_text("utf-8"))
    tally = {"llm": 0, "rule": 0, "same": 0}
    for case, answer in answers.items():
        tally["same" if answer == "same" else "llm" if answer == key[case] else "rule"] += 1
    print(
        f"{label}: LLM order preferred {tally['llm']}, rule order {tally['rule']}, "
        f"no difference {tally['same']}, of {len(answers)} answered"
    )


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    (score if "--score" in sys.argv else write_page)(sys.argv[1])
