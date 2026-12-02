"""Tests de sélection du périphérique et de repli ; aucun calcul LLM simulé n'est présenté comme réel."""
import unittest
from unittest.mock import patch
import types,sys
from modele import select_device,LazyExtractor
class FakeOOM(RuntimeError):pass
class DeviceTests(unittest.TestCase):
    def test_auto(self):
        self.assertEqual(select_device('auto',False),'cpu')
        self.assertEqual(select_device('auto',True),'cuda')
        self.assertEqual(select_device('cpu',True),'cpu')
        with self.assertRaises(RuntimeError):select_device('cuda',False)
    def test_oom_fallback(self):
        events=[];calls=[]
        fake_torch=types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda:True,OutOfMemoryError=FakeOOM,empty_cache=lambda:None))
        class Fake:
            def __init__(self,*args,device=None,**kwargs):
                calls.append(device)
                if device=='cuda':raise FakeOOM('simulated OOM')
            def __call__(self,q):return {'query':q},'test'
        with patch.dict(sys.modules,{'torch':fake_torch}),patch('modele.Extractor',Fake):
            x=LazyExtractor('adapter','legacy',device='auto');x.progress=lambda *a,**kw:events.append(a)
            self.assertIsNone(x.inner);self.assertEqual(x.device,'cuda');self.assertEqual(x('vente')[0],{'query':'vente'});self.assertEqual(x.device,'cpu');self.assertTrue(x.fallback);self.assertEqual(calls,['cuda','cpu']);self.assertIn('CPU',x.display_mode);self.assertTrue(any('GPU saturé' in a[1] for a in events));x('suivant');self.assertEqual(len(calls),2)
            y=LazyExtractor('adapter','legacy',device='cuda')
            with self.assertRaisesRegex(RuntimeError,'Mémoire GPU'):y('vente')
            self.assertEqual(y.device,'cuda')
if __name__=='__main__':unittest.main(verbosity=2)
