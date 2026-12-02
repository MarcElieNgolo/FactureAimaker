"""Continuation LoRA SFT + DPO, avec référence SFT figée et budget en temps réel.
Base NF4 ou FP16/BF16 gelée ; seul l'adaptateur existant est optimisé.
"""
import argparse, json, math, random, time, shutil, os, hashlib
from pathlib import Path
from collections import Counter
from common_v1 import BASE, load, dump, compact, context, schema_ok
from loss_utils import answer_logps
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data'
SYSTEM=("Tu extrais les informations de facturation et de reçus. Réponds uniquement par un objet JSON valide, sans Markdown. "
"Respecte le type et le vendeur du contexte. Statuts : complet, incomplet, erreur_devise. "
"Champs d'une transaction : type_document, nom_vendeur, client (nom, prenom), devise, moyen_paiement, remise_pourcent, tva_pourcent, conditions_paiement, articles. "
"Chaque article : produit, quantite, unite, prix_unitaire, prix_total_ligne. "
"Ne devine jamais une identité, un prix, une quantité, une devise ou un paiement. Une hésitation comme euh n'est pas un prénom. Si nom et prénom sont donnés, ne les redemande pas. Préserve les apostrophes et les noms composés. "
"Prix unitaire explicite : prix_total_ligne=null. Prix de lot explicite : prix_unitaire=null. Quantité supérieure à 1 sans précision : les deux prix=null, prix_mentionne conserve le montant ; demande une clarification. "
"Si une information manque, retourne statut=incomplet, donnees_partielles, infos_manquantes, question_utilisateur. Ne supprime aucun article. "
"Un conflit de devises non corrigé donne statut=erreur_devise et message. Une correction explicite remplace l'ancienne valeur. "
"Une facture peut avoir moyen_paiement=null ; un reçu exige un moyen de paiement. TVA et remise non mentionnées : 0. Conditions non mentionnées : null. Pas de calcul des totaux.")

def messages(q):return [{'role':'system','content':SYSTEM},{'role':'user','content':q}]
def enc(tok,q,answer,maxlen):
    prefix=tok.apply_chat_template(messages(q),tokenize=True,add_generation_prompt=True)
    full=tok.apply_chat_template(messages(q)+[{'role':'assistant','content':answer}],tokenize=True,add_generation_prompt=False)
    if full[:len(prefix)]!=prefix:raise ValueError('Chat template : préfixe non aligné')
    if len(full)>maxlen:raise ValueError(f'Exemple trop long : {len(full)} > {maxlen}; aucune troncature.')
    return (full,[-100]*len(prefix)+full[len(prefix):])

def batchify(rows,tok,torch):
    n=((max(len(x[0]) for x in rows)+7)//8)*8
    return {'input_ids':torch.tensor([x[0]+[tok.pad_token_id]*(n-len(x[0])) for x in rows],device='cuda'),
        'attention_mask':torch.tensor([[1]*len(x[0])+[0]*(n-len(x[0])) for x in rows],device='cuda'),
        'labels':torch.tensor([x[1]+[-100]*(n-len(x[1])) for x in rows],device='cuda')}

def _strict_schema(r):
    if not schema_ok(r):return False
    if r['statut']!='incomplet':return True
    d=r['donnees_partielles']; keys={'type_document','nom_vendeur','client','devise','moyen_paiement','remise_pourcent','tva_pourcent','conditions_paiement','articles'}
    if not keys<=set(d) or set(d)-keys-{'prix_commun_mentionne'}:return False
    if not isinstance(d['client'],dict) or set(d['client'])!={'nom','prenom'}:return False
    if any(v is not None and (not isinstance(v,str) or not v.strip()) for v in d['client'].values()):return False
    if d['type_document'] not in ['Facture','Reçu'] or not isinstance(d['nom_vendeur'],str):return False
    if not isinstance(d['articles'],list) or not d['articles']:return False
    akeys={'produit','quantite','unite','prix_unitaire','prix_total_ligne'}
    for a in d['articles']:
        if not isinstance(a,dict) or not akeys<=set(a) or set(a)-akeys-{'prix_mentionne'}:return False
        if not isinstance(a['produit'],str) or not a['produit'].strip():return False
        if a['unite'] is not None and not isinstance(a['unite'],str):return False
        if a['quantite'] is not None and (type(a['quantite']) not in [int,float] or a['quantite']<=0):return False
        if any(a.get(k) is not None and (type(a[k]) not in [int,float] or a[k]<0) for k in ['prix_unitaire','prix_total_ligne','prix_mentionne']):return False
        if sum(a.get(k) is not None for k in ['prix_unitaire','prix_total_ligne','prix_mentionne'])>1:return False
    return True

def strict_schema(r):
    try:return _strict_schema(r)
    except (TypeError,ValueError,KeyError,AttributeError):return False

def load_gpu(adapter,torch,training=True):
    from transformers import AutoModelForCausalLM,AutoTokenizer,BitsAndBytesConfig
    from peft import PeftModel,PeftConfig,prepare_model_for_kbit_training
    p=Path(adapter)
    if not (p/'adapter_config.json').is_file() or not any((p/f).is_file() for f in ['adapter_model.safetensors','adapter_model.bin']):raise FileNotFoundError(f'Adaptateur V2 absent ou incomplet : {p}')
    cfg=PeftConfig.from_pretrained(str(p))
    if cfg.base_model_name_or_path!=BASE:raise ValueError(f'Modèle inattendu dans l’adaptateur : {cfg.base_model_name_or_path}')
    dtype=torch.bfloat16 if torch.cuda.is_bf16_supported(including_emulation=False) else torch.float16
    tok=AutoTokenizer.from_pretrained(str(p) if (p/'tokenizer_config.json').is_file() else BASE)
    if tok.pad_token_id is None:tok.pad_token=tok.eos_token
    mode=os.environ.get('FACTURATION_MODE','qlora')
    if mode=='qlora':
        bnb=BitsAndBytesConfig(load_in_4bit=True,bnb_4bit_quant_type='nf4',bnb_4bit_use_double_quant=True,bnb_4bit_compute_dtype=dtype)
        model=AutoModelForCausalLM.from_pretrained(BASE,quantization_config=bnb,torch_dtype=dtype,device_map={'':0},attn_implementation='sdpa')
        if training:
            model=prepare_model_for_kbit_training(model,use_gradient_checkpointing=True,gradient_checkpointing_kwargs={'use_reentrant':False})
    elif mode=='lora':
        model=AutoModelForCausalLM.from_pretrained(BASE,torch_dtype=dtype,attn_implementation='sdpa').to('cuda')
    else:raise ValueError('FACTURATION_MODE doit valoir qlora ou lora')
    model=PeftModel.from_pretrained(model,str(p),is_trainable=training,autocast_adapter_dtype=True)
    if training:
        model.enable_input_require_grads(); model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant':False}); model.config.use_cache=False
    return model,tok,dtype

def save(model,tok,path,mirror=None,metadata=None):
    # Ne remplace jamais V2. Sauvegarde seulement l'adaptateur de politique, jamais la référence DPO.
    path=Path(path); tmp=path.with_name(path.name+'.tmp'); shutil.rmtree(tmp,ignore_errors=True); tmp.mkdir(parents=True)
    model.save_pretrained(tmp,selected_adapters=['default'],safe_serialization=True); tok.save_pretrained(tmp)
    if metadata is not None:dump(tmp/'resume_state.json',metadata)
    # Renommage de dossier après écriture complète.
    old=path.with_name(path.name+'.previous'); shutil.rmtree(old,ignore_errors=True)
    if path.exists():path.rename(old)
    tmp.rename(path); shutil.rmtree(old,ignore_errors=True)
    if mirror:
        dest=Path(mirror)/path.name; dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copytree(path,dest,dirs_exist_ok=True)
    print('Sauvegarde :',path,flush=True)

def plan_batches(rows,batch,acc,epochs,rng):
    # Mélange renouvelé à chaque époque, petits groupes pour réduire le padding.
    for ep in range(epochs):
        ids=list(range(len(rows))); rng.shuffle(ids)
        for start in range(0,len(ids),batch*acc):
            group=ids[start:start+batch*acc]
            yield ep,group

def train(args):
    import torch
    import torch.nn.functional as F
    from transformers import set_seed
    if not torch.cuda.is_available():raise RuntimeError('CUDA indisponible : vérifie PyTorch CUDA et nvidia-smi sur ton PC.')
    if args.mode:os.environ['FACTURATION_MODE']=args.mode
    set_seed(args.seed); rng=random.Random(args.seed)
    torch.backends.cuda.matmul.allow_tf32=True
    start=args.start or time.time(); end=start+args.minutes*60; out=Path(args.output); out.mkdir(parents=True,exist_ok=True)
    if any((out/x).exists() for x in ['adapter_sft','adapter_sft_last','adapter_dpo']):raise RuntimeError('Choisis un nouveau dossier de résultats ; ne mélange pas deux entraînements.')
    if time.time()>=end-120:raise RuntimeError('Budget déjà épuisé avant entraînement.')
    model,tok,dtype=load_gpu(args.adapter,torch)
    print('GPU:',torch.cuda.get_device_name(0),'VRAM (GiB):',round(torch.cuda.get_device_properties(0).total_memory/2**30,2),'mode:',os.environ.get('FACTURATION_MODE','qlora'),'dtype:',dtype,'deadline:',time.strftime('%H:%M:%S',time.localtime(end)),flush=True)
    model.print_trainable_parameters()
    src=load(DATA/'sft_train.json'); valid=load(DATA/'sft_validation.json'); pairs=load(DATA/'dpo_train.json')
    for x in src+valid:
        if not strict_schema(json.loads(x['reponse'])):raise ValueError('Schéma invalide : '+x['requête'])
    enc_s=[enc(tok,x['requête'],x['reponse'],args.max_length) for x in src]
    enc_v=[enc(tok,x['requête'],x['reponse'],args.max_length) for x in valid]
    enc_d=[(enc(tok,x['prompt'],x['chosen'],args.max_length),enc(tok,x['prompt'],x['rejected'],args.max_length)) for x in pairs]
    print('Longueurs maximales SFT/DPO:',max(len(x[0]) for x in enc_s),max(len(z[0]) for x in enc_d for z in x),flush=True)
    hist=[]; summary={'initial_adapter':str(args.adapter),'base':BASE,'budget_minutes':args.minutes,'sft_train_n':len(enc_s),'dpo_train_n':len(enc_d),'validation_n':len(enc_v),'method':'Continuation LoRA puis DPO (référence SFT fixe)','mode':os.environ.get('FACTURATION_MODE','qlora'),'head_chunk':args.head_chunk,'sft_epochs_max':args.sft_epochs,'dpo_epochs_max':args.dpo_epochs,'gpu':torch.cuda.get_device_name(0),'sft_optimizer_steps':0,'dpo_optimizer_steps':0,'sft_examples_seen':0,'dpo_pairs_seen':0,'sft_unique_examples_seen':0,'dpo_unique_pairs_seen':0,'skipped_optimizer_steps':0}
    # Reconstruct the original shuffle without altering the live RNG.
    data_hash=hashlib.sha256((DATA/'sft_train.json').read_bytes()).hexdigest()
    resume=args.resume_step
    total_steps=math.ceil(len(enc_s)/(args.batch*args.grad_accum))*args.sft_epochs
    if not 0<=resume<=total_steps:raise ValueError(f'Etape de reprise hors limites : {resume}/{total_steps}')
    meta_path=Path(args.adapter)/'resume_state.json'
    if meta_path.is_file():
        meta=load(meta_path)
        expected={'stage':'sft','sft_optimizer_steps':resume,'seed':args.seed,'batch':args.batch,'grad_accum':args.grad_accum,'data_sha256':data_hash}
        for k,v in expected.items():
            if meta.get(k)!=v:raise ValueError(f'Checkpoint incompatible : {k}={meta.get(k)!r}, attendu {v!r}')
    elif resume:
        print('Ancien checkpoint sans metadonnees : etape fournie par utilisateur. Optimiseur et RNG CUDA non recuperables.',flush=True)
    sft_seen=set(); previous_examples=0
    for idx,(_,group) in enumerate(plan_batches(enc_s,args.batch,args.grad_accum,args.sft_epochs,random.Random(args.seed)),1):
        if idx>resume:break
        previous_examples+=len(group);sft_seen.update(group)
    summary.update({'resume_step':resume,'sft_optimizer_steps':resume,'sft_examples_seen':previous_examples,'sft_unique_examples_seen':len(sft_seen),'sft_optimizer_steps_this_run':0,'sft_examples_this_run':0,'optimizer_restored':False,'sft_data_sha256':data_hash,'dtype':str(dtype)})
    print(f'Reprise SFT : {resume}/{total_steps} etapes, {previous_examples} exemples deja traites ; {total_steps-resume} etapes restantes. AdamW reinitialise.',flush=True)
    dump(out/'training_summary.json',summary)
    def log(stage,step,loss,**kw):
        item={'stage':stage,'step':step,'loss':round(float(loss),6),'elapsed_s':round(time.time()-start,1),**kw};hist.append(item); print(item,flush=True)
        dump(out/'training_history.json',hist);dump(out/'training_summary.json',summary)
    def optim(lr):
        ps=[p for p in model.parameters() if p.requires_grad]
        if not ps:raise RuntimeError('Aucun poids entraînable')
        # PEFT remonte les poids LoRA FP16 en FP32 pour éviter unscale FP16.
        for p in ps:
            if p.dtype==torch.float16:p.data=p.data.float()
        return torch.optim.AdamW(ps,lr=lr,weight_decay=.01),ps,torch.amp.GradScaler('cuda',enabled=(dtype==torch.float16))
    def amp():return torch.autocast(device_type='cuda',dtype=dtype)
    def sft_loss(rows):
        b=batchify(rows,tok,torch)
        with amp():
            lp,counts=answer_logps(model,b,args.head_chunk)
            return -lp.sum()/counts.sum()
    def val_loss(deadline,n=24):
        model.eval(); values=[]
        # Fixed, seeded subset; eval never affects training except choice of checkpoint.
        vi=random.Random(708).sample(range(len(enc_v)),min(n,len(enc_v)))
        with torch.no_grad():
            for j in range(0,len(vi),args.batch):
                if time.time()>deadline-20:break
                ids=vi[j:j+args.batch]; values.append((float(sft_loss([enc_v[i] for i in ids])),len(ids)))
        model.train(); return sum(v*n for v,n in values)/sum(n for v,n in values) if values else None, sum(n for _,n in values)
    available=end-time.time()-120
    # SFT ~60% of remaining compute, then DPO. Keep 2 min for final saves.
    sft_end=time.time()+max(0,available)*.60
    opt,params,scaler=optim(args.lr_sft); model.train(); best_loss=float('inf'); best_path=out/'adapter_sft'; last=out/'adapter_sft_last'; stop=False
    def save_sft(path):
        meta={'stage':'sft','sft_optimizer_steps':summary['sft_optimizer_steps'],'sft_examples_seen':summary['sft_examples_seen'],'seed':args.seed,'batch':args.batch,'grad_accum':args.grad_accum,'data_sha256':data_hash}
        save(model,tok,path,args.mirror,metadata=meta)
    # The loaded checkpoint is a valid candidate; do not discard it if further SFT degrades validation.
    if resume:
        save_sft(last);save_sft(best_path)
        vl,n=val_loss(sft_end)
        if vl is not None and n==24:
            best_loss=vl;log('sft_validation_reprise',resume,vl,validation_examples=n)
    for group_step,(ep,group) in enumerate(plan_batches(enc_s,args.batch,args.grad_accum,args.sft_epochs,rng),1):
        if group_step<=resume:continue
        if time.time()>sft_end-45:break
        opt.zero_grad(set_to_none=True); losses=[]; done=[]; chunks=[group[i:i+args.batch] for i in range(0,len(group),args.batch)]
        for ids in chunks:
            if time.time()>sft_end-20:stop=True;break
            loss=sft_loss([enc_s[i] for i in ids]); scaler.scale(loss/len(chunks)).backward(); losses.append(float(loss.detach()));done+=ids
        if stop:opt.zero_grad(set_to_none=True);break
        scaler.unscale_(opt);torch.nn.utils.clip_grad_norm_(params,1.0);old_scale=scaler.get_scale();scaler.step(opt);scaler.update()
        summary['skipped_optimizer_steps']+=int(scaler.get_scale()<old_scale)
        summary['sft_optimizer_steps']+=1;summary['sft_examples_seen']+=len(done);summary['sft_optimizer_steps_this_run']+=1;summary['sft_examples_this_run']+=len(done);sft_seen.update(done);summary['sft_unique_examples_seen']=len(sft_seen); step=summary['sft_optimizer_steps']
        if step%10==0 or step==resume+1:log('sft',step,sum(losses)/len(losses),epoch=ep+1,examples_seen=summary['sft_examples_seen'])
        if step==resume+1 or step%20==0:
            save_sft(last);dump(out/'training_summary.json',summary)
        if step%40==0:
            vl,n=val_loss(sft_end); log('sft_validation',step,vl if vl is not None else 0,validation_examples=n)
            save_sft(last)
            if vl is not None and n==24 and vl<best_loss:best_loss=vl;save_sft(best_path)
    if not summary['sft_optimizer_steps']:raise RuntimeError('Aucune étape SFT terminée ; augmente le budget ou diminue batch.')
    summary['sft_unique_examples_seen']=len(sft_seen)
    vl,n=val_loss(sft_end,24) if time.time()<sft_end-35 else (None,0)
    save_sft(last);dump(out/'training_summary.json',summary)
    if not best_path.exists() or (vl is not None and n==24 and vl<best_loss):
        save_sft(best_path); best_loss=vl if vl is not None and n==24 else best_loss
    summary['sft_best_validation_loss']=None if not math.isfinite(best_loss) else best_loss
    # Reload the selected SFT adapter as the policy and a second, immutable reference.
    del opt,params,scaler,model
    import gc;gc.collect();torch.cuda.empty_cache()
    if time.time()>end-150:
        summary['dpo_status']='non exécuté : budget épuisé';dump(out/'training_summary.json',summary);return
    model,tok,dtype=load_gpu(best_path,torch)
    model.load_adapter(str(best_path),adapter_name='reference',is_trainable=False)
    model.set_adapter('default')
    # DPO compares deterministic policy/reference forward passes; gradients only on policy.
    for mod in model.modules():
        if isinstance(mod,torch.nn.Dropout):mod.p=0.0
    for p_name,p in model.named_parameters():
        if '.reference.' in p_name:p.requires_grad_(False)
    opt,params,scaler=optim(args.lr_dpo)
    dpo_seen=set(); stop=False
    def logps(rows):
        b=batchify(rows,tok,torch)
        with amp():return answer_logps(model,b,args.head_chunk)[0]
    for ep,group in plan_batches(enc_d,args.dpo_batch,args.dpo_accum,args.dpo_epochs,rng):
        if time.time()>end-135:break
        opt.zero_grad(set_to_none=True); chunks=[group[i:i+args.dpo_batch] for i in range(0,len(group),args.dpo_batch)];losses=[]; margins=[]; wins=[];done=[]
        for ids in chunks:
            if time.time()>end-120:stop=True;break
            rows=[enc_d[i][0] for i in ids]+[enc_d[i][1] for i in ids];n=len(ids)
            model.set_adapter('reference');model.eval()
            with torch.no_grad():ref=logps(rows);refdiff=ref[:n]-ref[n:]
            model.set_adapter('default');model.train()
            for pn,p in model.named_parameters():
                if '.reference.' in pn:p.requires_grad_(False)
            policy=logps(rows); margin=(policy[:n]-policy[n:])-refdiff
            loss=-F.logsigmoid(args.beta*margin).mean()
            scaler.scale(loss/len(chunks)).backward(); losses.append(float(loss.detach()));margins.append(float(margin.detach().mean()));wins.append(float((margin.detach()>0).float().mean()));done+=ids
        if stop:opt.zero_grad(set_to_none=True);break
        scaler.unscale_(opt);torch.nn.utils.clip_grad_norm_(params,1.0);old_scale=scaler.get_scale();scaler.step(opt);scaler.update()
        summary['skipped_optimizer_steps']+=int(scaler.get_scale()<old_scale)
        summary['dpo_optimizer_steps']+=1;summary['dpo_pairs_seen']+=len(done);dpo_seen.update(done);summary['dpo_unique_pairs_seen']=len(dpo_seen);step=summary['dpo_optimizer_steps']
        if step%10==0 or step==1:log('dpo',step,sum(losses)/len(losses),reward_margin=sum(margins)/len(margins),preference_accuracy=sum(wins)/len(wins),pairs_seen=summary['dpo_pairs_seen'])
        if step==1 or step%20==0:
            save(model,tok,out/'adapter_dpo',args.mirror);dump(out/'training_summary.json',summary)
    model.set_adapter('default')
    if summary['dpo_optimizer_steps']:
        save(model,tok,out/'adapter_dpo',args.mirror);summary['dpo_status']='terminé ou arrêté au budget (voir compteurs)'
    else:summary['dpo_status']='aucune étape DPO terminée'
    summary['dpo_unique_pairs_seen']=len(dpo_seen);summary['elapsed_minutes']=round((time.time()-start)/60,2);summary['budget_reached']=time.time()>=end-135
    dump(out/'training_summary.json',summary);dump(out/'training_history.json',hist)
    if args.mirror:
        for file in ['training_summary.json','training_history.json']:shutil.copy2(out/file,Path(args.mirror)/file)
    print(json.dumps(summary,ensure_ascii=False,indent=2),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--adapter',required=True);p.add_argument('--output',default='resultats_v3');p.add_argument('--mirror');p.add_argument('--minutes',type=float,default=100);p.add_argument('--start',type=float);p.add_argument('--seed',type=int,default=42);p.add_argument('--resume-step',type=int,required=True);p.add_argument('--sft-epochs',type=int,default=2);p.add_argument('--dpo-epochs',type=int,default=1);p.add_argument('--batch',type=int,default=1);p.add_argument('--grad-accum',type=int,default=8);p.add_argument('--dpo-batch',type=int,default=1);p.add_argument('--dpo-accum',type=int,default=4);p.add_argument('--max-length',type=int,default=1536);p.add_argument('--lr-sft',type=float,default=5e-5);p.add_argument('--lr-dpo',type=float,default=1e-5);p.add_argument('--beta',type=float,default=.1);p.add_argument('--mode',choices=['qlora','lora']);p.add_argument('--head-chunk',type=int,default=128);a=p.parse_args();train(a)
if __name__=='__main__':main()
