# Technical architecture

```mermaid
flowchart TD
 A[Voice or text input] --> B[Verified JSON state + latest clarification]
 B --> C[Qwen 0.5B + LoRA]
 C --> D[Structured extraction]
 D --> E[Python validation and Decimal totals]
 E -->|Missing or ambiguous| F[Targeted clarification]
 F --> B
 E -->|Complete| G[Editable review and confirmation]
 G --> H[PDF and JSON]
 H --> I[SQLite history]
 I --> J[Temporary link and QR access]
```

The browser handles dictation, speech synthesis and interaction. The Python HTTP server manages authenticated sessions, context and document operations. The historical prompt is the default; simple clarifications can be parsed directly and richer ones re-extracted using the verified draft JSON, pending fields and latest clarification rather than replaying old dialogue. The model proposes structured facts; Python checks mandatory fields, price nature, currency consistency and calculations. Verified values are protected from implicit replacement. Unverified products, quantities and monetary proposals are masked in the model input. Original evidence is retained on the server, not replayed in the prompt. Static onboarding speech uses the browser TTS and does not call the model. The UI exposes operational events, not private model reasoning.

Confirmed PDFs and JSON are stored in SQLite. The latest database correction rolls back failed transactions and enables WAL with a busy timeout. Sharing uses random bearer tokens with server-side expiry; a separate PDF-only listener is optional. Passwords are hashed. This is a local prototype, not an independently security-audited production service.

Key files: `facturation_v5/studio.py`, `modele.py`, `dialogue.py`, `metier.py`, `documents.py`, `web/`; legacy inference runtime in `facturation_v3_local/`. The release includes the selected adapter and a manifest.

## Document archive
The `/documents` page calls authenticated `/api/archive`. SQLite filters owner-scoped JSON metadata, with normalized text search and bounded count/page queries. The API returns only summary metadata, not PDF blobs or bearer hashes. PDF/JSON and share actions retain owner checks. No LLM inference is needed for archive search.

## v1.3.1 clarification and account handling
The system checks repeated product mentions independently and preserves verified facts. Simple name and payment clarifications can be applied directly instead of generating a new JSON response. A narrow context-specific speech alias may map “Weva” to Wave only when payment is requested; uncertain or contradictory values require review. Account lookup normalizes case and whitespace without bypassing the original password. The selected model adapter is unchanged.
