# Facturation — Studio Vocal

Voice-first invoice and receipt **drafts** for small merchants. A locally fine-tuned Qwen2.5-0.5B-Instruct model extracts the sale; Python checks and completes the transaction with the merchant. No payment is executed and no certified tax invoice is issued.

## Run on Windows

Extract `Facturation_Livrable.zip`, open PowerShell in its `Facturation_Livrable` folder, and use Python 3.11. Real inference runs on CPU or a compatible NVIDIA GPU. GPU is preferred automatically. The development machine used a GTX 1660 Ti (6 GiB), PyTorch 2.6.0 CUDA 12.4.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
python -m pip install -r .\facturation_v3_local\requirements_local.txt
python -m pip install -r .\facturation_v5\requirements_studio.txt
python .\facturation_v5\studio.py
```

Open http://127.0.0.1:8766/ in Edge or Chrome. The first model load downloads Qwen2.5-0.5B-Instruct from Hugging Face; the selected LoRA adapter and tokenizer files are included in the standard export. The base model and virtual environment are not included. `--offline` uses an existing cache. Create a fictional merchant account; no credentials are bundled.

For real CPU inference, install `torch==2.6.0` from `https://download.pytorch.org/whl/cpu` instead of the CUDA installation above, then run `python .\facturation_v5\studio.py --cpu`.

For UI-only exploration, install just `requirements_studio.txt` and run `python .\facturation_v5\studio.py --demo`. This is a clearly labelled fixture-based simulation, not real inference; only supported examples work. See DEMO.md.

## Use the prototype

Choose invoice or receipt, click the central microphone and describe a sale. Dictation automatically submits the recognized utterance. Answer the missing-field questions, review the editable form, and explicitly confirm. Both document types require a payment method (planned or used). An incomplete or inconsistent transaction is blocked. The original PDF and JSON are saved to local SQLite on confirmation. Open **Mes documents** for the dedicated archive page. Search by name, first name or reference, combine inclusive date, document type, currency and temporary-access filters, sort and choose 10, 25 or 50 documents per page. Download PDF/JSON, renew or revoke access. Return to the voice studio without discarding the server-side draft (unsaved form edits are not retained). Never enter real customer data for judging.

The microphone and TTS depend on the browser/OS, and speech recognition may use a remote browser service. Text entry is available. Unconfirmed drafts are held in RAM. The default server is localhost only. A private-LAN PDF-only sharing server is optional; see facturation_v5/README_STUDIO.md. A public HTTPS tunnel is not included. Links expire after one hour; a fresh link or QR activation can be issued by the owner. Do not use a temporary invoice share URL as the public judging link.

## Tests

```powershell
python .\facturation_v5\verifier.py
python .\facturation_v5\tests_regression_v51.py
python .\facturation_v5\tests_dialogue_studio.py
python .\facturation_v5\tests_strict_qr.py
python .\facturation_v5\tests_serveur.py
python .\facturation_v5\tests_studio.py
python .\facturation_v5\tests_documents.py
python .\facturation_v5\tests_archive.py
```

55 unit/integration tests passed in the Linux development test environment, with simulated model extractions for HTTP and dialogue. The historical verifier also checks 25 dialogue turns. These tests are not LLM accuracy measurements. The earlier hybrid system achieved 23/24 on a small synthetic validation subset, before the latest strict payment policy and dialogue fixes. The alternative checkpoint achieved 22/24; the prior adapter was selected. Do not report that number as the latest independent accuracy. Real GPU, browser voice, and final user journeys must be checked on Windows.

## Source and attribution

Python, PyTorch, Hugging Face Transformers, PEFT, Accelerate, bitsandbytes, ReportLab, Pillow, SQLite, HTML/CSS/JS and browser speech APIs. Base model: https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct . Synthetic training corpora, development and evaluation assistance from ChatGPT; verify and disclose all upstream corpus sources and applicable licenses before public redistribution. Some earlier corpus labels were adapted from publicly viewable retail data previews; the data are not verified real transactions. The participant must complete the contribution and provenance section in SOUMISSION_DEVPOST.md. Do not include personal invoices, account data, credentials or private logs.

## Build the archive on the development PC

```powershell
python .\facturation_v5\export_livrable.py --output "$HOME\Downloads\Facturation_Livrable.zip"
```

The exporter copies an explicit list of source, data and model files, with a SHA-256 manifest. No training optimizer, backups, SQLite, account images or browser cache. Verify the archive and the actual selected adapter before publishing. Keep a stable source/release URL through judging.

## Contexte conversationnel et activité en direct

The historical system prompt remains the default. Initial extraction uses the original sale. Subsequent complex turns use the verified draft JSON, pending fields and the latest clarification instead of replaying the transcript. Unverified products, quantities and amounts are masked. Original text remains server-side for evidence checks; rejected turns are not promoted to facts. Simple answers are applied directly; `--reextract-all` optionally audits them using the same JSON context and cannot undo a verified direct answer. This new input format needs real-model validation. The initial raw text is still needed locally for recovering an omitted fact.

The workspace includes a static spoken quick-start guide in French and an optional English guide. It attempts playback once on first entry, subject to browser autoplay restrictions; the replay button works after a click. The guide never records audio or calls the model. Transaction understanding remains French; no automatic translation or additional translation API is bundled.

L'interface affiche les événements réels de transcription, extraction, contrôle, résultat et génération PDF. Un journal HTTP conserve les événements même quand le contrôle est plus court que l'intervalle de sondage ; un compteur affiche le temps et, pendant une génération réelle, le nombre de tokens produits. Il ne s'agit pas de la chaîne de pensée du modèle. Le compteur est absent pour les traitements sans génération LLM.

Le cas « véhicule » extrait pour « voiture » est normalisé uniquement en présence d'une voiture textuellement identifiable sans autre véhicule concurrent. Le montant « 1 000 000 de francs CFA » est reconnu. Une identité déformée reste à préciser. Tests CPU/HTTP : 49 tests et 25 tours historiques ; lancer également `python .\facturation_v5\tests_context_progress.py`. Validation GPU, voix et rendu navigateur Windows à réaliser sur la machine de destination.

### Mode automatique et interface Studio

`python facturation_v5/studio.py --prompt-original` utilise CUDA en priorité et le CPU en l'absence de CUDA. En cas de saturation CUDA signalée par PyTorch, le mode automatique réessaie l'extraction sur CPU avec le même adaptateur et conserve ce mode jusqu'au redémarrage. `--gpu` force CUDA sans repli ; `--cpu --cpu-threads 2` évite la VRAM. Le LLM est chargé à la première extraction, pas pendant l'inscription. Sur CPU, les poids sont chargés en FP32 : prévoir suffisamment de RAM et une latence supérieure. Les erreurs non liées à la mémoire CUDA ne déclenchent pas de repli.

L'inscription comporte des indications, une validation des champs, un aperçu du logo et un état de traitement. Le suivi du périphérique et les événements d'extraction restent visibles. Le design respecte les préférences de réduction des animations. Exécuter `python facturation_v5/tests_device.py` (périphériques et OOM simulés).

## v1.2 JSON memory verification

Run `python -m unittest discover -s facturation_v5 -p "tests_*.py" -v` from the project root. 55 tests passed in Linux, including seven successive clarifications with deliberately incomplete simulated model responses, and masking unverified fields in the prompt. Browser audio, Windows and the trained model require manual validation.


## v1.3 — Repeated mentions and account access

The original model and structured memory remain unchanged. Evidence is checked per product occurrence when repeated mentions make the original alignment uncertain. Repeated identical clarifications can recover quantities and prices without deleting unrelated verified lines. Explicit additional purchases, conflicting prices and unresolved monetary anchors still require review. The exact transcription variant `3000 français CFA` is recognized as a CFA amount in the Studio, and `une seule table` as quantity one. A package explicitly named in the source (e.g. a sachet of water) is not treated as a litre. Simple payment answers such as `Wave Wave` or `Ce sera Wave. Oui.` are handled directly without another model call in normal mode.

Existing account names may be entered with different letter case and whitespace. Accents are preserved, legacy ambiguous names require an exact match, and the original stored owner identifier is kept. Duplicate registration switches the interface to login; the original password remains required. No database migration or password reset is performed.

Run `python -m unittest discover -s facturation_v5 -p "tests_*.py" -v`. The v1.3 suite passes 62 tests in Linux, including the two exact reported transcripts with simulated model output and account normalization. This is not a real-model accuracy benchmark. Verify live speech, browser login and actual model inference on Windows before publishing.

### v1.3.1 — Short spoken clarifications

Standalone full-name answers are handled without another model generation in normal mode. The surname-first convention is explicitly announced for review; uncertain compound names require separate fields. A narrowly scoped transcription repair interprets “Weva” as Wave only in the payment question, with visible and spoken feedback. “Wifi” is not accepted as a payment method. Ambiguous prices still require clarification. Run `python facturation_v5/tests_short_clarifications.py` from the release directory. Tests use simulated extraction; real speech and model performance must be validated separately.
