import base64, io, json, tempfile, threading, unittest, urllib.request, urllib.error, http.cookiejar
from pathlib import Path
from PIL import Image
from studio import make_server,share_server
from tests_metier import fixture
from documents import Documents

class DocumentsTests(unittest.TestCase):
    def test_full_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/'accounts.db';srv=make_server(lambda q:(fixture(q),'simulation'),'simulation',0,db);now=[100000.0];srv.documents.clock=lambda:now[0]
            public=share_server(srv.documents,0,'127.0.0.1');threads=[threading.Thread(target=x.serve_forever,daemon=True) for x in (srv,public)]
            for t in threads:t.start()
            url=f'http://127.0.0.1:{srv.server_port}';pub=f'http://127.0.0.1:{public.server_port}'
            def browser():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            a,b=browser(),browser()
            def post(op,action,**kw):return json.load(op.open(urllib.request.Request(url+'/api/action',data=json.dumps(dict(action=action,**kw)).encode(),headers={'Content-Type':'application/json','X-Local-Request':'facturation'}),timeout=15))
            def denied(fn,code):
                with self.assertRaises(urllib.error.HTTPError) as ex:fn()
                self.assertEqual(ex.exception.code,code)
            try:
                logo=io.BytesIO();Image.new('RGB',(100,40),(21,91,73)).save(logo,'PNG');data='data:image/png;base64,'+base64.b64encode(logo.getvalue()).decode()
                post(a,'register',name='ETS Ivoire',password='password-test',logo=data);post(b,'register',name='Autre vendeur',password='password-test')
                # Reproduce the former lock: failed signup before saving a PDF.
                denied(lambda:post(b,'register',name='ets ivoire',password='password-test'),422)
                self.assertFalse(srv.accounts.db.in_transaction, 'Duplicate registration must release the write transaction')
                post(a,'reset',type='Reçu');post(a,'new',text='Monsieur Fofana a pris 4 téléphones à 200000 FCFA.');denied(lambda:post(a,'confirm',ack=True),422)
                self.assertEqual(json.load(a.open(url+'/api/history'))['documents'],[])
                for q in ['Ibrahim','Wave','prix total']:post(a,'reply',text=q)
                c=post(a,'confirm',ack=True)['confirmed'];id=c['reference'];p='/api/document/'+id
                pdf=a.open(url+p+'/pdf').read();self.assertTrue(pdf.startswith(b'%PDF-'));self.assertEqual(json.load(a.open(url+p+'/json'))['totaux']['total'],'200000');self.assertEqual(len(json.load(a.open(url+'/api/history'))['documents']),1)
                denied(lambda:b.open(url+p+'/pdf'),404);denied(lambda:post(b,'share',id=id),422)
                s1=post(a,'share',id=id);self.assertEqual(s1['expires'],now[0]+3600);token=s1['url'].split('/s/')[1];link=pub+'/s/'+token
                self.assertEqual(urllib.request.urlopen(link).read(),pdf);denied(lambda:urllib.request.urlopen(pub+'/api/history'),410)
                now[0]+=3599;self.assertEqual(urllib.request.urlopen(link).read(),pdf);now[0]+=1;denied(lambda:urllib.request.urlopen(link),410)
                s2=post(a,'share',id=id);link2=s2['url'];self.assertNotEqual(s1['url'],link2);self.assertEqual(urllib.request.urlopen(link2).read(),pdf)
                s3=post(a,'share',id=id);denied(lambda:urllib.request.urlopen(link2),410);post(a,'revoke',id=id);denied(lambda:urllib.request.urlopen(s3['url']),410)
                post(a,'logout');post(a,'login',name='ETS Ivoire',password='password-test');self.assertEqual(a.open(url+p+'/pdf').read(),pdf)
                other=Documents(db,clock=lambda:now[0]);self.assertEqual(other.get('ETS Ivoire',id)['pdf'],pdf);self.assertIsNone(other.get('Autre vendeur',id));other.close()
            finally:
                for x in (public,srv):x.shutdown();x.server_close()
                for t in threads:t.join()
                self.assertIsNone(srv.documents.db)
                self.assertIsNone(srv.accounts.db)
if __name__=='__main__':unittest.main(verbosity=2)
