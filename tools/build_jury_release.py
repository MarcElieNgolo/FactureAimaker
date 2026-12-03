"""Add reviewed public documentation to a locally exported weighted release.
Run from the publication repo; never copy a live account database.
"""
import argparse, hashlib, json, zipfile
from pathlib import Path, PurePosixPath
ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'Facturation_Livrable/'
DOCS = ['README.md', 'DEMO.md', 'PROVENANCE.md', 'SOUMISSION_DEVPOST.md',
        'docs/INSTALLATION.md', 'docs/USER_GUIDE.md', 'docs/MODEL_CARD.md',
        'docs/TECHNICAL_ARCHITECTURE.md', 'docs/EVALUATION.md', 'media/README.md']
IMAGES = ['01_registration','02_workspace','03_ai_processing','04_clarification_and_review',
          '05_document_preview','06_confirmation','07_export_controls','08_history',
          '09_temporary_sharing','10_completed_draft','11_confirmed_invoice']
DOCS += ['media/screenshots/'+n+'.png' for n in IMAGES]

def sha(b): return hashlib.sha256(b).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',required=True,type=Path); p.add_argument('--output',required=True,type=Path)
    a=p.parse_args(); src=a.input.resolve(); dst=a.output.resolve()
    if src==dst: p.error('Use different input and output ZIP paths.')
    with zipfile.ZipFile(src) as z:
        if z.testzip(): raise ValueError('Input ZIP CRC check failed')
        entries={}
        for info in z.infolist():
            if info.is_dir(): continue
            n=info.filename
            if not n.startswith(PREFIX): raise ValueError('Unexpected ZIP root: '+n)
            name=n[len(PREFIX):]
            if not name or '\\' in name or any(x in ('','..','.') for x in name.split('/')) or ':' in name or name in entries:
                raise ValueError('Unsafe or duplicate path: '+name)
            if any(part.lower().startswith(('.env','.git','__pycache__')) and part != '.gitignore' for part in PurePosixPath(name).parts) or any(x in name.lower() for x in ('.sqlite','.db','/venv/','/.venv/')):
                raise ValueError('Private or unexpected file: '+name)
            entries[name]=z.read(info)
    manifest=json.loads(entries.pop('MANIFEST.json'))
    if manifest.get('fichiers')!={n:sha(b) for n,b in entries.items()}: raise ValueError('Input manifest mismatch')
    for n in ('facturation_v5/modele_retenu/adapter_model.safetensors','facturation_v5/modele_retenu/adapter_config.json','facturation_v5/tests_short_clarifications.py','facturation_v5/web/archive.html'):
        if not entries.get(n): raise ValueError('Required v1.3.1 file missing: '+n)
    if not manifest.get('adapter_inclus'): raise ValueError('The trained adapter must be included')
    # Verify that the runtime patch published in Git matches the exported runtime.
    for n in ('dialogue.py','metier.py','serveur.py','studio.py','web/app.js','export_livrable.py','tests_voice_recovery.py','tests_short_clarifications.py','README_STUDIO.md','README_LIVRABLE.md'):
        name='facturation_v5/'+n
        if (ROOT/name).read_bytes().replace(b'\r\n',b'\n') != entries[name].replace(b'\r\n',b'\n'):
            raise ValueError('Publication and exported runtime differ: '+name)
    for n in DOCS: entries[n]=(ROOT/n).read_bytes()
    manifest['release']='1.3.1';manifest['fichiers']={n:sha(b) for n,b in sorted(entries.items())}
    entries['MANIFEST.json']=json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf-8')
    dst.parent.mkdir(parents=True,exist_ok=True); tmp=dst.with_suffix('.tmp.zip')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for n,b in sorted(entries.items()): z.writestr(PREFIX+n,b)
    with zipfile.ZipFile(tmp) as z:
        if z.testzip(): raise ValueError('Output ZIP CRC check failed')
        for n,h in manifest['fichiers'].items():
            if sha(z.read(PREFIX+n))!=h: raise ValueError('Output manifest mismatch: '+n)
    tmp.replace(dst)
    print(f'Jury release: {dst} | {dst.stat().st_size/1024**2:.2f} MiB | {len(entries)} files | adapter included')
    print('ZIP SHA256:',sha(dst.read_bytes()))
if __name__=='__main__':main()
