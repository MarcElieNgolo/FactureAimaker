# Facture AI Maker

**Speak your sales. Skip the paperwork.**

Release v1.3.1 · LaunchPad Hacks 2026 | Voice-first invoicing prototype for French-speaking small merchants.

![Workspace](media/screenshots/02_workspace.png)

[Download latest release](https://github.com/MarcElieNgolo/FactureAimaker/releases/latest) · [Installation](docs/INSTALLATION.md) · [Illustrated user guide](docs/USER_GUIDE.md) · [Architecture](docs/TECHNICAL_ARCHITECTURE.md) · [Model card](docs/MODEL_CARD.md) · [Evaluation](docs/EVALUATION.md)

## Why this project?
Manual entry of sales details can be repetitive and error-prone. Facture AI Maker explores a conversational alternative: describe a sale, answer targeted questions, review the extracted information and generate a document.

## Features
- French voice or text input; configurable spoken questions.
- Locally fine-tuned Qwen2.5-0.5B-Instruct with a LoRA adapter.
- Compact verified JSON memory, contextual clarifications and deterministic financial validation.
- Spoken quick-start guide in French and optional English guidance (transaction input remains French).
- Editable invoice and receipt drafts; payment method required.
- PDF and JSON export, seller logo, QR consultation and persistent history.
- Dedicated searchable and paginated invoice/receipt archive: customer names, references, dates, type, currency, and temporary-access status.
- Renewable one-hour sharing links; GPU-first inference with CPU fallback.

## Quick start (Windows)
Download the release ZIP, extract it and open PowerShell in `Facturation_Livrable`. Install Python 3.11 first. Choose the CPU or NVIDIA installation in the [installation guide](docs/INSTALLATION.md). Then run:

```powershell
python .\facturation_v5\studio.py --prompt-original
```

Open http://127.0.0.1:8766/ in Edge or Chrome. The first real extraction loads the model; internet access is needed to obtain the base model unless already cached. The adapter is included in the release. Use `--cpu` to force CPU or `--demo` for a fixture-based UI demonstration (not real AI).

## First use — create your own account
No shared demo credentials are required. On the first screen, choose **Créer mon espace** (Create my account). Enter a new business/seller name that has not already been registered on this installation, for example `Demo Shop 482` (use a different suffix if taken). The name must contain 2–100 characters, without commas or square brackets. Choose a password of 8–128 characters; keep it for future logins. A logo is optional. If the name is already registered, select **J’ai déjà un compte** and enter the original password, or create a different seller name. Accounts and invoices are stored locally; a fresh installation contains no pre-created account.

Choose **Facture** (invoice) or **Reçu** (receipt), then dictate in French or use the text input. Try: `Monsieur Koné Ibrahim a acheté deux chaises à 8000 francs CFA chacune. Paiement prévu par Wave.` Expected total: 16,000 FCFA. Review the draft, resolve any questions, check the confirmation box and generate the PDF. Open **Mes documents** to retrieve your files. The English guide explains the workflow; it does not translate English transactions.

## See it in action
![AI extraction](media/screenshots/03_ai_processing.png)

![Clarification and review](media/screenshots/04_clarification_and_review.png)

![Confirmed document](media/screenshots/06_confirmation.png)

![Dedicated document archive](media/screenshots/08_history.png)

Actual archive screenshot showing search filters and saved documents. The v1.3.1 update retains this page.

![Completed draft in v1.3.1](media/screenshots/10_completed_draft.png)

![Confirmed invoice preview in v1.3.1](media/screenshots/11_confirmed_invoice.png)

**Verification:** 67 automated Python/HTTP tests passed on the developer's Windows machine in 15.396 seconds. These checks include simulated model outputs; they are not a model accuracy percentage. See [evaluation](docs/EVALUATION.md).

## Limitations and transparency
This is a demonstration prototype, not a certified fiscal invoicing system. It does not execute payments. Model inference and stored documents are local; browser speech recognition and some voices may use external services. Default share URLs are localhost-only. Network sharing needs explicit configuration. Use fictional customer data. Review every generated document.

Built during the hackathon with a pretrained Qwen model, open-source libraries, synthetic examples and ChatGPT assistance for development, data, testing and documentation. See [provenance](PROVENANCE.md). No claim of training a foundation model from scratch. See the evaluation guide for the distinction between simulated tests and real model results.
