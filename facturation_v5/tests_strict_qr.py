import copy, json, tempfile, threading, unittest, urllib.request, urllib.error, http.cookiejar, hashlib, sqlite3
from pathlib import Path
from unittest.mock import patch
from serveur import Workspace, validate
from studio import make_server, share_server
from documents import Documents, pdf_document
from tests_metier import fixture, candidate, art

class StrictTests(unittest.TestCase):
    def test_payment_and_name(self):
        q='[Type=Facture,Vendeur:Demo] Dubois Ça peut pas Nigou Ivan achète une chaise à 8000 FCFA.'
        raw=candidate('Dubois','Ça peut pas Nigou Ivan',[art('une chaise',1,pu=8000)])
        w=Workspace(lambda _: (raw,'simulation'),'simulation');s=w.new(q)
        self.assertIsNone(s['data']['client']['prenom']);self.assertIn('moyen_paiement',s['result']['infos_manquantes']);self.assertIn('prenom_client',s['result']['infos_manquantes'])
        self.assertEqual(s['data']['articles'][0]['produit'],'Chaise')
        self.assertEqual(s['data']['articles'][0]['quantite'],1)
        with self.assertRaises(ValueError):w.confirm(True)
        s=w.reply('Nigou Ivan');self.assertIn('moyen_paiement',s['result']['infos_manquantes'])
        s=w.reply('je ne sais pas');self.assertTrue(s['errors'])
        s=w.reply('Wave');self.assertFalse(s['errors']);self.assertEqual(s['totals']['total'],'8000')
        self.assertEqual(w.confirm(True)['confirmed']['document']['moyen_paiement'],'Wave')
    def test_form_required(self):
        w=Workspace(lambda q:(fixture(q),'simulation'),'simulation');s=w.new('[Type=Facture,Vendeur:Q] Koné Ibrahim achète 5 sacs de ciment à 4500 FCFA l’unité.')
        self.assertIn('moyen_paiement',s['result']['infos_manquantes']);d=copy.deepcopy(s['data']);self.assertTrue(w.edit(d,True)['form_errors']);d['moyen_paiement']='Wave';d['client']['prenom']='Ça peut pas Ivan';self.assertTrue(w.edit(d,True)['form_errors']);d['client']['prenom']='Ibrahim';self.assertFalse(w.edit(d,True)['errors'])
        s=w.confirm(True)['confirmed']
        with tempfile.TemporaryDirectory() as tmp:
            docs=Documents(Path(tmp)/'db');
            try:
                bad=copy.deepcopy(s);bad['document']['moyen_paiement']=None
                with self.assertRaises(ValueError):docs.save('Q',bad,None)
                bad=copy.deepcopy(s);bad['totaux']['total']='1'
                with self.assertRaises(ValueError):docs.save('Q',bad,None)
                self.assertEqual(docs.list('Q'),[])
            finally:docs.close()
    def test_qr_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'db';srv=make_server(lambda q:(fixture(q),'simulation'),'simulation',0,db);pub=share_server(srv.documents,0,'127.0.0.1');now=[100000.];srv.documents.clock=lambda:now[0]
            threads=[threading.Thread(target=x.serve_forever,daemon=True) for x in (srv,pub)]
            for t in threads:t.start()
            url=f'http://127.0.0.1:{srv.server_port}';public=f'http://127.0.0.1:{pub.server_port}';op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            def post(action,**kw):return json.load(op.open(urllib.request.Request(url+'/api/action',data=json.dumps(dict(action=action,**kw)).encode(),headers={'Content-Type':'application/json','X-Local-Request':'facturation'}),timeout=10))
            def denied(link):
                with self.assertRaises(urllib.error.HTTPError) as e:urllib.request.urlopen(link)
                self.assertEqual(e.exception.code,410)
            qr=[]
            def capture(c,logo=None,qr_url=None):qr.append(qr_url);return pdf_document(c,logo,qr_url)
            try:
                post('register',name='QI',password='password-test');post('new',text='Koné Ibrahim achète 5 sacs de ciment à 4500 FCFA l’unité.')
                with self.assertRaises(urllib.error.HTTPError) as e:post('confirm',ack=True)
                self.assertEqual(e.exception.code,422);post('reply',text='Wave')
                with patch('documents.pdf_document',side_effect=capture):c=post('confirm',ack=True)['confirmed']
                id=c['reference'];self.assertTrue(qr[0].startswith(url+'/q/'));token=qr[0].split('/q/')[1];link=public+'/q/'+token;pdf=op.open(url+'/api/document/'+id+'/pdf').read()
                self.assertEqual(urllib.request.urlopen(link).read(),pdf);self.assertEqual(srv.documents.get('QI',id)['qr_hash'],hashlib.sha256(token.encode()).hexdigest())
                s1=post('share',id=id);now[0]+=3600;denied(link);denied(s1['url']);s2=post('share',id=id);self.assertEqual(urllib.request.urlopen(link).read(),pdf);denied(s1['url']);self.assertEqual(urllib.request.urlopen(s2['url']).read(),pdf);post('revoke',id=id);denied(link);denied(s2['url']);self.assertEqual(op.open(url+'/api/document/'+id+'/pdf').read(),pdf)
            finally:
                for x in (pub,srv):x.shutdown();x.server_close()
                for t in threads:t.join()
    def test_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'db';con=sqlite3.connect(path);con.execute('CREATE TABLE documents (id TEXT PRIMARY KEY, owner TEXT NOT NULL COLLATE NOCASE, created REAL NOT NULL, payload TEXT NOT NULL, pdf BLOB NOT NULL, share_hash TEXT UNIQUE, expires REAL)');con.execute('INSERT INTO documents VALUES(?,?,?,?,?,?,?)',('old','Q',0,'{}',b'old pdf',None,None));con.commit();con.close()
            docs=Documents(path)
            try:self.assertEqual(docs.get('Q','old')['pdf'],b'old pdf');self.assertIsNone(docs.get('Q','old')['qr_hash'])
            finally:docs.close()
if __name__=='__main__':unittest.main(verbosity=2)
