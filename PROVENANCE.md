# Provenance and attribution

The project uses Qwen2.5-0.5B-Instruct, PyTorch, Transformers, PEFT, Accelerate, bitsandbytes, SQLite, ReportLab, Pillow and browser speech APIs. ChatGPT assisted with synthetic data, code, debugging, evaluation and documentation. The following historical notes preserve the original dataset attribution. Verify upstream licenses and redistribution rights before publication. The participant must disclose team contributions and any pre-existing work in the Devpost submission; these facts have not been independently established.

## Historical dataset notes (original French retained for attribution)

# Training data provenance — historical notes

Verify original license terms and permissions before redistribution. AI assistance (ChatGPT) was used for code, synthetic data, evaluation and documentation.

## V3

Corpus V3 — sources et limites

Données de vente UCI : Online Retail II (D. Chen, 2012), DOI 10.24432/C5CG6D, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/ ; aperçu consulté https://huggingface.co/datasets/attik/Online-Retail-II-UCI. Online Retail (D. Chen, 2015), DOI 10.24432/C5BW33, CC BY 4.0 ; aperçu consulté https://huggingface.co/datasets/pavan-naik/Online-Retail. Seuls des libellés de produits des aperçus sont utilisés, traduits et simplifiés. Aucun identifiant client, montant d'origine, ni transaction complète n'est recopié. Le fichier data/audit.json liste la provenance de chaque libellé.
Receipt Line Items with Taxonomy : lxe, MIT (selon la fiche du dépôt), https://huggingface.co/datasets/lxe/receipt-line-items-taxonomy. Libellés « Great Value Paper Towels » et « English Breakfast » adaptés, sans marques.
Les 504 exemples de replay viennent du train V2 (voir provenance V2). Aucun exemple des tests V2 n'entre dans le SFT ou le DPO. Les 3 000 nouvelles dictées sont synthétiques, produites à partir de gabarits multiples, avec combinaisons diverses et contrastes intentionnels. Les prix, taxes, quantités, conditions et noms de personnes sont fictifs. Pas de téléchargement intégral Hugging Face dans cet environnement (DNS indisponible). Pas d'audit humain exhaustif ni de vérification de non-similarité sémantique. Les tests indépendants V3 sont synthétiques et ont d'autres produits/formulations de génération, mais ne remplacent pas un test sur des dictées réelles.
DPO : Rafailov et al., Direct Preference Optimization: Your Language Model is Secretly a Reward Model (2023), https://arxiv.org/abs/2305.18290. Implémentation directe PyTorch de l'objectif log-sigmoïde, avec référence SFT figée. Les paires rejetées sont des erreurs synthétiques inspirées des observations V2, non des prédictions V2 sur le test.

## V2

PROVENANCE ET CONVENTIONS — 630 exemples

Sources consultées et réellement utilisées :
1. Chen, D. (2012). Online Retail II. UCI Machine Learning Repository, DOI 10.24432/C5CG6D, CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Aperçu Hugging Face : https://huggingface.co/datasets/attik/Online-Retail-II-UCI/viewer et https://huggingface.co/datasets/attik/Online-Retail-II-UCI/viewer/default/train?p=3 . Quinze descriptions de produits traduites et simplifiées, puis adaptées avec noms, quantités, prix, moyens de paiement et phrases synthétiques. Les prix originaux en GBP ne sont pas repris.
2. lxe, receipt-line-items-taxonomy, MIT, https://huggingface.co/datasets/lxe/receipt-line-items-taxonomy . Huit catégories/libellés de produits ménagers génériques adaptés de l'aperçu household_synth (pas de marques ni de magasins réutilisés).
3. Dix requêtes fournies par le demandeur, corrigées selon les règles finales ; le reste des formulations, identités et prix est synthétique. Les noms dans ces exemples ne représentent pas des transactions vérifiées.

Limites : pas de téléchargement intégral des bases (résolution DNS indisponible dans le runtime), uniquement les lignes visibles consultées sur Hugging Face. Ce corpus n'est pas un jeu de transcriptions audio réelles. Les exemples générés réutilisent des gabarits variés, sans doublon exact de requête normalisée ni de paire requête/réponse. Les messages d’erreur identiques pour un même conflit sont conservés volontairement. Les répétitions pédagogiques de structures sont intentionnelles ; pas de certification de non-similarité sémantique exhaustive ni de test réel du modèle Qwen.

Conventions : FCFA, USD, EUR ; cash/en espèce -> Espèces ; Wave, Orange Money, Moov Money, MTN MoMo, Carte bancaire, Virement. Pour Facture le paiement peut être null ; pour Reçu il doit être connu. Une devise absente n'est jamais supposée. Quantité 1 et prix sans précision : prix_unitaire (montant équivalent). Quantité >1 ambiguë : prix_mentionne uniquement dans donnees_partielles, les deux prix restent null. Un prix partagé entre produits non attribuable est conservé sous prix_commun_mentionne. Une auto-correction explicite remplace l'information précédente. TVA/remise par défaut 0 selon le schéma demandé, ne constitue pas une détermination fiscale. Aucun calcul de total de facture dans les réponses. Les prix de lots sont stockés comme prix_total_ligne, non divisés.

Les 4 groupes sont exclusifs pour le comptage : 221 unitaires, 126 lots, 189 incomplets, 94 cas spéciaux (corrections, fiscalité, conditions, conflits). Les cas spéciaux complets s'ajoutent aux complets des deux premiers groupes. 315 Factures et 315 Reçus.


V2 : 108 ventes simples synthétiques remplacées par des paniers sectoriels de 2 à 5 articles (quantités toutes distinctes), 16 cas incomplets enrichis de champs fiscaux explicites. Les dix exemples initiaux et les 180 exemples liés aux catalogues Hugging Face sont conservés (certains cas incomplets peuvent être enrichis sans supprimer leurs données de source). Aucun nouveau téléchargement HF pour cette révision. Les taux sont des valeurs dictées dans des scénarios synthétiques et ne sont pas des recommandations fiscales. Les conditions de règlement des reçus décrivent exclusivement des paiements effectués, les factures peuvent mentionner des échéances futures. Les taux de remise et TVA sont globaux, pas par ligne.

## V5

The V5 extraction corpus consists of 360 new synthetic examples plus 160 reformatted replay examples; validation and test sets contain 72 cases each. The retained deployed adapter is the V3 SFT in the last recorded selection.
