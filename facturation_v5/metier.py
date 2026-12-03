"""Etat conversationnel et contrôles conservateurs. Aucun document n'est émis."""
import re, json, copy, unicodedata, math
from decimal import Decimal, InvalidOperation
from dataclasses import dataclass, field

def norm(x):
    return ''.join(c for c in unicodedata.normalize('NFKD',str(x).casefold().replace('’',"'")) if not unicodedata.combining(c)).replace('\u202f',' ').replace('\xa0',' ')

def text(x):return x.strip() if isinstance(x,str) and x.strip() else None

def identity_ok(x):
    # Only clear conversational fragments, not ordinary multi-part names.
    return bool(text(x) and len(x.strip())<=180 and re.fullmatch(r"[^\W\d_]+(?:[ '\-’][^\W\d_]+)*",x.strip(),re.UNICODE) and not re.search(r"\b(?:euh|hein|ca (?:ne )?peut pas|ca (?:n'est|est) pas|c'est pas|je ne sais pas|je sais pas|attends|non pardon|inconnu|aucun|bonjour|bonsoir|merci|il a|elle a|il va|elle va|on a|j'ai|je suis|pas venu|n'a pas|le prix|la quantite|et lui|est passe|a achete|a pris|m'a achete)\b",norm(x)) and not re.search(r'[\r\n\d]',x))

def payment_negated(x):
    return bool(re.search(r"[.!?;]\s*non\s*[.!? ]*$|\b(?:pas|non|jamais)\s+(?:encore\s+)?(?:paye|payee|regle|reglee|par|en|de paiement)|\b(?:aucun|sans)\s+(?:moyen de )?paiement\b",norm(x)))

def num(x, positive=False):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<0 or (positive and x==0):return None
    return x
NUM=r'\d+(?:[ \u00a0\u202f]\d{3})*(?:[,.]\d+)?'
CUR=r'(?:francs?\s*cfa|fr\.?\s*cfa|f\s*cfa|fcfa|cfa|xof|xaf|euros?|eur|€|dollar(?:s|d)?(?:\s*(?:us|americains?))?|usd|\$)'
# XAF is NOT treated as the same currency as XOF. The external schema has no XAF.
CURRENCY=re.compile(r'(?<![a-z])('+CUR+r')(?![a-z])',re.I)
def currency(x):
    x=norm(x).strip()
    if x=='xaf':return 'XAF'
    if x in ('€','eur','euro','euros'):return 'EUR'
    if x in ('$','usd') or x.startswith('dollar'):return 'USD'
    if x in ('xof','fcfa','cfa') or 'cfa' in x:return 'FCFA'
    return None

def currencies(s):return list(dict.fromkeys(currency(m.group()) for m in CURRENCY.finditer(norm(s))))

def value(s):
    try:
        z=norm(s).strip(); m=re.search(r'\s*(k|mil|mille|milliers?)$',z)
        factor=1000 if m else 1
        if m:z=z[:m.start()]
        d=Decimal(re.sub(r'\s','',z).replace(',','.'))*factor;return int(d) if d==d.to_integral_value() else float(d)
    except (InvalidOperation,ValueError):return None

PAYMENTS=[('Orange Money',r'orange\s*money|\bom\b'),('MTN MoMo',r'mtn\s*(?:momo|money)|\bmomo\b'),('Moov Money',r'moov\s*money|\bmoov\b'),('Wave',r'\bwav(?:e)?\b'),('Espèces',r'\bespec(?:e|es)?\b|\bliquide\b|\bcash\b'),('Virement',r'\bvirement\b'),('Carte bancaire',r'\bcarte(?: bancaire)?\b'),('Chèque',r'\bcheque\b')]
def payments(s):return [name for name,pat in PAYMENTS if re.search(pat,norm(s))]
def price_kind(s):
    s=norm(s)
    u=bool(re.search(r"\b(?:chacun[e]?|unitaire|a l'unite|l'unite|piece|par (?:article|sac|carton|bouteille|pot|paire|kg|kilo|litre|ordinateur|souris|clavier|telephone|chaise|ventilateur|imprimante|metre|heure))\b",s))
    g=bool(re.search(r'\b(?:global[e]?|total[e]?|le tout|ensemble|du lot|pour le lot)\b',s))
    if u and g:return None
    return 'unitaire' if u else 'global' if g else None

def product_pattern(p):
    words=re.findall(r"[a-z0-9]+",norm(p))
    if not words:return r'(?!)'
    # simple plural variation; no fuzzy substitutions or synonyms silently accepted
    return r'\b'+r"[\s'\-]+".join(re.escape(w.rstrip('sx') or w)+r'[sx]?' if len(w)>3 else re.escape(w) for w in words)+r'\b'

QWORDS={'un':1,'une':1,'deux':2,'trois':3,'quatre':4,'cinq':5,'six':6,'sept':7,'huit':8,'neuf':9,'dix':10,'onze':11,'douze':12,'quinze':15,'vingt':20}
UNITS={'sac':'sac','sacs':'sac','carton':'carton','cartons':'carton','bouteille':'bouteille','bouteilles':'bouteille','pot':'pot','pots':'pot','paire':'paire','paires':'paire','kg':'kg','kilo':'kg','kilos':'kg','litre':'litre','litres':'litre','piece':'pièce','pieces':'pièce','metre':'mètre','metres':'mètre','heure':'heure','heures':'heure','boite':'boîte','boites':'boîte','sachet':'sachet','sachets':'sachet'}
QTY=r'(?:'+NUM+'|'+ '|'.join(QWORDS)+r')'
QPRE=re.compile(r'(?<![\w])('+QTY+r')\s+(?:seul[e]?\s+)?(?:(?:('+ '|'.join(UNITS)+r')\s+(?:d[eu]\s+|des\s+|d\')?))?$',re.I)
# Monetary anchors are intentionally narrower than every possible free-text notation.
MONEY=NUM+r'(?:\s*(?:k|mil|mille|milliers?))?'
AMOUNT=re.compile(r'(?<![\w.,])('+MONEY+r')\s*(?:de\s+)?('+CUR+r')(?![a-z])',re.I)
BARE_AMOUNT=re.compile(r'(?<![a-z])(?:a|pour|prix(?: unitaire| global| total)?(?: de| :)?|total(?: de| :)?|montant global de|montant total de)\s+('+MONEY+r')(?:\s+francs?)?(?![\w,.])',re.I)
HEADER=re.compile(r'^\[Type=(Facture|Reçu|Recu),Vendeur:([^\]]+)\]\s*',re.I)

def product_answer(q):
    """Accept a product designation, not the whole sentence answering the question."""
    answer=q.strip(' .!?')
    answer=re.sub(r"^(?:(?:euh|eh bien|oui)[ ,]+)?(?:(?:son nom|le nom(?: de l['’]article)?|le produit|l['’]article)\s*[, :]?\s*(?:c['’]est|est|:)\s*|c['’]est\s+)", '',answer,flags=re.I).strip(' .!?')
    answer=re.sub(r'^(?:un|une|des|du|de la|le|la)\s+','',answer,flags=re.I).strip()
    if not text(answer) or len(answer)>100 or not re.fullmatch(r"[^\W_]+(?:[ '\-’][^\W_]+)*",answer,re.UNICODE):return None
    a=norm(answer)
    if a in ('oui','non','merci','ok','je ne sais pas','article','produit','inconnu') or re.search(r"\b(?:prix|montant|quantite|devise|facture|recu|paye|vendeur|prenom|aucun|inconnu|son nom|je|tu|il a|elle a|on a|c'est|bonjour|ca peut pas)\b",a) or payments(a) or currencies(a) or price_kind(a):return None
    return answer[0].upper()+answer[1:]


def quantity_answer(q,product):
    """Short, contextual quantity answer: decimal commas are not repetition separators."""
    s=norm(q).strip(' .!?')
    s=re.sub(r'^(?:(?:euh|eh bien|oui)[ ,]+)+','',s)
    # 2, 2 is a repeated dictation; 2,2 is a decimal. Distinct repeated values are refused.
    m=re.fullmatch(r'('+QTY+r')(?:\s*,\s+\1)+',s)
    if m:s=m[1]
    elif re.fullmatch(r'('+QTY+r')(?:\s*,\s+'+QTY+r')+',s):return None
    s=re.sub(r"^(?:c'est\s+|il y en a\s+|on (?:en )?a\s+|j'en ai\s+|finalement\s+|(?:la )?quantite\s*(?:(?:est|c'est)\s*)?(?:de\s+|[:=]\s*)?)",'',s)
    m=re.fullmatch(r'('+QTY+r')(?:\s+seul[e]?)?(?:\s*(?P<unit>'+'|'.join(sorted(UNITS,key=len,reverse=True))+r')(?:\s+(?:de|du|des))?)?(?:\s+'+product_pattern(product)+r')?',s)
    if not m:return None
    v=QWORDS[m[1]] if m[1] in QWORDS else value(m[1]);return (v,UNITS.get(m['unit'])) if num(v,True) is not None else None


def empty():return {'type_document':None,'nom_vendeur':None,'client':{'nom':None,'prenom':None},'devise':None,'moyen_paiement':None,'remise_pourcent':0,'tva_pourcent':0,'conditions_paiement':None,'articles':[]}

def extract_payload(raw):
    """Map V3/V4 or V5 candidate into one internal representation. Ignore its decisions."""
    if not isinstance(raw,dict):return empty()
    r=raw.get('donnees_partielles',raw)
    if not isinstance(r,dict):return empty()
    d=empty(); d['client'].update({k:text((r.get('client') or {}).get(k)) for k in ('nom','prenom')} if isinstance(r.get('client'),dict) else {})
    for k in ['type_document','nom_vendeur','devise','moyen_paiement','conditions_paiement']:d[k]=text(r.get(k))
    for k in ['remise_pourcent','tva_pourcent']:d[k]=num(r.get(k)) if num(r.get(k)) is not None and r[k]<=100 else 0
    for a in r.get('articles',[]) if isinstance(r.get('articles'),list) else []:
        if not isinstance(a,dict) or not text(a.get('produit')):continue
        p=a.get('prix');p=p if isinstance(p,dict) else {}
        if p:
            m=num(p.get('montant'));k=p.get('nature');c=text(p.get('devise'))
        else:
            vals=[(k,num(a.get(n))) for k,n in [('unitaire','prix_unitaire'),('global','prix_total_ligne'),('ambigu','prix_mentionne')] if num(a.get(n)) is not None]
            k,m=vals[0] if len(vals)==1 else ('absent',None);c=None
        if k not in ('unitaire','global','ambigu','absent') or m is None:k='absent';m=None
        elif k=='absent':m=None
        d['articles'].append({'produit':text(a['produit']),'quantite':num(a.get('quantite'),True),'unite':text(a.get('unite')),'prix':{'montant':m,'nature':k,'devise':c}})
    return d

@dataclass
class Session:
    d:dict=field(default_factory=empty)
    source:str=''
    conflict:list=field(default_factory=list)
    review:list=field(default_factory=list)
    price_verified:set=field(default_factory=set)
    product_verified:set=field(default_factory=set)
    qty_verified:set=field(default_factory=set)
    pending:tuple|None=None
    active:bool=False
    notes:list=field(default_factory=list)
    require_payment:bool=False
    # Evidence checks may intentionally defer unusual formulations rather than guess.
    def start(self,q,raw):
        self.d=extract_payload(raw);self.source=q;self.conflict=[];self.review=[];self.price_verified=set();self.product_verified=set();self.qty_verified=set();self.pending=None;self.active=True;self.notes=[]
        d=self.d; m=HEADER.match(q);body=q[m.end():] if m else q; s=norm(body)
        if self.require_payment:s=re.sub(r'(?<=\d)\s+francais\s+cfa\b',' francs cfa',s)
        s=re.sub(r'(?<=\d)(?=[a-z]{2,}\b)(?!mil\b|mille\b|milliers?\b|fcfa\b|cfa\b|eur\b|usd\b|xof\b|xaf\b|euros?\b|dollars?\b|dollard\b)', ' ', s)
        if m:d['type_document']='Facture' if norm(m[1])=='facture' else 'Reçu';d['nom_vendeur']=m[2].strip()
        else:
            # Bare transaction has no trusted header. Explicit type/vendor may be recovered conservatively.
            types=[t for t,p in [('Facture',r'\bfacture\b'),('Reçu',r'\brecu\b')] if re.search(p,s)]
            d['type_document']=types[0] if len(types)==1 else None
            v=re.search(r'\bvendeur\s*[:=]\s*([^;\n]+)',body,re.I)
            proposal=d['nom_vendeur']; explicit=proposal and re.search(r'\b(?:je suis le vendeur|vendeur(?: est)?|vendu par)\s*[:=]?\s+'+re.escape(norm(proposal))+r'(?!\w)',s)
            d['nom_vendeur']=v[1].strip() if v else proposal if explicit else None
        for k,v in d['client'].items():
            if v and re.search(r'\s+(?:viens|vient|viennent)$',norm(v)) and re.search(re.escape(norm(v))+r'\s+de\b',s):
                v=v.rsplit(None,1)[0];d['client'][k]=v
            if not v or norm(v) in ('euh','hein','monsieur','madame','tu','client','inconnu','je ne sais pas') or not re.search(r'(?<!\w)'+re.escape(norm(v))+r'(?!\w)',s):d['client'][k]=None
        if self.require_payment:
            for k,v in d['client'].items():
                if not identity_ok(v):d['client'][k]=None
        cs=currencies(s);self.conflict=cs if len(cs)>1 else []
        d['devise']=cs[0] if len(cs)==1 and cs[0] in ('FCFA','EUR','USD') else None
        if cs==['XAF']:self.conflict=['XAF (non prise en charge)'];self.notes.append('XAF non pris en charge par le schéma historique : reformuler dans une devise supportée ou annuler.')
        ps=payments(body);d['moyen_paiement']=ps[0] if len(ps)==1 else None
        if len(ps)>1 or (self.require_payment and payment_negated(body)) or (ps and re.search(r'\b(?:pas|non)\s+(?:encore\s+)?(?:paye|regle)|\b(?:pas|non)\s+(?:par|en)\b',s)):
            self.review.append('paiement_multiple');d['moyen_paiement']=None
        for k,word in [('remise_pourcent','remise'),('tva_pourcent','tva')]:
            hits=re.findall(r'\b'+word+r'\s*(?:de|a|:|=)?\s*('+NUM+r')\s*%',s)
            vals=[value(x) for x in hits];vals=[v for v in vals if v is not None and 0<=v<=100]
            if len(set(vals))==1:d[k]=vals[0]
            elif len(vals)>1 and re.search(r'\b(?:pardon|finalement|rectifie|corrige)\b',s):d[k]=vals[-1]
            elif len(vals)>1:self.review.append(k)
            elif re.search(r'\b'+word+r'\b',s):self.review.append(k)
            else:d[k]=0
        days=re.findall(r'\b(?:a|sous|dans)\s+(\d+)\s+jours?\b',s)
        if len(set(days))==1:d['conditions_paiement']=f'Paiement à {days[0]} jours'
        elif len(days)>1:self.review.append('conditions_paiement')
        elif re.search(r'\bcomptant\b',s):d['conditions_paiement']='Paiement comptant'
        elif d['conditions_paiement'] and re.search(r'\b(?:echeance|acompte|credit|differe|tranches?|conditions?)\b',s):self.review.append('conditions_paiement')
        else:d['conditions_paiement']=None
        # A grounded product name and an unambiguous monetary alignment are different facts.
        # Repeating a noun ("4000 FCFA pour les tomates") does not make its name unknown.
        mentions=[];matches=[];alignment_uncertain=False
        for i,a in enumerate(d['articles']):
            if self.require_payment:
                mdet=re.match(r'^(?:un|une)\s+(.+)$',a['produit'],re.I)
                if mdet and re.search(r'\b(?:un|une)\s+'+product_pattern(mdet[1]),s):a['produit']=mdet[1].capitalize()
            hits=list(re.finditer(product_pattern(a['produit']),s))
            # A broad LLM label may be made more specific using the actual wording.
            # Only a bounded, unambiguous alias; never turn a generic vehicle into a car.
            if self.require_payment and not hits and norm(a['produit']) in ('vehicule','vehicules'):
                car=list(re.finditer(r'\bvoitures?\b',s))
                other_vehicle=re.search(r'\b(?:motos?|camions?|bus|autocars?|camionnettes?|tracteurs?|scooters?|velos?|vehicules?)\b',s)
                other_line=any(j!=i and re.search(product_pattern(b['produit']), 'voiture') for j,b in enumerate(d['articles']))
                if len(car)==1 and not other_vehicle and not other_line:
                    a['produit']='Voiture';hits=car
            mentions.append(hits)
            if hits:self.product_verified.add(i)
        for i,hits in enumerate(mentions):
            if not hits:continue
            hit=hits[0]
            if len(hits)>1:
                # The same word on two proposed lines cannot be resolved by selecting an arbitrary occurrence.
                other=[h for j,hs in enumerate(mentions) if j!=i for h in hs]
                if any(h.start()<hits[-1].end() and h.end()>hits[0].start() for h in other):
                    alignment_uncertain=True;continue
                # A repeated mention after a correction may introduce a new quantity.
                between=s[hits[0].end():hits[-1].start()]
                if re.search(r'\b(?:pardon|finalement|rectifie|corrige|non)\b',between) and QPRE.search(between):hit=hits[-1]
                elif any(QPRE.search(s[x.end():y.start()]) or (self.require_payment and re.search(r'\b(?:encore|autre[s]?|supplementaire[s]?|en plus|de plus)\b',s[x.end():y.start()])) for x,y in zip(hits,hits[1:])):
                    alignment_uncertain=True;continue
                # Otherwise use the first mention, and the whole span to the next distinct product.
            matches.append((hit.start(),hit.end(),i))
        matches.sort()
        if alignment_uncertain or len({(x[0],x[1]) for x in matches})!=len(matches):
            if self.require_payment:
                self.repeated_evidence(s,mentions)
                return self.result()
            self.review.append('montants_non_associes');matches=[]
        assigned=set(); allamount=list(AMOUNT.finditer(s))
        for j,(lo,hi,i) in enumerate(matches):
            a=d['articles'][i]; prev=matches[j-1][1] if j else 0; nextlo=matches[j+1][0] if j+1<len(matches) else len(s)
            qm=QPRE.search(s[prev:lo]);start_next=nextlo
            if j+1<len(matches):
                nxt=QPRE.search(s[hi:nextlo]);start_next=hi+nxt.start() if nxt else nextlo
            if qm:
                qstr=qm[1];qty=QWORDS[qstr] if qstr in QWORDS else value(qstr)
                if num(qty,True) is not None:a['quantite']=qty;a['unite']=UNITS.get(qm[2],'pièce');self.qty_verified.add(i)
            span=s[hi:start_next]
            if i not in self.qty_verified:
                post=re.match(r'^\s*('+NUM+r')\s*(kg|kilos?|litres?|metres?|heures?|pieces?|sacs?|cartons?|bouteilles?|pots?|paires?|boites?)(?![a-z])',span)
                if post and num(value(post[1]),True) is not None:
                    a['quantite']=value(post[1]);a['unite']=UNITS[post[2]];self.qty_verified.add(i)
            hits=list(AMOUNT.finditer(span))
            if re.search(r'(?<!\w)-\s*\d',span):
                a['prix']={'montant':None,'nature':'absent','devise':None};continue
            # Ignore repeated/corrected old prices only when a correction marker separates them.
            h=hits[0] if len(hits)==1 else hits[-1] if hits and re.search(r'\b(?:pardon|finalement|rectifie|corrige|non)\b',span[hits[0].end():]) else None
            if h:
                for hh in hits:assigned.add(hi+hh.start())
                v=value(h[1]); c=currency(h[2]); local=span[(hits[-2].end() if len(hits)>1 else 0):]
                # Stop at payment/tax clauses; never borrow a marker from another line.
                local=re.split(r'\b(?:paiement|paye|reglement|remise|tva)\b',local,maxsplit=1)[0]
                k=price_kind(local)
                if not k and a['quantite']==1 and i in self.qty_verified and not (re.search(r'\b(?:global|total|unitaire|chacun)\b',local)):k='unitaire'
                a['prix']={'montant':v,'nature':k or 'ambigu','devise':c};self.price_verified.add(i)
            elif not hits:
                pre=[h for h in allamount if h.end()<=lo and re.fullmatch(r'\s+(?:de|du|des)\s*',s[h.end():lo])] if len(d['articles'])==1 else []
                if len(pre)==1:
                    h=pre[0];assigned.add(h.start());a['prix']={'montant':value(h[1]),'nature':'global','devise':currency(h[2])};self.price_verified.add(i);continue
                bare_span=re.split(r'\b(?:paiement|paye|reglement|remise|tva)\b',span,maxsplit=1)[0]
                bare=[b for b in BARE_AMOUNT.finditer(bare_span) if not re.match(r'\s*(?:jours?|%|mois|ans?)\b',bare_span[b.end():])]; h=bare[0] if len(bare)==1 else None
                if h:
                    k=price_kind(re.split(r'\b(?:paiement|paye|reglement|remise|tva)\b',span,maxsplit=1)[0]) or ('unitaire' if a['quantite']==1 and i in self.qty_verified else 'ambigu')
                    a['prix']={'montant':value(h[1]),'nature':k,'devise':None};self.price_verified.add(i)
                else:a['prix']['devise']=None
            else:
                # Existing model price is a proposal, not proof. Do not upgrade an unverified amount.
                a['prix']['devise']=None
        if len(matches)!=len(d['articles']):self.notes.append('Un ou plusieurs produits proposés ne sont pas alignés de façon certaine avec le texte. Les propositions restent en mémoire mais ne sont pas validées.')
        if any(h.start() not in assigned for h in allamount):self.review.append('montants_non_associes')
        # Conflicting repeated currencies are not resolved by guessing. Restatement is required.
        return self.result()

    def repeated_evidence(self,s,mentions):
        """Resolve repeated mentions independently; never erase unrelated verified lines."""
        occurrences=sorted((h.start(),h.end(),i) for i,hs in enumerate(mentions) for h in hs)
        allamount=list(AMOUNT.finditer(s)); assigned=set(); quantities={}; prices={}; blocked=set()
        for j,(lo,hi,i) in enumerate(occurrences):
            prev=occurrences[j-1][1] if j else 0
            end=occurrences[j+1][0] if j+1<len(occurrences) else len(s)
            if lo<prev or (j+1<len(occurrences) and end<hi):
                blocked.add(i)
                if j:blocked.add(occurrences[j-1][2])
                if j+1<len(occurrences):blocked.add(occurrences[j+1][2])
                continue
            prefix=s[prev:lo]; qm=QPRE.search(prefix)
            if qm and i in quantities and re.search(r'\b(?:puis|ensuite|de nouveau)\b[^.!?;]{0,70}\b(?:achet\w*|pris|command\w*)\b',prefix):blocked.add(i)
            if qm:
                qty=QWORDS[qm[1]] if qm[1] in QWORDS else value(qm[1])
                if num(qty,True) is not None:quantities.setdefault(i,[]).append((qty,UNITS.get(qm[2],'pièce')))
            if re.search(r"\b(?:encore|autre[s]?|supplementaire[s]?|en plus|de plus)\s+(?:(?:un|une|des|deux|trois|\d+)\s+)?(?:seul[e]?\s+)?$",prefix) or re.search(r"\b(?:un|une|deux|trois|\d+)\s+autres?\s+$",prefix):blocked.add(i)
            span=s[hi:end]
            # A monetary anchor belongs to the closest preceding product unless it explicitly names the next one.
            for h in AMOUNT.finditer(span):
                if re.search(r'-\s*$',span[:h.start()]):continue
                target=i; referential=bool(re.match(r'^\s*(?:qui est|est)\s*$',span[:h.start()]))
                if j+1<len(occurrences) and re.fullmatch(r"\s+pour\s+(?:les|le|la|des|un|une)\s*",span[h.end():]):
                    target=occurrences[j+1][2];referential=True
                # A bare amount after an unrelated clause is not attached by proximity alone.
                before=span[:h.start()]
                if target==i and not re.fullmatch(r"\s*(?:(?:a|pour|de|est|qui est|c'est|au prix de|prix de|prix unitaire de|prix total de|pour un montant global de)\s*)?",before):continue
                local=re.split(r"[.!?;]|\b(?:et il|et elle|ensuite|paiement|paye|reglement|remise|tva)\b",span[h.end():],maxsplit=1)[0]
                k=price_kind(before+' '+local)
                prices.setdefault(target,[]).append((value(h[1]),currency(h[2]),k,hi+h.start(),referential))
        for i,a in enumerate(self.d['articles']):
            qs=quantities.get(i,[]); ps=prices.get(i,[])
            # A repeated independent purchase is not automatically merged, even at the same price.
            if i in blocked or sum(not x[4] for x in ps)>1:continue
            if qs and len({x[0] for x in qs})==1 and len({x[1] for x in qs})==1:
                a['quantite'],a['unite']=qs[0];self.qty_verified.add(i)
                if norm(a['produit'])=='eau' and a['unite']=='sachet' and not any(j!=i and 'sachet' in norm(b['produit']) for j,b in enumerate(self.d['articles'])):a['produit']='Sachet d’eau'
            if ps and len({(x[0],x[1]) for x in ps})==1 and len({x[2] for x in ps if x[2]})<=1:
                v,c=ps[0][:2];k=next((x[2] for x in ps if x[2]),None)
                if num(v) is not None:
                    a['prix']={'montant':v,'nature':k or ('unitaire' if i in self.qty_verified and a['quantite']==1 else 'ambigu'),'devise':c};self.price_verified.add(i)
                    assigned.update(x[3] for x in ps)
        if any(h.start() not in assigned for h in allamount):self.review.append('montants_non_associes')
        if blocked:self.notes.append('Mentions répétées ambiguës : précisez les lignes concernées sans cumuler automatiquement.')

    def tasks(self):
        d=self.d; t=[]
        for i,a in enumerate(d['articles']):
            if i in self.qty_verified and i in self.price_verified and a['quantite']==1 and a['prix']['nature']=='ambigu':a['prix']['nature']='unitaire'
        if self.conflict:return [('conflit',None)]
        for k in ('type_document','nom_vendeur'):
            if not d[k]:t.append((k,None))
        for k in ('nom','prenom'):
            if not d['client'][k] or (self.require_payment and not identity_ok(d['client'][k])):t.append((k+'_client',None))
        if not d['devise']:t.append(('devise',None))
        if ((self.require_payment or d['type_document']=='Reçu') and not d['moyen_paiement']) or 'paiement_multiple' in self.review:t.append(('moyen_paiement',None))
        if not d['articles']:t.append(('articles',None))
        for i,a in enumerate(d['articles']):
            if i not in self.product_verified:t.append(('produit_article',i))
            if not a['quantite'] or i not in self.qty_verified:t.append(('quantite_article',i))
            if not a['unite']:t.append(('unite_article',i))
            p=a['prix']
            if p['montant'] is None or i not in self.price_verified:t.append(('prix_article',i))
            elif p['nature']=='ambigu':t.append(('clarification_prix_unitaire_ou_total',i))
            if p['devise'] and d['devise'] and p['devise']!=d['devise']:t.append(('devise_article',i))
        for k in dict.fromkeys(self.review):
            if k!='paiement_multiple':t.append((k,None))
        return t

    def question(self,task):
        k,i=task; a=self.d['articles'][i] if i is not None else None
        label=f"l’article {i+1} ({a['produit']})" if a else ''
        if k=='conflit' and len(self.conflict)==1:return 'Devise non prise en charge par le schéma : '+self.conflict[0]+'. Reformulez la transaction complète ou annulez.'
        if k=='conflit':return 'Plusieurs devises apparaissent ('+' et '.join(self.conflict)+'). Corrigez explicitement le montant et la devise de chaque article concerné, ou reformulez avec /nouveau ; aucune conversion automatique.'
        if k=='clarification_prix_unitaire_ou_total':return f"Pour {label}, les {a['prix']['montant']} {self.d['devise'] or ''} correspondent-ils au prix unitaire ou au montant global ?"
        if k=='produit_article':return f'Quel est le nom exact de {label} ?'
        if k=='nom_client' and self.require_payment and not self.d['client']['prenom']:
            return 'Quel est le nom du client ? Vous pouvez donner son nom puis son prénom, par exemple « Le client s’appelle Koné Ibrahim ». Pour un nom composé, précisez les deux champs.'
        if k=='prenom_client' and len((self.d['client']['nom'] or '').split())>1:
            return 'Précisez séparément le nom et le prénom du client (ex. « nom du client : Dupont ; prénom : Alain »).'
        if k=='prix_article':return f"Quel est le prix de {label} ? Indiquez le montant et précisez unitaire ou global."
        if k=='quantite_article':return f"Quelle est la quantité exacte de {label} ?"
        if k=='unite_article':return f"Quelle est l’unité de {label} (pièce, sac, kg…) ?"
        if k=='devise_article':return f"Quelle est la devise et le montant exact de {label} ?"
        return {'type_document':'Voulez-vous une facture ou un reçu ?', 'nom_vendeur':'Quel est le nom du vendeur ?', 'nom_client':'Quel est le nom du client ?', 'prenom_client':'Quel est le prénom du client ?', 'devise':'Dans quelle devise les montants sont-ils exprimés (FCFA, EUR, USD) ?', 'moyen_paiement':('Quel moyen de paiement est prévu pour cette facture (Wave, espèces, carte, virement...) ?' if self.require_payment and self.d['type_document']=='Facture' else 'Quel moyen de paiement a été utilisé ?'), 'articles':'Indiquez la transaction complète avec les articles, quantités et prix (commande /nouveau).', 'montants_non_associes':'Certains montants ne sont pas associés de façon certaine à un article. Reformulez la transaction complète avec /nouveau.', 'remise_pourcent':'Quel est le taux exact de remise en pourcentage ?', 'tva_pourcent':'Quel est le taux exact de TVA en pourcentage ?', 'conditions_paiement':'Quelles sont les conditions de paiement exactes ?'}[k]

    def result(self):
        t=self.tasks();self.pending=t[0] if t else None
        if self.conflict:return {'statut':'erreur_devise','message':self.question(t[0])}
        d=copy.deepcopy(self.d); arts=[]
        for i,a in enumerate(d['articles']):
            p=a.pop('prix');verified=i in self.price_verified;k=p['nature'] if verified else 'absent'
            a.update(prix_unitaire=p['montant'] if k=='unitaire' else None,prix_total_ligne=p['montant'] if k=='global' else None)
            if k=='ambigu':a['prix_mentionne']=p['montant']
            if i not in self.qty_verified:a['quantite']=None
            arts.append(a)
        d['articles']=arts
        if t:return {'statut':'incomplet','donnees_partielles':d,'infos_manquantes':list(dict.fromkeys(k for k,i in t)),'question_utilisateur':self.question(t[0])}
        return {'statut':'complet',**d}

    def reply(self,q):
        """Return (result, accepted). No model call for routine clarifications."""
        s=norm(q).strip(' .!?');t=self.pending;d=self.d
        if not self.active:return self.result(),False
        if ';' in q and not self.conflict:
            saved=copy.deepcopy(self.__dict__)
            for part in q.split(';'):
                if not part.strip():continue
                _,ok=self.reply(part.strip())
                if not ok:self.__dict__.update(saved);return self.result(),False
            return self.result(),True
        if re.search(r'(?<!\w)-\s*\d',s):return self.result(),False
        # Targeted correction is accepted only for a uniquely named article (or single article).
        targets=[i for i,a in enumerate(d['articles']) if re.search(product_pattern(a['produit']),s)]
        ix=re.search(r'\b(?:article|ligne)\s+(\d+|'+ '|'.join(QWORDS)+r')\b',s)
        if ix:
            i=(QWORDS[ix[1]] if ix[1] in QWORDS else int(ix[1]))-1
            if i<0 or i>=len(d['articles']) or (targets and i not in targets):return self.result(),False
            targets=[i]
        if self.conflict:
            # Can resolve a conflict only if all original prices are available and individually verified.
            if not d['articles'] or len(targets)!=1 or 'montants_non_associes' in self.review or len(self.price_verified)!=len(d['articles']):return self.result(),False
            i=targets[0];a=d['articles'][i];pm=list(AMOUNT.finditer(s));k=price_kind(s) or ('unitaire' if a['quantite']==1 else None)
            if len(pm)!=1 or not k:return self.result(),False
            c=currency(pm[0][2]);v=value(pm[0][1])
            if c not in ('FCFA','EUR','USD') or num(v) is None:return self.result(),False
            a['prix']={'montant':v,'nature':k,'devise':c};self.price_verified.add(i)
            cs=list(dict.fromkeys(x['prix']['devise'] for x in d['articles']))
            if len(cs)==1 and cs[0] in ('FCFA','EUR','USD'):d['devise']=cs[0];self.conflict=[]
            else:self.conflict=[x or 'devise non vérifiée' for x in cs]
            return self.result(),True
        # Explicit corrections of scalar fields, accepted even after the document is complete.
        if re.match(r'^(?:finalement |non[ ,]+|correction[ :]+)?(?:paiement|reglement|moyen de paiement)\b',s):
            ps=payments(s)
            if len(ps)==1 and not re.search(r'\b(?:pas|aucun)\b',s):
                d['moyen_paiement']=ps[0];self.review=[x for x in self.review if x!='paiement_multiple'];return self.result(),True
        mm=re.fullmatch(r'(?:finalement |correction[ :]+)?(remise|tva)\s*(?:de|a|:|=)?\s*('+NUM+r')\s*%',s)
        if mm and num(value(mm[2])) is not None and value(mm[2])<=100:
            key='remise_pourcent' if mm[1]=='remise' else 'tva_pourcent';d[key]=value(mm[2]);self.review=[x for x in self.review if x!=key];return self.result(),True
        # Explicit identity changes use original spelling, not casefolded text.
        nm=re.fullmatch(r"(?:finalement\s+|correction[ :]+|non[ ,]+)?(?:le\s+)?(pr[ée]nom|nom du client|nom du vendeur|vendeur)\s*(?:c['’]est|est|:|=)\s*(.+)",q.strip(),re.I)
        if nm:
            val=nm[2].strip(' .!?');label=norm(nm[1]);
            if (not self.require_payment or identity_ok(val)) and re.fullmatch(r"[^\W\d_]+(?:[ '\-’][^\W\d_]+){0,7}",val,re.UNICODE) and not re.search(r'\b(?:oui|non|inconnu|pas|merci|euh)\b',norm(val)) and not payments(val) and not currencies(val):
                if label in ('vendeur','nom du vendeur'):d['nom_vendeur']=val
                else:d['client']['prenom' if label=='prenom' else 'nom']=val
                return self.result(),True
        days=re.fullmatch(r'(?:finalement )?(?:paiement|echeance|conditions de paiement)\s*(?:a|sous|dans|:)\s*(\d+)\s+jours?',s)
        if days:
            d['conditions_paiement']=f'Paiement à {days[1]} jours';self.review=[x for x in self.review if x!='conditions_paiement'];return self.result(),True
        # An unambiguous explicit change to the nature of an already verified amount.
        if len(targets)==1 and price_kind(s) and not list(AMOUNT.finditer(s)) and not re.search(r'\d',s) and re.search(r'\b(?:prix|montant|finalement)\b',s) and targets[0] in self.price_verified and (not t or t[1]==targets[0]):
            d['articles'][targets[0]]['prix']['nature']=price_kind(s);return self.result(),True
        explicit=bool(re.search(r'\b(?:finalement|corrige|pardon|rectifie|pour|prix|quantite)\b',s))
        if explicit and (len(targets)==1 or not targets and len(d['articles'])==1) and not (t and t[0]=='quantite_article' and (not targets or targets==[t[1]]) and re.search(r'\bquantite\b',s)):
            i=targets[0] if targets else 0;a=d['articles'][i]
            qm=re.search(r'\b(?:quantite\s*(?:(?:est|c\'est)\s*)?(?:de|:|=)?|finalement)\s*('+QTY+r')\s*(?:$|(?:(?:'+ '|'.join(UNITS)+r')\s+(?:d[eu]\s+|des\s+|d\')?)?'+product_pattern(a['produit'])+r')',s)
            if qm:
                v=QWORDS.get(qm[1],None) if qm[1] in QWORDS else value(qm[1]);
                if num(v,True) is not None:
                    if a['quantite']!=v and a['prix']['nature']=='global':self.price_verified.discard(i)
                    a['quantite']=v;self.qty_verified.add(i);return self.result(),True
            pm=list(AMOUNT.finditer(s));k=price_kind(s)
            bare=re.search(r"(?:c'est|prix|a|de)\s+("+NUM+r")\s+(?:prix\s+)?(?:unitaire|global|total|chacun[e]?|l'unite)\b",s) if not pm else None
            if (len(pm)==1 or bare) and k:
                c=currency(pm[0][2]) if pm else d['devise'];v=value(pm[0][1] if pm else bare[1]);
                if c!=d['devise'] and d['devise'] is not None:return self.result(),False
                a['prix']={'montant':v,'nature':k,'devise':c};self.price_verified.add(i);return self.result(),True
        if not t:
            ps=payments(s)
            if len(ps)==1 and re.fullmatch(r'(?:en |par |avec )?(?:'+ '|'.join(p for _,p in PAYMENTS)+r')',s):
                d['moyen_paiement']=ps[0];return self.result(),True
            return self.result(),False
        k,i=t;a=d['articles'][i] if i is not None else None;ok=False
        if k=='clarification_prix_unitaire_ou_total':
            kind=price_kind(s)
            # A reply mentioning another article cannot silently resolve the current one.
            if kind and (not targets or targets==[i]) and not re.search(r'\d',s):a['prix']['nature']=kind;ok=True
        elif k in ('prix_article','devise_article'):
            # Accept one price with explicit kind, or quantity 1 where no distinction is needed.
            pm=list(AMOUNT.finditer(s)); bare=re.fullmatch(r"(?:c'est\s+|le prix est\s+)?("+NUM+r")\s*(?:(?:prix\s+)?(?:unitaire|global|total|chacun[e]?|l'unite))?",s)
            if (len(pm)==1 or bare) and (not targets or targets==[i]):
                v=value(pm[0][1] if pm else bare[1]); c=currency(pm[0][2]) if pm else d['devise'];kind=price_kind(s) or ('unitaire' if a['quantite']==1 else 'ambigu')
                if c in (None,d['devise']) or d['devise'] is None:
                    a['prix']={'montant':v,'nature':kind,'devise':c};self.price_verified.add(i);ok=True
        elif k=='produit_article':
            answer=product_answer(q)
            if answer:
                a['produit']=answer;self.product_verified.add(i);ok=True
                # Re-anchor the corrected name against original text, not the clarification.
                temp=Session(require_payment=self.require_payment);temp.start(self.source,copy.deepcopy(d))
                if i in temp.product_verified:
                    for key in ('quantite','unite'):
                        if i in temp.qty_verified and i not in self.qty_verified:a[key]=temp.d['articles'][i][key]
                    if i in temp.qty_verified:self.qty_verified.add(i)
                    if i in temp.price_verified and i not in self.price_verified:a['prix']=copy.deepcopy(temp.d['articles'][i]['prix']);self.price_verified.add(i)
                    if 'montants_non_associes' not in temp.review:self.review=[x for x in self.review if x!='montants_non_associes']
        elif k=='quantite_article':
            parsed=quantity_answer(q,a['produit']) if not targets or targets==[i] else None
            if parsed:
                v,unit=parsed
                if a['quantite'] is not None and a['quantite']!=v and a['prix']['nature']=='global' and i in self.qty_verified:self.price_verified.discard(i)
                a['quantite']=v;self.qty_verified.add(i);ok=True
                if unit:a['unite']=unit
        elif k=='unite_article':
            if s in UNITS:a['unite']=UNITS[s];ok=True
        elif k=='devise':
            cs=currencies(s)
            if len(cs)==1 and cs[0] in ('FCFA','EUR','USD') and not any(a['prix']['devise'] not in (None,cs[0]) for a in d['articles']):d['devise']=cs[0];ok=True
        elif k=='moyen_paiement':
            ps=payments(s)
            if len(ps)==1 and not re.search(r'\b(?:pas|aucun|non)\b',s):d['moyen_paiement']=ps[0];self.review=[x for x in self.review if x!='paiement_multiple'];ok=True
        elif k=='type_document':
            if s in ('facture','une facture','recu','un recu'):d[k]='Facture' if 'facture' in s else 'Reçu';ok=True
        elif k in ('nom_client','prenom_client','nom_vendeur'):
            answer=re.sub(r"^(?:euh\s+|c'est\s+|il s'appelle\s+|le (?:nom|prenom|vendeur) (?:est|c'est)\s+)+",'',q.strip(),flags=re.I).strip(' .!?')
            if (not self.require_payment or identity_ok(answer)) and re.fullmatch(r"[^\W\d_]+(?:[ '\-’][^\W\d_]+){0,5}",answer,re.UNICODE) and norm(answer) not in ('oui','non','merci','euh','ok','je ne sais pas','inconnu') and not re.search(r'\b(?:je ne sais|pas encore|pas de|aucun|inconnu|impossible|ignore|peut etre)\b',norm(answer)) and not payments(answer) and not currencies(answer) and not price_kind(answer) and not re.search(r'\b(?:prix|montant|quantite|devise|facture|recu)\b',norm(answer)):
                if k=='nom_vendeur':d[k]=answer
                else:
                    other=d['client']['nom' if k=='prenom_client' else 'prenom']
                    if other and re.search(r'(?<!\w)'+re.escape(norm(answer))+r'(?!\w)',norm(other)):
                        return self.result(),False
                    d['client'][k.split('_')[0]]=answer
                ok=True
        elif k in ('remise_pourcent','tva_pourcent'):
            m=re.fullmatch(r'('+NUM+r')\s*%?',s)
            if m and num(value(m[1])) is not None and value(m[1])<=100:d[k]=value(m[1]);self.review.remove(k);ok=True
        elif k=='conditions_paiement':
            m=re.fullmatch(r'(?:paiement\s*)?(?:a|sous|dans)?\s*(\d+)\s+jours?',s)
            if m:d[k]=f'Paiement à {m[1]} jours';self.review.remove(k);ok=True
            elif s in ('aucune','aucune condition','comptant'):d[k]=None if s!='comptant' else 'Paiement comptant';self.review.remove(k);ok=True
        
        return self.result(),ok

    def totals(self):
        if self.tasks():return None
        d=self.d;sub=sum(Decimal(str(a['prix']['montant']))*(Decimal(str(a['quantite'])) if a['prix']['nature']=='unitaire' else 1) for a in d['articles']);discount=sub*Decimal(str(d['remise_pourcent']))/100;tax=(sub-discount)*Decimal(str(d['tva_pourcent']))/100
        return {'sous_total':str(sub),'remise':str(discount),'tva':str(tax),'total':str(sub-discount+tax),'devise':d['devise']}
