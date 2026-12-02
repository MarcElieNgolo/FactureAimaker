# Correctif V5.1 (moteur métier uniquement)

Installer dans le dossier facturation_v5 existant, après sauvegarde de metier.py. Ne modifie ni les poids, ni le corpus, ni le format du JSON de sortie.

`python .\facturation_v5\verifier.py` puis `python .\facturation_v5\tests_regression_v51.py`.

Le modèle V3 SFT reste utilisable avec `infer_v5.py --adapter ... --format legacy --raw`. Les rapports d'évaluation précédents ne doivent pas être réutilisés : choisir un nouveau nom de sortie pour eval_v5.py.

- 700k est une écriture valide : 700000 ; la devise reste inconnue si non indiquée. 500 mil = 500000. Aucun changement des poids.
- Quantités décimales après le produit, y compris 1kg sans espace.
- Montant devant le produit : traitement limité au cas explicite d'un seul article « montant devise de produit » ; prix global.
- Une quantité confirmée à 1 lève l'ambiguïté de prix (sauf prix global explicite).
- Si le modèle propose un produit incorrect, une réponse de prix n'est pas acceptée comme nom. Après correction du produit, récupération des quantités et prix à partir de la requête originale, lorsqu'ils sont vérifiables.
- Vendeur explicite reconnu si sa proposition correspond au texte ; séparation des noms à confirmer en cas de chevauchement.
- Une confirmation générique « lignes vérifiées » ne suffit plus pour autoriser un montant non associé.

Tests CPU : 16 tests historiques + 6 régressions et 25 tours des dialogues historiques. Propositions d'extraction simulées d'après les logs. Aucun test réel CUDA. Les expressions non couvertes peuvent encore demander une reformulation. Le moteur ne garantit pas de détecter tous les articles oubliés. Ne pas émettre de documents réels sans validation humaine.
