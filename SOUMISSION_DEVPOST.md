# LaunchPad Hacks 2026 — proposed submission (English)

**Project name:** Facturation — Voice-first Invoicing Studio

**Elevator pitch:** Turn everyday spoken sales into reviewed invoice and receipt drafts, using a lightweight local AI model, contextual clarifications, and reliable financial checks.

## Inspiration
Small merchants often describe sales verbally and then enter the same details manually. We wanted to reduce that repetition without letting a language model invent financial information.

## What it does
Choose an invoice or receipt, describe a sale by voice or text, answer targeted questions, and review an editable draft. The application checks missing fields, prices, quantities, currencies and payment methods. Confirmed drafts become PDF documents, saved in a local history with optional seller branding and one-hour share access. A QR code points to the document's temporary consultation route. It does not execute payments or issue certified tax invoices.

## How we built it
The prototype uses Qwen2.5-0.5B-Instruct with locally trained LoRA/QLoRA adapters, a Python validation and conversation engine, Decimal arithmetic, SQLite, ReportLab, and a browser-based HTML/CSS/JavaScript interface. Speech recognition and synthesis use browser capabilities. The underlying extraction model runs locally on a compatible NVIDIA GPU.

## Challenges we ran into
Initial models sometimes confused unit prices with totals or asked for details that had already been provided. Preference optimization improved training metrics without consistently improving generated documents. We separated extraction from deterministic business validation, added conversation state, and tested regressions such as repeated product names and spoken quantities. Speech transcription can still misrecognize words, and users must review the draft.

## Accomplishments that we're proud of
We built an end-to-end prototype, from local model inference and voice interaction to PDF generation, document history and expiring access links. [Add the actual Windows demo/test results after testing. Do not claim unmeasured accuracy.]

## What we learned
A lower training loss does not necessarily imply a more reliable application. A compact language model can be paired with explicit rules, contextual state and human confirmation to make financial workflows safer and more understandable.

## What's next
Evaluate on diverse consented or anonymized transactions, improve speech recognition and article coverage, strengthen public deployment security, and validate fiscal requirements with local experts.

## Built with
Python, PyTorch, Transformers, PEFT, bitsandbytes, Accelerate, Qwen2.5, SQLite, ReportLab, Pillow, HTML, CSS, JavaScript, Web Speech API.

## Attribution and event work — complete before submission
- Team members and individual contributions: [fill in]
- Work completed between Oct 16 and Dec 4, 2026: [verify dates; describe your own implementation, experiments and testing]
- Pre-existing work, third-party datasets/assets and licenses: [fill in after review]
- Base model: Qwen2.5-0.5B-Instruct (https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct). Synthetic training data and AI assistance from ChatGPT were used during development (code, data generation, documentation and debugging). [Review and expand to match the actual contribution and provenance.]
- Source repository / stable build link: [URL]
- Demo video: [URL]
- Screenshots: [attach]

Official event rules: https://launchpad-hacks.devpost.com/rules . Submit before Dec 4, 2026, 5 PM EST (22:00 UTC / Abidjan). Judging dates: Dec 5–9. Keep the judging material accessible throughout. Do not present fixture-based demo as actual model inference.
