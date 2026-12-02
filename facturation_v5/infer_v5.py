"""CLI multi-tours. Ne soumet aucune transaction à un service externe."""
import argparse,json
from metier import Session,HEADER
from modele import Extractor

def show(r,session,raw=None):
    if raw is not None:print('Extraction brute :',raw)
    print(json.dumps(r,ensure_ascii=False,indent=2))
    for n in session.notes:print('Note :',n)
    if r['statut']=='complet':
        print('Totaux indicatifs (remise avant TVA) :',json.dumps(session.totals(),ensure_ascii=False))
        print('Vérifiez les lignes et montants. /valider pour confirmer le brouillon, /nouveau pour un autre document. Aucun document émis.')

def main():
    p=argparse.ArgumentParser();p.add_argument('--adapter');p.add_argument('--format',choices=['legacy','v5'],default='legacy');p.add_argument('--mode',choices=['qlora','lora'],default='qlora');p.add_argument('--offline',action='store_true');p.add_argument('--query');p.add_argument('--raw',action='store_true');p.add_argument('--demo',action='store_true');a=p.parse_args()
    if a.demo:
        from tests_metier import fixture
        extract=lambda q:(fixture(q),'DEMO : extraction simulée, pas de modèle')
    else:
        if not a.adapter:p.error('--adapter est obligatoire hors --demo')
        extract=Extractor(a.adapter,a.format,a.mode,a.offline)
    sess=Session()
    def start(q):
        raw,txt=extract(q);r=sess.start(q,raw);show(r,sess,txt if a.raw else None)
        if raw is None:print('Extraction JSON invalide : reformulez avec /nouveau ou fournissez les précisions.')
    if a.query:start(a.query);return
    print('Conversation avec état en mémoire. /nouveau [texte], /etat, /annuler, /valider, exit. Les réponses courtes complètent la transaction en cours.')
    if a.demo:print('DEMO limitée : aucune inférence IA. Utiliser uniquement les exemples de tests.')
    while True:
        try:q=input('Requête > ').strip()
        except (EOFError,KeyboardInterrupt):print('\nFin de session.');return
        if not q:continue
        if q.lower() in ('exit','quit'):return
        if q.lower()=='/annuler':sess=Session();print('Brouillon annulé.');continue
        if q.lower()=='/etat':
            if sess.active:show(sess.result(),sess)
            else:print('Aucune transaction en cours.')
            continue
        if q.lower()=='/valider':
            if sess.active and not sess.tasks():print('Brouillon confirmé par vous. Aucun envoi ni émission de document.');sess=Session()
            else:print('Il reste des informations à vérifier.')
            continue
        if q.lower().startswith('/nouveau'):
            new=q[len('/nouveau'):].strip();sess=Session()
            if new:start(new)
            else:print('Saisissez la nouvelle transaction.')
            continue
        if not sess.active:start(q);continue
        if HEADER.match(q):
            print('Une transaction est déjà ouverte. /nouveau suivi du texte complet pour la remplacer explicitement.');continue
        r,ok=sess.reply(q)
        if not ok:print('Réponse non interprétée avec certitude. Aucun champ modifié. Répondez à la question ou utilisez /nouveau pour reformuler.')
        show(r,sess)
if __name__=='__main__':main()
