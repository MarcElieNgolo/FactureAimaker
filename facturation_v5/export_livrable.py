"""Export reproductible : sources sélectionnées, adaptateur, données et documentation. Pas de venv ni données de session."""
import argparse, hashlib, json, zipfile, tempfile, shutil
from pathlib import Path
from serveur import choose,ROOT
V3=ROOT.parent/'facturation_v3_local'

def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--adapter');p.add_argument('--format',choices=['legacy','v5']);p.add_argument('--sans-poids',action='store_true');a=p.parse_args()
    adapter,fmt=choose();adapter=Path(a.adapter).resolve() if a.adapter else adapter.resolve();fmt=a.format or fmt
    dest=Path(a.output).expanduser().resolve();dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.suffix.lower()!='.zip':p.error('--output doit se terminer par .zip')
    if not a.sans_poids and (not (adapter/'adapter_config.json').is_file() or not (adapter/'adapter_model.safetensors').is_file()):p.error('Adaptateur safetensors sélectionné introuvable : '+str(adapter))
    with tempfile.TemporaryDirectory() as tmp:
        stage=Path(tmp)/'Facturation_Livrable';stage.mkdir();app=stage/'facturation_v5';app.mkdir();runtime=stage/'facturation_v3_local';runtime.mkdir()
        for name in ('build_corpus.py','dialogue.py','documents.py','eval_v5.py','export_livrable.py','infer_v5.py','metier.py','modele.py','serveur.py','studio.py','tests_archive.py','tests_context_progress.py','tests_device.py','tests_dialogue_studio.py','tests_documents.py','tests_metier.py','tests_regression_v51.py','tests_serveur.py','tests_strict_qr.py','tests_studio.py','tests_voice_recovery.py','tests_short_clarifications.py','train_v5.py','verifier.py'):
            shutil.copy2(ROOT/name,app/name)
        for name in ('README.md','README_V51.md','README_LIVRABLE.md','SOUMISSION_DEVPOST.md','DEMO.md','README_STUDIO.md','requirements_studio.txt','PROVENANCE.md'):
            shutil.copy2(ROOT/name,app/name)
        for folder, names in (('web',('index.html','style.css','app.js','archive.html','archive.css','archive.js')),('data',('audit.json','dialogues_regression.json','sft_nouveaux.json','sft_test.json','sft_train.json','sft_validation.json'))):
            (app/folder).mkdir()
            for name in names:shutil.copy2(ROOT/folder/name,app/folder/name)
        for name in ('engine_resume.py','common_v1.py','loss_utils.py','requirements_local.txt'):
            shutil.copy2(V3/name,runtime/name)
        if not a.sans_poids:
            target=app/'modele_retenu';target.mkdir()
            allow=('adapter_config.json','adapter_model.safetensors','tokenizer_config.json','tokenizer.json','special_tokens_map.json','added_tokens.json','vocab.json','merges.txt','chat_template.jinja')
            for n in allow:
                if (adapter/n).is_file():shutil.copy2(adapter/n,target/n)
            cfg=json.loads((target/'adapter_config.json').read_text(encoding='utf-8-sig'));cfg['base_model_name_or_path']='Qwen/Qwen2.5-0.5B-Instruct';(target/'adapter_config.json').write_text(json.dumps(cfg,ensure_ascii=False,indent=2),encoding='utf-8')
            (app/'modele_selection.json').write_text(json.dumps({'adapter':'modele_retenu','format':fmt},indent=2),encoding='utf-8')
        shutil.copy2(ROOT/'README_LIVRABLE.md',stage/'README.md');shutil.copy2(ROOT/'SOUMISSION_DEVPOST.md',stage/'SOUMISSION_DEVPOST.md');shutil.copy2(ROOT/'DEMO.md',stage/'DEMO.md');shutil.copy2(ROOT/'PROVENANCE.md',stage/'PROVENANCE.md')
        (stage/'.gitignore').write_text('**/__pycache__/\n*.pyc\n.venv/\n*.sqlite3*\n*.db*\n.env*\n*.log\n*.zip\n',encoding='utf-8')
        (stage/'MANIFEST.json').write_text(json.dumps({'base':'Qwen/Qwen2.5-0.5B-Instruct','adapter_inclus':not a.sans_poids,'format':fmt,'fichiers':{str(x.relative_to(stage)).replace('\\','/'):sha(x) for x in sorted(stage.rglob('*')) if x.is_file()}},ensure_ascii=False,indent=2),encoding='utf-8')
        temp=dest.with_suffix('.tmp.zip')
        with zipfile.ZipFile(temp,'w',zipfile.ZIP_DEFLATED,compresslevel=5) as z:
            for f in sorted(stage.rglob('*')):
                if f.is_file():z.write(f,str(f.relative_to(stage.parent)).replace('\\','/'))
        with zipfile.ZipFile(temp) as z:
            if z.testzip():raise RuntimeError('ZIP corrompu')
        temp.replace(dest)
    print('Livrable :',dest,'|',round(dest.stat().st_size/1024**2,2),'Mio | adaptateur inclus :',not a.sans_poids)
if __name__=='__main__':main()
