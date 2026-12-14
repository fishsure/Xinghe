"""Optional CPU objective checks in the configured training environment.

Run separately from the stdlib control tests; imports Torch but not torch_npu.
"""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import torch
from ai4ai.onpolicy_math import clipped_policy_loss,reference_kl,opd_advantages,grpo_advantages,response_log_distribution

def check():
    torch.set_num_threads(1)
    logits=torch.tensor([[0.,0.],[0.,0.]],requires_grad=True)
    scores=logits.log_softmax(-1)[:,0];old=scores.detach().clone()
    adv=torch.tensor(grpo_advantages([1,0])[0]);loss,_=clipped_policy_loss(torch,scores,old,adv);loss.backward()
    assert logits.grad[0,0]<0 and logits.grad[1,0]>0
    teacher=torch.tensor([-.1,-2.],requires_grad=True);current=torch.tensor([-1.,-1.],requires_grad=True)
    advantages=opd_advantages(current.detach(),teacher)
    assert not advantages.requires_grad
    loss,_=clipped_policy_loss(torch,current,current.detach(),advantages);loss.backward()
    assert current.grad[0]<0 and current.grad[1]>0 and teacher.grad is None
    assert torch.equal(opd_advantages(torch.tensor([-40.,40.]),torch.zeros(2)),torch.tensor([10.,-10.]))
    assert torch.allclose(reference_kl(torch,torch.zeros(2),torch.zeros(2)),torch.zeros(2))
    x=torch.tensor([.5,-.5],requires_grad=True);loss,fraction=clipped_policy_loss(torch,x,torch.zeros(2),torch.tensor([1.,-1.]));loss.backward()
    assert fraction.item()==1 and torch.equal(x.grad,torch.zeros(2))
    logits=torch.zeros((6,3),requires_grad=True)
    distribution=response_log_distribution(logits,3,3)
    loss=-distribution.gather(-1,torch.tensor([[0],[1],[2]])).mean();loss.backward()
    assert torch.equal(logits.grad[:2],torch.zeros((2,3))) and torch.equal(logits.grad[5],torch.zeros(3))
    assert logits.grad[2:5].abs().sum()>0
    print('Response-only causal mask, policy gradient direction, frozen teacher, symmetric K1 clamp, clipping and k3 checks passed')
if __name__=='__main__':check()
