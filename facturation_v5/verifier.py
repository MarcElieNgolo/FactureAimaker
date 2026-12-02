"""Contrôles CPU hors GPU : corpus et dialogues de régression."""
import json,unittest
from pathlib import Path
from metier import Session
from train_v5 import check
import tests_metier
ROOT=Path(__file__).resolve().parent
if __name__=='__main__':
    check();suite=unittest.defaultTestLoader.loadTestsFromModule(tests_metier)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():raise SystemExit(1)
    cases=json.loads((ROOT/'data/dialogues_regression.json').read_text(encoding='utf-8'));n=0
    for x in cases:
        s=Session();r=s.start(x['requete_initiale'],x['extraction_simulee']);assert r['statut']==x['statut_initial'],x['id']
        for t in x['tours']:
            r,ok=s.reply(t['utilisateur']);assert ok==t['accepte'] and r==t['etat_attendu'],(x['id'],t['utilisateur']);n+=1
    print(f'OK : {len(cases)} dialogues, {n} tours. Extraction simulée, aucun score LLM.')
