# Installation and troubleshooting

## Requirements
Windows, Python 3.11, a recent Edge or Chrome browser, sufficient RAM and disk space, microphone for voice input. NVIDIA CUDA is optional. Development hardware: GTX 1660 Ti (6 GB). CPU inference is slower and uses FP32. No API key is required for local model inference.

Download the [release](https://github.com/MarcElieNgolo/FactureAimaker/releases/latest), extract it, and open PowerShell inside the extracted `Facturation_Livrable` directory. Do not install into the original development directory.

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

### CPU installation
```powershell
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r .\facturation_v3_local\requirements_local.txt
python -m pip install -r .\facturation_v5\requirements_studio.txt
python .\facturation_v5\studio.py --prompt-original --cpu
```

### NVIDIA installation (instead of CPU installation)
```powershell
python -m pip install torch==2.6.0 --index-url https://download.pytorch.org/whl/cu124
python -m pip install -r .\facturation_v3_local\requirements_local.txt
python -m pip install -r .\facturation_v5\requirements_studio.txt
python .\facturation_v5\studio.py --prompt-original
```

Open http://127.0.0.1:8766/. The default mode prefers CUDA and falls back to CPU when CUDA is unavailable or a CUDA memory error is handled. `--gpu` forces GPU; `--cpu --cpu-threads 2` limits CPU threads. `--offline` requires a cached base model. The base model is Qwen/Qwen2.5-0.5B-Instruct; the release includes the selected adapter, not the base weights. First extraction may take longer. CPU installation on a clean judge machine has not been independently verified.

### UI-only demonstration
Install `requirements_studio.txt` and run `python .\facturation_v5\studio.py --demo`. This uses simulated extraction, not the trained model.

## Troubleshooting
- Microphone: allow browser permission, select an input device, or use text entry.
- Slow inference: wait for first load, use GPU if available; CPU is slower.
- CUDA memory: stop competing GPU workloads or use `--cpu`.
- Database busy: stop duplicate Studio instances; keep the database intact. Restart the server. Do not delete account data.
- PDF blocked: complete mandatory fields, resolve ambiguities and check the review confirmation box.
- Sharing: localhost links work only on the host. See the user guide for LAN setup.
- PowerShell activation blocked: use `.venv\Scripts\python.exe` directly instead of `python`.

Stop the server with Ctrl+C. Back up the SQLite database with the server stopped. Do not publish it.

- If the browser disconnects during PDF generation, reload the workspace or check **Mes documents** before retrying; the document may already have been saved.
- The archive page does not require model inference. Date ranges and pagination are validated on the server.

## v1.2 welcome and context
No new dependency is required. The historical system prompt is retained. Use `--reextract-all` only to audit every accepted clarification with the model; normal mode is faster. The spoken guide may require a browser click. The English guide does not translate transaction input.

## First launch and registration (v1.3.1)
After startup, create a local seller account with a **new, unused seller name** and a password of 8–128 characters. No pre-existing account or shared password is required. If a name is taken, use your original password to sign in or register a different name. See the [illustrated guide](USER_GUIDE.md).

If `ModuleNotFoundError: No module named 'reportlab'` occurs, check that the virtual environment is active and install the Studio requirements using the same Python interpreter. For example:

```powershell
.\.venv\Scripts\python.exe -m pip install -r .\facturation_v5\requirements_studio.txt
.\.venv\Scripts\python.exe .\facturation_v5\studio.py --prompt-original
```

The normal command prefers GPU and falls back to CPU when supported. Avoid `--offline` on a fresh installation unless the base model is already cached. A fresh-machine installation has not yet been independently verified.
