# `sra-intake-check`

Tiny, MIT-licensed, stdlib-only Python toolkit built by **ValenGrid** (`valengrid.com`):

1. **`checker.py`** — Public HTML enquiry-readiness & signal checker (`robots.txt` respected, honest `User-Agent`). Checks `<title>`, `<meta name="description">`, `<h1>` count, `hreflang`, clickable `tel:`, `wa.me` links, SRA Digital Badge script presence, and links referencing complaints/fees.
2. **`intake_guardrail_demo.py`** — Deterministic, fail-closed intake router (no LLM). Only short administrative requests are accepted automatically. Everything else goes to a person, and patterns in English, Roman Urdu, Urdu and Arabic only choose a more specific response (emergency, personal data, advice, prompt override).

   **Why it fails closed.** Version 2 accepted anything its phrase lists did not recognise. In a later red-team run it accepted 63 of 69 new risky messages, including "I want to end my life". Those messages are now in `adversarial_corpus.json`. The phrase lists still miss most new wording, so do not treat them as a safety boundary.
3. **`ANONYMIZED_15_FIRM_SUMMARY.md`** — Real aggregate snapshot from 15 active UK corporate law firm homepages observed `2026-12-25` (zero named firms, zero invented stats).

> **Disclaimer:** Public HTML signal check and deterministic demo code only. **Not** legal, regulatory, or SRA compliance advice. ValenGrid is not affiliated with or endorsed by the SRA. Missing HTML signals do not prove lost clients or search rankings.

## Quick Start
```bash
python3 -B -m unittest test_suite -v
python3 -B checker.py https://example.com
python3 -B intake_guardrail_demo.py
```

## Anti-Selling Note
Hand this starter repo to your own developer free under the MIT license. If you prefer a fixed-scope **5-Day Intake Blueprint** built directly inside your private Git repo (triage & routing only — never legal advice), see [valengrid.com](https://valengrid.com/).

Maintained by **Arsalan Khan** (CS PhD scholar & Lecturer, FAST School of Management, Islamabad) & Ali Hassan at ValenGrid.
