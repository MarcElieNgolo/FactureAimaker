"""Log-probabilités exactes des tokens assistant, par petits blocs de vocabulaire.
Pour Qwen2 + LoRA standard uniquement. Le head est évalué par blocs de tokens,
avec recomputation au backward pour éviter de conserver tous les logits.
"""
def answer_logps(model,batch,chunk=128):
    import torch
    import torch.nn.functional as F
    from torch.utils.checkpoint import checkpoint
    base=model.get_base_model()
    hidden=base.model(input_ids=batch['input_ids'],attention_mask=batch['attention_mask'],use_cache=False,return_dict=True).last_hidden_state
    labels=batch['labels'][:,1:]
    counts=(labels!=-100).sum(dim=1)
    if (counts==0).any():raise ValueError('Aucun token assistant dans un exemple')
    def block_loss(h,y):
        return F.cross_entropy(base.lm_head(h).float(),y,reduction='sum')
    sums=[]
    for i in range(labels.size(0)):
        mask=labels[i]!=-100
        h=hidden[i,:-1][mask]; y=labels[i][mask]
        parts=[]
        for j in range(0,len(y),chunk):
            hh=h[j:j+chunk]; yy=y[j:j+chunk]
            if torch.is_grad_enabled() and hh.requires_grad:
                parts.append(checkpoint(block_loss,hh,yy,use_reentrant=False,preserve_rng_state=False))
            else:parts.append(block_loss(hh,yy))
        sums.append(-torch.stack(parts).sum())
    return torch.stack(sums),counts
