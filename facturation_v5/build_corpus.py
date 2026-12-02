"""Générateur de données extraction-only V5. Les entrées historiques proviennent exclusivement des trains V3/V4."""
import json,random,itertools,re,argparse,zipfile
from pathlib import Path
from collections import Counter
from metier import empty,extract_payload,norm
ROOT=Path(__file__).resolve().parent;DATA=ROOT/'data'
# Pools distincts entre les splits. (singulier, pluriel, genre)
POOLS={
 'train':[('Imprimante','imprimantes','f'),('Souris','souris','f'),('Clavier','claviers','m'),('Ordinateur','ordinateurs','m'),('Téléphone','téléphones','m'),('Chaise','chaises','f'),('Ventilateur','ventilateurs','m'),('Batterie','batteries','f'),('Lampe','lampes','f'),('Table','tables','f'),('Marteau','marteaux','m'),('Cartouche','cartouches','f'),('Cahier','cahiers','m'),('Écran','écrans','m'),('Perceuse','perceuses','f'),('Casque','casques','m')],
 'validation':[('Agrafeuse','agrafeuses','f'),('Calculatrice','calculatrices','f'),('Projecteur','projecteurs','m'),('Étagère','étagères','f'),('Routeur','routeurs','m'),('Casserole','casseroles','f'),('Tapis','tapis','m'),('Enveloppe','enveloppes','f')],
 'test':[('Scanner','scanners','m'),('Multiprise','multiprises','f'),('Congélateur','congélateurs','m'),('Valise','valises','f'),('Poubelle','poubelles','f'),('Climatiseur','climatiseurs','m'),('Cafetière','cafetières','f'),('Radio','radios','f')]
}
IDENT={'train':[('N’Dri','Awa'),('Dago','Éric'),('Bamba','Mariam'),('Konan','Armand'),('Touré','Grâce'),('Koffi','Yao'),('Ouattara','Fanta'),('Dembélé','Ali')], 'validation':[('Kobenan','Naomie'),('Kacou','Luc'),('N’Cho','Émilie'),('Kouadio','Rayan')], 'test':[('Assalé','Nina'),('N’Zi','Hervé'),('Tano','Édith'),('Gnahoré','Yann')]}
VENDOR={'train':['Atelier V5 Ivoire','Comptoir Acajou','Maison Corail','Marché Azur','Boutique Oranger'], 'validation':['Comptoir Jade V5','Maison Ambre V5','Magasin Cèdre V5'], 'test':['Atelier Indigo V5','Comptoir Quartz V5','Marché Grenat V5']}
CUR={'FCFA':['FCFA','francs CFA','XOF','F CFA'],'EUR':['euros','EUR','€'],'USD':['dollars US','USD','dollars']}
PAY=[('Wave','Wave'),('Espèces','espèces'),('Orange Money','Orange Money'),('Virement','virement bancaire'),('Carte bancaire','carte bancaire'),('Moov Money','Moov Money'),('MTN MoMo','MTN MoMo')]

def pack(q,d):return {'requête':q,'reponse':json.dumps(d,ensure_ascii=False,separators=(',',':'))}
def make(split,n,seed):
    rng=random.Random(seed); result=[]; combos=list(itertools.product('UGA',repeat=3)); used=set()
    for i in range(n):
        name,first=rng.choice(IDENT[split]);vendor=rng.choice(VENDOR[split]);typ='Facture' if i%2==0 else 'Reçu';ctx=i%17!=0
        nart=3 if i<n*3//4 else 1+(i%3); kinds=combos[i%27][:nart] if nart==3 else tuple('UGAX'[ (i+j)%4] for j in range(nart))
        products=rng.sample(POOLS[split],nart);d=empty();d.update(type_document=typ if ctx else None,nom_vendeur=vendor if ctx else None,client={'nom':name,'prenom':first if i%13!=0 else None})
        curr=['FCFA','EUR','USD'][i%3]; mixed=nart>1 and i%19==0; unknown=i%23==0 and not mixed
        ptxt=[];actual_curr=[]
        for j,((prod,plural,g),kind) in enumerate(zip(products,kinds)):
            q=1 if (i+j)%8==0 else rng.randint(2,9); actual_kind={'U':'unitaire','G':'global','A':'ambigu','X':'absent'}[kind]
            if kind=='A' and q==1:actual_kind='unitaire'
            c= ('EUR' if curr!='EUR' else 'FCFA') if mixed and j==nart-1 else curr
            amt=rng.randint(10,450)*50 if c=='FCFA' else rng.randint(10,450)
            if unknown: c=None
            label=rng.choice(CUR[c]) if c else 'francs'
            val=f'{amt:,}'.replace(',',' ') if (i+j)%3==0 else str(amt)
            item=f"{('une' if g=='f' else 'un') if q==1 and (i+j)%2 else q} {prod.lower() if q==1 else plural}"
            if kind=='U':
                marker=rng.choice(['chacune' if g=='f' else 'chacun',"l’unité",'pièce','par article','prix unitaire'])
                form=f'{item} à {val} {label} {marker}' if marker!='prix unitaire' else f'{item}, prix unitaire : {val} {label}'
            elif kind=='G':form=rng.choice([f'{item} pour un montant global de {val} {label}',f'{item}, le tout pour {val} {label}',f'{item} pour un total de {val} {label}',f'{item}, {val} {label} au total'])
            elif kind=='A':form=f'{item} à {val} {label}'
            else:form=f'{item} sans prix renseigné';amt=None;c=None
            if kind=='U' and j==0 and i%11==0:
                old=amt+500 if curr=='FCFA' else amt+10;form=f'{item} à {old} {label} l’unité, non pardon à {val} {label} l’unité'
            if q>1 and j==0 and i%29==0:form=f'{q+1} {plural}, pardon '+form
            ptxt.append(form);actual_curr.append(c);d['articles'].append({'produit':prod,'quantite':q,'unite':'pièce','prix':{'montant':amt,'nature':actual_kind,'devise':c}})
        cs=set(c for c in actual_curr if c);d['devise']=next(iter(cs)) if len(cs)==1 else None
        client=f'{name} {first}' if d['client']['prenom'] else f'Monsieur {name}'
        head=f'[Type={typ},Vendeur:{vendor}] ' if ctx else ''
        phrase=rng.choice([f'{client} achète ',f'Pour {client}, noter ',f'Le client c’est {client}, il a pris ',f'Euh, c’est pour {client} : ']);q=head+phrase+', '.join(ptxt[:-1])+(' et ' if nart>1 else '')+ptxt[-1]+'.'
        if i%5!=0:
            pay,label=rng.choice(PAY);d['moyen_paiement']=pay;q+=f' Paiement par {label}.' if pay!='Espèces' else ' Paiement en espèces.'
        if i%7==0:d['remise_pourcent']=5;q+=' Remise de 5 %.'
        if i%9==0:d['tva_pourcent']=18;q+=' TVA de 18 %.'
        if i%10==0:d['conditions_paiement']='Paiement à 30 jours';q+=' Paiement à 30 jours.'
        if norm(q) in used:raise ValueError('doublon')
        used.add(norm(q));result.append(pack(q,d))
    return result

def load_old(zip_path,member):
    with zipfile.ZipFile(zip_path) as z:return json.loads(z.read(member))
def build(v3,v4):
    DATA.mkdir(exist_ok=True); old=[];forbidden=set();root=Path(v3)
    def read(root,folder,name):
        if root.is_dir():return json.loads((root/'data'/name).read_text(encoding='utf-8'))
        return load_old(root,folder+'/data/'+name)
    for root,folder,train,vs in [(Path(v3),'facturation_v3_local','sft_train.json',['sft_validation.json','test_independant.json','test_v2_gel.json','validation_v2_gel.json']),(Path(v4),'facturation_v4_correctif','sft_correctif_train.json',['sft_correctif_validation.json','sft_correctif_test.json'])]:
        old+=read(root,folder,train)
        for f in vs:forbidden.update(norm(x['requête']) for x in read(root,folder,f))
    new=make('train',360,895);val=make('validation',72,896);test=make('test',72,1897)
    # Retain exactly the historical supervised price semantics; do not invent mixed-line currencies or shared prices.
    rng=random.Random(1247);rng.shuffle(old);replay=[];seen={norm(x['requête']) for x in new+val+test}
    for x in old:
        a=json.loads(x['reponse']);d=a.get('donnees_partielles',a)
        if a['statut']=='erreur_devise' or d.get('prix_commun_mentionne') is not None or norm(x['requête']) in forbidden|seen:continue
        r=extract_payload(a)
        if not r['articles']:continue
        for art in r['articles']:
            if art['prix']['montant'] is not None:art['prix']['devise']=r['devise']
        replay.append(pack(x['requête'],r));seen.add(norm(x['requête']))
        if len(replay)==160:break
    assert len(replay)==160
    tr=new+replay;rng.shuffle(tr);allsets=[{norm(x['requête']) for x in seq} for seq in [tr,val,test]]
    assert not any(a&b for a,b in itertools.combinations(allsets,2));assert not set.union(*allsets)&forbidden
    for seq in [tr,val,test]:
        assert len(seq)==len({norm(x['requête']) for x in seq})
        for x in seq:
            d=json.loads(x['reponse']);assert set(d)==set(empty()) and d==extract_payload(d)
            for a in d['articles']:assert (a['prix']['montant'] is None)==(a['prix']['nature']=='absent')
    for name,rows in [('sft_train',tr),('sft_nouveaux',new),('sft_validation',val),('sft_test',test)]:
        (DATA/(name+'.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    audit={'train':len(tr),'nouveaux':len(new),'replay':len(replay),'validation':len(val),'test':len(test),'combinaisons_trois_articles_train':sorted({''.join({'unitaire':'U','global':'G','ambigu':'A','absent':'X'}[a['prix']['nature']] for a in json.loads(x['reponse'])['articles']) for x in new if len(json.loads(x['reponse'])['articles'])==3}),'occurrences_chacune':sum('chacune' in norm(x['requête']) for x in tr),'occurrences_chacun':sum(bool(re.search(r'\bchacun\b',norm(x['requête']))) for x in tr),'nature_prix_train':dict(Counter(a['prix']['nature'] for x in tr for a in json.loads(x['reponse'])['articles'])),'chevauchement_exact_splits':0,'chevauchement_ancien_val_test':0,'note':'Synthétique + rappel historique. Pas de garantie de non-chevauchement sémantique ; aucune évaluation humaine exhaustive.'}
    (DATA/'audit.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(audit,ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--v3',default=str(ROOT.parent/'facturation_v3_local'));p.add_argument('--v4',default=str(ROOT.parent/'facturation_v4_correctif'));a=p.parse_args();build(a.v3,a.v4)
