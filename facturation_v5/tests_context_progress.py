"""Tests du contexte cumulatif et de la progression HTTP ; extractions simulées."""
import copy, tempfile, threading, json, unittest, urllib.request, urllib.error, http.cookiejar
from pathlib import Path
from serveur import Workspace
from metier import Session
from tests_metier import candidate, art
from studio import make_server

class ContextTests(unittest.TestCase):
    def test_vehicle_car_and_de_francs(self):
        q='[Type=Facture,Vendeur:Quincaillerie Super] Le tour et lui est passé à la boutique et a acheté une voiture à 1000000 de francs CFA en espèces.'
        w=Workspace(lambda q:(candidate('Le Tour','et lui',[art('Véhicule',1,pu=1000000)]),'sim'),'simulation')
        s=w.new(q);a=s['data']['articles'][0]
        self.assertEqual((a['produit'],a['quantite'],a['prix']['montant'],a['prix']['nature']),('Voiture',1,1000000,'unitaire'))
        self.assertEqual(s['data']['moyen_paiement'],'Espèces')
        self.assertEqual(s['result']['infos_manquantes'],['prenom_client'])
    def test_generic_vehicle_not_specialized_without_proof(self):
        q='[Type=Facture,Vendeur:Q] Koné Ibrahim achète une voiture à 1000000 FCFA et une moto à 200000 FCFA. Wave.'
        s=Session(require_payment=True);s.start(q,candidate('Koné','Ibrahim',[art('Véhicule',1,pu=1000000)]))
        self.assertNotIn(0,s.product_verified);self.assertTrue(s.tasks());self.assertIsNone(s.totals())
    def test_history_and_contextual_reply(self):
        initial='[Type=Facture,Vendeur:Q] Monsieur Dubois achète une chaise à 8000 FCFA.'
        calls=[]
        def extract(q):
            calls.append(q)
            return candidate('Dubois',None if len(calls)==1 else 'Ivan',[art('Chaise',1,pu=8000)],pay='Wave' if len(calls)>1 else None),'sim'
        w=Workspace(extract,'simulation');w.new(initial)
        s=w.reply('Wave');self.assertEqual(len(calls),1);self.assertEqual(s['data']['moyen_paiement'],'Wave')
        s=w.reply('Ça peut pas Nigou Ivan');self.assertIsNone(s['data']['client']['prenom']);self.assertEqual(len(calls),1)
        s=w.reply('Le client s’appelle Dubois Ivan. Il a payé par Wave.')
        self.assertEqual(len(calls),2);self.assertNotIn(initial,calls[1]);self.assertIn('brouillon',calls[1]);self.assertIn('Wave',calls[1]);self.assertNotIn('Nigou',calls[1]);self.assertIn('Dubois Ivan',calls[1]);self.assertFalse(s['errors'],s);self.assertEqual(s['totals']['total'],'8000')
    def test_contextual_recovery_and_no_price_override(self):
        q='[Type=Facture,Vendeur:Q] Dubois Ivan achète une chaise à 8000 FCFA.'
        calls=[]
        def extract(text):
            calls.append(text)
            return candidate('Dubois','Ivan',[art('Chaise',1,pu=8000 if len(calls)==1 else 9000)],pay='Wave'),'sim'
        w=Workspace(extract,'simulation');w.new(q)
        s=w.reply('Il a payé par Wave et il a acheté une chaise à 9000 FCFA.')
        self.assertEqual(len(calls),2);self.assertEqual(s['data']['articles'][0]['prix']['montant'],8000);self.assertIsNone(s['data']['moyen_paiement']);self.assertEqual(w.accepted,[])
    def test_reextract_all_preserves_direct_reply(self):
        calls=[]
        def extract(text):
            calls.append(text)
            return candidate('Dubois',None,[art('Chaise',1,pu=8000)],pay=None),'sim'
        w=Workspace(extract,'simulation',reextract_all=True)
        w.new('[Type=Facture,Vendeur:Q] Dubois achète une chaise à 8000 FCFA.')
        s=w.reply('Ivan');self.assertEqual(s['data']['client']['prenom'],'Ivan');self.assertEqual(len(calls),2)
        s=w.reply('Wave');self.assertEqual(s['data']['moyen_paiement'],'Wave');self.assertEqual(len(calls),3);self.assertIn('Ivan',calls[2]);self.assertFalse(s['errors'],s)

    def test_long_json_memory_with_unreliable_model(self):
        calls=[]
        original='[Type=Facture,Vendeur:Q] Dubois achète chaise et table.'
        def extract(q):
            calls.append(q)
            # Simulated model continually forgets the previously accepted answers.
            return candidate('Dubois',None,[art('Chaise',None),art('Table',None)]),'sim'
        w=Workspace(extract,'simulation',reextract_all=True);w.new(original)
        for answer in ['Ivan','FCFA','Wave','2','8000 FCFA unitaire','3','12000 FCFA unitaire']:
            s=w.reply(answer)
        self.assertEqual(len(calls),8)
        self.assertFalse(s['errors'],s);self.assertEqual(s['totals']['total'],'52000')
        for text in calls[1:]:
            self.assertNotIn(original,text)
            payload=json.loads(text.splitlines()[-1]);self.assertIn('brouillon',payload)
            self.assertNotIn('Précision du client',text)
        last=json.loads(calls[-1].splitlines()[-1]);d=last['brouillon']
        self.assertEqual(d['client'],{'nom':'Dubois','prenom':'Ivan'})
        self.assertEqual(d['moyen_paiement'],'Wave');self.assertEqual(d['devise'],'FCFA')
        self.assertEqual(d['articles'][0]['prix']['montant'],8000)
        self.assertEqual(d['articles'][1]['quantite'],3)
        self.assertEqual(last['nouvelle_precision'],'12000 FCFA unitaire')
    def test_memory_masks_unverified_proposals(self):
        from dialogue import context_snapshot, contextual_text
        w=Workspace(lambda q:(candidate('Dubois','Faux',[art('Article 1',99,pu=99999)]),'sim'),'simulation')
        w.new('[Type=Facture,Vendeur:Q] Client Dubois.')
        data=context_snapshot(w.session);a=data['brouillon']['articles'][0]
        self.assertIsNone(a['produit']);self.assertIsNone(a['quantite']);self.assertIsNone(a['prix']['montant']);self.assertIsNone(data['brouillon']['client']['prenom'])
        text=contextual_text(w.session,'Texte avec "guillemets" et \nretour','test',w.original)
        payload=json.loads(text.splitlines()[-1]);self.assertEqual(payload['nouvelle_precision'],'Texte avec "guillemets" et \nretour')
        self.assertNotIn('99999',text)

class ProgressTests(unittest.TestCase):
    def test_live_and_completed_events(self):
        started=threading.Event();release=threading.Event()
        class Mock:
            progress=None
            def __call__(self,q):
                if self.progress:self.progress('extraction','Analyse simulée des tokens',tokens=32)
                started.set();release.wait(5)
                return candidate('Dubois','Ivan',[art('Chaise',1,pu=8000)]),'sim'
        with tempfile.TemporaryDirectory() as tmp:
            srv=make_server(Mock(),'simulation',0,Path(tmp)/'accounts.db')
            worker=threading.Thread(target=srv.serve_forever,daemon=True);worker.start();url=f'http://127.0.0.1:{srv.server_port}'
            jar=http.cookiejar.CookieJar();op=urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
            def post(action,**kw):
                return json.load(op.open(urllib.request.Request(url+'/api/action',data=json.dumps(dict(action=action,**kw)).encode(),headers={'Content-Type':'application/json','X-Local-Request':'facturation'}),timeout=10))
            res=[];errs=[]
            def run():
                try:res.append(post('new',text='Dubois Ivan achète une chaise à 8000 FCFA. Paiement Wave.',request_id='test-1'))
                except Exception as e:errs.append(e)
            client=None
            try:
                post('register',name='Q vendeur',password='password-test')
                client=threading.Thread(target=run);client.start();self.assertTrue(started.wait(3))
                live=json.load(op.open(url+'/api/progress',timeout=3));self.assertEqual(live['request_id'],'test-1');self.assertEqual(live['phase'],'extraction');self.assertEqual(live['tokens'],32);self.assertFalse(live['done'])
                release.set();client.join(10);self.assertFalse(errs,errs);self.assertTrue(res)
                done=res[0]['progress'];self.assertTrue(done['done']);self.assertEqual(done['phase'],'ready');self.assertIn('validation',[e['phase'] for e in done['events']]);self.assertEqual(res[0]['totals']['total'],'8000')
                saved=json.load(op.open(url+'/api/progress',timeout=3));self.assertTrue(saved['done']);self.assertEqual(saved['events'],done['events'])
            finally:
                release.set()
                if client:client.join(10)
                srv.shutdown();srv.server_close();worker.join()
if __name__=='__main__':unittest.main(verbosity=2)
