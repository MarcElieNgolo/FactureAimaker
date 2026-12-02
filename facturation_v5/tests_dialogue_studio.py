import copy, unittest
from serveur import Workspace
from tests_metier import candidate, art
from metier import Session
from dialogue import greeting, merge_turn

class DialogueTests(unittest.TestCase):
    def test_greeting_then_full_sale(self):
        calls=[]
        def extract(q):
            calls.append(q)
            return candidate('Dubois','Ivan',[art('Chaise',1,pu=5000),art('Table',1,pu=8000)]),'sim'
        w=Workspace(extract,'simulation');s=w.new('[Type=Facture,Vendeur:Q] Bonjour.')
        self.assertFalse(s['active']);self.assertEqual(calls,[])
        s=w.new('[Type=Facture,Vendeur:Q] Dubois Ivan achète une chaise à 5000 FCFA et une table à 8000 FCFA. Paiement par Wave.')
        self.assertFalse(s['errors']);self.assertEqual(s['totals']['total'],'13000');self.assertEqual(len(calls),1)
    def test_full_reply_merges_known_identity(self):
        def extract(q):
            if 'chaise' in q:return candidate('Dubois','Ivan',[art('Chaise',1,pu=8000)]),'sim'
            return candidate('Dubois',None,[]),'sim'
        w=Workspace(extract,'simulation');w.new('[Type=Facture,Vendeur:Q] Client Dubois.')
        s=w.reply('Dubois Ivan achète une chaise à 8000 FCFA, il a payé par Wave.')
        self.assertFalse(s['errors'],s);self.assertEqual(s['totals']['total'],'8000');self.assertEqual(s['data']['client']['prenom'],'Ivan')
    def test_conflicting_reply_is_atomic(self):
        def extract(q):
            if 'chaise' in q:return candidate('Koné','Ivan',[art('Chaise',1,pu=8000)]),'sim'
            return candidate('Dubois',None,[]),'sim'
        w=Workspace(extract,'simulation');w.new('[Type=Facture,Vendeur:Q] Client Dubois.')
        old=copy.deepcopy(w.session.d);s=w.reply('Koné Ivan achète une chaise à 8000 FCFA. Paiement par Wave.')
        self.assertEqual(w.session.d,old);self.assertIn('identité',s['notice'])
    def test_suspicious_identity_and_out_of_order_payment(self):
        w=Workspace(lambda q:(candidate('Dubois',None,[art('Chaise',1,pu=8000)]),'sim'),'simulation')
        w.new('[Type=Facture,Vendeur:Q] Dubois achète une chaise à 8000 FCFA.')
        s=w.reply('Ça peut pas Nigou Ivan');self.assertIsNone(s['data']['client']['prenom'])
        s=w.reply('il a payé par Wave');self.assertEqual(s['data']['moyen_paiement'],'Wave');self.assertIsNone(s['data']['client']['prenom'])
        s=w.reply('Nigou Ivan');self.assertFalse(s['errors']);self.assertEqual(s['data']['client']['prenom'],'Nigou Ivan')
    def test_quantity_natural(self):
        s=Session(require_payment=True);s.start('[Type=Facture,Vendeur:Q] Dubois Ivan achète chaise à 8000 FCFA. Paiement Wave.',candidate('Dubois','Ivan',[art('Chaise',None,pu=8000)]));self.assertEqual(s.pending,('quantite_article',0))
        r,ok=s.reply('On a une seule chaise.');self.assertTrue(ok);self.assertEqual(r['statut'],'complet');self.assertEqual(s.totals()['total'],'8000')
    def test_product_reply_does_not_guess_quantity(self):
        s=Session(require_payment=True);s.start('[Type=Facture,Vendeur:Q] Dubois Ivan. Paiement Wave en FCFA.',candidate('Dubois','Ivan',[art('Article 1',None)]));self.assertEqual(s.pending,('produit_article',0))
        r,ok=s.reply("C'est une chaise.");self.assertTrue(ok);self.assertEqual(s.d['articles'][0]['produit'],'Chaise');self.assertEqual(s.pending,('quantite_article',0))
    def test_explicit_addition(self):
        old=Session(require_payment=True);old.start('[Type=Facture,Vendeur:Q] Dubois Ivan achète une chaise à 5000 FCFA.',candidate('Dubois','Ivan',[art('Chaise',1,pu=5000)]))
        new=Session(require_payment=True);new.start('[Type=Facture,Vendeur:Q] Ajoute aussi une table à 8000 FCFA. Paiement Wave.',candidate(None,None,[art('Table',1,pu=8000)]))
        s,notice=merge_turn(old,new,'Ajoute aussi une table à 8000 FCFA. Paiement Wave.');self.assertIsNotNone(s,notice);self.assertEqual(s.totals()['total'],'13000');self.assertEqual(len(s.d['articles']),2)
    def test_ambiguous_yes(self):
        w=Workspace(lambda q:(candidate('Dubois','Ivan',[art('Chaise',3,pm=8000)]),'sim'),'simulation');w.new('[Type=Facture,Vendeur:Q] Dubois Ivan achète 3 chaises à 8000 FCFA. Paiement Wave.')
        s=w.reply('oui');self.assertTrue(s['errors']);self.assertIsNone(s['totals']);s=w.reply('prix total');self.assertEqual(s['totals']['total'],'8000')
    def test_unresolved_original_amount_preserved(self):
        old=Session(require_payment=True);old.start('[Type=Facture,Vendeur:Q] Dubois Ivan. 5000 FCFA.',candidate('Dubois','Ivan',[art('Article 1',None)]))
        new=Session(require_payment=True);new.start('[Type=Facture,Vendeur:Q] Une chaise à 8000 FCFA. Paiement Wave.',candidate(None,None,[art('Chaise',1,pu=8000)]))
        s,notice=merge_turn(old,new,'Une chaise à 8000 FCFA. Paiement Wave.');self.assertIsNone(s);self.assertIn('montants',notice)

    def test_bamba_repeated_product_and_voice(self):
        q="[Type=Facture,Vendeur:Quincaillerie Super] J'ai un ami qui est venu, il s'appelle Bamba Amara. Bienvenue, il m'a acheté une table à 3000 francs CFA et il a pris des tomates à franc CFA. 4000 francs CFA pour les tomates."
        w=Workspace(lambda q:(candidate('Bamba','Amara',[art('Table',1,pu=3000),art('Tomate',None,pm=4000)]),'sim'),'simulation')
        s=w.new(q)
        self.assertEqual(s['data']['articles'][0]['prix']['montant'],3000)
        self.assertEqual(s['data']['articles'][1]['prix']['montant'],4000)
        self.assertEqual(w.session.product_verified,{0,1})
        s=w.reply("Eh bien c'est wav.");self.assertEqual(s['data']['moyen_paiement'],'Wave')
        self.assertEqual(w.session.pending,('quantite_article',1))
        s=w.reply('La quantité est de 2.');self.assertEqual(s['data']['articles'][1]['quantite'],2)
        s=w.reply('prix total');self.assertFalse(s['errors']);self.assertEqual(s['totals']['total'],'7000')
    def test_contextual_quantity_and_name(self):
        from metier import quantity_answer, product_answer
        self.assertEqual(product_answer("Son nom, c'est tomate."),'Tomate')
        self.assertEqual(quantity_answer('2, 2','Tomate'),(2,None))
        self.assertEqual(quantity_answer('2,2','Tomate'),(2.2,None))
        self.assertIsNone(quantity_answer('2, 3','Tomate'))
        self.assertEqual(quantity_answer('La quantité est de 2.','Tomate'),(2,None))

if __name__=='__main__':unittest.main(verbosity=2)
