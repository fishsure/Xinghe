"""Small auditable mathematical primitives; no framework import in the API.

GRPO normalization and k3/K1 estimators follow the locally installed veRL 0.9
objectives. This scoped implementation has one on-policy optimizer update per
sampled group and seq-mean-token-mean aggregation; no Ray/vLLM service is started.
See docs/RL_OPD.md and docs/PROVENANCE.md for scope and reference fingerprints.
"""
import math
from .answers import parse_answer

def exact_reward(completion,answer):
    if type(answer)is not int:raise ValueError('An exact integer ground truth is required')
    predicted=parse_answer(completion)
    return float(predicted==answer),predicted

def grpo_advantages(rewards):
    if len(rewards)<2 or not all(math.isfinite(x) for x in rewards):raise ValueError('A finite group of at least two rewards is required')
    mean=sum(rewards)/len(rewards)
    std=math.sqrt(sum((r-mean)**2 for r in rewards)/(len(rewards)-1))
    return [(r-mean)/(std+1e-6) for r in rewards],std

def clipped_policy_loss(torch,current,old,advantages,clip=.2):
    ratio=(current-old).clamp(-20,20).exp()
    plain=-advantages*ratio
    clipped=-advantages*ratio.clamp(1-clip,1+clip)
    return torch.maximum(plain,clipped).mean(),(clipped>plain).float().mean()

def reference_kl(torch,current,reference):
    gap=(reference-current).clamp(-20,20)
    return (gap.exp()-gap-1).clamp(0,10)

def opd_advantages(old,teacher):
    # Pure sampled reverse-KL K1 policy-gradient distillation. Scores are for
    # the STUDENT'S sampled tokens, never teacher-generated/SFT target strings.
    # Match the reference loss_max_clamp=10, leaving negative K1 values valid.
    return -(old-teacher).clamp(min=-10,max=10).detach()


def response_log_distribution(logits,prompt_length,response_length):
    """Align causal logits to response labels, including the generated EOS."""
    if logits.ndim!=2 or prompt_length<1 or response_length<1 or logits.shape[0]!=prompt_length+response_length:raise ValueError('Invalid prompt/response logit alignment')
    return logits[prompt_length-1:prompt_length+response_length-1].float().log_softmax(-1)
