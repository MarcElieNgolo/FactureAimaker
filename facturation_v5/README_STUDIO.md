# Facturation — Studio Vocal Plus

Correctif à extraire dans `facturation_v5`, après Studio Vocal. Aucun nouvel entraînement ; les comptes existants sont conservés. Arrêter le serveur avant la mise à jour.

```powershell
cd "$HOME\Documents\First_hackaton"
.\.venv\Scripts\Activate.ps1
python -m pip install -r .\facturation_v5\requirements_studio.txt
python .\facturation_v5\tests_studio.py
python .\facturation_v5\tests_documents.py
python .\facturation_v5\studio.py
```

Ouvrir http://127.0.0.1:8766/. `--offline` utilise le cache du modèle ; `--demo` est une simulation explicitement indiquée. Le modèle reste local.

## Voix et interaction

Choisir Facture ou Reçu, puis cliquer sur le micro. La transcription s’affiche progressivement et la phrase finale est envoyée automatiquement. Le serveur expose les phases extraction, validation, génération PDF ; le navigateur affiche aussi écoute, transcription, lecture, attente de précision et brouillon complet. Les animations indiquent un état, pas le volume audio ni une chaîne de pensée. Une animation de confettis apparaît au passage à un brouillon complet. La lecture vocale et la reprise automatique du micro restent configurables. Les commandes et corrections manuelles restent disponibles. Dire « confirmer le document » après relecture.

Sous Voix et vitesse, choisir une voix française disponible et écouter un aperçu. Par défaut la voix française locale est privilégiée si le navigateur la signale ; vitesse 1,15×. La préférence reste dans ce navigateur. La liste dépend de Windows et du navigateur ; installer une voix française dans Paramètres > Heure et langue > Voix si nécessaire. Aucun appel TTS supplémentaire ni clé API. La dictée peut utiliser un service distant du navigateur. La reprise automatique peut nécessiter un clic selon les permissions. Ne pas présenter ce prototype comme intégralement hors ligne en mode vocal.

## Historique et téléchargement

Les documents explicitement confirmés sont sauvegardés en SQLite (`studio_accounts.sqlite3`) avec leur JSON et PDF immuable, logo inclus. Mes documents permet de chercher, télécharger à nouveau, partager ou révoquer. Les documents déjà confirmés avant ce correctif ne sont pas importés automatiquement : ils n'étaient pas persistés. Les brouillons non confirmés et les sessions restent en RAM. Garder une sauvegarde de la base SQLite (serveur arrêté). Les comptes et documents personnels ne sont jamais inclus dans le ZIP de soumission. Le PDF reste un document de démonstration, pas une facture fiscale certifiée.

## Partage temporaire

Le bouton Partager 1 h génère un jeton aléatoire, dont seul le hash est conservé en base, et une expiration serveur de 3600 secondes. Le renouvellement génère un nouveau lien et invalide l'ancien ; la révocation est immédiate. Le destinataire n'a pas besoin de compte. Le lien ne donne accès qu'au PDF concerné. Une copie déjà téléchargée ne peut pas être révoquée.

Par défaut le lien est local au PC (127.0.0.1). Pour partager avec un autre appareil du même réseau Wi-Fi privé, relever l'IPv4 du PC avec `ipconfig`, puis remplacer l'adresse exemple :

```powershell
python .\facturation_v5\studio.py --share-lan --share-base "http://192.168.1.20:8767"
```

Autoriser le port 8767 sur le réseau privé seulement si Windows le demande ; ne pas désactiver le pare-feu. Le serveur principal reste sur 127.0.0.1:8766. Le port 8767 expose uniquement les PDF via jeton ; aucun compte ni endpoint d'administration. Le PC doit rester allumé et le serveur actif. Le partage LAN utilise HTTP : réservé à un réseau de confiance, documents de démonstration. Pour un lien accessible sur Internet, prévoir un tunnel HTTPS ou un hébergement sécurisé vers le port de partage uniquement. Si une URL publique HTTPS est déjà configurée, lancer `studio.py --share-base https://votre-url` (sans `--share-lan`) et diriger le tunnel vers 127.0.0.1:8767. Aucun tunnel ni hébergement n'est créé automatiquement. Ne jamais publier le port 8766.

## Livrable

```powershell
python .\facturation_v5\export_livrable.py --output "$HOME\Downloads\Facturation_Livrable.zip"
```

Le ZIP inclut les sources, les exigences PDF, les données et l'adaptateur retenu. Pas de base SQLite, comptes, factures ou logos personnels ; pas de venv ni modèle de base Qwen. Installer les dépendances du modèle et `requirements_studio.txt` sur la machine cible.

## Démo

Créer un vendeur fictif, choisir une voix, choisir Reçu, dicter « Monsieur Fofana a pris quatre téléphones à deux cent mille francs CFA », répondre « Ibrahim », « Wave », « prix total ». Vérifier les 200 000 FCFA, dire « confirmer le document », télécharger le PDF, ouvrir Mes documents et créer un lien. Démontrer le renouvellement et la révocation (le lien précédent doit cesser de fonctionner), puis la reconnexion et le retéléchargement.

Les tests HTTP utilisent des extractions simulées. Les PDF ont été générés et inspectés ; les scripts JS sont vérifiés syntaxiquement. La dictée, le TTS, les animations en navigateur Windows, le réseau LAN et l'inférence réelle doivent être testés sur le PC. L’environnement de test a bloqué la navigation Chromium locale ; pas de validation visuelle complète de l’interface dans le navigateur.

## Correctif dialogue et validation stricte

Le Studio exige maintenant un moyen de paiement **prévu ou utilisé** pour une facture comme pour un reçu (les autres scripts historiques gardent leur règle pour ne pas changer les mesures des anciens entraînements). La validation du formulaire, la confirmation et la persistance du PDF refusent les champs requis absents et les incohérences de prix/devise. Les conditions de paiement restent facultatives. Les noms qui contiennent des fragments de phrases évidents sont refusés. Le paiement indiqué n’est pas exécuté ni certifié.

Une salutation seule n’ouvre pas de transaction. Une précision riche déclenche une nouvelle extraction de la vente initiale avec les précisions déjà acceptées et le dernier message ; les preuves sont vérifiées séparément sur le texte initial et le dernier message, puis fusionnées sans remplacement implicite d'un client ou d'un montant. Les phrases ambiguës restent visibles dans la conversation. La reconnaissance vocale collecte les fragments finaux avec un délai de silence de 1,8 s (30 s max par écoute), sous réserve du comportement du navigateur. Une mauvaise transcription ne peut pas être récupérée à coup sûr par le modèle.

Le prompt historique compatible avec les poids est le seul utilisé par défaut. L'ancien second essai guidé est désactivé (activation expérimentale par `--prompt-guided`). Il n'y a pas de nouvel entraînement.

Chaque **nouveau** PDF inclut un QR de consultation. Le QR fixe reste imprimable mais n'est actif que durant une fenêtre de 3600 s ; le partage renouvelé réactive ce QR et crée un nouveau lien `/s/` (ancien lien `/s/` invalidé). Révocation = QR et lien désactivés. Les anciens PDF restent inchangés. Pour scanner depuis un téléphone, configurer `--share-lan --share-base` AVANT de confirmer le document. Les liens localhost sont propres au PC.

Tests supplémentaires : `python tests_dialogue_studio.py` et `python tests_strict_qr.py`. Tous les tests de conversation et HTTP emploient des extractions simulées ; la dictée réelle et le secours de prompt sont à tester sur Windows.

## Correctif dialogue V2

Une répétition explicative du même produit n'invalide plus son nom. Le moteur distingue le nom vérifié de l'association des montants, normalise « wav », nettoie « son nom, c'est tomate », reconnaît « la quantité est de 2 » et distingue « 2, 2 » (répétition) de « 2,2 » (décimal). Les associations encore ambiguës restent bloquées. La case de relecture et la raison du blocage PDF sont affichées près des boutons. Test de régression sur la conversation Bamba Amara avec extraction simulée : table 3000 + tomates 4000 global = 7000 FCFA. 43 tests CPU/HTTP réussis ; exécution réelle sous Windows à vérifier.

## Contexte conversationnel et activité en direct

Le prompt système historique reste inchangé par défaut. Les réponses simples (quantité, paiement, etc.) sont appliquées directement lorsqu'elles sont non ambiguës. Pour un complément riche, le modèle reçoit la transcription initiale et les précisions acceptées, avec leurs champs et la dernière réponse. Le moteur vérifie les faits dans les textes utilisateur et protège les valeurs déjà vérifiées. Les tours refusés ne deviennent pas des faits. `--reextract-all` force également une réextraction contextuelle après les réponses simples acceptées : expérimental, plus lent ; aucune annulation d'une réponse simple vérifiée si la réextraction échoue.

L'interface affiche les événements réels de transcription, extraction, contrôle, résultat et génération PDF. Un journal HTTP conserve les événements même quand le contrôle est plus court que l'intervalle de sondage ; un compteur affiche le temps et, pendant une génération réelle, le nombre de tokens produits. Il ne s'agit pas de la chaîne de pensée du modèle. Le compteur est absent pour les traitements sans génération LLM.

Le cas « véhicule » extrait pour « voiture » est normalisé uniquement en présence d'une voiture textuellement identifiable sans autre véhicule concurrent. Le montant « 1 000 000 de francs CFA » est reconnu. Une identité déformée reste à préciser. Tests CPU/HTTP : 49 tests et 25 tours historiques ; lancer également `python .\facturation_v5\tests_context_progress.py`. Validation GPU, voix et rendu navigateur Windows à réaliser sur la machine de destination.

### Mode automatique et interface Studio

`python facturation_v5/studio.py --prompt-original` utilise CUDA en priorité et le CPU en l'absence de CUDA. En cas de saturation CUDA signalée par PyTorch, le mode automatique réessaie l'extraction sur CPU avec le même adaptateur et conserve ce mode jusqu'au redémarrage. `--gpu` force CUDA sans repli ; `--cpu --cpu-threads 2` évite la VRAM. Le LLM est chargé à la première extraction, pas pendant l'inscription. Sur CPU, les poids sont chargés en FP32 : prévoir suffisamment de RAM et une latence supérieure. Les erreurs non liées à la mémoire CUDA ne déclenchent pas de repli.

L'inscription comporte des indications, une validation des champs, un aperçu du logo et un état de traitement. Le suivi du périphérique et les événements d'extraction restent visibles. Le design respecte les préférences de réduction des animations. Exécuter `python facturation_v5/tests_device.py` (périphériques et OOM simulés).
