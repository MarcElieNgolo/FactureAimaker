import copy, json, threading, unittest, urllib.request, urllib.error
from serveur import Workspace, validate, server
from tests_metier import fixture, candidate, art, start

class TestsWeb(unittest.TestCase):
    def test_missing_and_followups(self):
        w=Workspace(lambda q:(fixture(q),'simulation'),'simulation')
        s=w.new('[Type=Reçu,Vendeur:ETS Ivoire] Monsieur Fofana a pris 4 téléphones à 200000 FCFA.')
        self.assertTrue(s['errors']);self.assertIsNone(s['totals'])
        with self.assertRaises(ValueError):w.confirm(True)
        for r in ['Ibrahim','Wave','prix total']:s=w.reply(r)
        self.assertFalse(s['errors']);self.assertEqual(s['totals']['total'],'200000')
        self.assertEqual(w.confirm(True)['confirmed']['totaux']['total'],'200000')
    def test_manual_validation(self):
        w=Workspace(lambda q:(fixture(q),'simulation'),'simulation');s=w.new('[Type=Facture,Vendeur:Q] Koné Ibrahim achète 5 sacs de ciment à 4500 FCFA l’unité. Paiement par Wave.')
        d=copy.deepcopy(s['data']);d['articles'][0]['prix']['montant']=None
        self.assertTrue(w.edit(d,True)['form_errors']);self.assertEqual(w.state()['totals']['total'],'22500')
        d['articles'][0]['prix']['montant']=4500;d['articles'][0]['prix']['devise']='EUR';self.assertTrue(w.edit(d,True)['form_errors'])
        d['articles'][0]['prix']['devise']='FCFA';d['articles'][0]['quantite']=6
        self.assertEqual(w.edit(d,True)['totals']['total'],'27000');self.assertTrue(w.confirm(True)['confirmed']['revue_manuelle'])
    def test_compact(self):
        q="[Type=Facture,Vendeur:Paul Franklin] J'ai facturé 1kg de tomate à M. KONE FRANK à 3000 fcfa en espèc"
        s,r=start(q,candidate('KONE','FRANK',[art('Tomate',1,'kg',pm=3000)]));self.assertEqual(r['statut'],'complet');self.assertEqual(r['moyen_paiement'],'Espèces');self.assertEqual(s.totals()['total'],'3000')
        q="[Type=Facture,Vendeur:ange Doll] J'ai vendu 3 kg de tomate, 5pommes à 4000"
        s,r=start(q,candidate(None,None,[art('Tomate',3,'kg'),art('Pomme',5,pm=4000)],dev=None));a=r['donnees_partielles']['articles'];self.assertIsNone(a[0]['prix_unitaire']);self.assertNotIn('prix_mentionne',a[0]);self.assertEqual(a[1]['quantite'],5);self.assertEqual(a[1]['prix_mentionne'],4000)
        q="[Type=Facture,Vendeur:Q] par wave 3kg de tomates à 4000 dollard à Diarra Ehou Ange Fréderic oh euh de l'eau aussi à 800 dollard"
        s,r=start(q,candidate('Diarra','Ehou Ange Fréderic',[art('Tomate',3,'kg',pm=4000),art('Eau',None,'litre')],dev='USD'));self.assertEqual(r['donnees_partielles']['devise'],'USD');self.assertEqual(r['donnees_partielles']['articles'][0]['quantite'],3)
    def test_http(self):
        srv=server(Workspace(lambda q:(fixture(q),'simulation'),'simulation'),0);t=threading.Thread(target=srv.serve_forever,daemon=True);t.start();base=f'http://127.0.0.1:{srv.server_port}'
        def post(action,**kw):
            req=urllib.request.Request(base+'/api/action',data=json.dumps({'action':action,**kw}).encode(),headers={'Content-Type':'application/json','X-Local-Request':'facturation'});return json.load(urllib.request.urlopen(req,timeout=3))
        try:
            self.assertIn(b'Facturation',urllib.request.urlopen(base).read());s=post('new',text='[Type=Facture,Vendeur:Q] Koné Ibrahim achète 5 sacs de ciment à 4500 FCFA l’unité. Paiement par Wave.');self.assertEqual(s['totals']['total'],'22500')
            with self.assertRaises(urllib.error.HTTPError) as err:urllib.request.urlopen(base+'/api/export')
            self.assertEqual(err.exception.code,409)
            post('confirm',ack=True);d=json.load(urllib.request.urlopen(base+'/api/export'));self.assertEqual(d['lignes_totaux'],['22500'])
        finally:srv.shutdown();srv.server_close();t.join()
if __name__=='__main__':unittest.main(verbosity=2)
