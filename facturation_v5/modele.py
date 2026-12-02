"""Charge les poids existants. Le prompt V3 est conservé en mode legacy."""
import sys, os, json, copy
from pathlib import Path
ROOT=Path(__file__).resolve().parent
V3=ROOT.parent/'facturation_v3_local'
SYSTEM_V5=("Extrais les données du texte, sans prendre de décision, sans question et sans calcul. "
"Réponds uniquement par un objet JSON contenant type_document, nom_vendeur, client {nom,prenom}, devise, moyen_paiement, remise_pourcent, tva_pourcent, conditions_paiement, articles. "
"Chaque article contient produit, quantite, unite, prix {montant,nature,devise}. Nature = unitaire, global, ambigu ou absent. "
"Ne mélange pas les montants des articles. Chacun/chacune/à l'unité/par unité = unitaire ; le tout/total/lot = global ; sans précision pour quantité >1 = ambigu ; quantité 1 sans précision = unitaire. "
"Prix non fourni : montant null, nature absent. Devise normalisée FCFA, EUR, USD (ou null si inconnue). "
"Devises différentes : devise globale null, conserve la devise de chaque article. Ne devine rien. "
"Respecte le contexte [Type=...,Vendeur:...] s'il existe. Sans contexte et sans mention explicite, type et vendeur null. "
"Conserve les corrections finales explicites, les apostrophes et toutes les lignes. Remise et TVA non citées : 0. Conditions non citées : null.")

def modules():
    if not (V3/'engine_resume.py').is_file():raise SystemExit('Le dossier facturation_v3_local et son correctif de reprise doivent être à côté de facturation_v5.')
    sys.path.insert(0,str(V3))
    import engine_resume
    return engine_resume

def messages(q,format='v5'):
    return modules().messages(q) if format=='legacy' else [{'role':'system','content':SYSTEM_V5},{'role':'user','content':q}]

STUDIO_GUIDANCE=("\nPour cette extraction, la dernière saisie est une transaction ou un complément de transaction, pas une réponse à inventer. "
"Conserve toutes les lignes et les montants effectivement cités, y compris après une hésitation. "
"Si le client répète le nom du même article pour en préciser le prix, conserve une seule ligne pour cet article avec son montant ; ne fusionne pas deux achats distincts. Les noms de produits et les identités sont des désignations, pas des phrases. Ne confonds pas un fragment de phrase ou une salutation avec un nom. Ne devine ni prénom, ni devise, ni paiement. "
"Respecte 1kg, 5pommes, 1,5 kilo, 700k = 700000, et les expressions chacun/chacune/unitaire/total. "
"Le moyen de paiement est requis pour les deux types de document dans le Studio. Ne l'invente pas. "
"Respecte exactement la structure JSON demandée plus haut ; le serveur contrôle le statut et les questions.")

class Extractor:
    def __init__(self,adapter,format='legacy',mode='qlora',offline=False,max_new_tokens=512,studio_retry=False,device="cuda",cpu_threads=2):
        os.environ['FACTURATION_MODE']=mode
        if offline:os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
        import torch
        self.torch=torch;self.format=format;self.studio_retry=studio_retry;self.progress=None
        self.device=device
        if device=='cpu':
            from transformers import AutoModelForCausalLM,AutoTokenizer
            from peft import PeftModel,PeftConfig
            torch.set_num_threads(max(1,cpu_threads))
            adapter=Path(adapter)
            cfg=PeftConfig.from_pretrained(str(adapter))
            base='Qwen/Qwen2.5-0.5B-Instruct'
            if cfg.base_model_name_or_path!=base:raise ValueError('Adaptateur incompatible avec Qwen2.5-0.5B-Instruct.')
            self.tok=AutoTokenizer.from_pretrained(str(adapter) if (adapter/'tokenizer_config.json').is_file() else base,local_files_only=offline)
            if self.tok.pad_token_id is None:self.tok.pad_token=self.tok.eos_token
            model=AutoModelForCausalLM.from_pretrained(base,torch_dtype=torch.float32,local_files_only=offline,attn_implementation='sdpa').to('cpu')
            self.model=PeftModel.from_pretrained(model,str(adapter),is_trainable=False)
        else:
            if not torch.cuda.is_available():raise RuntimeError('CUDA indisponible. Redémarrez le Studio avec --cpu.')
            self.model,self.tok,_=modules().load_gpu(Path(adapter),torch,training=False)
        self.model.eval();self.model.config.use_cache=True
        self.cfg=copy.deepcopy(self.model.generation_config);self.cfg.do_sample=False;self.cfg.temperature=1.;self.cfg.top_p=1.;self.cfg.top_k=50;self.cfg.max_new_tokens=max_new_tokens;self.cfg.pad_token_id=self.tok.pad_token_id;self.cfg.use_cache=True
    def _generate(self,q,guided=False):
        msgs=messages(q,self.format)
        if guided:msgs=copy.deepcopy(msgs);msgs[0]['content']+=STUDIO_GUIDANCE
        progress=self.progress
        if progress:progress('extraction','Préparation du texte et du prompt historique.')
        ins=self.tok(self.tok.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True),return_tensors='pt',add_special_tokens=False).to(self.device)
        kwargs={};start=ins['input_ids'].shape[1]
        if progress:
            from transformers import StoppingCriteria, StoppingCriteriaList
            class Observe(StoppingCriteria):
                def __call__(self,input_ids,scores,**kwargs):
                    n=int(input_ids.shape[1]-start)
                    if n==1 or n%8==0:progress('extraction','Analyse IA : génération structurée des informations.',tokens=n)
                    return False  # observation only; never stops generation
            kwargs['stopping_criteria']=StoppingCriteriaList([Observe()])
            progress('extraction','Analyse IA : génération structurée des informations.',tokens=0)
        with self.torch.inference_mode():out=self.model.generate(**ins,generation_config=self.cfg,**kwargs)
        if progress:progress('extraction','Lecture et décodage de la réponse JSON.',tokens=int(out.shape[1]-start))
        raw=self.tok.decode(out[0,start:],skip_special_tokens=True).strip()
        try:return json.loads(raw),raw
        except ValueError:return None,raw

    def __call__(self,q):
        raw,txt=self._generate(q)
        if not self.studio_retry:return raw,txt
        from dialogue import rich_turn,body
        from metier import Session,currencies
        # One guided retry only if a transaction-like message yielded no grounded article.
        # Retain the original candidate unless the retry adds verifiable data without contradictions.
        first=Session(require_payment=True);first.start(q,raw)
        if not rich_turn(body(q)) or first.conflict or first.product_verified:return raw,txt
        r2,t2=self._generate(q,True);second=Session(require_payment=True);second.start(q,r2)
        if second.conflict or not second.product_verified:return raw,txt
        for k in ('nom','prenom'):
            v=first.d['client'][k]
            if v and second.d['client'][k]!=v:return raw,txt
        return r2,t2


def select_device(requested='auto', cuda_available=None):
    if requested not in ('auto','cpu','cuda'):raise ValueError('Périphérique inconnu.')
    if requested=='cpu':return 'cpu'
    if cuda_available is None:
        import torch
        cuda_available=torch.cuda.is_available()
    if cuda_available:return 'cuda'
    if requested=='cuda':raise RuntimeError('CUDA indisponible. Utilisez le mode automatique ou --cpu.')
    return 'cpu'

class LazyExtractor:
    """Charge à la première vente. Auto : GPU prioritaire, CPU sans CUDA ou après OOM."""
    def __init__(self,adapter,format,offline=False,device='auto',cpu_threads=2,studio_retry=False):
        self.adapter=adapter;self.format=format;self.offline=offline;self.requested=device;self.device=select_device(device);self.cpu_threads=cpu_threads;self.studio_retry=studio_retry;self.inner=None;self.progress=None;self.fallback=False
    @property
    def display_mode(self):
        return 'IA locale · '+('GPU' if self.device=='cuda' else 'CPU')+(' · secours' if self.fallback else '')+' · '+self.format
    def _run(self,q):
        if self.inner is None:
            if self.progress:self.progress('extraction','Chargement initial du modèle sur '+self.device.upper()+' ; les prochains tours réutiliseront les poids.')
            self.inner=Extractor(self.adapter,self.format,'qlora',self.offline,studio_retry=self.studio_retry,device=self.device,cpu_threads=self.cpu_threads)
        self.inner.progress=self.progress
        try:return self.inner(q)
        finally:self.inner.progress=None
    def __call__(self,q):
        import torch
        try:return self._run(q)
        except torch.cuda.OutOfMemoryError:
            self.inner=None
            if self.requested!='auto' or self.device!='cuda':
                raise RuntimeError('Mémoire GPU insuffisante. Relancez le Studio en mode automatique ou avec --cpu.') from None
        # Outside the exception handler: release the failed generation's traceback before retry.
        import gc
        gc.collect();torch.cuda.empty_cache()
        self.device='cpu';self.fallback=True
        if self.progress:self.progress('extraction','GPU saturé : reprise sur CPU avec les mêmes poids. Le calcul peut prendre plus de temps.')
        return self._run(q)
