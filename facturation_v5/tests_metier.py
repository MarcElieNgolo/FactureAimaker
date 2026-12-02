"""Tests unitaires CPU avec propositions d'extraction simulées. Pas de mesure LLM."""
import unittest, json
from metier import Session,empty

def art(p,q=1,u='pièce',pu=None,pg=None,pm=None):
    x={'produit':p,'quantite':q,'unite':u,'prix_unitaire':pu,'prix_total_ligne':pg}
    if pm is not None:x['prix_mentionne']=pm
    return x

def candidate(name,first,arts,typ='Facture',seller='ETS Ivoire',dev='FCFA',pay=None,**kw):
    d=empty();d.update(type_document=typ,nom_vendeur=seller,client={'nom':name,'prenom':first},devise=dev,moyen_paiement=pay,articles=arts);d.update(kw)
    return {'statut':'incomplet','donnees_partielles':d,'infos_manquantes':['clarification_prix_unitaire_ou_total'],'question_utilisateur':'Question erronée du modèle'}

def fixture(q):
    q=q.lower()
    if 'diomandé' in q:return candidate('Diomandé','Alain',[art('Ordinateur',2,pu=250000),art('Clavier',3),art('Souris',5,pg=25000)],pay='Wave')
    if 'fofana' in q:return candidate('Fofana',None,[art('Téléphone',4,pm=200000)],typ='Reçu')
    if 'ciment' in q:return candidate('Koné','Ibrahim',[art('Ciment',5,'sac',pu=4500)])
    if 'ventilateur' in q:return candidate("N'Guessan",'Paul',[art('Ventilateur',5,pu=15000)])
    if 'diallo' in q:return candidate('Diallo','Fatou',[art('Ordinateur',2,pu=500)],typ='Reçu',dev=None,pay='Carte bancaire')
    if 'kouamé' in q:return candidate('Kouamé','Jean',[art('Téléphone',4,pu=85000)],typ='Reçu',pay='Espèces')
    if 'ordinateur' in q:return candidate('Koné','Ibrahim',[art('Ordinateur',1),art('Souris',1,pu=5000)],typ='Reçu',pay='Wave')
    if 'frank' in q:return candidate('Frank','Paul',[art('Voiture'),art('Eau')])
    return None

def start(q,c=None):
    s=Session();r=s.start(q,c if c is not None else fixture(q));return s,r

class Tests(unittest.TestCase):
    def test_multi_prices(self):
        s,r=start('[Type=Facture,Vendeur:Tech Afrique] Diomandé Alain achète 2 ordinateurs à 250000 FCFA chacun, 3 claviers à 12000 FCFA chacun et 5 souris pour un montant global de 25000 FCFA. Paiement par Wave.')
        self.assertEqual(r['statut'],'complet',r);self.assertEqual(r['articles'][1]['prix_unitaire'],12000);self.assertEqual(r['articles'][2]['prix_total_ligne'],25000);self.assertEqual(s.totals()['total'],'561000')
    def test_one(self):
        s,r=start('[Type=Reçu,Vendeur:ETS Ivoire] Koné Ibrahim achète un ordinateur à 150000 FCFA et une souris à 5000 FCFA. Paiement par Wave.')
        self.assertEqual(r['statut'],'complet',r);self.assertEqual(r['articles'][0]['prix_unitaire'],150000)
    def test_euros(self):
        s,r=start('[Type=Reçu,Vendeur:Tech Afrique] Diallo Fatou achète 2 ordinateurs à 500 euros chacun, paiement par carte bancaire.')
        self.assertEqual(r['statut'],'complet',r);self.assertEqual(r['devise'],'EUR')
    def test_tax(self):
        s,r=start('[Type=Reçu,Vendeur:ETS Ivoire] Kouamé Jean achète 4 téléphones à 85000 FCFA chacun. Remise de 10 %, TVA de 18 %, paiement en espèces.')
        self.assertEqual(r['statut'],'complet',r);self.assertEqual(s.totals()['total'],'361080')
    def test_invoice_receipt(self):
        q='Koné Ibrahim achète 5 sacs de ciment à 4 500 FCFA l’unité.'
        self.assertEqual(start('[Type=Facture,Vendeur:Q] '+q)[1]['statut'],'complet')
        s,r=start('[Type=Reçu,Vendeur:Q] '+q);self.assertEqual(r['infos_manquantes'],['moyen_paiement']);r,ok=s.reply('par Wave');self.assertTrue(ok);self.assertEqual(r['statut'],'complet')
    def test_followups(self):
        s,r=start('[Type=Reçu,Vendeur:ETS Ivoire] Monsieur Fofana a pris 4 téléphones à 200000 FCFA.')
        self.assertEqual(r['infos_manquantes'],['prenom_client','moyen_paiement','clarification_prix_unitaire_ou_total'])
        r,ok=s.reply("Euh c'est Ibrahim");self.assertTrue(ok);self.assertEqual(r['donnees_partielles']['client']['prenom'],'Ibrahim')
        r,ok=s.reply('Wave');self.assertTrue(ok);self.assertEqual(s.pending,('clarification_prix_unitaire_ou_total',0))
        r0=r;r,ok=s.reply('oui');self.assertFalse(ok);self.assertEqual(r0,r)
        r,ok=s.reply('c’est le prix global');self.assertTrue(ok);self.assertEqual(r['statut'],'complet');self.assertEqual(s.totals()['total'],'200000')
    def test_wrong_target(self):
        q='[Type=Reçu,Vendeur:ETS Ivoire] Koné Ibrahim achète 2 ordinateurs à 150000 FCFA et 3 souris à 5000 FCFA. Paiement par Wave.'
        s,r=start(q);self.assertEqual(s.pending,('clarification_prix_unitaire_ou_total',0));r,ok=s.reply('pour les souris c’est unitaire');self.assertFalse(ok);self.assertEqual(s.pending,('clarification_prix_unitaire_ou_total',0));r,ok=s.reply('unitaire');self.assertTrue(ok);self.assertEqual(s.pending,('clarification_prix_unitaire_ou_total',1));r,ok=s.reply('global');self.assertTrue(ok);self.assertEqual(r['statut'],'complet')
    def test_currency_conflict(self):
        s,r=start('[Type=Reçu,Vendeur:Tech Afrique] Diomandé Alain achète un ordinateur à 250000 FCFA et un clavier à 30 euros. Paiement par Wave.')
        self.assertEqual(r['statut'],'erreur_devise');r,ok=s.reply('FCFA');self.assertFalse(ok);self.assertEqual(r['statut'],'erreur_devise')
    def test_quantity_correction(self):
        s,r=start("[Type=Reçu,Vendeur:Chez Amadou] Le client c'est N'Guessan Paul, il a pris 5 ventilateurs, pardon 7 ventilateurs à 15000 francs chacun. Il a payé par Orange Money.")
        self.assertEqual(r['infos_manquantes'],['devise']);self.assertEqual(r['donnees_partielles']['articles'][0]['quantite'],7);r,ok=s.reply('FCFA');self.assertTrue(ok);self.assertEqual(r['statut'],'complet');r,ok=s.reply('finalement 9 ventilateurs');self.assertTrue(ok);self.assertEqual(r['articles'][0]['quantite'],9)
    def test_days(self):
        q='[Type=Facture,Vendeur:Tech Afrique] Traoré Moussa achète 2 imprimantes à 95000 FCFA chacune. Paiement par virement bancaire à 30 jours.'
        s,r=start(q,candidate('Traoré','Moussa',[art('Imprimante',2,pu=95000)]));self.assertEqual(r['statut'],'complet',r);self.assertEqual(r['conditions_paiement'],'Paiement à 30 jours')
    def test_price_correction(self):
        q='[Type=Facture,Vendeur:ETS Ivoire] Kouassi Paul prend 6 chaises à 15000 FCFA chacune, non pardon à 12500 FCFA chacune. Paiement en espèces.'
        s,r=start(q,candidate('Kouassi','Paul',[art('Chaise',6,pu=15000)]));self.assertEqual(r['statut'],'complet',r);self.assertEqual(r['articles'][0]['prix_unitaire'],12500)
    def test_wrong_product(self):
        s,r=start('[Type=Facture,Vendeur:Tech Afrique] Traoré Moussa achète 2 imprimantes à 95000 FCFA chacune.',candidate('Traoré','Moussa',[art('Impression',2,pu=95000)]));self.assertEqual(r['statut'],'incomplet');self.assertIn('produit_article',r['infos_manquantes'])
    def test_unassigned_amount(self):
        s,r=start('[Type=Facture,Vendeur:Q] Koné Ibrahim achète 5 sacs de ciment à 4500 FCFA l’unité et 1 souris à 5000 FCFA.',candidate('Koné','Ibrahim',[art('Ciment',5,'sac',pu=4500)]));self.assertEqual(r['statut'],'incomplet');self.assertIn('prix_article',r['infos_manquantes'])
    def test_no_context(self):
        s,r=start('Frank Paul a acheté voiture 500 avec l’eau 300');self.assertEqual(r['statut'],'incomplet');self.assertIn('type_document',r['infos_manquantes']);self.assertIn('nom_vendeur',r['infos_manquantes']);self.assertIn('devise',r['infos_manquantes']);r,ok=s.reply('une facture');self.assertTrue(ok);r,ok=s.reply('Boutique Frank');self.assertTrue(ok);self.assertEqual(s.d['client']['prenom'],'Paul')
    def test_invalid_extraction(self):
        s=Session();r=s.start('[Type=Facture,Vendeur:Q] Koné Ibrahim achète un livre à 500 FCFA.',None);self.assertEqual(r['statut'],'incomplet');self.assertIn('articles',r['infos_manquantes'])
    def test_global_quantity_correction(self):
        q='[Type=Facture,Vendeur:Q] Koné Ibrahim achète 5 sacs de ciment pour un montant global de 25000 FCFA.'
        s,r=start(q);self.assertEqual(r['statut'],'complet');r,ok=s.reply('finalement 7 sacs de ciment');self.assertTrue(ok);self.assertEqual(r['statut'],'incomplet');self.assertIn('prix_article',r['infos_manquantes'])
if __name__=='__main__':unittest.main(verbosity=2)
