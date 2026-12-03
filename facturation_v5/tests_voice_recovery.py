import tempfile, unittest
from pathlib import Path
from serveur import Workspace
from studio import Accounts
from metier import Session
from tests_metier import candidate,art
from dialogue import simple_field

class VoiceRecoveryTests(unittest.TestCase):
    def check_sale(self,body,raw,reply,total):
        calls=[]
        def extract(q):
            calls.append(q)
            if len(calls)>1:raise AssertionError('A direct answer must not call the model')
            return raw,'simulated original model output'
        w=Workspace(extract,'simulation');r=w.new('[Type=Facture,Vendeur:Quincaillerie Super] '+body)
        self.assertEqual(w.session.pending,('moyen_paiement',None),r)
        r=w.reply(reply);self.assertFalse(r['errors'],r);self.assertEqual(r['totals']['total'],total);self.assertEqual(len(calls),1)
        return r
    def test_yann_exact_transcript(self):
        self.check_sale("Yann duomondé m'a acheté des tomates à 4000 francs CFA l'unité et il a acheté une tomate. Ensuite, il m'a acheté, euh. Une table à 20000 francs CFA l'unité. Il a acheté une seule table.",candidate('Yann','duomondé',[art('Tomate',1,pu=4000),art('Table',1,pu=20000)]),'Wave Wave.','24000')
    def test_paul_exact_transcript(self):
        r=self.check_sale("Paul Chamberlain m'a acheté une table à 3000 français CFA et de l'eau à 4000 francs CFA. Image t une table et un sachet d'eau. C'est le sachet d'eau qui est 4000 francs CFA.",candidate('Paul','Chamberlain',[art('Table',1),art('Eau',1,'litre',pg=4000)]),'Ce sera wave. Oui.','7000')
        self.assertEqual(r['data']['articles'][1]['unite'],'sachet')
    def test_repeated_conflicting_prices(self):
        s=Session(require_payment=True);r=s.start('[Type=Facture,Vendeur:Q] Paul Jean achète une table à 3000 FCFA et une chaise à 4000 FCFA puis une table à 5000 FCFA. Wave.',candidate('Paul','Jean',[art('Table',1,pu=3000),art('Chaise',1,pu=4000)]))
        self.assertNotEqual(r['statut'],'complet');self.assertNotIn(0,s.price_verified);self.assertIn(1,s.price_verified)
    def test_additional_purchase_not_collapsed(self):
        s=Session(require_payment=True);r=s.start('[Type=Facture,Vendeur:Q] Paul Jean achète une table à 3000 FCFA et encore une table. Wave.',candidate('Paul','Jean',[art('Table',1,pu=3000)]))
        self.assertNotEqual(r['statut'],'complet')
    def test_another_table_is_not_a_restatement(self):
        for phrase in ('et une autre table','puis il a acheté une table'):
            s=Session(require_payment=True);r=s.start('[Type=Facture,Vendeur:Q] Paul Jean achète une table à 3000 FCFA '+phrase+'. Wave.',candidate('Paul','Jean',[art('Table',1,pu=3000)]))
            self.assertNotEqual(r['statut'],'complet',phrase)
    def test_payment_contradiction(self):
        s=Session(require_payment=True)
        for q in ('Wave ou espèces','pas Wave','Ce sera Wave. Non.','Wave et espèces'):
            self.assertFalse(simple_field(s,q),q)
        self.assertTrue(simple_field(s,'Ce sera Wave. Oui.'))
        self.assertFalse(simple_field(s,'Espèces'))
        self.assertEqual(s.d['moyen_paiement'],'Wave')
    def test_account_normalization(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=Accounts(Path(tmp)/'accounts.db')
            try:
                a.register('Établissements  Super','password-test')
                self.assertEqual(a.login('  ÉTABLISSEMENTS Super ','password-test')['name'],'Établissements  Super')
                with self.assertRaises(ValueError):a.login('Établissements Super','bad-password')
                with self.assertRaises(ValueError):a.register('établissements Super','password-other')
                self.assertFalse(a.db.in_transaction)
                with self.assertRaises(ValueError):a.login('Etablissements Super','password-test')
            finally:a.close()
if __name__=='__main__':unittest.main(verbosity=2)
