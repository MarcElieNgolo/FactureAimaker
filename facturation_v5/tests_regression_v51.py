"""Reproduction CPU des erreurs remontées par les logs utilisateur."""
import unittest
from tests_metier import start,candidate,art

class Regression(unittest.TestCase):
    def test_k(self):
        s,r=start('[Type=Facture,Vendeur:Tech Afrique] paul françois viens de me prendre 3 voitures à 700k chacune',candidate('Paul','François Viens',[art('Voiture',3,pu=700000)],dev=None))
        self.assertEqual(r['donnees_partielles']['articles'][0]['prix_unitaire'],700000)
        self.assertEqual(r['donnees_partielles']['client']['prenom'],'François')
        r,ok=s.reply('FCFA');self.assertTrue(ok);self.assertEqual(s.totals()['total'],'2100000')
    def test_post_quantity(self):
        s,r=start("je viens de voir madame Koné Abata elle m'a pris du poulet à 1500 et de la tomate 1.5 kilo à 800",candidate('Koné','Abata',[art('Poulet',None,pm=1500),art('Tomate',1.5,'kg',pm=800)],dev=None))
        self.assertEqual(r['donnees_partielles']['articles'][1]['quantite'],1.5)
        for x in ['une facture','Elie Diabaté','en fcfa','la quantité est 1','prix unitaire']:
            r,ok=s.reply(x);self.assertTrue(ok,(x,r))
        self.assertEqual(r['statut'],'complet');self.assertEqual(s.totals()['total'],'2700.0')
    def test_preposed_amount(self):
        s,r=start("euh je viens de vendre 500 mil fcfa de tomate 1kg à Jean François par carte , c'est une facture je suis le vendeur Paul Eric",candidate('Jean François',None,[art('Tomate',1,'kg',pm=500000)],seller='Paul Eric',pay='Carte bancaire'))
        self.assertEqual(r['infos_manquantes'],['prenom_client']);self.assertEqual(r['donnees_partielles']['nom_vendeur'],'Paul Eric');self.assertEqual(r['donnees_partielles']['articles'][0]['prix_total_ligne'],500000)
        self.assertFalse(s.reply('François')[1]);self.assertTrue(s.reply('nom du client : Jean')[1]);self.assertTrue(s.reply('François')[1]);self.assertEqual(s.totals()['total'],'500000')
    def test_wrong_reply_product(self):
        q='[Type=Facture,Vendeur:Tech Afrique] Traoré Moussa achète 2 imprimantes à 95000 FCFA chacune. Paiement par virement bancaire à 30 jours.'
        s,r=start(q,candidate('Traoré','Moussa',[art('Impression',2,pu=95000)]));self.assertFalse(s.reply("c'est le prix total")[1]);self.assertEqual(s.result(),r)
        r,ok=s.reply('imprimante');self.assertTrue(ok);self.assertEqual(r['statut'],'complet');self.assertEqual(s.totals()['total'],'190000');self.assertEqual(r['conditions_paiement'],'Paiement à 30 jours')
    def test_ambiguous_one(self):
        q='[Type=Facture,Vendeur:Q] Koné Ibrahim achète du ciment à 4500 FCFA.'
        s,r=start(q,candidate('Koné','Ibrahim',[art('Ciment',None,pm=4500)]));r,ok=s.reply('1');self.assertTrue(ok);self.assertEqual(r['statut'],'complet');self.assertEqual(s.totals()['total'],'4500')
    def test_no_blind_confirmation(self):
        q='[Type=Facture,Vendeur:Q] Koné Ibrahim achète 5 sacs de ciment à 4500 FCFA l’unité et 1 souris à 5000 FCFA.'
        s,r=start(q,candidate('Koné','Ibrahim',[art('Ciment',5,'sac',pu=4500)]));self.assertFalse(s.reply('lignes vérifiées')[1]);self.assertEqual(s.result()['statut'],'incomplet')
if __name__=='__main__':unittest.main(verbosity=2)
