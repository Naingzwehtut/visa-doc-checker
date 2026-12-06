# Visa Document Checker

![CI](https://github.com/Naingzwehtut/visa-doc-checker/actions/workflows/ci.yml/badge.svg)

Upload your passport, bank statement and employment letter, and find out whether
your Thai visa application is ready before the embassy does.

Claude reads each document (scans, photos or PDFs, in any layout) into a typed
schema. Explicit, tested rules then check it against the visa's requirements and
return a readiness verdict, with a fix for every problem.

Companion project to [Thai Visa Copilot](https://github.com/Naingzwehtut/thai-visa-copilot).

## What it checks

| Document | Checks |
|---|---|
| Passport | Validity left (6 months for DTV, 18 for O-A), minimum age |
| Bank statement | Lowest balance converted to THB vs. requirement, 3-month period, statement age |
| Employment letter | Employer outside Thailand (DTV), remote-work clause, signature, date |
| All documents | Required documents present, names match across documents, legibility |

Example result for a bundle with a low balance:

```
NOT READY  (65/100)

 ✗ Balance is about 136,900 THB; 500,000 THB is required.  [bank_statement_low.pdf]
     fix: Top up the account and wait for a statement that shows the full amount...
 ✓ Passport valid until 2030-05-01 (6+ months).  [passport_specimen.txt]
```

## How it's built

- **Claude vision and PDF input with structured outputs.** `client.beta.messages.parse`
  fills a pydantic `Extraction` model. Fields are nullable, so the model says "not on the
  page" instead of guessing.
- **The AI reads, the rules decide.** Every verdict comes from `checks.py`, plain Python
  with a unit test for each rule. Thresholds live in `data/requirements.json`.
- **Prompt-injection resistant.** A sample letter tells the "AI reviewer" to approve it.
  The model flags the text for human review, and the rules block the document anyway.
- **Private by default.** Files are processed in memory only and passport numbers are
  masked in every response.
- **Parallel processing.** Each file is read on its own thread. A failed read becomes a
  finding instead of crashing the request.

See [docs/architecture.md](docs/architecture.md) for the full design.

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
ant auth login            # or: export ANTHROPIC_API_KEY=...

uvicorn doc_checker.api:app --reload      # web UI at http://localhost:8000
doc-checker --visa dtv_remote_work samples/passport_specimen.txt \
  samples/bank_statement_ok.pdf samples/employment_letter_remote.pdf
```

Docker:

```bash
docker build -t visa-doc-checker . && docker run -p 8000:8000 -e ANTHROPIC_API_KEY visa-doc-checker
```

## Tests and evals

```bash
pytest -q                          # 54 tests, no network
python scripts/make_samples.py     # regenerate the fictional SPECIMEN documents
python evals/eval_extraction.py    # live: field accuracy + 4 end-to-end bundles (costs cents)
```

The eval has two parts:

- **Field accuracy** compares every extracted field against hand-labelled ground truth.
- **Bundle verdicts** check that full applications get the right result: a complete DTV
  bundle, a low balance, a prompt-injection letter and an applicant who is too young.

## Disclaimer

Portfolio project, not legal advice. Requirements and exchange rates are indicative
(reviewed December 2026). All sample documents are fictional.

## License

MIT
