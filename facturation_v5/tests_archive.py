"""Archive API and disconnected-browser regression tests; no real model required."""
import copy, http.cookiejar, io, json, tempfile, threading, unittest, urllib.request, urllib.error
from pathlib import Path
from urllib.parse import urlencode
from studio import make_server
from tests_metier import fixture

class ArchiveTests(unittest.TestCase):
    def test_archive_and_disconnect(self):
        with tempfile.TemporaryDirectory() as tmp:
            srv=make_server(lambda q:(fixture(q),'simulation'),'simulation',0,Path(tmp)/'accounts.db')
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start();url=f'http://127.0.0.1:{srv.server_port}'
            def browser():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            a,b,anon=browser(),browser(),browser()
            def post(op,action,**kw):return json.load(op.open(urllib.request.Request(url+'/api/action',data=json.dumps(dict(action=action,**kw)).encode(),headers={'Content-Type':'application/json','X-Local-Request':'facturation'}),timeout=15))
            def search(op=a,**kw):return json.load(op.open(url+'/api/archive?'+urlencode(kw),timeout=15))
            def denied(call,code):
                with self.assertRaises(urllib.error.HTTPError) as ex:call()
                self.assertEqual(ex.exception.code,code)
            try:
                self.assertIn('Mes documents',a.open(url+'/documents').read().decode());denied(lambda:search(anon),401)
                for path in ('archive.js','archive.css'):self.assertEqual(a.open(url+'/'+path).status,200)
                post(a,'register',name='ETS Ivoire',password='password-test');post(b,'register',name='Autre vendeur',password='password-test')
                self.assertEqual(search()['total'],0)
                post(a,'reset',type='Reçu');post(a,'new',text='Monsieur Fofana a pris 4 téléphones à 200000 FCFA.');
                for x in ['Ibrahim','Wave','prix total']:post(a,'reply',text=x)
                c=post(a,'confirm',ack=True)['confirmed'];original=c['reference'];pdf=srv.documents.get('ETS Ivoire',original)['pdf']
                # Insert legitimate confirmed copies with controlled dates, names and types, including old records.
                for i in range(23):
                    x=copy.deepcopy(c);x['reference']=f'DEMO-ARCH{i:04d}';x['date']=f'2026-11-{i+1:02d}';x['document']['client']={'nom':'Koné' if i%2==0 else "N’Guessan",'prenom':'Ibrahim' if i%3==0 else 'Amara'};x['document']['type_document']='Facture' if i%2==0 else 'Reçu';srv.documents.save('ETS Ivoire',x,None)
                x=copy.deepcopy(c);x['reference']='DEMO-PRIVATE';x['document']['nom_vendeur']='Autre vendeur';srv.documents.save('Autre vendeur',x,None)
                self.assertEqual(search()['total'],24);self.assertEqual(len(search()['documents']),10);self.assertEqual(search(page=3)['page'],3);self.assertEqual(len(search(page=3)['documents']),4);self.assertEqual(search(page=100)['page'],3)
                pages=[search(page=i)['documents'] for i in (1,2,3)];self.assertEqual(len({d['id'] for p in pages for d in p}),24)
                self.assertEqual(search(q='IBRAHIM kone')['total'],4);self.assertEqual(search(nom='KONE',prenom='ibrahim')['total'],4);self.assertEqual(search(q="n'guessan")['total'],11)
                self.assertEqual(search(q='demo arch0000')['total'],1);self.assertEqual(search(**{'from':'2026-11-01','to':'2026-11-01'})['total'],1)
                self.assertEqual(search(type='Facture')['total'],12);self.assertEqual(search(type='Reçu')['total'],12);self.assertEqual(search(devise='EUR')['total'],0)
                self.assertEqual(search(sort='oldest')['documents'][0]['id'],'DEMO-ARCH0000');self.assertEqual(search(size=25)['pages'],1)
                self.assertEqual(search(q='nonexistent')['total'],0);self.assertEqual(search(q="' OR 1=1 --")['total'],0)
                for kw in ({'from':'2026-02-30'},{'from':'2026-12-01','to':'2026-11-01'},{'size':10000},{'page':0},{'sort':'DROP TABLE'},{'owner':'Autre vendeur'}):denied(lambda:search(**kw),422)
                denied(lambda:a.open(url+'/api/archive?page=1&page=2'),422)
                self.assertEqual(search(b)['total'],1);self.assertEqual(search(q='PRIVATE')['total'],0);denied(lambda:a.open(url+'/api/document/DEMO-PRIVATE/pdf'),404);denied(lambda:post(a,'share',id='DEMO-PRIVATE'),422)
                self.assertNotIn('pdf',search()['documents'][0]);self.assertNotIn('qr_hash',search()['documents'][0]);self.assertNotIn('share_hash',search()['documents'][0]);self.assertEqual(srv.documents.get('ETS Ivoire',original)['pdf'],pdf)
                link=post(a,'share',id=original);self.assertEqual(search(share='active')['total'],1) # original only (copies have no QR)
                post(a,'revoke',id=original);self.assertEqual(search(share='active')['total'],0);denied(lambda:urllib.request.urlopen(link['url']),410)
                # Browser disconnection during a response must never raise or send a second response.
                class ClosedSocket:
                    def write(self,data):raise ConnectionAbortedError(10053,'simulated Windows browser disconnect')
                h=object.__new__(srv.RequestHandlerClass);h.wfile=ClosedSocket();h.request_version='HTTP/1.1';h.command='GET';h.requestline='GET / HTTP/1.1';h.close_connection=False
                h.send({'ok':True});self.assertTrue(h.close_connection);self.assertEqual(search()['total'],24)
                post(a,'logout');denied(lambda:search(a),401);post(a,'login',name='ETS Ivoire',password='password-test');self.assertEqual(search()['total'],24)
            finally:srv.shutdown();srv.server_close();thread.join()
if __name__=='__main__':unittest.main(verbosity=2)
