"""Immutable confirmed documents, private history and rotating bearer links."""
import base64, hashlib, io, json, re, secrets, sqlite3, threading, time, unicodedata
from datetime import date
from xml.sax.saxutils import escape
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, KeepTogether
from PIL import Image as PILImage
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from decimal import Decimal
from urllib.parse import urlsplit
from serveur import validate, PAY

TTL=3600

def search_key(value):
    text=unicodedata.normalize('NFKD',str(value or '').casefold())
    return ' '.join(re.sub(r"[^\w]+",' ',''.join(c for c in text if not unicodedata.combining(c))).split())

def archive_filters(params):
    allowed={'q','nom','prenom','type','from','to','sort','page','size','devise','share'}
    if set(params)-allowed or any(len(v)!=1 for v in params.values()):raise ValueError('Filtres inconnus ou répétés.')
    f={k:v[0].strip() for k,v in params.items()}
    for k in ('q','nom','prenom'):
        if len(f.get(k,''))>120:raise ValueError('Recherche limitée à 120 caractères.')
        if f.get(k) and not search_key(f[k]):raise ValueError('Saisissez au moins une lettre ou un chiffre pour rechercher.')
    for k in ('from','to'):
        v=f.get(k,'')
        if v:
            try:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v):raise ValueError()
                date.fromisoformat(v)
            except ValueError:raise ValueError('Date invalide (AAAA-MM-JJ).')
    if f.get('from') and f.get('to') and f['from']>f['to']:raise ValueError('La date de début doit précéder ou égaler la date de fin.')
    for k,values in [('type',('','Facture','Reçu')),('devise',('','FCFA','EUR','USD')),('share',('','active','inactive')),('sort',('recent','oldest','name'))]:
        if f.get(k,'recent' if k=='sort' else '') not in values:raise ValueError('Filtre invalide : '+k)
    try:
        f['page']=int(f.get('page','1'));f['size']=int(f.get('size','10'))
        if not 1<=f['page']<=1000000 or f['size'] not in (10,25,50):raise ValueError()
    except ValueError:raise ValueError('Pagination invalide (10, 25 ou 50 documents par page).')
    return f


def pdf_document(c,logo=None,qr_url=None):
    out=io.BytesIO(); styles=getSampleStyleSheet(); ink=colors.HexColor('#183a32'); green=colors.HexColor('#155b49'); gray=colors.HexColor('#65736f'); pale=colors.HexColor('#eff5f1'); line=colors.HexColor('#dce5df')
    for name, font, size, leading, color in [('MetaF','Helvetica',9,13,gray),('TitleF','Helvetica-Bold',29,34,ink),('CellF','Helvetica',10,14,ink),('HeadF','Helvetica-Bold',9,13,colors.white),('BoldF','Helvetica-Bold',11,15,ink),('TotalF','Helvetica-Bold',17,22,colors.white),('SmallF','Helvetica',8,11,gray)]:
        styles.add(ParagraphStyle(name=name,fontName=font,fontSize=size,leading=leading,textColor=color,splitLongWords=True))
    def p(t,style='CellF'):return Paragraph(escape(str(t)),styles[style])
    def fmt(n):
        if n is None:return '—'
        z=Decimal(str(n)); ss=format(z,'f'); a,_,b=ss.partition('.'); b=b.rstrip('0'); return f'{int(a):,}'.replace(',',' ')+(','+b if b else '')
    d=c['document'];t=c['totaux'];cur=t['devise'];story=[]; width=A4[0]-96
    left=[p('FACTURATION  /  STUDIO VOCAL','MetaF'),Spacer(1,7),p(d['type_document'].upper(),'TitleF'),Spacer(1,6),p(c['reference']+'  |  '+c['date'],'MetaF')]
    right=[]
    if logo:
        raw=base64.b64decode(logo.split(',',1)[1]);im=PILImage.open(io.BytesIO(raw));im.thumbnail((800,400));buf=io.BytesIO();im.convert('RGB').save(buf,format='PNG');buf.seek(0);w,h=im.size;scale=min(104/w,58/h);right.append(Image(buf,width=w*scale,height=h*scale))
    else:right.append(p('DOCUMENT DE VENTE','MetaF'))
    header=Table([[left,right]],colWidths=[width-132,132]);header.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(1,0),(1,0),'RIGHT'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0),('LINEBELOW',(0,0),(-1,-1),1.1,green),('BOTTOMPADDING',(0,0),(-1,-1),15)]));story.extend([header,Spacer(1,19)])
    parties=Table([[[p('ÉMETTEUR','MetaF'),Spacer(1,4),p(d['nom_vendeur'],'BoldF')],[p('CLIENT','MetaF'),Spacer(1,4),p(d['client']['nom']+' '+d['client']['prenom'],'BoldF')]]],colWidths=[width/2]*2)
    parties.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),pale),('VALIGN',(0,0),(-1,-1),'TOP'),('TOPPADDING',(0,0),(-1,-1),12),('BOTTOMPADDING',(0,0),(-1,-1),12),('LEFTPADDING',(0,0),(-1,-1),12)]));story.extend([parties,Spacer(1,22)])
    rows=[[p(x,'HeadF') for x in ('Désignation','Qté','Unité','Prix / nature','Montant')]]
    for i,a in enumerate(d['articles']):
        uni=a['prix_unitaire'] is not None;price=a['prix_unitaire'] if uni else a['prix_total_ligne'];rows.append([p(a['produit']),p(fmt(a['quantite'])),p(a['unite']),p(fmt(price)+' '+cur+' / '+('unitaire' if uni else 'global')),p(fmt(c['lignes_totaux'][i])+' '+cur)])
    table=Table(rows,colWidths=[width-352,42,55,130,125],repeatRows=1,hAlign='LEFT');table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),green),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,pale]),('VALIGN',(0,0),(-1,-1),'TOP'),('BOTTOMPADDING',(0,0),(-1,-1),10),('TOPPADDING',(0,0),(-1,-1),10),('LINEBELOW',(0,1),(-1,-1),.4,line)]));story.extend([table,Spacer(1,20)])
    totalrows=[[p('Sous-total'),p(fmt(t['sous_total'])+' '+cur)],[p('Remise ('+fmt(d['remise_pourcent'])+' %)'),p(fmt(t['remise'])+' '+cur)],[p('TVA ('+fmt(d['tva_pourcent'])+' %)'),p(fmt(t['tva'])+' '+cur)],[p('TOTAL','HeadF'),p(fmt(t['total'])+' '+cur,'TotalF')]]
    totals=Table(totalrows,colWidths=[105,155],hAlign='RIGHT');totals.setStyle(TableStyle([('BACKGROUND',(0,-1),(-1,-1),green),('LINEABOVE',(0,-1),(-1,-1),.5,green),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]))
    notes=[p('MODE DE RÈGLEMENT','MetaF'),Spacer(1,4),p(d['moyen_paiement'],'BoldF')]
    if d.get('conditions_paiement'):notes += [Spacer(1,8),p('Conditions : '+d['conditions_paiement'])]
    if qr_url:
        q=QrCodeWidget(qr_url,barBorder=4);x0,y0,x1,y1=q.getBounds();size=91;drawing=Drawing(size,size,transform=[size/(x1-x0),0,0,size/(y1-y0),-x0*size/(x1-x0),-y0*size/(y1-y0)]);drawing.add(q)
        notes += [Spacer(1,12),drawing,p('Scannez pour consulter le PDF.','SmallF'),p('Accès temporaire : 1 h, renouvelable par le vendeur.','SmallF')]
    block=Table([[notes,totals]],colWidths=[width-268,268]);block.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('LEFTPADDING',(0,0),(-1,-1),0),('RIGHTPADDING',(0,0),(-1,-1),0)]));story.extend([KeepTogether([block,Spacer(1,17),p(c['mention'],'SmallF')])])
    def footer(canvas,doc):
        canvas.setStrokeColor(line);canvas.line(48,42,A4[0]-48,42);canvas.setFont('Helvetica',8);canvas.setFillColor(gray);canvas.drawString(48,28,'Facturation Studio Vocal  •  '+c['reference']);canvas.drawRightString(A4[0]-48,28,str(doc.page))
    SimpleDocTemplate(out,pagesize=A4,leftMargin=48,rightMargin=48,topMargin=43,bottomMargin=56,title=f"{d['type_document']} {c['reference']}").build(story,onFirstPage=footer,onLaterPages=footer)
    return out.getvalue()

def check_confirmed(c,owner):
    d=c.get('document') or {}
    if d.get('statut')!='complet' or d.get('nom_vendeur')!=owner:raise ValueError('Document non complet ou vendeur incohérent.')
    internal={k:v for k,v in d.items() if k!='articles'}; internal['articles']=[]
    for a in d.get('articles',[]):
        u,g=a.get('prix_unitaire'),a.get('prix_total_ligne')
        if (u is None)==(g is None):raise ValueError('Prix unitaire ou global exclusif requis.')
        internal['articles'].append({**a,'prix':{'montant':u if u is not None else g,'nature':'unitaire' if u is not None else 'global','devise':d.get('devise')}})
    errors=validate(internal)
    if errors:raise ValueError('Document refusé : '+errors[0]['message'])
    # Independent last gate: verify amounts against the confirmed lines, not model arithmetic.
    lines=[Decimal(str(a['prix']['montant']))*(Decimal(str(a['quantite'])) if a['prix']['nature']=='unitaire' else 1) for a in internal['articles']]
    subtotal=sum(lines);discount=subtotal*Decimal(str(d['remise_pourcent']))/100;tax=(subtotal-discount)*Decimal(str(d['tva_pourcent']))/100
    expected={'sous_total':subtotal,'remise':discount,'tva':tax,'total':subtotal-discount+tax}
    try:
        if c['totaux']['devise']!=d['devise'] or [Decimal(str(x)) for x in c['lignes_totaux']]!=lines or any(Decimal(str(c['totaux'][k]))!=v for k,v in expected.items()):raise ValueError('Montants incohérents.')
    except (KeyError,TypeError,ArithmeticError):raise ValueError('Montants incohérents.')

class Documents:
    def __init__(self,path,clock=time.time):
        self.db=sqlite3.connect(path,timeout=8,check_same_thread=False);self.db.row_factory=sqlite3.Row;self.lock=threading.RLock();self.clock=clock
        self.db.execute("PRAGMA busy_timeout=8000")
        self.db.create_function("search_key",1,search_key,deterministic=True)
        with self.db:
            self.db.execute('CREATE TABLE IF NOT EXISTS documents (id TEXT PRIMARY KEY, owner TEXT NOT NULL COLLATE NOCASE, created REAL NOT NULL, payload TEXT NOT NULL, pdf BLOB NOT NULL, share_hash TEXT UNIQUE, expires REAL)')
            self.db.execute('CREATE INDEX IF NOT EXISTS documents_owner ON documents(owner,created)')
            if 'qr_hash' not in {r[1] for r in self.db.execute('PRAGMA table_info(documents)')}:self.db.execute('ALTER TABLE documents ADD COLUMN qr_hash TEXT')
            self.db.execute('CREATE UNIQUE INDEX IF NOT EXISTS documents_qr ON documents(qr_hash)')
    def close(self):
        with self.lock:
            if self.db is not None:
                self.db.close();self.db=None
    def save(self,owner,c,logo,qr_base=None):
        check_confirmed(c,owner)
        id=c['reference'];payload=json.dumps(c,ensure_ascii=False,allow_nan=False)
        with self.lock,self.db:
            old=self.db.execute('SELECT owner,payload FROM documents WHERE id=?',(id,)).fetchone()
            if old:
                if old['owner'].casefold()!=owner.casefold() or old['payload']!=payload:raise ValueError('Référence déjà utilisée.')
                return id
            qr=secrets.token_urlsafe(32) if qr_base else None
            pdf=pdf_document(c,logo,qr_base.rstrip('/')+'/q/'+qr if qr else None)
            now=self.clock();self.db.execute('INSERT INTO documents(id,owner,created,payload,pdf,qr_hash,expires) VALUES(?,?,?,?,?,?,?)',(id,owner,now,payload,pdf,hashlib.sha256(qr.encode()).hexdigest() if qr else None,now+TTL if qr else None));return id
    def list(self,owner):
        with self.lock:
            rows=self.db.execute('SELECT id,payload,created,expires FROM documents WHERE owner=? ORDER BY created DESC',(owner,)).fetchall();now=self.clock();out=[]
            for r in rows:
                c=json.loads(r['payload']);d=c['document'];out.append({'id':r['id'],'date':c['date'],'type':d['type_document'],'client':d['client']['nom']+' '+d['client']['prenom'],'total':c['totaux']['total'],'devise':c['totaux']['devise'],'expires':r['expires'],'share_active':bool(r['expires'] and r['expires']>now)})
            return out
    def archive(self,owner,params):
        f=archive_filters(params); now=self.clock()
        # Only owner-scoped metadata is searched; PDF blobs and bearer hashes never leave SQLite.
        cols={k:"json_extract(payload,'"+v+"')" for k,v in {'nom':'$.document.client.nom','prenom':'$.document.client.prenom','date':'$.date','type':'$.document.type_document','devise':'$.totaux.devise','total':'$.totaux.total'}.items()}
        clauses=['owner=?']; args=[owner]
        for key in ('nom','prenom'):
            for word in search_key(f.get(key)).split():
                clauses.append(f'instr(search_key({cols[key]}),?)>0');args.append(word)
        combined="search_key(coalesce("+cols['nom']+",'')||' '||coalesce("+cols['prenom']+",'')||' '||id)"
        for word in search_key(f.get('q')).split():
            clauses.append(f'instr({combined},?)>0');args.append(word)
        for key in ('type','devise'):
            if f.get(key):clauses.append(cols[key]+'=?');args.append(f[key])
        for key,op in [('from','>='),('to','<=')]:
            if f.get(key):clauses.append(cols['date']+op+'?');args.append(f[key])
        if f.get('share'):
            clauses.append('expires>?' if f['share']=='active' else '(expires IS NULL OR expires<=?)');args.append(now)
        where=' AND '.join(clauses)
        order={'recent':cols['date']+' DESC, created DESC, id DESC','oldest':cols['date']+' ASC, created ASC, id ASC','name':'search_key('+cols['nom']+'), search_key('+cols['prenom']+'), created DESC, id DESC'}[f.get('sort','recent')]
        fields=','.join(v+' AS '+k for k,v in cols.items())
        with self.lock,self.db:
            # Snapshot count and page together, including across other SQLite connections.
            self.db.execute('BEGIN')
            total=self.db.execute('SELECT count(*) FROM documents WHERE '+where,args).fetchone()[0]
            pages=max(1,(total+f['size']-1)//f['size']);page=min(f['page'],pages)
            rows=self.db.execute('SELECT id,expires,'+fields+' FROM documents WHERE '+where+' ORDER BY '+order+' LIMIT ? OFFSET ?',args+[f['size'],(page-1)*f['size']]).fetchall()
        result=[]
        for r in rows:
            d=dict(r);d['client']=d['nom']+' '+d['prenom'];d['share_active']=bool(d['expires'] and d['expires']>now);result.append(d)
        return {'documents':result,'total':total,'page':page,'pages':pages,'size':f['size']}
    def get(self,owner,id):
        with self.lock:return self.db.execute('SELECT * FROM documents WHERE owner=? AND id=?',(owner,id)).fetchone()
    def share(self,owner,id):
        token=secrets.token_urlsafe(32); expires=self.clock()+TTL
        with self.lock,self.db:
            r=self.db.execute('UPDATE documents SET share_hash=?,expires=? WHERE owner=? AND id=?',(hashlib.sha256(token.encode()).hexdigest(),expires,owner,id))
            if r.rowcount!=1:raise ValueError('Document introuvable.')
        return token,expires
    def revoke(self,owner,id):
        with self.lock,self.db:
            if self.db.execute('UPDATE documents SET share_hash=NULL,expires=NULL WHERE owner=? AND id=?',(owner,id)).rowcount!=1:raise ValueError('Document introuvable.')
    def public(self,token):
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):return None
        with self.lock:return self.db.execute('SELECT id,pdf FROM documents WHERE share_hash=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),self.clock())).fetchone()

    def public_qr(self,token):
        if not re.fullmatch(r'[A-Za-z0-9_-]{43}',token):return None
        with self.lock:return self.db.execute('SELECT id,pdf FROM documents WHERE qr_hash=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),self.clock())).fetchone()
