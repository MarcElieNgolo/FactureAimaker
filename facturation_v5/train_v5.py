"""SFT extraction-only. Court pilote, reprise complète par étape absolue, comparaison métier.
Le moteur V5 utilise la même API locale de chargement Qwen/PEFT et la loss segmentée V3.
"""
import argparse,json,random,os,hashlib,math,time,gc,shutil,signal,sys
from pathlib import Path
from modele import modules,messages,ROOT,SYSTEM_V5
from eval_v5 import read,dump,evaluate,subset,DATA
from metier import norm,extract_payload

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def fingerprint(p):return {k:sha(p/k) for k in ('adapter_config.json','adapter_model.safetensors','adapter_model.bin') if (p/k).is_file()}
def check():
    seq=[read(DATA/f'sft_{n}.json') for n in ('train','validation','test')];sets=[]
    for rows in seq:
        k={norm(x['requête']) for x in rows};assert len(k)==len(rows);sets.append(k)
        for x in rows:
            a=json.loads(x['reponse']);assert a==extract_payload(a)
    assert not any(sets[i]&sets[j] for i in range(3) for j in range(i));print('Corpus contrôlé :',*(len(s) for s in seq));return seq

def encode(tok,x):
    m=messages(x['requête'],'v5');p=tok.apply_chat_template(m,tokenize=True,add_generation_prompt=True);f=tok.apply_chat_template(m+[{'role':'assistant','content':x['reponse']}],tokenize=True,add_generation_prompt=False)
    if f[:len(p)]!=p or len(f)>1536:raise ValueError('Tokenisation non alignée ou trop longue, aucun tronquage.')
    return f,[-100]*len(p)+f[len(p):]

def checkpoints(out):
    r=[]
    for p in out.glob('checkpoint_*'):
        try:
            s=int(p.name.split('_')[-1]);assert read(p/'state.json')['step']==s;assert (p/'optimizer.pt').is_file();assert (p/'adapter'/'adapter_config.json').is_file();assert (p/'adapter'/'adapter_model.safetensors').is_file();r.append((s,p))
        except (OSError,ValueError,AssertionError,KeyError):continue
    return sorted(r)

def save(out,step,model,tok,opt,scaler,torch,history):
    p=out/f'checkpoint_{step:05d}';tmp=out/f'.checkpoint_{step:05d}.tmp'
    if p.exists():return p
    shutil.rmtree(tmp,ignore_errors=True);tmp.mkdir();model.save_pretrained(tmp/'adapter',safe_serialization=True);tok.save_pretrained(tmp/'adapter')
    torch.save({'optimizer':opt.state_dict(),'scaler':scaler.state_dict(),'rng':torch.get_rng_state(),'cuda_rng':torch.cuda.get_rng_state_all(),'python_rng':random.getstate()},tmp/'optimizer.pt')
    dump(tmp/'state.json',{'step':step,'history':history});tmp.rename(p);dump(out/'history.json',history);print('Checkpoint complet :',p,flush=True);return p

def choose(out,base,rows):
    b=base['scores'];best=base;reasons={}
    for r in rows:
        s=r['scores'];reject=[]
        for k in ('faux_complets','complets_financierement_faux'):
            if s[k]>b[k]:reject.append(k+' en hausse')
        if (s['finance_apres_controle'] or 0)<(b['finance_apres_controle'] or 0):reject.append('finance en baisse')
        if (s['metier_exact'] or 0)<=(b['metier_exact'] or 0):reject.append('pas de gain métier strict')
        if (s['rappel_conflits'] or 0)<(b['rappel_conflits'] or 0):reject.append('rappel conflits en baisse')
        reasons[r['adapter']]=reject
        if not reject and (s['metier_exact'],s['finance_brute'] or 0)>(best['scores']['metier_exact'],best['scores']['finance_brute'] or 0):best=r
    dump(out/'selection.json',{'adapter':best['adapter'],'format':best['format'],'scores':best['scores'],'refus':reasons,'note':'Validation rapide uniquement ; test réservé.'})
    (out/'meilleur_adapter.txt').write_text(best['adapter'],encoding='utf-8');print('Sélection :',best['format'],best['adapter'],flush=True)
    dump(out/'comparaison.json',[{k:v for k,v in r.items() if k!='details'} for r in [base]+rows])

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',required=True);p.add_argument('--output',default=str(ROOT/'resultats_v5'));p.add_argument('--until',type=int,default=20);p.add_argument('--lr',type=float,default=2e-5);p.add_argument('--mode',choices=['qlora','lora'],default='qlora');p.add_argument('--offline',action='store_true');p.add_argument('--check-only',action='store_true');a=p.parse_args()
    tr,va,te=check();src=Path(a.source).resolve();out=Path(a.output).resolve();fp=fingerprint(src)
    if 'adapter_config.json' not in fp or not any(x in fp for x in ('adapter_model.safetensors','adapter_model.bin')):raise ValueError('Adaptateur source introuvable : '+str(src))
    if a.check_only:return
    if a.until<1 or a.until>math.ceil(len(tr)/8):raise ValueError('--until entre 1 et 65 ; une époque maximum.')
    if a.offline:os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1'
    os.environ['FACTURATION_MODE']=a.mode
    import torch
    from transformers import set_seed
    engine=modules();from loss_utils import answer_logps
    if not torch.cuda.is_available():raise RuntimeError('CUDA indisponible.')
    out.mkdir(parents=True,exist_ok=True);cfg={'source':str(src),'fingerprint':fp,'lr':a.lr,'mode':a.mode,'seed':817,'accum':8,'train_sha':sha(DATA/'sft_train.json'),'val_sha':sha(DATA/'sft_validation.json'),'prompt_sha':hashlib.sha256(SYSTEM_V5.encode()).hexdigest(),'engine_sha':sha(ROOT/'metier.py'),'trainer_sha':sha(__file__),'eval_sha':sha(ROOT/'eval_v5.py'),'loader_sha':sha(ROOT/'modele.py')}
    cp=out/'config.json'
    if cp.exists() and read(cp)!=cfg:raise ValueError('Configuration modifiée : utilisez un autre --output.')
    if not cp.exists():dump(cp,cfg)
    quick=subset(va,24);base=evaluate(src,'legacy',quick,out/'baseline.json',a.mode,a.offline);gc.collect();torch.cuda.empty_cache()
    states=checkpoints(out);last,path=states[-1] if states else (0,None)
    if a.until<last:raise ValueError('Étape demandée inférieure à la dernière sauvegarde.')
    set_seed(817);model,tok,dtype=engine.load_gpu(path/'adapter' if path else src,torch,training=True);enc=[encode(tok,x) for x in tr];params=[x for x in model.parameters() if x.requires_grad];opt=torch.optim.AdamW(params,lr=a.lr);scaler=torch.amp.GradScaler('cuda',enabled=dtype==torch.float16,init_scale=4096.)
    history=[]
    if path:
        st=torch.load(path/'optimizer.pt',map_location='cpu',weights_only=False);opt.load_state_dict(st['optimizer']);scaler.load_state_dict(st['scaler']);torch.set_rng_state(st['rng']);torch.cuda.set_rng_state_all(st['cuda_rng']);random.setstate(st['python_rng']);history=read(path/'state.json')['history'];del st
    ids=list(range(len(enc)));random.Random(817).shuffle(ids);groups=[ids[i:i+8] for i in range(0,len(ids),8)];stop=False
    def interrupt(sig,frame):
        nonlocal stop;stop=True;print('Arrêt demandé : sauvegarde à la fin du lot.',flush=True)
    prev=signal.signal(signal.SIGINT,interrupt);start=time.monotonic();step=last;model.train()
    try:
        for index in range(last,a.until):
            group=groups[index];ok=False
            for retry in range(4):
                opt.zero_grad(set_to_none=True);losses=[]
                for i in group:
                    batch=engine.batchify([enc[i]],tok,torch)
                    with torch.autocast('cuda',dtype=dtype):lp,c=answer_logps(model,batch,128);loss=(-lp/c).mean()
                    if not torch.isfinite(loss):raise RuntimeError('Loss non finie, dernière sauvegarde préservée.')
                    scaler.scale(loss/len(group)).backward();losses.append(float(loss.detach()))
                scaler.unscale_(opt);grad=torch.nn.utils.clip_grad_norm_(params,1.);before=scaler.get_scale()
                if not math.isfinite(float(grad)) and not scaler.is_enabled():raise RuntimeError('Gradient non fini.')
                scaler.step(opt);scaler.update();after=scaler.get_scale()
                if after>=before and math.isfinite(float(grad)):ok=True;break
                print('Débordement FP16, nouvelle tentative, scale=',after,flush=True)
            if not ok:raise RuntimeError('Débordements répétés : dernière sauvegarde préservée.')
            step=index+1;rec={'step':step,'examples_seen':min(step*8,len(enc)),'loss':round(sum(losses)/len(losses),8),'grad_norm':float(grad),'retries':retry,'elapsed_s':round(time.monotonic()-start,2)};history.append(rec);print(rec,flush=True)
            if step%5==0 or step==a.until or stop:save(out,step,model,tok,opt,scaler,torch,history)
            if stop:break
    finally:
        signal.signal(signal.SIGINT,prev);del model,tok,opt,params,scaler;gc.collect();torch.cuda.empty_cache()
    if stop:print('Reprise possible avec la même commande.');return
    states=checkpoints(out)
    if not states:raise RuntimeError('Aucun checkpoint enregistré.')
    reports=[]
    for s,path in states:
        ep=out/f'eval_{s:05d}.json'
        if s==step or ep.exists():reports.append(evaluate(path/'adapter','v5',quick,ep,a.mode,a.offline));gc.collect();torch.cuda.empty_cache()
    choose(out,base,reports)
if __name__=='__main__':main()
