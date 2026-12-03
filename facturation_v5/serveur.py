"""Serveur local mono-utilisateur, sans dépendance web. Ne réalise aucun paiement."""
import argparse, copy, json, threading, secrets, datetime, webbrowser, html, re
from pathlib import Path
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from metier import Session, HEADER, empty, num, text, identity_ok, norm
from dialogue import greeting, rich_turn, simple_field, merge_turn, grounded_subset, contextual_text, task_label, changed_label, direct_identity, voice_payment_alias

ROOT=Path(__file__).resolve().parent
PAY=['Espèces','Wave','Orange Money','MTN MoMo','Moov Money','Virement','Carte bancaire','Chèque']
CUR=['FCFA','EUR','USD']

def validate(d):
    """Validation serveur indépendante du LLM ; null autorisé uniquement si facultatif."""
    errors=[]
    def err(path,message):errors.append({'champ':path,'message':message})
    if not isinstance(d,dict):return [{'champ':'document','message':'Objet JSON attendu.'}]
    if d.get('type_document') not in ('Facture','Reçu'):err('type_document','Choisissez facture ou reçu.')
    if not text(d.get('nom_vendeur')):err('nom_vendeur','Indiquez le vendeur.')
    client=d.get('client');client=client if isinstance(client,dict) else {}
    for k in ('nom','prenom'):
        if not identity_ok(client.get(k)):err('client.'+k,'Indiquez le '+('prénom' if k=='prenom' else 'nom')+' exact du client, sans fragment de phrase.')
    if d.get('devise') not in CUR:err('devise','Choisissez FCFA, EUR ou USD.')
    if d.get('moyen_paiement') not in PAY:err('moyen_paiement','Indiquez un moyen de paiement valide.')
    for k in ('remise_pourcent','tva_pourcent'):
        v=d.get(k)
        if num(v) is None or v>100:err(k,'Un taux de 0 à 100 est requis.')
    if d.get('conditions_paiement') is not None and not text(d.get('conditions_paiement')):err('conditions_paiement','Texte ou valeur nulle attendu.')
    arts=d.get('articles')
    if not isinstance(arts,list) or not arts:err('articles','Ajoutez au moins un article.');return errors
    if len(arts)>50:err('articles','50 articles maximum.');return errors
    for i,a in enumerate(arts):
        pre=f'articles[{i}]'; label=f'Article {i+1}'
        if not isinstance(a,dict):err(pre,label+' invalide.');continue
        if not text(a.get('produit')) or re.fullmatch(r'(?:article|produit)(?:\s+\d+)?',a.get('produit','').strip(),re.I):err(pre+'.produit',label+' : désignation exacte du produit requise.')
        if num(a.get('quantite'),True) is None:err(pre+'.quantite',label+' : quantité positive requise.')
        if not text(a.get('unite')):err(pre+'.unite',label+' : unité requise.')
        p=a.get('prix');p=p if isinstance(p,dict) else {}
        if num(p.get('montant')) is None:err(pre+'.prix.montant',label+' : montant valide requis.')
        if p.get('nature') not in ('unitaire','global'):err(pre+'.prix.nature',label+' : précisez unitaire ou global.')
        if p.get('devise') not in CUR:err(pre+'.prix.devise',label+' : devise requise.')
        elif p['devise']!=d.get('devise'):err(pre+'.prix.devise',label+' : devise différente du document ; aucun mélange.')
    return errors

def canonical(d):
    """Keep only recognized fields, no executable content or opaque model fields."""
    r=empty()
    for k in r:
        if k not in ('client','articles'):r[k]=d.get(k)
    r['client']={k:d['client'].get(k) for k in ('nom','prenom')}
    for a in d['articles']:
        r['articles'].append({**{k:a.get(k) for k in ('produit','quantite','unite')},'prix':{k:a['prix'].get(k) for k in ('montant','nature','devise')}})
    return r

class Workspace:
    def __init__(self,extract,mode,progress=None,reextract_all=False):
        self.progress=progress;self.reextract_all=reextract_all;self.accepted=[];self.extract=extract; self.mode=mode; self.session=Session(require_payment=True);self.raw=None;self.messages=[];self.confirmed=None;self.original='';self.manual=False
    def emit(self,phase,detail):
        if self.progress:self.progress(phase,detail)
    def state(self,notice=''):
        s=self.session
        if not s.active:return {'active':False,'mode':self.mode,'notice':notice,'messages':self.messages,'confirmed':self.confirmed,'data':empty(),'errors':[],'raw':self.raw}
        r=s.result(); d=copy.deepcopy(s.d)
        # show only verified values in editable draft; proposals remain accessible in raw JSON.
        for i,a in enumerate(d['articles']):
            if i not in s.qty_verified:a['quantite']=None
            if i not in s.price_verified:a['prix']['montant']=None;a['prix']['nature']='absent'
            if a['prix']['devise'] is None:a['prix']['devise']=d['devise']
        errors=validate(d)
        for k,i in s.tasks():errors.append({'champ':k if i is None else f'articles[{i}].{k}','message':s.question((k,i))})
        # expose all task messages; exact duplicates removed
        errors=list({(e['champ'],e['message']):e for e in errors}.values())
        totals=s.totals() if not errors else None
        return {'active':True,'mode':self.mode,'notice':notice,'messages':self.messages,'data':d,'result':r,'errors':errors,'totals':totals,'raw':self.raw,'notes':s.notes,'confirmed':self.confirmed,'manual':self.manual}
    def new(self,q):
        if not isinstance(q,str) or not q.strip() or len(q)>6000:raise ValueError('Saisissez un texte de 1 à 6000 caractères.')
        if greeting(q):
            self.messages.extend([{'role':'user','text':q},{'role':'assistant','text':'Bonjour ! Décrivez votre vente : client, articles, quantités, prix et moyen de paiement.'}]);return self.state('Aucune transaction créée.')
        self.emit('extraction','Lecture de la vente : extraction IA avec le prompt historique.')
        raw,rawtext=self.extract(q)
        self.emit('validation','Contrôle des identités, articles, prix et moyens de paiement.')
        s=Session(require_payment=True);s.start(q,raw)
        if not s.product_verified and not any(s.d['client'].values()) and not s.conflict:
            self.raw=rawtext
            self.messages.extend([{'role':'user','text':q},{'role':'assistant','text':'Je n’ai pas identifié avec certitude la vente. Répétez le nom du client, les articles, les quantités et les prix ; vous pouvez parler en plusieurs phrases.'}])
            return self.state('Transcription ou extraction insuffisante : aucun brouillon inventé.')
        self.session=s;self.raw=rawtext;self.original=q;self.accepted=[];self.messages.append({'role':'user','text':q});self.confirmed=None;self.manual=False
        self.add_response();return self.state()
    def add_response(self):
        r=self.session.result();self.emit('validation','Vérification des champs obligatoires et calcul des totaux si possible.');self.messages.append({'role':'assistant','text':r.get('question_utilisateur') or r.get('message') or 'Brouillon complet. Vérifiez les informations, puis confirmez pour exporter.'})
    def reply(self,q):
        if not self.session.active:return self.new(q)
        if not isinstance(q,str) or not q.strip() or len(q)>2000:raise ValueError('Réponse vide ou trop longue.')
        if HEADER.match(q):return self.state('Une transaction est ouverte : utilisez « Nouvelle transaction » pour en commencer une autre.')
        if self.confirmed:return self.state('Brouillon déjà confirmé. Commencez une nouvelle transaction.')
        self.messages.append({'role':'user','text':q})
        if greeting(q):
            self.messages.append({'role':'assistant','text':'Bonjour ! Nous continuons le brouillon en cours.'});self.add_response();return self.state()
        ok=False;notice='';label=task_label(self.session);self._context_called=False
        before=copy.deepcopy(self.session)
        # Direct interpretation is faster for a clear, single answer. Complex turns
        # go to the model with original context, not as a new standalone sale.
        self.emit('extraction','Analyse de la précision et de la question en attente.')
        compound=rich_turn(q) or (len(q.split())>=4 and bool(re.search(r'[;.!?]|\bet\b',q.strip(' .!?'),re.I)))
        direct=voice_payment_alias(self.session,q)
        if direct is None:direct=direct_identity(self.session,q)
        if direct is not None:
            ok,notice=direct
            if ok:self.messages.append({'role':'assistant','text':notice})
        elif simple_field(self.session,q):ok=True
        elif not compound and self.session.pending and self.session.pending[0]=='articles':pass
        elif not compound or ';' in q:
            trial=copy.deepcopy(self.session);_,ok=trial.reply(q)
            if ok:self.session=trial
        if direct is not None:pass
        elif not ok and compound and not self.session.conflict and not self.session.tasks():
            notice='Le brouillon est déjà complet. Pour une autre vente, choisissez Nouveau document ; pour une correction, indiquez le champ précis.'
        elif not ok and not self.session.conflict and (compound or (self.session.pending and self.session.pending[0]=='articles')):
            # The current verified JSON and latest clarification are given to the LLM.
            # A rejected turn is never retained as accepted evidence. Evidence for a new
            # proposal is checked against the original and the newest turn separately.
            # Do not reinterpret a suspicious name fragment or a bare yes as a name.
            if self.session.pending and self.session.pending[0] in ('nom_client','prenom_client') and re.search(r"\b(?:ca (?:ne )?peut pas|je ne sais pas|je sais pas|c'est pas)\b",norm(q)):
                notice='Je n’ai pas compris ce nom avec certitude. Répétez uniquement le nom ou le prénom.'
            else:
                ok,notice=self.contextual_extract(q,label,before)
        elif not ok and not compound:
            trial=copy.deepcopy(self.session);_,ok=trial.reply(q)
            if ok:self.session=trial
            elif not self.session.conflict and len(q.split())>=5 and self.session.tasks() and not (self.session.pending and self.session.pending[0] in ('nom_client','prenom_client')):
                ok,notice=self.contextual_extract(q,label,before)
        if ok:
            if self.reextract_all and not getattr(self,'_context_called',False) and not self.session.conflict:
                # Optional expensive audit. Never undo a validated direct clarification.
                accepted_state=copy.deepcopy(self.session)
                try:self.contextual_extract(q,label,accepted_state)
                except Exception:
                    self.session=accepted_state
                    self.emit('validation','Réextraction indisponible ; la précision déjà vérifiée est conservée.')
            self.accepted.append((changed_label(before,self.session,label),q))
        else:
            self.session=before
            self.messages.append({'role':'assistant','text':notice or 'Je ne peux pas appliquer cette précision avec certitude. Aucun changement ; reformulez ou corrigez le formulaire.'})
        self._context_called=False
        self.add_response();return self.state(notice)
    def contextual_extract(self,q,label,before):
        self._context_called=True
        prompt=contextual_text(before,q,label,self.original)
        if len(prompt)>16000:return False,'Conversation trop longue pour une nouvelle extraction sûre. Complétez le formulaire ou recommencez la vente.'
        self.emit('extraction','Mémoire JSON : chargement des données vérifiées et de la nouvelle précision.')
        raw,rawtext=self.extract(prompt)
        self.emit('validation','Comparaison avec les données déjà vérifiées, sans écrasement.')
        if not isinstance(raw,dict):return False,'La réponse IA n’est pas un JSON exploitable ; aucune donnée modifiée.'
        header=HEADER.match(self.original)
        prefix=header.group() if header else ''
        latest=Session(require_payment=True);latest.start(prefix+q,raw)
        recovered=Session(require_payment=True);recovered.start(self.original,raw)
        # Recover original evidence only when it is grounded and cannot conflict
        # with existing validated values. Never pass the mixed prompt to regex.
        base=before;recovered_ok=False
        if not self.manual and not recovered.conflict and recovered.product_verified and 'montants_non_associes' not in recovered.review:
            prior,prior_notice=merge_turn(before,grounded_subset(recovered),self.original,recover_original=True)
            if prior is not None:base=prior;recovered_ok=True
        merged,notice=merge_turn(base,grounded_subset(latest),q)
        if merged is None:
            # A correction carrying no new values may still have recovered omitted original data,
            # but not if the newest turn contradicted a known value or had unassigned money.
            if recovered_ok and notice=='Je n’ai pas identifié de nouvelle information certaine dans cette phrase.' and not latest.review and not latest.conflict:
                self.session=base;self.raw=rawtext;return True,'Informations initiales retrouvées, sans modifier les données déjà vérifiées.'
            return False,notice
        self.session=merged;self.raw=rawtext;return True,notice
    def edit(self,d,ack):
        if not self.session.active:raise ValueError('Commencez une transaction.')
        if self.confirmed:raise ValueError('Ce brouillon est confirmé ; commencez une nouvelle transaction.')
        if ack is not True:raise ValueError('Confirmez explicitement la relecture des données saisies et de toutes les lignes.')
        errors=validate(d)
        if errors:return {**self.state('Formulaire non enregistré : corrigez les champs signalés.'),'form_errors':errors}
        # A reviewed manual replacement is explicit; never convert one currency to another silently.
        s=Session(d=canonical(d),source=self.original,active=True,require_payment=True)
        s.product_verified=set(range(len(s.d['articles'])));s.qty_verified=set(s.product_verified);s.price_verified=set(s.product_verified)
        self.session=s;self.manual=True;self.messages.append({'role':'assistant','text':'Formulaire complet saisi et relu manuellement. Vérifiez le récapitulatif avant confirmation.'});return self.state()
    def confirm(self,ack):
        st=self.state()
        if not st['active'] or st['errors'] or not st.get('totals'):raise ValueError('Document incomplet : corrigez tous les champs avant confirmation.')
        if ack is not True:raise ValueError('La relecture et la confirmation explicites sont nécessaires.')
        if not self.confirmed:self.confirmed={'reference':'DEMO-'+secrets.token_hex(4).upper(),'date':datetime.date.today().isoformat(),'document':copy.deepcopy(st['result']),'totaux':st['totals'],'lignes_totaux':[str(Decimal(str(a['prix']['montant']))*(Decimal(str(a['quantite'])) if a['prix']['nature']=='unitaire' else 1)) for a in self.session.d['articles']],'mode':self.mode,'revue_manuelle':self.manual,'mention':'Brouillon de démonstration confirmé localement ; ni facture fiscale émise, ni paiement exécuté.'}
        return self.state('Document de démonstration confirmé. Export disponible.')

def server(workspace,port=8766):
    lock=threading.Lock()
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send_data(self,body,kind='application/json; charset=utf-8',status=200,filename=None):
            if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False,allow_nan=False).encode('utf-8')
            self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            if filename:self.send_header('Content-Disposition',f'attachment; filename="{filename}"')
            self.end_headers();self.wfile.write(body)
        def trusted(self):return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
        def do_GET(self):
            if not self.trusted():return self.send_data({'error':'Hôte refusé'},status=403)
            p=urlsplit(self.path).path
            static={'/':('index.html','text/html'),'/app.js':('app.js','application/javascript'),'/style.css':('style.css','text/css')}
            if p in static:
                name,kind=static[p];return self.send_data((ROOT/'web'/name).read_bytes(),kind+'; charset=utf-8')
            if p=='/api/state':
                with lock:return self.send_data(workspace.state())
            if p=='/api/export':
                with lock:
                    if not workspace.confirmed:return self.send_data({'error':'Confirmez le brouillon avant export.'},status=409)
                    return self.send_data(workspace.confirmed,filename='document_facturation.json')
            return self.send_data({'error':'Route inconnue'},status=404)
        def do_POST(self):
            origin=self.headers.get('Origin');port=self.server.server_port
            if not self.trusted() or (origin and origin not in (f'http://127.0.0.1:{port}',f'http://localhost:{port}')) or self.headers.get('X-Local-Request')!='facturation':return self.send_data({'error':'Requête refusée.'},status=403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=100000:raise ValueError('Taille de requête invalide.')
                p=json.loads(self.rfile.read(n)); action=p.get('action')
                with lock:
                    if action=='new':r=workspace.new(p.get('text'))
                    elif action=='reply':r=workspace.reply(p.get('text'))
                    elif action=='edit':r=workspace.edit(p.get('data'),p.get('ack'))
                    elif action=='confirm':r=workspace.confirm(p.get('ack'))
                    elif action=='reset':workspace.__init__(workspace.extract,workspace.mode);r=workspace.state('Nouvelle transaction.')
                    else:raise ValueError('Action inconnue.')
                return self.send_data(r,status=422 if r.get('form_errors') else 200)
            except (ValueError,TypeError,KeyError,AttributeError) as e:return self.send_data({'error':str(e)},status=422)
            except Exception as e:
                print('Erreur serveur :',type(e).__name__,str(e)[:300],flush=True);return self.send_data({'error':'Échec du traitement. Vérifiez le terminal ; le brouillon précédent est conservé si possible.'},status=500)
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)

def choose():
    for p in (ROOT/'resultats_v51'/'selection.json',ROOT/'resultats_v5'/'selection.json',ROOT/'modele_selection.json'):
        if p.is_file():
            s=json.loads(p.read_text(encoding='utf-8-sig'));a=Path(s['adapter']);a=a if a.is_absolute() else ROOT/a
            if (a/'adapter_config.json').is_file():return a,s['format']
    a=ROOT.parent/'facturation_v3_local'/'resultats_v3_reprise_20261201_004151_491620'/'adapter_sft_last'
    return a,'legacy'

def main():
    p=argparse.ArgumentParser();p.add_argument('--adapter');p.add_argument('--format',choices=['legacy','v5']);p.add_argument('--mode',choices=['qlora','lora'],default='qlora');p.add_argument('--offline',action='store_true');p.add_argument('--demo',action='store_true');p.add_argument('--port',type=int,default=8766);p.add_argument('--no-browser',action='store_true');a=p.parse_args()
    if a.demo:
        from tests_metier import fixture
        extract=lambda q:(fixture(q),'EXTRACTION SIMULÉE — pas de LLM');mode='simulation'
    else:
        from modele import Extractor
        path,fmt=choose();path=Path(a.adapter) if a.adapter else path;fmt=a.format or fmt
        if not (path/'adapter_config.json').is_file():p.error('Adaptateur introuvable : '+str(path))
        print('Chargement du modèle réel :',path,fmt,flush=True);extract=Extractor(path,fmt,a.mode,a.offline);mode='IA locale · '+fmt
    srv=server(Workspace(extract,mode),a.port);url=f'http://127.0.0.1:{srv.server_port}/';print('Serveur local :',url,flush=True)
    if not a.no_browser:webbrowser.open(url)
    try:srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:srv.server_close()
if __name__=='__main__':main()
