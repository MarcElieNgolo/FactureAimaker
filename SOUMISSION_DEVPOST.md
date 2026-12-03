# Devpost submission — Facture AI Maker

**Pitch:** Speak your sales. Skip the paperwork. A voice-first invoicing assistant powered by a locally fine-tuned language model.

## Inspiration
Manual invoice entry can be repetitive for small merchants. I wanted to explore a conversational alternative for French-speaking businesses.

## What it does
Facture AI Maker extracts sales details from speech or text, asks targeted questions, checks financial consistency and lets the seller review and confirm invoice or receipt drafts. It supports PDF and JSON export, a searchable paginated archive with customer/date filters, QR consultation and renewable one-hour sharing. The verified JSON draft preserves accepted information across clarification turns.

## How I built it
I combined a pretrained Qwen2.5-0.5B-Instruct model adapted with LoRA, contextual extraction, Python validation, SQLite, ReportLab and browser speech APIs. The model runs locally with GPU-first selection and CPU fallback.

## Challenges and learning
Small-model extraction, ambiguous prices, speech transcription, context retention, GPU memory and database concurrency required iterative improvements. I learned that reliable AI applications need deterministic checks and explicit user review alongside model training.

## What's next
Improve recognition of regional French accents, broaden real-world evaluation, and investigate secure deployment and local fiscal compliance.

## Transparency
The prototype does not issue certified fiscal invoices or execute payments. Browser speech services may be remote. Development used pretrained models, open-source libraries, synthetic data and ChatGPT assistance. Complete the team contribution and pre-existing-work disclosure before submission; see PROVENANCE.md.

**Built with:** Python, PyTorch, Qwen, Transformers, PEFT, LoRA, SQLite, JavaScript, HTML, CSS, ReportLab, Web Speech API.

**Source:** https://github.com/MarcElieNgolo/FactureAimaker

**Download:** https://github.com/MarcElieNgolo/FactureAimaker/releases/latest

**First use:** create your own local seller account with a new, unused business name and password; no demo credentials are required. See [installation](https://github.com/MarcElieNgolo/FactureAimaker/blob/main/docs/INSTALLATION.md) and [user guide](https://github.com/MarcElieNgolo/FactureAimaker/blob/main/docs/USER_GUIDE.md).

**Video:** Add the actual published walkthrough URL in Devpost.

**Evaluation:** 67 automated tests passed on the developer's Windows machine. These are software tests, not a model accuracy score. A real multi-item EUR transaction was completed after two price clarifications, with the correct total of 1,440 EUR.
