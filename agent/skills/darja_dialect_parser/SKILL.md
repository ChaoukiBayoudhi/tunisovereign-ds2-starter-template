---
name: darja-dialect-parser
description: Parse a Tunisian Darja, Arabizi or French water request into a structured intent (governorate, urgency, requested units).
---

# DarjaDialectParserSkill

Code: `agent/skills/tunisovereign_skills.py` — first node of the agent (`darja_intake`).

## When to use
At the start of a run, to understand a farmer message such as
`"Ya khouya fi Kasserine el sonda habtet 28% ... lazmenna maa urgent!"`.

## Input
`execute(raw_darja_text: str, default_gov: str = "Kasserine")`

## Output (dict)
| Key | Meaning |
|---|---|
| `skill` | `"DarjaDialectParserSkill"` |
| `detected_dialect` | `"ar-TN (Tunisian Darja)"` |
| `governorate` | Detected governorate, else `default_gov` |
| `intent_type` | `URGENT_QUOTA_AND_ANOMALY_CHECK` or `ROUTINE_STATUS_QUERY` |
| `requested_units` | `3200.0` if urgent, else `1800.0` |
| `raw_excerpt` | First 120 characters of the message |

## Rules
- Urgent keywords: `atchan, habtet, fuit, aks, urgent, chah, maach` (whole-word match, case-insensitive).
- Supported governorates: Kasserine, Sidi Bouzid, Gafsa, Kairouan, Tozeur, Sfax, Beja.
- `TypeError` if the text is not a string; `ValueError` if `default_gov` is empty.

## LLM refinement
`agent/llm_client.py::refine_intent_with_llm` improves this result with Groq (or Ollama) when a key is configured:
it can read the governorate, the urgency and an explicit amount from free text. The answer is validated and
bounded; on any failure the rule-based result above is used unchanged. The output then also has `parser: "groq:<model>"`.

## Limitations
Rule-based baseline, not a trained NLP model: without the LLM the requested units are fixed values (3200 / 1800), not extracted from the text.
