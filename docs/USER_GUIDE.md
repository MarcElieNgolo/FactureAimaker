# Illustrated user guide

The screenshots below are from the actual French interface. English captions explain the workflow. Use fictional customer data.

## 1. Create a seller account
Enter a business name (2–100 characters) and password (8–128 characters). Optionally upload a PNG, JPEG or WebP logo up to 500 KB. Select **Créer mon espace**. Returning users select **J’ai déjà un compte**.

![Registration](../media/screenshots/01_registration.png)

## 2. Choose and dictate
Select **Facture** (invoice) or **Reçu** (receipt). Click the microphone and describe the sale in French. The seller is already filled in. Text entry is available under **Préférer la saisie texte**.

![Workspace](../media/screenshots/02_workspace.png)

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
Open **Mes documents** to search, retrieve PDF/JSON files, create a new share link or revoke access. Confirmed documents persist locally across sessions; unconfirmed drafts are held in memory.

![History](../media/screenshots/08_history.png)

## 8. Temporary sharing
Select **Partager 1 h**. Copy or share the URL. Renewing creates a new link and invalidates the old link; it also reactivates the fixed QR code for one hour. Revocation disables access. Downloaded copies cannot be revoked.

![Sharing, token redacted](../media/screenshots/09_temporary_sharing.png)

By default the link works only on the host computer. For a trusted private LAN, find the host IPv4 address with `ipconfig`, then start the server **before generating the PDF**:

```powershell
python .\facturation_v5\studio.py --share-lan --share-base "http://192.168.1.20:8767"
```

Replace the example IP with the real host IP. Allow the sharing port only on the private network. The host must remain running. The main server remains local. Public internet sharing requires a separately configured HTTPS endpoint; none is bundled. Do not expose the main server or use an expiring document link as the Devpost demo link.
