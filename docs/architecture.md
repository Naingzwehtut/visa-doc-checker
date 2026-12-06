# Architecture

```
 Upload (web UI / CLI)
        │  files + target visa
        ▼
 FastAPI /api/check ── size and count limits, in-memory only
        │
        ▼
 pipeline.check_documents ── one thread per file
        │
        ├─▶ Extractor.extract (Claude)            per file
        │     image → image block, PDF → document block, TXT → text document
        │     structured outputs → validated `Extraction` (pydantic)
        │     null instead of guessing; injected instructions → suspicious_content
        │
        ▼
 checks.build_report (pure Python, no AI)
        ├─ passport: expiry vs. required validity, age
        ├─ bank statement: lowest balance → THB, period length, freshness
        ├─ employment letter: employer country, remote clause, signature, date
        ├─ cross-document: required documents present, names match (fuzzy)
        └─ redact: passport number masked before leaving the server
        ▼
 Report: readiness (ready / needs_attention / not_ready), score, findings with fixes
```

## Design decisions

**The AI reads, the rules decide.** Claude is very good at reading messy scans
in any layout. It is not the right place to apply "500,000 THB for 3 months".
Splitting the two means every verdict can be traced to one tested rule, and
changing a threshold is a JSON edit, not a prompt change.

**Structured outputs, no free-form parsing.** The `Extraction` pydantic model
is the JSON schema Claude must follow. Every field is required but nullable,
so the model has to say "not on the page" explicitly instead of making a value up.

**Prompt injection is expected, not hoped away.** Uploaded documents are
untrusted input. The extraction prompt treats them as data and quotes any
instructions it finds in `suspicious_content`, which triggers a human review.
More importantly, even if the model were fooled, it has no authority: the
verdict comes from the rules. The `dtv-injection` eval case checks exactly this.

**Privacy by default.** Files never touch disk, passport numbers are masked in
every response, and the samples are clearly marked fictional SPECIMEN documents.

**Conservative on money.** The balance check uses the lowest balance in the
period when visible (embassies look at that, not the closing balance) and warns
when a balance is within 5% of the limit, because exchange rates move.

## Quality

| Layer | How it's checked |
|---|---|
| Rules | `tests/test_checks.py`, every finding code, edge cases, injection resistance |
| Extraction plumbing | Fake client: media types, schema passed, refusal / truncation / credentials |
| Pipeline and API | Parallel extraction, failures, upload limits, masking |
| Real model quality | `evals/eval_extraction.py`, field accuracy plus end-to-end bundle verdicts |
