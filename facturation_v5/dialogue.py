"""Conservative multi-field continuation; only evidence-backed proposals are merged."""
import copy,re,json
from metier import HEADER, AMOUNT, BARE_AMOUNT, Session, norm, payments, currencies, payment_negated, product_pattern, identity_ok


def body(q):
    m=HEADER.match(q)
    return q[m.end():] if m else q


def greeting(q):
    s=norm(body(q)).strip(' .!?,;:')
    return bool(re.fullmatch(r'(?:euh[ ,]+)?(?:bonjour|bonsoir|salut|allo|hello|coucou)(?:[ ,]+(?:bonjour|bonsoir|salut|ca va|monsieur|madame))?',s))


def rich_turn(q):
    s=norm(q)
    return bool(re.search(r"\b(?:achet\w*|vend\w*|factur\w*|a pris|a prend|a prendre|a preleve|client\s+(?:est|c'est|s'appelle)|ajout\w*|a commande|a choisi|a paye)\b",s) or (re.search(r'\d',s) and re.search(r'\bet\b|;|\baussi\b',s)))


def simple_field(s,q):
    """Unambiguous standalone replies may arrive before the expected question."""
    a=norm(q).strip(' .!?');d=s.d
    if s.conflict:return False
    ps=payments(a)
    # Accept bounded spoken payment answers, including repeated words and an affirmative tail.
    payment_form=re.sub(r'[.!?,;]+',' ',a).strip()
    payment_form=re.sub(r'\s+',' ',payment_form)
    payment_form=re.sub(r"^(?:(?:euh|eh bien|oui|finalement) )+",'',payment_form)
    payment_form=re.sub(r"^(?:ce sera|ca sera|c'est|il a paye|elle a paye|le client a paye|paiement(?: prevu)?(?: est)?|reglement(?: est)?|moyen de paiement(?: est)?) ",'',payment_form)
    payment_form=re.sub(r"^(?:un |une )?(?:en |par |avec |via )?",'',payment_form)
    payment_form=re.sub(r"(?: oui)+$",'',payment_form)
    pay_pattern=r"wav(?:e)?|orange money|om|mtn momo|mtn money|momo|moov money|moov|espec(?:e|es)?|liquide|cash|virement(?: bancaire)?|carte(?: bancaire)?|cheque"
    direct=bool(re.fullmatch(r"(?P<method>"+pay_pattern+r")(?: (?P=method))*",payment_form))
    if len(ps)==1 and not payment_negated(a) and direct:
        if d['moyen_paiement'] not in (None,ps[0]) and not re.search(r'\b(?:finalement|correction|non)\b',a):return False
        d['moyen_paiement']=ps[0];s.review=[x for x in s.review if x!='paiement_multiple'];s.result();return True
    cs=currencies(a)
    if len(cs)==1 and cs[0] in ('FCFA','EUR','USD') and re.fullmatch(r"(?:(?:euh|oui)[ ,]+)?(?:en |c'est |devise\s*[:=]?\s*)?(?:fcfa|cfa|francs? cfa|f cfa|xof|eur|euros?|usd|dollars?d?)",a):
        if d['devise'] not in (None,cs[0]) or any(x['prix']['devise'] not in (None,cs[0]) for x in d['articles']):return False
        d['devise']=cs[0];s.result();return True
    return False


def direct_identity(session,q):
    """Recognise a standalone full-name answer; don't send it through the LLM.
    Two unlabelled words use the studio's displayed surname-first convention.
    Compound names need explicit field labels unless a known component anchors them.
    """
    if not session.pending or session.pending[0] not in ('nom_client','prenom_client') or session.conflict:
        return None
    m=re.fullmatch(r"(?:(?:euh|eh bien|oui)[ ,]+)?(?:le client|la cliente|il|elle)\s+s['’]appelle\s+(.+?)",q.strip(' .!?'),re.I)
    if not m:return None
    val=m[1].strip(); a=norm(val)
    # A genuine multi-field sentence remains on the contextual model path.
    if re.search(r"[.;!?]|\b(?:a paye|paie|a achete|a pris|m'a achete|paiement|a commande)\b",a):return None
    if not identity_ok(val) or payments(val) or currencies(val) or re.search(r"\b(?:et|ou|mais|donc|voila|oui|non|pas|peut|etre|inconnu|client|nom|prenom|monsieur|madame|je|tu|il|elle|est|s'appelle|aucun|desole|merci|ok|wifi|weva)\b",a):
        return False,'Indiquez le nom et le prénom séparément, par exemple « nom du client : Paul ; prénom : André ».'
    parts=val.split(); d=session.d['client']; known_nom=d['nom'];known_pre=d['prenom']
    if known_nom:
        n=len(known_nom.split())
        if len(parts)>n and norm(' '.join(parts[:n]))==norm(known_nom):
            proposed=(' '.join(parts[:n]),' '.join(parts[n:]))
        else:return False,'Le nom déjà enregistré ne correspond pas. Précisez uniquement le prénom ou corrigez le formulaire.'
    elif known_pre:
        n=len(known_pre.split())
        if len(parts)>n and norm(' '.join(parts[-n:]))==norm(known_pre):
            proposed=(' '.join(parts[:-n]),' '.join(parts[-n:]))
        else:return False,'Le prénom déjà enregistré ne correspond pas. Précisez uniquement le nom ou corrigez le formulaire.'
    elif len(parts)==2:proposed=tuple(parts)
    elif len(parts)==1:
        d[session.pending[0].split('_')[0]]=val;session.result()
        return True,'Identité partielle enregistrée.'
    else:return False,'Pour un nom composé, indiquez « nom du client : … ; prénom : … ».'
    if any(not identity_ok(x) for x in proposed):return False,'Précisez séparément le nom et le prénom.'
    if (known_nom and norm(known_nom)!=norm(proposed[0])) or (known_pre and norm(known_pre)!=norm(proposed[1])):
        return False,'Cette identité contredit les données déjà enregistrées. Corrigez le formulaire.'
    d['nom']=known_nom or proposed[0];d['prenom']=known_pre or proposed[1];session.result()
    return True,f"Nom : {d['nom']} ; prénom : {d['prenom']}. Vérifiez l’ordre lors de la relecture."


def voice_payment_alias(session,q):
    """Narrow ASR repair, only when payment is explicitly requested."""
    if session.conflict or session.pending!=('moyen_paiement',None):return None
    a=norm(q).strip(' .!?')
    a=re.sub(r'[.!?,;]+',' ',a);a=re.sub(r'\s+',' ',a).strip()
    a=re.sub(r"^(?:(?:euh|eh bien|oui) )+",'',a)
    a=re.sub(r"^(?:ce sera|c'est|paiement(?: prevu)?(?: est)?|il a paye) ",'',a)
    a=re.sub(r'^(?:par |en |via )','',a);a=re.sub(r'(?: oui)+$','',a)
    if re.fullmatch(r'weva(?: weva)*',a):
        if session.d['moyen_paiement'] not in (None,'Wave'):return False,'Le paiement enregistré est différent. Corrigez le formulaire.'
        session.d['moyen_paiement']='Wave';session.review=[x for x in session.review if x!='paiement_multiple'];session.result()
        return True,'« Weva » interprété comme Wave. Vérifiez le moyen de paiement avant confirmation.'
    if re.fullmatch(r'wi[ -]?fi(?: wi[ -]?fi)*',a):
        return False,'« Wifi » n’est pas un moyen de paiement. Dites Wave, espèces, carte ou virement, ou choisissez dans le formulaire.'
    if re.search(r'\b(?:weva|wi[ -]?fi)\b',a) and not rich_turn(q):
        return False,'Moyen de paiement incertain ou contradictoire. Indiquez un seul moyen de paiement ou choisissez dans le formulaire.'
    return None


def merge_turn(old, new, utterance, recover_original=False):
    """Atomic merge. No accepted scalar/line is overwritten by implicit contradictions.
    A complete restatement with changed data requires explicit manual correction/reset.
    """
    if old.conflict or new.conflict:return None,'Des devises contradictoires sont présentes. Corrigez les lignes explicitement ou recommencez.'
    if len(new.product_verified)!=len(new.d['articles']) or (re.search(r'\b(?:ajoute[rz]?|aussi|en plus|egalement)\b',norm(utterance)) and not new.product_verified):
        return None,'Un article du complément n’est pas reconnu avec certitude. Répétez le complément sans changer le brouillon.'
    s=copy.deepcopy(old); d=s.d; n=new.d; added=False
    for k in ('type_document','nom_vendeur','devise','moyen_paiement','conditions_paiement'):
        v=n[k]
        if v is None:continue
        if d[k] is None:d[k]=v;added=True
        elif norm(d[k])!=norm(v):return None,'La nouvelle phrase contredit '+k+'. Précisez la correction ou utilisez le formulaire.'
    for k in ('nom','prenom'):
        v=n['client'][k]
        if not identity_ok(v):continue
        if not d['client'][k]:d['client'][k]=v;added=True
        elif norm(d['client'][k])!=norm(v):return None,'Cette phrase semble concerner une autre identité. Précisez le nom ou le prénom à corriger.'
    for k,label in [('remise_pourcent','remise'),('tva_pourcent','tva')]:
        if re.search(r'\b'+label+r'\b',norm(utterance)) and k not in new.review:
            if d[k] not in (0,n[k]):return None,'Un taux déjà renseigné est différent. Indiquez explicitement la correction.'
            if d[k]!=n[k]:d[k]=n[k];added=True
    # Remove only unverified placeholders, never a grounded article.
    if not s.product_verified and new.product_verified:
        if s.d['articles'] and (s.qty_verified or s.price_verified or ((AMOUNT.search(norm(body(s.source))) or BARE_AMOUNT.search(norm(body(s.source)))) and not (recover_original and 'montants_non_associes' not in new.review and len(new.price_verified)==len(new.d['articles'])))):
            return None,'Le premier message contient des montants ou des lignes non résolus. Reformulez toute la vente avec Nouveau document ou complétez le formulaire.'
        d['articles']=copy.deepcopy(n['articles']);s.product_verified=set(new.product_verified);s.qty_verified=set(new.qty_verified);s.price_verified=set(new.price_verified);s.review=list(dict.fromkeys([x for x in s.review if x!='montants_non_associes']+new.review));s.source=new.source;added=True
    elif new.product_verified:
        used=set()
        for j,a in enumerate(n['articles']):
            if j not in new.product_verified:continue
            matches=[i for i,b in enumerate(d['articles']) if i in s.product_verified and norm(b['produit'])==norm(a['produit'])]
            if len(matches)>1:return None,'Plusieurs lignes portent le même nom. Indiquez le numéro de la ligne.'
            if not matches:
                if not recover_original and not re.search(r'\b(?:ajoute[rz]?|aussi|en plus|egalement)\b',norm(utterance)):return None,'Nouvel article détecté. Dites « ajoute aussi … » ou corrigez le brouillon.'
                i=len(d['articles']);d['articles'].append(copy.deepcopy(a));s.product_verified.add(i)
                if j in new.qty_verified:s.qty_verified.add(i)
                if j in new.price_verified:s.price_verified.add(i)
                added=True;continue
            i=matches[0]
            if i in used:return None,'Une même ligne apparaît plusieurs fois. Précisez les articles.'
            used.add(i);b=d['articles'][i]
            if j in new.qty_verified:
                if i in s.qty_verified and (b['quantite'],b['unite'])!=(a['quantite'],a['unite']):return None,'Quantité différente pour '+b['produit']+'. Précisez la correction.'
                if i not in s.qty_verified:b['quantite']=a['quantite'];b['unite']=a['unite'];s.qty_verified.add(i);added=True
            if j in new.price_verified:
                if i not in s.price_verified:b['prix']=copy.deepcopy(a['prix']);s.price_verified.add(i);added=True
                else:
                    x,y=b['prix'],a['prix']
                    if x['montant']!=y['montant'] or (x['devise'] and y['devise'] and x['devise']!=y['devise']) or (x['nature']!='ambigu' and y['nature']!='ambigu' and x['nature']!=y['nature']):return None,'Prix différent pour '+b['produit']+'. Précisez la correction.'
                    if x['nature']=='ambigu' and y['nature']!='ambigu':x['nature']=y['nature'];added=True
                    if x['devise'] is None and y['devise']:x['devise']=y['devise'];added=True
        s.review=list(dict.fromkeys(s.review+new.review));s.source+='\n'+utterance
    # Unknown amounts must continue blocking confirmation, even if some other fields were recovered.
    s.review=list(dict.fromkeys(s.review+new.review));s.notes=list(dict.fromkeys(s.notes+new.notes));s.result()
    return (s,'Informations récupérées sans effacer les champs déjà vérifiés.') if added else (None,'Je n’ai pas identifié de nouvelle information certaine dans cette phrase.')


def grounded_subset(s):
    """Remove proposals from older turns when checking the newest user text.
    Do not remove an unresolved-amount warning. The actual draft is untouched.
    """
    s=copy.deepcopy(s)
    keep=sorted(s.product_verified)
    s.d['articles']=[s.d['articles'][i] for i in keep]
    s.qty_verified={j for j,i in enumerate(keep) if i in s.qty_verified}
    s.price_verified={j for j,i in enumerate(keep) if i in s.price_verified}
    s.product_verified=set(range(len(keep)))
    s.result();return s


def context_snapshot(session):
    """Only trusted current values enter the next model prompt, never guesses or old turns.
    Preserve line positions and known ambiguous prices; unknowns remain null.
    """
    s=copy.deepcopy(session)
    tasks=s.tasks()
    d=copy.deepcopy(s.d)
    for i,a in enumerate(d['articles']):
        if i not in s.product_verified:a['produit']=None
        if i not in s.qty_verified:a['quantite']=None;a['unite']=None
        if i not in s.price_verified:a['prix']={'montant':None,'nature':'absent','devise':None}
    return {'brouillon':d,'champs_a_completer':[{'champ':k,**({'article':i+1} if i is not None else {})} for k,i in tasks]}


def contextual_text(session, latest, task, original=''):
    """Keep the historical system prompt. The user payload is a compact JSON state + new reply."""
    m=HEADER.match(original)
    prefix=m.group()+'\n' if m else ''
    packet=context_snapshot(session)
    packet['question_en_attente']=task
    packet['nouvelle_precision']=latest
    return prefix+'Complète uniquement les informations manquantes avec la nouvelle précision. Conserve les valeurs du brouillon et toutes ses lignes. Ne devine rien. Retourne le JSON habituel.\n'+json.dumps(packet,ensure_ascii=False,separators=(',',':'),allow_nan=False)


def task_label(session):
    if not session.pending:return 'complément ou correction'
    k,i=session.pending
    if i is not None and i<len(session.d['articles']):return f'{k}, article {i+1} ({session.d["articles"][i]["produit"]})'
    return k


def changed_label(before, after, fallback):
    """Label accepted facts, not the question that happened to precede them."""
    old,new=before.d,after.d;fields=[]
    for key in ('type_document','nom_vendeur','devise','moyen_paiement','conditions_paiement','remise_pourcent','tva_pourcent'):
        if old.get(key)!=new.get(key):fields.append(key)
    for key in ('nom','prenom'):
        if old['client'].get(key)!=new['client'].get(key):fields.append(key+'_client')
    for i,a in enumerate(new['articles']):
        if i>=len(old['articles']):fields.append(f'article {i+1} ajouté');continue
        b=old['articles'][i]
        for key in ('produit','quantite','unite','prix'):
            if a[key]!=b[key]:fields.append(f'article {i+1}, {key}')
        if i not in before.qty_verified and i in after.qty_verified:fields.append(f'article {i+1}, quantité confirmée')
        if i not in before.price_verified and i in after.price_verified:fields.append(f'article {i+1}, prix confirmé')
    return ', '.join(dict.fromkeys(fields)) or fallback
