# Model card

Base: [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct). Adaptation: supervised fine-tuning with LoRA; legacy V3 SFT adapter selected for the final hybrid system. The foundation model is pretrained, not trained from scratch by the participant.

Intended use: French sales extraction for invoice and receipt drafts. The output is structured transaction data, not a final financial decision. Python validation and explicit user review are required.

Development explored V2, V3 SFT, DPO and later hybrid candidates. DPO showed undesirable behavior and was not selected. The historical prompt is retained for compatibility. Training examples are predominantly synthetic; some product labels were adapted from retail dataset previews. See provenance for attribution and redistribution checks.

Limitations: speech transcription errors, ambiguous prices, names, multiple items and unseen phrasing can cause extraction errors. No guarantee of accuracy, fiscal compliance or multilingual performance. CPU mode uses FP32 and may be slower. The model adapter is included in the release; base weights are fetched separately.

## Release v1.3.1
No additional model training was performed for this release. Improvements concern evidence recovery, memory, short clarifications, and account access. The 67 Windows tests exercise software behavior, mostly with simulated extraction; real model accuracy is not established by that count.
