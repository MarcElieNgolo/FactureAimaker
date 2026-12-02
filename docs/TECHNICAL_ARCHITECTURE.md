# Technical architecture

```mermaid
flowchart TD
 A[Voice or text input] --> B[Conversation context]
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

The browser handles dictation, speech synthesis and interaction. The Python HTTP server manages authenticated sessions, context and document operations. The historical prompt is the default; simple clarifications can be parsed directly and richer ones re-extracted with accepted context. The model proposes structured facts; Python checks mandatory fields, price nature, currency consistency and calculations. Verified values are protected from implicit replacement. The UI exposes operational events, not private model reasoning.

Confirmed PDFs and JSON are stored in SQLite. The latest database correction rolls back failed transactions and enables WAL with a busy timeout. Sharing uses random bearer tokens with server-side expiry; a separate PDF-only listener is optional. Passwords are hashed. This is a local prototype, not an independently security-audited production service.

Key files: `facturation_v5/studio.py`, `modele.py`, `dialogue.py`, `metier.py`, `documents.py`, `web/`; legacy inference runtime in `facturation_v3_local/`. The release includes the selected adapter and a manifest.
