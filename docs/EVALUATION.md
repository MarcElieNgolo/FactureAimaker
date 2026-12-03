# Evaluation and evidence

## Development checks
The latest development report recorded 52 passing Python/HTTP tests in Linux, including simulated extraction, document persistence, SQLite transaction recovery, sharing and device selection. Historical dialogue verification covered 25 turns. These counts are development reports, not independently rerun for this documentation patch and not measures of model accuracy.

An earlier small synthetic validation comparison reported 23/24 for the V3 hybrid and 22/24 for a V5 candidate, before the latest policy and dialogue changes. These are selection-stage results, not a final held-out benchmark. Do not advertise them as production accuracy.

## Actual user demonstration
The supplied Windows screenshots show registration, workspace, GPU extraction, a missing-payment clarification, Wave selection, a confirmed 4,000 FCFA table invoice, export controls, history and a one-hour share dialog. The user also reported successful PDF generation after the SQLite correction. The 0.3-second display is PDF processing time, not end-to-end model latency. No standalone PDF screenshot or active-listening screenshot was supplied.

## Suggested reproducible tests
From the release root with dependencies installed:
```powershell
python .\facturation_v5\tests_studio.py
python .\facturation_v5\tests_documents.py
python .\facturation_v5\tests_strict_qr.py
python .\facturation_v5\tests_context_progress.py
python .\facturation_v5\tests_device.py
python .\facturation_v5\tests_dialogue_studio.py
```

Try a fictional sale: `Monsieur Koné Ibrahim a acheté une table à 4000 francs CFA.` Supply Wave when asked. Expected total: 4,000 FCFA. Then try multiple items, ambiguous global/unit pricing, missing payment and mixed currencies. Verify the PDF, history, renewal and revocation. Record actual outcomes; do not assume all scenarios pass.

## v1.1 archive regression
A fresh Linux run completed 53 Python/HTTP tests successfully, including an archive scenario with 24 owner-scoped documents, a separate seller, accent-insensitive name search, inclusive dates, pagination, parameter validation, access isolation, link revocation and a simulated Windows 10053 disconnect. The JavaScript syntax checks passed. Real browser navigation was blocked by the test environment; the updated interface still needs Windows testing. These checks are not model accuracy measurements.

## v1.2 JSON memory
55 Python/HTTP tests passed in Linux, including a seven-clarification dialogue with an intentionally forgetful simulated model and a check that unverified fields and previous rejected guesses are not injected into the JSON memory. This does not establish real model accuracy. The new context format and browser audio require Windows manual validation. The user-provided v1.1 archive screenshot confirms the dedicated archive page was displayed on Windows.

## v1.3.1 — Windows verification
The developer supplied the Windows terminal log for `python -m unittest discover -s facturation_v5 -p "tests_*.py" -v`: **67 tests passed in 15.396 seconds**, including the five short-clarification tests (0.024 seconds). Coverage includes contextual recovery, repeated product mentions, account normalization, payment aliases, archive filtering, persistence, temporary QR access and simulated device fallback. The tests are primarily software and simulated-extraction tests, not a measured model accuracy rate.

A separate user-reported real conversation contained 8 tomatoes at 80 EUR and 2 chairs at 400 EUR, with cash payment. The assistant asked whether each price was unit or global. After the user confirmed both were unit prices, the draft total was correctly displayed as 1,440 EUR (8 × 80 + 2 × 400). Two additional screenshots show a completed draft and confirmed 100 FCFA invoice preview for a bottle of water, paid by Wave. The screenshots do not establish standalone PDF correctness or a representative held-out accuracy score. No new training was performed for v1.3.1.

For reproducibility, run the full suite with dependencies installed:
```powershell
python -m unittest discover -s facturation_v5 -p "tests_*.py" -v
```
