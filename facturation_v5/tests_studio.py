import json, tempfile, threading, unittest, urllib.request, urllib.error, http.cookiejar, sqlite3
from pathlib import Path
from studio import make_server, Accounts
from tests_metier import fixture
class StudioTests(unittest.TestCase):
    def test_duplicate_registration_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'accounts.db';accounts=Accounts(path)
            other=sqlite3.connect(path,timeout=.1)
            try:
                accounts.register('Vendeur Test','password-test')
                with self.assertRaises(ValueError):accounts.register('vendeur test','password-test')
                self.assertFalse(accounts.db.in_transaction)
                with other:other.execute('CREATE TABLE write_probe (n INTEGER)')
                self.assertEqual(accounts.login('Vendeur Test','password-test')['name'],'Vendeur Test')
            finally:other.close();accounts.close()
    def test_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            srv=make_server(lambda q:(fixture(q),'simulation'),'simulation',0,Path(tmp)/'accounts.db');t=threading.Thread(target=srv.serve_forever,daemon=True);t.start();url=f'http://127.0.0.1:{srv.server_port}'
            def browser():return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
            a,b=browser(),browser()
            def post(op,action,**kw):return json.load(op.open(urllib.request.Request(url+'/api/action',data=json.dumps(dict(action=action,**kw)).encode(),headers={'Content-Type':'application/json','X-Local-Request':'facturation'}),timeout=10))
            try:
                self.assertIsNone(json.load(a.open(url+'/api/state'))['profile'])
                with self.assertRaises(urllib.error.HTTPError) as e:post(a,'new',text='test')
                self.assertEqual(e.exception.code,401)
                post(a,'register',name='ETS Ivoire',password='password-test');post(b,'register',name='Autre vendeur',password='password-test')
                post(a,'reset',type='Reçu');s=post(a,'new',text='Monsieur Fofana a pris 4 téléphones à 200000 FCFA.');self.assertEqual(s['data']['nom_vendeur'],'ETS Ivoire');self.assertTrue(s['errors'])
                self.assertFalse(json.load(b.open(url+'/api/state'))['active'])
                with self.assertRaises(urllib.error.HTTPError):post(a,'confirm',ack=True)
                for q in ['Ibrahim','Wave','prix total']:s=post(a,'reply',text=q)
                self.assertEqual(s['totals']['total'],'200000');post(a,'confirm',ack=True);self.assertEqual(json.load(a.open(url+'/api/export'))['totaux']['total'],'200000')
                with self.assertRaises(urllib.error.HTTPError):b.open(url+'/api/export')
                post(a,'logout');self.assertIsNone(json.load(a.open(url+'/api/state'))['profile']);post(a,'login',name='ETS Ivoire',password='password-test')
                self.assertEqual(json.load(a.open(url+'/api/state'))['profile']['name'],'ETS Ivoire')
                self.assertNotIn(b'password-test',(Path(tmp)/'accounts.db').read_bytes())
            finally:
                srv.shutdown();srv.server_close();t.join()
                self.assertIsNone(srv.accounts.db)
                self.assertIsNone(srv.documents.db)
                srv.server_close()
if __name__=='__main__':unittest.main(verbosity=2)
