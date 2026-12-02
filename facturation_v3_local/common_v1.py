import json
import re
import random
import unicodedata
from pathlib import Path
from collections import Counter, defaultdict

BASE = 'Qwen/Qwen2.5-0.5B-Instruct'
SYSTEM = ('Tu extrais les informations de facturation et de reçus à partir de textes libres. '
          'Réponds uniquement avec un objet JSON valide, sans Markdown. '
          'Respecte le type et le vendeur du contexte. Ne devine pas les informations manquantes. '
          'Si une quantité supérieure à un a un prix ambigu, demande si le prix est unitaire ou total. '
          'Ne mélange pas les devises. Les statuts sont complet, incomplet et erreur_devise. '
          'Ne calcule pas les totaux à la place du backend. Une facture peut avoir un moyen de paiement non renseigné, contrairement à un reçu. '
          'Si aucune remise ni TVA ne sont mentionnées, utilise 0 pour ces taux.')
FIELDS = {'type_document','nom_vendeur','client','devise','moyen_paiement','remise_pourcent','tva_pourcent','conditions_paiement','articles'}
ARTICLE = {'produit','quantite','unite','prix_unitaire','prix_total_ligne'}
STATUS = {'complet','incomplet','erreur_devise'}

def dump(path, obj):
    path=Path(path)
    tmp=path.with_name(path.name+'.tmp')
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)

def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(',', ':'))

def schema_ok(r):
    if not isinstance(r, dict) or r.get('statut') not in STATUS:
        return False
    s = r['statut']
    if s == 'erreur_devise':
        return set(r) == {'statut','message'} and isinstance(r['message'],str) and bool(r['message'])
    if s == 'incomplet':
        return (set(r) == {'statut','donnees_partielles','infos_manquantes','question_utilisateur'}
                and isinstance(r['donnees_partielles'],dict) and isinstance(r['infos_manquantes'],list)
                and bool(r['infos_manquantes']) and all(isinstance(x,str) for x in r['infos_manquantes'])
                and isinstance(r['question_utilisateur'],str) and bool(r['question_utilisateur']))
    if set(r) != FIELDS | {'statut'} or not isinstance(r['client'],dict) or set(r['client']) != {'nom','prenom'}:
        return False
    if r['type_document'] not in ('Facture','Reçu') or not all(isinstance(v,str) and v.strip() for v in r['client'].values()):
        return False
    if not all(isinstance(r[k],str) and r[k].strip() for k in ('nom_vendeur','devise')):
        return False
    if r['type_document']=='Reçu' and not r['moyen_paiement']:
        return False
    if not all(type(r[k]) in (float,int) and 0<=r[k]<=100 for k in ('remise_pourcent','tva_pourcent')):
        return False
    if not isinstance(r['articles'],list) or not r['articles']:
        return False
    for a in r['articles']:
        if not isinstance(a,dict) or set(a)!=ARTICLE: return False
        if not all(isinstance(a[k],str) and a[k].strip() for k in ('produit','unite')): return False
        if type(a['quantite']) not in (int,float) or a['quantite']<=0: return False
        prices = [a[k] for k in ('prix_unitaire','prix_total_ligne') if a[k] is not None]
        if len(prices)!=1 or type(prices[0]) not in (int,float) or prices[0]<0: return False
    return True

def context(q):
    m = re.match(r'^\[Type=(Facture|Reçu),Vendeur:([^\]]+)\]\s+\S', q)
    if not m: raise ValueError('Contexte de requête invalide: '+q[:100])
    return m.group(1), m.group(2)

def validate(rows):
    if not isinstance(rows,list) or not rows: raise ValueError('Dataset vide ou non conforme.')
    seen=set()
    for i,x in enumerate(rows,1):
        if not isinstance(x,dict) or set(x)!={'requête','reponse'} or not all(isinstance(v,str) for v in x.values()):
            raise ValueError(f'Exemple {i}: deux clés chaînes attendues.')
        q=x['requête']; typ,vendor=context(q); r=json.loads(x['reponse'])
        key=' '.join(unicodedata.normalize('NFKC',q).casefold().split())
        if key in seen: raise ValueError(f'Doublon à la ligne {i}')
        seen.add(key)
        if not schema_ok(r): raise ValueError(f'Exemple {i}: schéma invalide: {r}')
        d=r if r['statut']=='complet' else r.get('donnees_partielles',{})
        if d and (d.get('type_document')!=typ or d.get('nom_vendeur')!=vendor):
            raise ValueError(f'Exemple {i}: incohérence du contexte')
    return Counter(json.loads(x['reponse'])['statut'] for x in rows)

def split(rows, seed=42):
    # Stratification conjointe statut/type, avec allocation exacte des effectifs.
    rng=random.Random(seed); groups=defaultdict(list)
    for x in rows:
        groups[(json.loads(x['reponse'])['statut'], context(x['requête'])[0])].append(x)
    for g in groups.values(): rng.shuffle(g)
    def take(groups, n):
        total=sum(map(len,groups.values())); quotas={k:len(v)*n/total for k,v in groups.items()}
        counts={k:int(v) for k,v in quotas.items()}
        for k in sorted(quotas,key=lambda k:quotas[k]-counts[k],reverse=True)[:n-sum(counts.values())]: counts[k]+=1
        result=[]; remaining={}
        for k,v in groups.items(): result.extend(v[:counts[k]]); remaining[k]=v[counts[k]:]
        rng.shuffle(result); return result,remaining
    n=round(len(rows)*0.1)
    test,rest=take(groups,n); val,rest=take(rest,n)
    train=[x for g in rest.values() for x in g]; rng.shuffle(train)
    return train,val,test

def prompt_messages(q):
    return [{'role':'system','content':SYSTEM},{'role':'user','content':q}]

def encode_example(tok, row, max_length):
    messages=prompt_messages(row['requête'])
    prefix=tok.apply_chat_template(messages, tokenize=True, add_generation_prompt=True)
    full=tok.apply_chat_template(messages+[{'role':'assistant','content':compact(json.loads(row['reponse']))}],tokenize=True,add_generation_prompt=False)
    if full[:len(prefix)]!=prefix: raise ValueError('Préfixe Qwen non aligné : vérifier le chat template.')
    if len(full)>max_length: raise ValueError(f'Exemple de {len(full)} tokens, augmente --max-length (aucune troncature silencieuse).')
    return {'input_ids':full,'attention_mask':[1]*len(full),'labels':[-100]*len(prefix)+full[len(prefix):]}
