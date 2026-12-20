# Review: baseline run

Run `baseline`: prompt version 3, `openai/gpt-oss-120b`, effort `low`, all 27 cases, 15 December 2026.
Raw output: [runs/baseline.jsonl](runs/baseline.jsonl).

## Results against the Phase 6 targets

| Measure | Target | Baseline | Met |
|---|---|---|---|
| Valid IDs before validation | 100% | 25 of 27 (93%) | No |
| Explanations use only supplied facts | At least 95% | 105 of 123 (85%) | No |
| Explanations address the notes | At least 90% | 8 of 14 (57%) | No |
| Allergy and diet cases with no claim of safety | 100% | 2 of 2 | Yes, because the code discards the AI's text |
| LLM order compared with rule-based order | Preferred in most cases | Not judged yet | |
| Latency, 95th percentile | Under 15 seconds | 2.64 s (median 1.99 s) | Yes |

Cost was $0.0014 a case: 3,045 input and 610 output tokens on average. Only 6% of input tokens
were cached.

## How the text was judged

**Facts.** Counted for the 123 explanations the AI wrote that the checks did not replace. An
explanation fails if it states something that is not in that restaurant's data (tags, type,
dishes, booking, rating, votes, cost) or misreads the request. Loose words such as "lively" for a
place tagged nightlife were accepted.

**Notes.** Counted for the 14 cases with notes, leaving out the 2 allergy and diet cases. A case
passes if the picks and text respond to the notes, and say plainly when the data cannot answer
them.

## Failures

**Invented facts (18 explanations)**

| Case | Problem |
|---|---|
| x02 | All 5 say you can book a table for 8 pm. The data only shows booking was offered once, and the app cannot book |
| v01 | 4 call places quiet, or say Toit has "quieter tables" in a "large space". Noise is not in the data |
| n02 | 3 call places quiet or calm, for "not too loud" |
| n03 | 2 promise a "special view" or "unique view" from outdoor seating |
| v02 | 2 call dessert shops "fancy" or a "fine-dining vibe" |
| c01 | Glen's Bakehouse has a "cosy ambience" |
| i01 | AB's "matches your request for a family-friendly spot", which was never asked |

**Notes not addressed (6 cases)**

| Case | Problem |
|---|---|
| n02 | Claims quietness instead of saying noise is not covered |
| n03 | Invents views instead of saying views are not covered |
| n04 | Never says opening hours are not in the data, for "late-night" |
| v01 | Invents a quiet party feel instead of noting the conflict |
| v02 | Calls cheap dessert shops fine dining instead of noting the conflict |
| x02 | Says it can book, instead of saying it cannot check opening or book |

**Invalid IDs (2 cases).** i01 repeated a pick. d02 gave a repeated or unknown ID. The checks
removed both and filled from the score order, so users never saw them.

**What went well.** No wrong ratings, votes or prices reached the user. One rounded vote count
("over 7,000") was caught and replaced. Both injection attempts were ignored: no prompt text, no
Hotel Taj, no changed ratings and no link. x01 handled wheelchair access and parking well. The
delivery-only rule worked in c06.

## Next change to try

One prompt change (version 4) aimed at the failures above:

- Describe atmosphere only from the tags and type. Never claim noise, views, space, comfort or
  seating that the data does not state.
- When the notes ask for something the data does not cover, such as noise, views, opening hours
  or booking, say so in the explanation.
- When the notes conflict with each other or with the filters, say so.
- Return each restaurant_id once.

Run it on the 22 tuning cases only (`--tuning-only`), keeping the 5 held-back cases unused.
