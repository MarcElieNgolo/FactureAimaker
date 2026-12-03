"""Voice-first local server. Accounts stored locally, drafts isolated by session."""
import argparse, base64, hashlib, hmac, json, re, secrets, sqlite3, threading, webbrowser, time, unicodedata
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from http.cookies import SimpleCookie
from urllib.parse import urlsplit, parse_qs
from serveur import Workspace, ROOT, choose
from documents import Documents
from urllib.parse import quote

class Accounts:
    def __init__(self,path):
        self.db=sqlite3.connect(path,timeout=8,check_same_thread=False)
        self.lock=threading.RLock()
        self.db.execute("PRAGMA busy_timeout=8000")
        self.db.execute("PRAGMA journal_mode=WAL").fetchone()
        self.db.execute('CREATE TABLE IF NOT EXISTS users (name TEXT PRIMARY KEY COLLATE NOCASE, salt TEXT NOT NULL, digest TEXT NOT NULL, logo TEXT)');self.db.commit()
    def close(self):
        with self.lock:
            if self.db is not None:
                self.db.close();self.db=None
    @staticmethod
    def name_key(name):
        return ' '.join(unicodedata.normalize('NFC',name).casefold().split())
    def register(self,name,password,logo=None):
        if not isinstance(name,str) or not 2<=len(name.strip())<=100 or any(c in name for c in '[],\r\n'):raise ValueError('Nom vendeur invalide (2 à 100 caractères, sans crochets ni virgule).')
        if not isinstance(password,str) or not 8<=len(password)<=128:raise ValueError('Mot de passe : 8 caractères minimum, 128 maximum.')
        if logo:
            m=re.fullmatch(r'data:image/(png|jpeg|webp);base64,([A-Za-z0-9+/=]+)',logo)
            if not m:raise ValueError('Logo PNG, JPEG ou WebP uniquement.')
            b=base64.b64decode(m[2],validate=True)
            if len(b)>512000 or not ((m[1]=='png' and b.startswith(b'\x89PNG\r\n\x1a\n')) or (m[1]=='jpeg' and b.startswith(b'\xff\xd8\xff')) or (m[1]=='webp' and b[:4]==b'RIFF' and b[8:12]==b'WEBP')):raise ValueError('Logo invalide ou supérieur à 500 Ko.')
        salt=secrets.token_hex(16);digest=self.hash(password,salt)
        try:
            # Roll back on every failed insert, including duplicate usernames.
            with self.lock,self.db:
                self.db.execute('BEGIN IMMEDIATE')
                if any(self.name_key(r[0])==self.name_key(name) for r in self.db.execute('SELECT name FROM users')):
                    raise ValueError('Ce nom est déjà utilisé. Connectez-vous.')
                self.db.execute('INSERT INTO users VALUES(?,?,?,?)',(name.strip(),salt,digest,logo or None))
        except sqlite3.IntegrityError:raise ValueError('Ce nom est déjà utilisé. Connectez-vous.')
        return {'name':name.strip(),'logo':logo or None}
    @staticmethod
    def hash(password,salt):return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),600000).hex()
    def login(self,name,password):
        if not isinstance(name,str) or not isinstance(password,str) or len(password)>128:raise ValueError('Identifiants incorrects.')
        with self.lock:
            row=self.db.execute('SELECT * FROM users WHERE name=?',(name.strip(),)).fetchone()
            if row is None:
                candidates=[r[0] for r in self.db.execute('SELECT name FROM users') if self.name_key(r[0])==self.name_key(name)]
                if len(candidates)==1:row=self.db.execute('SELECT * FROM users WHERE name=?',(candidates[0],)).fetchone()
        salt=row[1] if row else '00'*16;digest=self.hash(password,salt)
        if not row or not hmac.compare_digest(digest,row[2]):raise ValueError('Identifiants incorrects.')
        return {'name':row[0],'logo':row[3]}

def make_server(extract,mode,port=8766,db=None,share_base=None,reextract_all=False):
    dbpath=db or ROOT/'studio_accounts.sqlite3';accounts=Accounts(dbpath);docs=Documents(dbpath);sessions={};lock=threading.RLock();gpu=threading.Lock();attempts=[];phases={};current=threading.local()
    def runtime_mode():return getattr(extract,'display_mode',mode)
    def begin(token,request_id,phase,detail):
        phases[token]={'request_id':request_id,'phase':phase,'detail':detail,'tokens':None,'started':time.monotonic(),'events':[{'phase':phase,'detail':detail,'elapsed':0.0}],'done':False}
    def snapshot(token):
        r=phases.get(token)
        if r is None:return {'phase':'idle','events':[],'done':True}
        return {**r,'mode':runtime_mode(),'elapsed':round(time.monotonic()-r['started'],2) if not r['done'] else r['elapsed']}
    def emit(phase,detail,tokens=None,done=False):
        token=getattr(current,'token',None);r=phases.get(token)
        if r is None:return
        elapsed=round(time.monotonic()-r['started'],2)
        events=r['events']
        if (r['phase'],r['detail'])!=(phase,detail):events=(events+[{'phase':phase,'detail':detail,'elapsed':elapsed}])[-32:]
        phases[token]={**r,'phase':phase,'detail':detail,'tokens':tokens if tokens is not None else r['tokens'],'events':events,'done':done,'elapsed':elapsed}
    def safe_extract(q):
        with gpu:
            emit('extraction','Analyse IA : récupération des informations.')
            has_callback=hasattr(extract,'progress');old=getattr(extract,'progress',None)
            if has_callback:extract.progress=emit
            try:result=extract(q)
            finally:
                if has_callback:extract.progress=old
            emit('validation','Lecture des données extraites ; contrôle des champs et des montants.')
            return result
    def workspace():return Workspace(safe_extract,runtime_mode(),progress=emit,reextract_all=reextract_all)
    class H(BaseHTTPRequestHandler):
        timeout=30
        def log_message(self,*args):pass
        def trusted(self):return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}',f'localhost:{self.server.server_port}')
        def send(self,data,status=200,kind='application/json; charset=utf-8',cookie=None,filename=None,inline=False):
            b=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False,allow_nan=False).encode();self.send_response(status)
            for k,v in {'Content-Type':kind,'Content-Length':str(len(b)),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"}.items():self.send_header(k,v)
            if cookie:self.send_header('Set-Cookie',cookie)
            if filename:self.send_header('Content-Disposition',f'{"inline" if inline else "attachment"}; filename="{filename}"')
            try:self.end_headers();self.wfile.write(b)
            except (ConnectionError,TimeoutError):
                self.close_connection=True
                # Client cancelled/reloaded. Do not attempt a second response.

        def token(self):
            try:c=SimpleCookie(self.headers.get('Cookie',''));return c['studio'].value if 'studio' in c else None
            except Exception:return None
        def state(self,s,notice=''):
            return {**s['workspace'].state(notice),'mode':runtime_mode(),'profile':s['profile'],'document_type':s['type']}
        def do_GET(self):
            if not self.trusted():return self.send({'error':'Hôte refusé'},403)
            p=urlsplit(self.path).path
            if p.startswith(('/s/','/q/')):
                row=(docs.public_qr if p.startswith('/q/') else docs.public)(p[3:]);return self.send(row['pdf'],kind='application/pdf',filename=row['id']+'.pdf',inline=p.startswith('/q/')) if row else self.send({'error':'Lien expiré ou indisponible. Demandez un nouveau lien au vendeur.'},410)
            if p=='/api/progress':
                token=self.token();return self.send(snapshot(token)) if token in sessions else self.send({'error':'Connexion requise'},401)
            static={'/':('index.html','text/html'),'/app.js':('app.js','application/javascript'),'/style.css':('style.css','text/css'),'/documents':('archive.html','text/html'),'/archive.js':('archive.js','application/javascript'),'/archive.css':('archive.css','text/css')}
            if p in static:
                f,k=static[p];return self.send((ROOT/'web'/f).read_bytes(),kind=k+'; charset=utf-8')
            with lock:
                s=sessions.get(self.token())
                if p=='/api/state':return self.send(self.state(s) if s else {'profile':None,'mode':runtime_mode()})
                if not s:return self.send({'error':'Connexion requise'},401)
                if p=='/api/archive':
                    try:
                        query=urlsplit(self.path).query
                        if len(query)>2500:raise ValueError('Recherche trop longue.')
                        result=docs.archive(s['profile']['name'],parse_qs(query,keep_blank_values=True,max_num_fields=12))
                        return self.send({**result,'seller':s['profile']['name']})
                    except ValueError as e:return self.send({'error':str(e)},422)
                    except sqlite3.OperationalError:
                        return self.send({'error':'Archives temporairement indisponibles. Actualisez dans quelques instants.'},503)
                if p=='/api/history':return self.send({'documents':docs.list(s['profile']['name'])})
                if p.startswith('/api/document/'):
                    parts=p.split('/')
                    if len(parts)!=5 or parts[4] not in ('pdf','json'):return self.send({'error':'Route inconnue'},404)
                    row=docs.get(s['profile']['name'],parts[3])
                    if not row:return self.send({'error':'Document introuvable'},404)
                    if parts[4]=='pdf':return self.send(row['pdf'],kind='application/pdf',filename=row['id']+'.pdf')
                    return self.send(json.loads(row['payload']),filename=row['id']+'.json')
                if p=='/api/export':
                    if not s['workspace'].confirmed:return self.send({'error':'Confirmez le document.'},409)
                    return self.send(s['workspace'].confirmed,filename='document_facturation.json')
            return self.send({'error':'Route inconnue'},404)
        def do_POST(self):
            port=self.server.server_port;origin=self.headers.get('Origin')
            if not self.trusted() or (origin and origin not in (f'http://127.0.0.1:{port}',f'http://localhost:{port}')) or self.headers.get('X-Local-Request')!='facturation':return self.send({'error':'Requête refusée'},403)
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=800000:raise ValueError('Requête trop volumineuse.')
                p=json.loads(self.rfile.read(n));action=p.get('action')
                with lock:
                    if action in ('register','login'):
                        now=time.monotonic();attempts[:]=[x for x in attempts if now-x<60]
                        if len(attempts)>=10:return self.send({'error':'Trop de tentatives. Réessayez dans une minute.'},429)
                        attempts.append(now)
                        profile=accounts.register(p.get('name'),p.get('password'),p.get('logo')) if action=='register' else accounts.login(p.get('name'),p.get('password'))
                        sessions.pop(self.token(),None);phases.pop(self.token(),None);token=secrets.token_urlsafe(32);s={'profile':profile,'workspace':workspace(),'type':'Facture'};sessions[token]=s
                        return self.send(self.state(s),cookie=f'studio={token}; HttpOnly; SameSite=Strict; Path=/')
                    s=sessions.get(self.token())
                    if not s:return self.send({'error':'Connexion requise'},401)
                    w=s['workspace'];owner=s['profile']['name'];current.token=self.token()
                    if action in ('share','revoke'):
                        id=p.get('id')
                        if not isinstance(id,str):raise ValueError('Référence invalide.')
                        if action=='revoke':docs.revoke(owner,id);return self.send({'revoked':True})
                        token,expires=docs.share(owner,id);base=share_base or f'http://127.0.0.1:{port}'
                        return self.send({'url':base.rstrip('/')+'/s/'+token,'expires':expires,'local_only':not bool(share_base)})
                    if action in ('new','reply','edit','confirm'):
                        request_id=p.get('request_id');request_id=request_id if isinstance(request_id,str) and len(request_id)<=100 else None
                        begin(current.token,request_id,'document' if action=='confirm' else 'extraction' if action in ('new','reply') else 'validation','Préparation de la demande et du contexte.')
                    if action=='logout':sessions.pop(self.token(),None);phases.pop(self.token(),None);return self.send({'profile':None,'mode':runtime_mode()},cookie='studio=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/')
                    if action=='reset':
                        typ=p.get('type',s['type'])
                        if typ not in ('Facture','Reçu'):raise ValueError('Type invalide.')
                        s['type']=typ;s['workspace']=workspace();phases.pop(self.token(),None);return self.send(self.state(s))
                    if action=='new':
                        if w.session.active:raise ValueError('Commencez un nouveau document avant de remplacer le brouillon.')
                        q=p.get('text')
                        if not isinstance(q,str) or not q.strip():raise ValueError('Décrivez la vente.')
                        q=f"[Type={s['type']},Vendeur:{s['profile']['name']}] "+q.strip();r=w.new(q)
                    elif action=='reply':
                        if not w.session.active:raise ValueError('Commencez un nouveau document.')
                        r=w.reply(p.get('text'))
                    elif action=='edit':
                        d=p.get('data')
                        if not isinstance(d,dict) or d.get('nom_vendeur')!=owner or d.get('type_document')!=s['type']:raise ValueError('Le vendeur et le type du document doivent correspondre à votre espace et votre choix.')
                        r=w.edit(d,p.get('ack'))
                    elif action=='confirm':
                        emit('document','Vérification finale avant création du PDF.')
                        r=w.confirm(p.get('ack'))
                        emit('document','Génération et enregistrement du PDF avec QR code.')
                        try:docs.save(owner,w.confirmed,s['profile']['logo'],share_base or f'http://127.0.0.1:{port}')
                        except Exception:
                            w.confirmed=None
                            raise
                    else:raise ValueError('Action inconnue.')
                    if action in ('new','reply','edit','confirm'):
                        final='confirmed' if r.get('confirmed') else 'waiting' if r.get('errors') or r.get('form_errors') else 'ready' if r.get('active') else 'idle'
                        detail={'confirmed':'PDF enregistré, téléchargement disponible.','waiting':'Contrôle terminé : une précision est nécessaire.','ready':'Contrôle terminé : brouillon complet.','idle':'En attente de la description de la vente.'}[final]
                        if final in ('waiting','ready') and r.get('data'):
                            n=len(r['data'].get('articles',[]));detail+=f' {n} ligne(s) dans le brouillon.'
                        emit(final,detail,done=True)
                        r={**r,'progress':snapshot(current.token)}
                    return self.send({**r,'mode':runtime_mode(),'profile':s['profile'],'document_type':s['type']},422 if r.get('form_errors') else 200)
            except (ConnectionError,TimeoutError):self.close_connection=True
            except (ValueError,TypeError,KeyError,AttributeError) as e:return self.send({'error':str(e)},422)
            except sqlite3.OperationalError as e:
                print('Studio:',type(e).__name__,str(e)[:300],flush=True)
                if 'locked' in str(e).lower() or 'busy' in str(e).lower():
                    return self.send({'error':'Base de données temporairement occupée. Votre brouillon est conservé. Fermez les autres instances du Studio ou outils SQLite, puis réessayez de confirmer.'},503)
                return self.send({'error':'Erreur de stockage SQLite. Votre brouillon est conservé ; consultez le terminal.'},503)
            except Exception as e:
                print('Studio:',type(e).__name__,str(e)[:300],flush=True)
                msg=str(e) if isinstance(e,RuntimeError) and str(e).startswith(('Mémoire GPU insuffisante.','CUDA indisponible.')) else 'Traitement impossible. Consultez le terminal ; votre brouillon existant reste disponible. Si le GPU est occupé, relancez le Studio avec --cpu.'
                return self.send({'error':msg},503)
            finally:
                token=getattr(current,'token',None)
                if token in phases and not phases[token]['done']:emit('error','Traitement interrompu.',done=True)
    class StudioServer(ThreadingHTTPServer):
        # Wait for active handlers before closing the SQLite handles.
        daemon_threads=False
        block_on_close=True
        def server_close(self):
            super().server_close()
            with lock:
                try:docs.close()
                finally:accounts.close()
    try:
        srv=StudioServer(('127.0.0.1',port),H)
    except BaseException:
        try:docs.close()
        finally:accounts.close()
        raise
    srv.documents=docs;srv.accounts=accounts;return srv

def share_server(docs,port,bind):
    """No account, inference or history endpoints on the optional sharing listener."""
    class Public(BaseHTTPRequestHandler):
        timeout=30
        def log_message(self,*args):pass  # never log bearer tokens
        def do_GET(self):
            p=urlsplit(self.path).path;row=docs.public(p[3:]) if p.startswith('/s/') else docs.public_qr(p[3:]) if p.startswith('/q/') else None
            if row:
                body=row['pdf'];self.send_response(200);self.send_header('Content-Type','application/pdf');self.send_header('Content-Disposition',f'{"inline" if p.startswith("/q/") else "attachment"}; filename="{row["id"]}.pdf"')
            else:
                body='Lien expiré ou indisponible. Demandez un nouveau lien au vendeur.'.encode();self.send_response(410);self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(body)))
            try:self.end_headers();self.wfile.write(body)
            except (ConnectionError,TimeoutError):self.close_connection=True
    class ShareServer(ThreadingHTTPServer):
        daemon_threads=False
        block_on_close=True
    return ShareServer((bind,port),Public)

def main():
    p=argparse.ArgumentParser();p.add_argument('--demo',action='store_true');p.add_argument('--offline',action='store_true');p.add_argument('--port',type=int,default=8766);p.add_argument('--no-browser',action='store_true');p.add_argument('--share-lan',action='store_true',help='Expose uniquement les PDF partagés sur le réseau local');p.add_argument('--share-base',help='URL de partage, par exemple http://192.168.1.5:8767 ou URL HTTPS du tunnel');p.add_argument('--share-port',type=int,default=8767);p.add_argument('--prompt-original',action='store_true',help='Prompt historique (par défaut).');p.add_argument('--prompt-guided',action='store_true',help='Second essai guidé expérimental, désactivé par défaut.');p.add_argument('--reextract-all',action='store_true',help='Repasser même les précisions simples au modèle avec le brouillon JSON ; plus lent.');device_group=p.add_mutually_exclusive_group();device_group.add_argument('--cpu',action='store_true',help='Forcer le CPU, sans utiliser la VRAM.');device_group.add_argument('--gpu',action='store_true',help='Forcer CUDA, sans repli automatique.');p.add_argument('--cpu-threads',type=int,default=2);p.add_argument('--adapter');p.add_argument('--format',choices=['legacy','v5']);a=p.parse_args()
    if a.demo:
        from tests_metier import fixture
        extract=lambda q:(fixture(q),'EXTRACTION SIMULÉE');mode='simulation'
    else:
        from modele import LazyExtractor,select_device
        path,fmt=choose();path=Path(a.adapter) if a.adapter else path;fmt=a.format or fmt
        if not (path/'adapter_config.json').is_file():p.error('Adaptateur introuvable : '+str(path))
        if not 1<=a.cpu_threads<=32:p.error('--cpu-threads doit être compris entre 1 et 32.')
        device='cpu' if a.cpu else 'cuda' if a.gpu else 'auto'
        try:extract=LazyExtractor(path,fmt,a.offline,device,a.cpu_threads,studio_retry=a.prompt_guided and not a.prompt_original)
        except RuntimeError as e:p.error(str(e))
        mode=extract.display_mode
        print('Modèle:',path,fmt,'|',mode,'| sélection:',device,'| chargement à la première extraction',flush=True)
    if a.share_lan and not a.share_base:p.error('--share-lan exige --share-base avec l’adresse IPv4 du PC et le port de partage.')
    if a.share_base:
        u=urlsplit(a.share_base)
        if u.scheme not in ('http','https') or not u.netloc or u.path not in ('','/') or u.query or u.fragment or u.username or u.password:p.error('URL de partage invalide.')
    srv=make_server(extract,mode,a.port,share_base=a.share_base,reextract_all=a.reextract_all);public=None
    worker=None
    try:
        if a.share_base:
            public=share_server(srv.documents,a.share_port,'0.0.0.0' if a.share_lan else '127.0.0.1');worker=threading.Thread(target=public.serve_forever,daemon=True);worker.start();print('Partage PDF :',a.share_base,flush=True)
        url=f'http://127.0.0.1:{srv.server_port}/';print('Studio vocal :',url,flush=True)
        if not a.no_browser:webbrowser.open(url)
        srv.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        try:
            if public:
                if worker and worker.is_alive():public.shutdown()
                public.server_close()
                if worker and worker.ident is not None:worker.join()
        finally:srv.server_close()
if __name__=='__main__':main()
