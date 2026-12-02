# Facturation — Studio Vocal

Voice-first invoice and receipt **drafts** for small merchants. A locally fine-tuned Qwen2.5-0.5B-Instruct model extracts the sale; Python checks and completes the transaction with the merchant. No payment is executed and no certified tax invoice is issued.

## Run on Windows

Extract `Facturation_Livrable.zip`, open PowerShell in its `Facturation_Livrable` folder, and use Python 3.11. Real inference requires a compatible NVIDIA GPU and driver. The development machine used a GTX 1660 Ti (6 GiB), PyTorch 2.6.0 CUDA 12.4.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
python -m pip install -r .\facturation_v3_local\requirements_local.txt
python -m pip install -r .\facturation_v5\requirements_studio.txt
python .\facturation_v5\studio.py
```

Open http://127.0.0.1:8766/ in Edge or Chrome. The first model load downloads Qwen2.5-0.5B-Instruct from Hugging Face; the selected LoRA adapter and tokenizer files are included in the standard export. The base model and virtual environment are not included. `--offline` uses an existing cache. Create a fictional merchant account; no credentials are bundled.

For CPU-only UI exploration, install just `requirements_studio.txt` and run `python .\facturation_v5\studio.py --demo`. This is a clearly labelled fixture-based simulation, not real inference; only supported examples work. See DEMO.md.

## Use the prototype

Choose invoice or receipt, click the central microphone and describe a sale. Dictation automatically submits the recognized utterance. Answer the missing-field questions, review the editable form, and explicitly confirm. Both document types require a payment method (planned or used). An incomplete or inconsistent transaction is blocked. The original PDF and JSON are saved to local SQLite on confirmation. Use history to download or share again. Never enter real customer data for judging.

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
```

49 unit/integration tests passed in the Linux development test environment, with simulated model extractions for HTTP and dialogue. The historical verifier also checks 25 dialogue turns. These tests are not LLM accuracy measurements. The earlier hybrid system achieved 23/24 on a small synthetic validation subset, before the latest strict payment policy and dialogue fixes. The alternative checkpoint achieved 22/24; the prior adapter was selected. Do not report that number as the latest independent accuracy. Real GPU, browser voice, and final user journeys must be checked on Windows.

## Source and attribution

Python, PyTorch, Hugging Face Transformers, PEFT, Accelerate, bitsandbytes, ReportLab, Pillow, SQLite, HTML/CSS/JS and browser speech APIs. Base model: https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct . Synthetic training corpora, development and evaluation assistance from ChatGPT; verify and disclose all upstream corpus sources and applicable licenses before public redistribution. Some earlier corpus labels were adapted from publicly viewable retail data previews; the data are not verified real transactions. The participant must complete the contribution and provenance section in SOUMISSION_DEVPOST.md. Do not include personal invoices, account data, credentials or private logs.

## Build the archive on the development PC

```powershell
python .\facturation_v5\export_livrable.py --output "$HOME\Downloads\Facturation_Livrable.zip"
```

The exporter copies an explicit list of source, data and model files, with a SHA-256 manifest. No training optimizer, backups, SQLite, account images or browser cache. Verify the archive and the actual selected adapter before publishing. Keep a stable source/release URL through judging.

## Contexte conversationnel et activité en direct

Le prompt système historique reste inchangé par défaut. Les réponses simples (quantité, paiement, etc.) sont appliquées directement lorsqu'elles sont non ambiguës. Pour un complément riche, le modèle reçoit la transcription initiale et les précisions acceptées, avec leurs champs et la dernière réponse. Le moteur vérifie les faits dans les textes utilisateur et protège les valeurs déjà vérifiées. Les tours refusés ne deviennent pas des faits. `--reextract-all` force également une réextraction contextuelle après les réponses simples acceptées : expérimental, plus lent ; aucune annulation d'une réponse simple vérifiée si la réextraction échoue.

L'interface affiche les événements réels de transcription, extraction, contrôle, résultat et génération PDF. Un journal HTTP conserve les événements même quand le contrôle est plus court que l'intervalle de sondage ; un compteur affiche le temps et, pendant une génération réelle, le nombre de tokens produits. Il ne s'agit pas de la chaîne de pensée du modèle. Le compteur est absent pour les traitements sans génération LLM.

Le cas « véhicule » extrait pour « voiture » est normalisé uniquement en présence d'une voiture textuellement identifiable sans autre véhicule concurrent. Le montant « 1 000 000 de francs CFA » est reconnu. Une identité déformée reste à préciser. Tests CPU/HTTP : 49 tests et 25 tours historiques ; lancer également `python .\facturation_v5\tests_context_progress.py`. Validation GPU, voix et rendu navigateur Windows à réaliser sur la machine de destination.

### Mode automatique et interface Studio

`python facturation_v5/studio.py --prompt-original` utilise CUDA en priorité et le CPU en l'absence de CUDA. En cas de saturation CUDA signalée par PyTorch, le mode automatique réessaie l'extraction sur CPU avec le même adaptateur et conserve ce mode jusqu'au redémarrage. `--gpu` force CUDA sans repli ; `--cpu --cpu-threads 2` évite la VRAM. Le LLM est chargé à la première extraction, pas pendant l'inscription. Sur CPU, les poids sont chargés en FP32 : prévoir suffisamment de RAM et une latence supérieure. Les erreurs non liées à la mémoire CUDA ne déclenchent pas de repli.

L'inscription comporte des indications, une validation des champs, un aperçu du logo et un état de traitement. Le suivi du périphérique et les événements d'extraction restent visibles. Le design respecte les préférences de réduction des animations. Exécuter `python facturation_v5/tests_device.py` (périphériques et OOM simulés).
