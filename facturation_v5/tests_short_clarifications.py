import unittest,copy
from serveur import Workspace
from tests_metier import candidate,art

class ShortClarifications(unittest.TestCase):
    def workspace(self,q,raw):
        calls=[]
        def extract(text):
            calls.append(text)
            if len(calls)>1: raise AssertionError('Unnecessary model call')
            return raw,'simulated original extraction'
        w=Workspace(extract,'simulation');w.new('[Type=Facture,Vendeur:Q] '+q)
        return w,calls
    def test_exact_tomato_and_identity(self):
        w,calls=self.workspace("Hé hé hé j'ai j'ai j'ai vendu voilà tomate 4000 francs, voilà tomate 4000 francs CFA. Il a payé en espèces, hein, hein ? Voilà et puis c'est tout. Il a pris 2 kilos de tomates.",candidate(None,None,[art('Tomate',2,'kg',pm=4000)]))
        self.assertEqual(w.session.pending,('nom_client',None))
        r=w.reply("Le client s'appelle Paul André.")
        self.assertEqual(r['data']['client'],{'nom':'Paul','prenom':'André'})
        self.assertEqual(w.session.pending,('clarification_prix_unitaire_ou_total',0))
        self.assertEqual(r['data']['articles'][0]['quantite'],2)
        self.assertEqual(r['data']['moyen_paiement'],'Espèces')
        self.assertIsNone(r['totals']);r=w.reply('prix total');self.assertEqual(r['totals']['total'],'4000');self.assertEqual(len(calls),1)
    def test_weva_and_wifi(self):
        w,calls=self.workspace('Monsieur Kone Ibrahim a acheté 2 chaises à 8000 francs CFA chacune. Paiement prévu par Wifi.',candidate('Kone','Ibrahim',[art('Chaise',2,pu=8000)]))
        self.assertEqual(w.session.pending,('moyen_paiement',None))
        r=w.reply('Wifi.');self.assertIsNone(r['data']['moyen_paiement']);self.assertIn('pas un moyen',r['notice'])
        for ambiguous in ('Weva ou espèces', 'Weva non', 'Wifi ou Wave'):
            r=w.reply(ambiguous);self.assertIsNone(r['data']['moyen_paiement'],ambiguous)
        r=w.reply('Weva.');self.assertEqual(r['data']['moyen_paiement'],'Wave');self.assertEqual(r['totals']['total'],'16000');self.assertIn('interprété',r['notice']);self.assertEqual(len(calls),1)
    def test_known_identity_and_conflict(self):
        w,calls=self.workspace('Paul achète une chaise à 5000 FCFA. Wave.',candidate('Paul',None,[art('Chaise',1,pu=5000)]))
        before=copy.deepcopy(w.session.d)
        r=w.reply("Le client s'appelle Koné André.");self.assertEqual(w.session.d,before)
        r=w.reply("Le client s'appelle Paul André.");self.assertEqual(r['data']['client'],{'nom':'Paul','prenom':'André'});self.assertFalse(r['errors']);self.assertEqual(len(calls),1)
    def test_uncertain_identity(self):
        w,calls=self.workspace('Une chaise à 5000 FCFA. Wave.',candidate(None,None,[art('Chaise',1,pu=5000)]))
        for q in ("Le client s'appelle je ne sais pas.","Le client s'appelle Paul et André.","Le client s'appelle Paul André Jean."):
            r=w.reply(q);self.assertEqual(r['data']['client'],{'nom':None,'prenom':None});self.assertTrue(r['errors'])
        r=w.reply('nom du client : Paul ; prénom : André');self.assertFalse(r['errors']);self.assertEqual(len(calls),1)
    def test_alias_not_a_global_payment(self):
        w,calls=self.workspace('Une chaise à 5000 FCFA.',candidate(None,None,[art('Chaise',1,pu=5000)]))
        from dialogue import voice_payment_alias
        self.assertIsNone(voice_payment_alias(w.session,'Weva.'))
        self.assertIsNone(w.session.d['moyen_paiement'])
if __name__=='__main__':unittest.main(verbosity=2)
