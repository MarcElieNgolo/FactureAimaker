"""Evaluation sur le même lot, avant/après le changement de représentation.
Les métriques extraction brute et résultat final sont séparées. Aucune optimisation sur le test.
"""
import argparse,json,random,os,time,copy,math
from pathlib import Path
from metier import Session,extract_payload,norm
from modele import Extractor,ROOT
DATA=ROOT/'data'

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def dump(p,x):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.tmp');tmp.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8');tmp.replace(p)
def gold(d):
    d=copy.deepcopy(d);cs={a['prix']['devise'] for a in d['articles'] if a['prix']['devise']}; codes=[]
    if len(cs)>1:return {'statut':'erreur_devise'}
    for k in ('type_document','nom_vendeur'):
        if not d[k]:codes.append(k)
    for k in ('nom','prenom'):
        if not d['client'][k]:codes.append(k+'_client')
    if not d['devise']:codes.append('devise')
    if d['type_document']=='Reçu' and not d['moyen_paiement']:codes.append('moyen_paiement')
    if not d['articles']:codes.append('articles')
    for a in d['articles']:
        p=a.pop('prix');k=p['nature'];a.update(prix_unitaire=p['montant'] if k=='unitaire' else None,prix_total_ligne=p['montant'] if k=='global' else None)
        if k=='ambigu':a['prix_mentionne']=p['montant'];codes.append('clarification_prix_unitaire_ou_total')
        if k=='absent':codes.append('prix_article')
        if not a['quantite']:codes.append('quantite_article')
        if not a['unite']:codes.append('unite_article')
    if codes:return {'statut':'incomplet','donnees_partielles':d,'infos_manquantes':list(dict.fromkeys(codes))}
    return {'statut':'complet',**d}

def canonical(x):
    if isinstance(x,str):return ' '.join(norm(x).split())
    if isinstance(x,list):return [canonical(z) for z in x]
    if isinstance(x,dict):return {k:canonical(v) for k,v in x.items() if k not in ('question_utilisateur','message')}
    return x

def datafields(x):
    if x.get('statut')=='erreur_devise':return None
    d=x.get('donnees_partielles',x);return {k:v for k,v in d.items() if k!='statut'}

def finance(d):
    if not d:return None
    return canonical({k:d.get(k) for k in ('devise','remise_pourcent','tva_pourcent','conditions_paiement','moyen_paiement','articles')})

def raw_project(raw):
    """Projection extraction brute sans règles, ne considère pas le statut LLM."""
    d=extract_payload(raw);a=[]
    for x in d['articles']:
        p=x.pop('prix');k=p['nature'];x.update(prix_unitaire=p['montant'] if k=='unitaire' else None,prix_total_ligne=p['montant'] if k=='global' else None)
        if k=='ambigu':x['prix_mentionne']=p['montant']
        a.append(x)
    d['articles']=a;return d

def score(details):
    n=len(details);normal=[x for x in details if x['attendu']['statut']!='erreur_devise'];complete=[x for x in details if x['attendu']['statut']=='complet'];inc=[x for x in details if x['attendu']['statut']=='incomplet'];conf=[x for x in details if x['attendu']['statut']=='erreur_devise']
    def frac(rows,f):return round(sum(bool(f(x)) for x in rows)/len(rows),6) if rows else None
    def same(x):
        a=x['attendu'];b=x['resultat'];
        if a['statut']!=b['statut']:return False
        if a['statut']=='erreur_devise':return True
        return canonical(datafields(a))==canonical(datafields(b)) and set(a.get('infos_manquantes',[]))==set(b.get('infos_manquantes',[]))
    return {'n':n,'n_complets':len(complete),'n_incomplets':len(inc),'n_conflits':len(conf),'json_brut_valide':frac(details,lambda x:isinstance(x['extraction_brute'],dict)),
      'statut_correct':frac(details,lambda x:x['attendu']['statut']==x['resultat']['statut']),
      'finance_brute':frac(normal,lambda x:finance(datafields(x['attendu']))==finance(raw_project(x['extraction_brute']))),
      'finance_apres_controle':frac(normal,lambda x:finance(datafields(x['attendu']))==finance(datafields(x['resultat']))),
      'extraction_complete_brute':frac(normal,lambda x:canonical(datafields(x['attendu']))==canonical(raw_project(x['extraction_brute']))),
      'metier_exact':frac(details,same),'complets_acceptes':frac(complete,lambda x:x['resultat']['statut']=='complet'),
      'faux_complets':sum(x['attendu']['statut']!='complet' and x['resultat']['statut']=='complet' for x in details),
      'complets_financierement_faux':sum(x['resultat']['statut']=='complet' and x['attendu']['statut']=='complet' and finance(datafields(x['attendu']))!=finance(datafields(x['resultat'])) for x in details),
      'clarifications_inutiles':sum(x['resultat']['statut']=='incomplet' for x in complete),
      'rappel_conflits':frac(conf,lambda x:x['resultat']['statut']=='erreur_devise')}

def subset(rows,n):
    if n<=0 or n>=len(rows):return rows
    # Fixed stratified selection, not sorted by ease.
    groups={k:[] for k in ('complet','incomplet','erreur_devise')}
    for x in rows:groups[gold(json.loads(x['reponse']))['statut']].append(x)
    rng=random.Random(501);[rng.shuffle(g) for g in groups.values()];out=[]
    while len(out)<n:
        for k,g in groups.items():
            if g and len(out)<n:out.append(g.pop())
    rng.shuffle(out);return out

def evaluate(adapter,format,rows,path,mode='qlora',offline=False):
    path=Path(path);det=[]
    if path.exists():
        old=read(path);det=old.get('details',[])
        # Never reuse mismatched prompts, model path or incomplete mismatched input.
        if old.get('adapter')!=str(Path(adapter).resolve()) or old.get('format')!=format or old.get('mode')!=mode or any(x['requête']!=y['requête'] or x['attendu']!=gold(json.loads(y['reponse'])) for x,y in zip(det,rows)) or len(det)>len(rows):raise ValueError('Rapport incompatible : choisir un nouveau fichier.')
        if len(det)==len(rows):return old
    e=Extractor(adapter,format,mode,offline)
    for i,x in enumerate(rows[len(det):],len(det)+1):
        raw,txt=e(x['requête']);s=Session();r=s.start(x['requête'],raw);det.append({'requête':x['requête'],'attendu':gold(json.loads(x['reponse'])),'extraction_brute':raw,'texte_brut':txt,'resultat':r,'notes':s.notes})
        report={'adapter':str(Path(adapter).resolve()),'format':format,'mode':mode,'complete':i==len(rows),'scores':score(det),'details':det}
        dump(path,report);print(f'{i}/{len(rows)} : statut={report["scores"]["statut_correct"]} métier={report["scores"]["metier_exact"]}',flush=True)
    return report

def main():
    p=argparse.ArgumentParser();p.add_argument('--adapter',required=True);p.add_argument('--format',choices=['legacy','v5'],default='legacy');p.add_argument('--mode',choices=['qlora','lora'],default='qlora');p.add_argument('--split',choices=['validation','test'],default='validation');p.add_argument('--n',type=int,default=24);p.add_argument('--output',default=str(ROOT/'evaluation_v5.json'));p.add_argument('--offline',action='store_true');a=p.parse_args()
    rows=subset(read(DATA/f'sft_{a.split}.json'),a.n);r=evaluate(a.adapter,a.format,rows,a.output,a.mode,a.offline);print(json.dumps(r['scores'],indent=2,ensure_ascii=False))
if __name__=='__main__':main()
