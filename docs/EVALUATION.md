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
