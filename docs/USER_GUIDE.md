# Illustrated user guide

The screenshots below are from the actual French interface. English captions explain the workflow. Use fictional customer data.

## 1. Create a seller account
No demo credentials are needed. Create your own local seller account:

1. Enter a new business name that is not already registered on this installation (2–100 characters; no commas or square brackets). Example: `Demo Shop 482`; choose a different name or suffix if it is taken.
2. Choose a password (8–128 characters) and keep it for later use.
3. Optionally upload a PNG, JPEG or WebP logo up to 500 KB.
4. Select **Créer mon espace** (Create my account).

If the name already exists, the interface switches to login. Select **J’ai déjà un compte** (I already have an account) and use the original password, or return to registration with a new name. Case and whitespace variations do not create separate accounts when the name is equivalent. The seller name appears on the documents. A fresh release has no bundled user database.

![Registration](../media/screenshots/01_registration.png)

## 2. Choose and dictate
Select **Facture** (invoice) or **Reçu** (receipt). Click the microphone and describe the sale in French. The seller is already filled in. Text entry is available under **Préférer la saisie texte**.

The v1.2 welcome guide explains the workflow and reads a complete example aloud. Use **Écouter le guide** to replay it or **English guide** for English instructions. Browser autoplay may require a click. The guide does not activate the microphone. English guidance is not automatic transaction translation.

![Workspace (before the welcome guide was added)](../media/screenshots/02_workspace.png)

## 3. Follow extraction
The interface shows listening, extraction, validation and result stages. The activity log displays actual processing events and elapsed time; token counts appear during model generation. These are operational events, not internal reasoning.

![Extraction](../media/screenshots/03_ai_processing.png)

## 4. Answer clarifications and review
The captured example is a table sold to Koné Ibrahim for 4,000 FCFA. The assistant asks for the payment method; the user supplies Wave. Review all fields, including quantities, unit/global price, currency, discount and VAT. Payment is mandatory for both document types. Invoice payment may be planned rather than completed. Edit incorrect fields, acknowledge the corrections and save them. Check the final confirmation box and select **Confirmer et générer le PDF**.

![Clarification](../media/screenshots/04_clarification_and_review.png)

## 5. Confirmed result
The confirmed document preview shows the seller, customer, items, total and payment method. It is a demonstration document, not a certified tax invoice.

![Preview](../media/screenshots/05_document_preview.png)

![Confirmation](../media/screenshots/06_confirmation.png)

## 6. Export
Select **Télécharger PDF**, **JSON** or **Ouvrir le PDF**. The voice settings allow a supported voice and reading speed to be selected. The screenshot shows export controls, not the standalone PDF itself.

![Export](../media/screenshots/07_export_controls.png)

## 7. History
Open **Mes documents** to navigate to the separate archive page. Search by surname, first name or reference (accents and case are ignored). Combine inclusive date ranges, document type, currency and temporary consultation status; choose the sort order and 10, 25 or 50 rows per page. Select **Rechercher** to apply filters or **Réinitialiser** to clear them. Retrieve PDF/JSON, create or renew a share link, or revoke access. Use **Retour au studio** to continue creating documents. Confirmed documents persist locally across sessions; server-side unconfirmed drafts are held in memory. Unsaved manual form changes are not preserved when leaving the studio.

![Dedicated document archive](../media/screenshots/08_history.png)

Actual v1.1 archive page, retained in v1.2.

## 8. Temporary sharing
Select **Partager 1 h**. Copy or share the URL. Renewing creates a new link and invalidates the old link; it also reactivates the fixed QR code for one hour. Revocation disables access. Downloaded copies cannot be revoked.

![Sharing, token redacted](../media/screenshots/09_temporary_sharing.png)

By default the link works only on the host computer. For a trusted private LAN, find the host IPv4 address with `ipconfig`, then start the server **before generating the PDF**:

```powershell
python .\facturation_v5\studio.py --share-lan --share-base "http://192.168.1.20:8767"
```

Replace the example IP with the real host IP. Allow the sharing port only on the private network. The host must remain running. The main server remains local. Public internet sharing requires a separately configured HTTPS endpoint; none is bundled. Do not expose the main server or use an expiring document link as the Devpost demo link.

## 9. Additional v1.3.1 screenshots
The following actual screenshots show a completed single-item draft and its confirmed invoice preview (100 FCFA, Wave). They are not screenshots of the standalone PDF.

![Completed draft](../media/screenshots/10_completed_draft.png)

![Confirmed invoice preview](../media/screenshots/11_confirmed_invoice.png)

Short, explicit clarifications are processed without unnecessary model generation in normal mode. For ambiguous prices, answer whether the amount is per item or for the whole line. For an identity, explicitly state the surname and first name if their order is unclear.
