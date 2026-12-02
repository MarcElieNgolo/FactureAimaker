# Facturation V5 — extraction, validation et dialogue

## Objectif

La V3 SFT a donné 90,91 % d'extraction financière indépendante du statut sur la validation ciblée V4 (22 cas hors conflit), mais 0 document complet correctement accepté sur ce petit ensemble. Le DPO a dégradé la génération. La V5 sépare les responsabilités au lieu de poursuivre ce DPO. Aucun ancien poids n'est modifié.

- Le modèle propose les identités, produits, quantités, unités, montants et leur nature.
- Le moteur local vérifie les données par rapport au texte quand il peut les aligner avec une preuve lexicale et numérique. Il ignore le statut et les questions générés par l'ancien adaptateur. Les données non vérifiables restent à clarifier.
- Un état de transaction retient le brouillon, les prix, la question ciblée et les réponses précédentes. Il recalcule toutes les informations manquantes après chaque changement. Une question à la fois ; les codes indiquent toutes les informations manquantes connues.
- Le calcul des totaux est séparé et indicatif (remise avant TVA, sans règle d'arrondi fiscale spécifique). La commande `/valider` confirme seulement un brouillon local : aucune émission de facture, aucun paiement, aucune transmission.

## Installer (Windows PowerShell)

Placer `facturation_v5.zip` dans Downloads. Le dossier V3 avec `engine_resume.py`, `loss_utils.py` et les dépendances existantes doit rester à côté du nouveau dossier.

```powershell
cd "$HOME\Documents\First_hackaton"
Expand-Archive -LiteralPath "$HOME\Downloads\facturation_v5.zip" -DestinationPath . -Force
.\.venv\Scripts\Activate.ps1
python .\facturation_v5\verifier.py
$sft = "$HOME\Documents\First_hackaton\facturation_v3_local\resultats_v3_reprise_20261201_004151_491620\adapter_sft_last"
if (!(Test-Path "$sft\adapter_config.json")) { throw "Adaptateur V3 introuvable" }
```

Les tests utilisent uniquement Python standard, sans GPU. Pour une démonstration avec quelques extractions simulées :

```powershell
python .\facturation_v5\infer_v5.py --demo
```

## Utiliser le modèle déjà entraîné (recommandé en premier)

```powershell
python .\facturation_v5\infer_v5.py --adapter "$sft" --format legacy --raw
```

`--raw` affiche la réponse brute du LLM avant le contrôle. Sans `--raw`, seul le résultat métier est affiché. `--offline` facultatif si le modèle de base et le tokenizer sont dans le cache local. `--mode lora` permet de tester le modèle non quantifié ; le mode par défaut est qlora. Ne pas changer la précision pendant un comparatif.

Exemple de dialogue (résultats garantis seulement pour les fixtures CPU, pas pour l'extraction réelle du modèle) :

```text
[Type=Reçu,Vendeur:ETS Ivoire] Monsieur Fofana a pris 4 téléphones à 200000 FCFA.
Ibrahim
Wave
prix total
/etat
/valider
```

Le système attend la réponse à la question courante. Il accepte aussi `Ibrahim; Wave; prix total` dans ce cas, dans cet ordre ; si une partie est invalide, le groupe n'est pas appliqué. Les réponses à des questions ambiguës comme `oui` ne changent pas le brouillon. La question contient l'article et le montant concernés. Une précision portant sur un autre article n'est pas appliquée au mauvais article. Corrections explicites : `finalement 7 ventilateurs`, `pour les souris c'est 5000 FCFA l'unité`, `le prénom est Issa`, `finalement remise de 10 %`, `paiement à 30 jours`. Si la quantité change et qu'un prix global avait été donné, le montant global doit être reconfirmé. Les autres formulations peuvent nécessiter une reformulation.

- `/etat` : affiche le brouillon.
- `/nouveau` : abandonne le brouillon en cours et attend un nouveau texte ; `/nouveau [Type=...] ...` démarre directement un autre brouillon.
- `/annuler` : abandonne le brouillon.
- `/valider` : confirme un brouillon complet, puis réinitialise l'état ; aucun document n'est émis.
- `exit` : quitte. L'état est en RAM, il n'est pas conservé après la fermeture.

Si les devises se contredisent, le système demande une correction explicite de l'article et de son montant, à condition d'avoir pu vérifier toutes les lignes ; sinon, il demande une nouvelle formulation complète. Il ne convertit pas les devises et ne remplace pas 30 EUR par 30 FCFA. En cas d'extraction manquante, le moteur ne fabrique pas de ligne. Les ambiguïtés non prises en charge restent à confirmer.

## Mesurer les performances avant toute reprise GPU

```powershell
python .\facturation_v5\eval_v5.py --adapter "$sft" --format legacy --split validation --n 24 --output .\facturation_v5\baseline_hybride.json
```

Le rapport conserve les réponses brutes et les résultats contrôlés, ainsi que `finance_brute`, `finance_apres_controle`, `statut_correct`, `metier_exact`, `faux_complets`, `complets_financierement_faux`, etc. Les critères incluent l'exactitude des articles et champs, pas seulement le statut. Le conflit de devises est évalué séparément. Les métriques sont indicatives sur 24 requêtes synthétiques. Ne pas utiliser les tests finaux pour choisir les hyperparamètres.

## Option : entraîner le nouveau JSON interne V5

`data/sft_train.json` contient 520 paires `requête`/`reponse` (la réponse est une chaîne JSON, sans statut ni questions). 360 nouvelles, 160 de rappel V3/V4 provenant exclusivement de leurs ensembles d'entraînement. Les exemples partagés dont le prix est commun à plusieurs articles et les anciennes réponses d'erreur devise sans extraction ont été exclus du rappel. Les 72 validations et 72 tests sont distincts par requête normalisée ; les familles de produits des nouveaux splits sont séparées. Les jeux sont synthétiques et peuvent partager des constructions linguistiques. Il n'est pas garanti qu'ils soient sémantiquement indépendants des anciens corpus.

Exemple de prix interne :

```json
{"produit":"Souris","quantite":5,"unite":"pièce","prix":{"montant":25000,"nature":"global","devise":"FCFA"}}
```

`nature` : `unitaire`, `global`, `ambigu`, `absent`. Le modèle apprend l'extraction uniquement ; le backend produit ensuite le format historique `complet`/`incomplet`/`erreur_devise`. Un document incomplet sans type/vendeur comporte des valeurs nulles ; c'est une extension volontaire du schéma historique, qui imposait un en-tête. `prix_mentionne` garde les montants ambigus. Une devise par ligne conserve les conflits dans le JSON interne.

Commencer par un petit palier de 20 étapes (160 exemples, cross-entropy assistant-only, LR 2e-5, QLoRA NF4, FP16 sur GTX 1660 Ti, accumulation 8). C'est un choix expérimental ; aucun DPO, aucune loss pondérée, aucun résultat GPU garanti. L'évaluation sur les mêmes 24 exemples est faite avant et après. Un checkpoint toutes les 5 étapes, avec optimiseur, GradScaler et RNG Python/CPU/CUDA ; reprise à la dernière sauvegarde, sans garantie bit-à-bit sur toutes les opérations CUDA. Aucun checkpoint n'est effacé. Le programme s'arrête au palier et ne poursuit pas automatiquement.

```powershell
$out = "$HOME\Documents\First_hackaton\facturation_v5\resultats_v5"
python .\facturation_v5\train_v5.py --source "$sft" --output "$out" --check-only
python .\facturation_v5\train_v5.py --source "$sft" --output "$out" --until 20
Get-Content "$out\comparaison.json" -Raw
Get-Content "$out\selection.json" -Raw
```

Si le diagnostic le justifie, poursuivre avec `--until 40`, puis 60 ou 65 (65 = une époque entière). Le script charge le dernier checkpoint et conserve les hyperparamètres ; pour changer de configuration, choisir un autre dossier de sortie. Si une interruption intervient entre deux checkpoints, au maximum les mises à jour depuis la dernière sauvegarde peuvent être répétées. Sur Ctrl+C, il tente de sauvegarder après le lot courant. En cas de coupure électrique, un dossier temporaire non finalisé n'est pas considéré comme un checkpoint.

La sélection refuse une hausse des faux complets ou des documents complets financièrement erronés, une baisse de finance contrôlée ou de rappel des conflits, et exige un gain métier strict par rapport à la V3 hybride. Si le nouveau modèle n'est pas retenu, l'adaptateur de référence reste sélectionné en format legacy. Le petit échantillon ne constitue pas une certification de sécurité. L'évaluation rapide ne mesure pas à elle seule la préservation de toutes les compétences V2/V3.

```powershell
$sel = Get-Content "$out\selection.json" -Raw | ConvertFrom-Json
python .\facturation_v5\infer_v5.py --adapter "$($sel.adapter)" --format "$($sel.format)" --raw
```

Pour vérifier toute la validation (72) avant de retenir un modèle :

```powershell
python .\facturation_v5\eval_v5.py --adapter "$($sel.adapter)" --format "$($sel.format)" --split validation --n 0 --output .\facturation_v5\validation_complete.json
```

Test final de 72 requêtes, uniquement après sélection :

```powershell
python .\facturation_v5\eval_v5.py --adapter "$($sel.adapter)" --format "$($sel.format)" --split test --n 0 --output .\facturation_v5\test_final.json
```

## Limites, vérifications et fichiers

- `metier.py` : règles et session. L'alignement prix/produit est lexical et limité aux formulations prises en charge ; il ne remplace pas une compréhension générale du français. Certaines formulations rares, prix placés avant le produit, unités atypiques, montants sans marqueur ou corrections complexes demandent davantage de vérification. Un article totalement oublié par le modèle, sans ancre de prix reconnue, peut échapper aux contrôles. Toujours vérifier le brouillon avant confirmation. La gestion des conflits est conservatrice, notamment pour une correction de devise dans la phrase initiale.
- `modele.py`, `infer_v5.py` : chargement des anciens et nouveaux poids. La compatibilité d'exécution repose sur le moteur V3 installé. Aucun GPU dans l'environnement de préparation ; le véritable modèle n'a pas été exécuté ici. Le script conserve le prompt original pour le mode legacy.
- `data/dialogues_regression.json` : 8 dialogues, 25 tours avec propositions simulées et états attendus. Pas un corpus d'entraînement. Les états détaillés sont des instantanés de régression du moteur ; les tests unitaires indépendants vérifient des valeurs et transitions concrètes.
- `tests_metier.py`, `verifier.py` : tests CPU. Ils valident la logique, pas le LLM.
- `data/sft_nouveaux.json`, `data/sft_train.json`, `data/sft_validation.json`, `data/sft_test.json`, `data/audit.json` : données, audit exact. Les jeux sont synthétiques et n'ont pas été relus humainement en totalité. Les 72 tests livrés sont d'une graine distincte du jeu utilisé pour un audit préalable des règles.
- `train_v5.py`, `eval_v5.py` : apprentissage facultatif, évaluation des générations réelles. Aucune interface graphique temps réel intégrée ; le terminal et les rapports JSON fournissent les métriques. Aucun serveur, aucune facture réelle émise.

Conserver la V3 SFT jusqu'à ce que les résultats réels du système hybride et, éventuellement, du nouveau modèle soient satisfaisants.

## Studio actuel
Voir README_STUDIO.md et README_LIVRABLE.md pour la version web, paiement obligatoire pour facture et reçu. Les scripts historiques gardent leurs règles et métriques d’origine.
