"""Scoped single-device GRPO / sampled reverse-KL on-policy distillation.

Rollouts are sampled from the current student at temperature 1 with no top-k/p
filtering. Only response-token likelihoods enter the loss. Teacher/reference
weights are frozen; task rewards are diagnostic only for OPD. See RL_OPD.md.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ai4ai.answers import SCORER_VERSION
from ai4ai.onpolicy_math import exact_reward,grpo_advantages,clipped_policy_loss,reference_kl,opd_advantages,response_log_distribution
from ai4ai.model_inspection import inspect_model,compatible

def write_json(path,value):
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(value,ensure_ascii=False,indent=2));temp.replace(path)

def phase(name,step):print(json.dumps({'event':'onpolicy_phase','phase':name,'step':step}),flush=True)

def train(plan_path):
    plan_path=Path(plan_path).resolve()
    if ROOT/'runs' not in plan_path.parents:raise ValueError('Worker plan must belong to this workspace run')
    plan=json.loads(plan_path.read_text());method=plan['method'];steps=plan['steps'];group=plan['rollouts'];limit=plan['max_new_tokens']
    if method not in {'rl','opd'} or type(steps)is not int or not 1<=steps<=20 or type(group)is not int or not 2<=group<=8 or type(limit)is not int or not 16<=limit<=256:raise ValueError('Invalid bounded worker plan')
    target=(ROOT/plan['output_path']).resolve()
    if target!=plan_path.parent:raise ValueError('Worker output must be its owned plan directory')
    data_path=(ROOT/plan['data_path']).resolve()
    if hashlib.sha256(data_path.read_bytes()).hexdigest()!=plan['dataset_sha256']:raise ValueError('On-policy data changed before launch')
    rows=[json.loads(line) for line in data_path.read_text().splitlines() if line.strip()]
    if not rows or any(type(r.get('answer'))is not int or not isinstance(r.get('prompt'),str) for r in rows):raise ValueError('Integer-verifiable prompts are required')
    model_path=(ROOT/plan['model_path']).resolve()
    teacher_path=(ROOT/plan['teacher_path']).resolve() if method=='opd' else model_path
    if method=='opd' and not compatible(inspect_model(model_path),inspect_model(teacher_path)):raise ValueError('Teacher and student token vocabularies differ')
    phase('loading_models',0)
    import torch
    import torch_npu
    from transformers import AutoModelForCausalLM,AutoTokenizer
    torch.set_num_threads(1);torch.manual_seed(plan['seed']);torch.npu.set_device(0)
    rng=random.Random(plan['seed']);rng.shuffle(rows)
    tokenizer=AutoTokenizer.from_pretrained(model_path,local_files_only=True)
    actor=AutoModelForCausalLM.from_pretrained(model_path,dtype=torch.float32,local_files_only=True,attn_implementation='eager').to('npu:0').eval()
    auxiliary=AutoModelForCausalLM.from_pretrained(teacher_path,dtype=torch.bfloat16 if method=='opd' else torch.float32,local_files_only=True,attn_implementation='eager').to('npu:0').eval()
    auxiliary.requires_grad_(False)
    if any(p.requires_grad for p in auxiliary.parameters()):raise RuntimeError('Auxiliary policy must be frozen')
    optimizer=torch.optim.AdamW(actor.parameters(),lr=plan['learning_rate'],weight_decay=0.0,foreach=False)
    anchor=next(p for p in reversed(list(actor.parameters())) if p.ndim==1 and p.numel()<=65536)
    teacher_anchor=next(p for p in reversed(list(auxiliary.parameters())) if p.ndim==1 and p.numel()<=65536)
    teacher_before=teacher_anchor.detach().float().cpu().clone()
    total_delta=0.0;updates=0;skipped=0;all_metrics=[];cursor=0;started=time.monotonic()
    trace_file=(target/'onpolicy-rollouts.jsonl').open('w')

    def record(value):trace_file.write(json.dumps(value,ensure_ascii=False)+'\n');trace_file.flush()
    def token_scores(model,prompt_ids,response_ids,gradient=False):
        ids=torch.tensor([prompt_ids+response_ids],dtype=torch.long,device='npu:0')
        with torch.set_grad_enabled(gradient),torch.autocast(device_type='npu',dtype=torch.bfloat16):
            logits=model(input_ids=ids,attention_mask=torch.ones_like(ids),use_cache=False).logits[0]
            distribution=response_log_distribution(logits,len(prompt_ids),len(response_ids))
            sampled=distribution.gather(-1,torch.tensor(response_ids,dtype=torch.long,device='npu:0').unsqueeze(-1)).squeeze(-1)
            detached=distribution.detach();entropy=-(detached.exp()*detached).sum(-1).mean().item()
        return sampled,entropy

    try:
        for step in range(1,steps+1):
            batch=None;advantages=None
            for attempt in range(1,plan['max_group_attempts']+1 if method=='rl' else 2):
                phase('rolling_out',step)
                row=rows[cursor%len(rows)];cursor+=1
                text=tokenizer.apply_chat_template([{'role':'user','content':row['prompt']}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
                prompt_ids=tokenizer.encode(text,add_special_tokens=False)
                if not 1<=len(prompt_ids)<=256:raise ValueError('On-policy prompt exceeds the validated 256-token limit')
                batch=[]
                for sample in range(group):
                    prompt=torch.tensor([prompt_ids],dtype=torch.long,device='npu:0');sample_started=time.monotonic()
                    with torch.inference_mode(),torch.autocast(device_type='npu',dtype=torch.bfloat16):
                        generated=actor.generate(input_ids=prompt,attention_mask=torch.ones_like(prompt),max_new_tokens=limit,do_sample=True,temperature=1.0,top_k=0,top_p=1.0,typical_p=1.0,repetition_penalty=1.0,eos_token_id=tokenizer.eos_token_id,pad_token_id=tokenizer.eos_token_id,use_cache=True)
                    response=generated[0,len(prompt_ids):].tolist()
                    if not response:raise RuntimeError('Student generated an empty response')
                    completion=tokenizer.decode(response,skip_special_tokens=True);reward,predicted=exact_reward(completion,row['answer'])
                    trace_id=f's{step}-g{attempt}-r{sample}'
                    value={'event':'rollout','trace_id':trace_id,'step':step,'group_id':attempt,'sample_index':sample,'method':method,'prompt':row['prompt'],'completion':completion,'response_token_ids':response,'response_tokens':tokenizer.convert_ids_to_tokens(response),'answer':row['answer'],'predicted':predicted,'reward':reward,'reward_used_for_training':method=='rl','generated_tokens':len(response),'hit_token_limit':len(response)>=limit,'latency_seconds':round(time.monotonic()-sample_started,3),'policy_version':step-1,'teacher':plan.get('teacher'),'scorer_version':SCORER_VERSION,'decoding':'student sampling: temperature=1, top_p=1, top_k=0, thinking disabled'}
                    record(value);batch.append({'prompt':prompt_ids,'response':response,'record':value})
                if method=='opd':break
                advantages,std=grpo_advantages([r['record']['reward'] for r in batch])
                if std>0:break
                skipped+=1
                for row_adv,r in zip(advantages,batch):record({'event':'scoring','trace_id':r['record']['trace_id'],'advantage':row_adv,'used_for_update':False,'reason':'zero reward variance'})
            if method=='rl' and not std>0:raise RuntimeError('No informative GRPO reward group within the bounded sampling budget; requested optimizer step cannot be completed')
            # Re-score the student's own actions; cache only detached old-policy
            # and frozen-teacher/reference probabilities across backprop passes.
            phase('teacher_scoring' if method=='opd' else 'rl',step)
            for i,r in enumerate(batch):
                old,_=token_scores(actor,r['prompt'],r['response'])
                auxiliary_scores,_=token_scores(auxiliary,r['prompt'],r['response'])
                r['old']=old.detach().cpu();r['aux']=auxiliary_scores.detach().cpu()
                signal=opd_advantages(r['old'],r['aux']) if method=='opd' else torch.full_like(r['old'],advantages[i])
                r['signal']=signal
                record({'event':'scoring','trace_id':r['record']['trace_id'],'used_for_update':None,'scored':True,'advantage':signal.mean().item(),'student_log_probs':r['old'].tolist(),'teacher_log_probs':r['aux'].tolist() if method=='opd' else None,'reference_log_probs':r['aux'].tolist() if method=='rl' else None,'token_advantages':signal.tolist()})
            phase(method,step);optimizer.zero_grad(set_to_none=True)
            before=anchor.detach().float().cpu().clone();loss_value=0.0;kl_value=0.0;entropy_value=0.0;clip_value=0.0;k1_value=0.0;teacher_value=0.0
            for r in batch:
                current,entropy=token_scores(actor,r['prompt'],r['response'],gradient=True)
                old=r['old'].to('npu:0');aux=r['aux'].to('npu:0');signal=r['signal'].to('npu:0')
                policy_loss,clip_fraction=clipped_policy_loss(torch,current,old,signal,plan['clip_ratio'])
                kld=reference_kl(torch,current,aux).mean() if method=='rl' else current.new_zeros(())
                loss=(policy_loss+plan['kl_coef']*kld)/len(batch)
                if not torch.isfinite(loss):raise RuntimeError('Non-finite policy loss')
                loss.backward();loss_value+=loss.detach().item();kl_value+=kld.detach().item()/len(batch);entropy_value+=entropy/len(batch);clip_value+=clip_fraction.detach().item()/len(batch)
                k1_value+=(old-aux).mean().item()/len(batch);teacher_value+=aux.mean().item()/len(batch)
                del current,policy_loss,loss
            grad_norm=torch.nn.utils.clip_grad_norm_(actor.parameters(),1.0,error_if_nonfinite=True).item()
            if not grad_norm>0:raise RuntimeError('No nonzero policy gradient; refusing to claim an update')
            optimizer.step();updates+=1
            delta=(anchor.detach().float().cpu()-before).norm().item();total_delta+=delta
            if any(p.grad is not None for p in auxiliary.parameters()) or not torch.equal(teacher_before,teacher_anchor.detach().float().cpu()):raise RuntimeError('Frozen auxiliary policy changed')
            for r in batch:record({'event':'update','trace_id':r['record']['trace_id'],'used_for_update':True,'optimizer_step':step})
            metrics={'step':step,'train/loss':loss_value,'train/grad_norm':grad_norm,'train/lr':plan['learning_rate'],'reward/mean':sum(r['record']['reward'] for r in batch)/len(batch),'policy/entropy':entropy_value,'policy/clip_fraction':clip_value,'rollout/mean_length':sum(len(r['response']) for r in batch)/len(batch),'rollout/skipped_groups':skipped,'model/parameter_delta':delta}
            if method=='rl':metrics['policy/kl']=kl_value
            else:metrics.update({'distill/kl_k1':k1_value,'distill/teacher_logp':teacher_value})
            all_metrics.append(metrics)
            print(' - '.join(f'{key}:{value:.10g}' for key,value in metrics.items()),flush=True)
            write_json(target/'onpolicy-progress.json',{'method':method,'optimizer_steps':updates,'metrics':metrics,'parameter_delta_l2':total_delta})
        if not total_delta>0:raise RuntimeError('No observed parameter change')
        phase('exporting',updates)
        export=target/'model.tmp'
        if export.exists() or (target/'model').exists():raise FileExistsError('Refusing to overwrite an existing model export')
        actor.save_pretrained(export,safe_serialization=True);tokenizer.save_pretrained(export);export.rename(target/'model')
        write_json(target/'onpolicy-result.json',{'method':method,'optimizer_steps':updates,'teacher':plan.get('teacher'),'frozen_auxiliary_verified':True,'parameter_delta_l2':total_delta,'parameter_delta_scope':'sum of L2 changes of a trainable norm vector, checked after actual optimizer updates','skipped_groups':skipped,'generation_settings':{'temperature':1,'top_p':1,'top_k':0,'max_new_tokens':limit,'thinking':False},'loss': 'GRPO clipped outcome policy gradient + k3 KL' if method=='rl' else 'pure on-policy sampled reverse-KL k1 policy gradient','scorer_version':SCORER_VERSION,'metrics':all_metrics,'elapsed_seconds':round(time.monotonic()-started,3),'model_path':str((target/'model').relative_to(ROOT)),'scope':'single-device Qwen3 arithmetic adapter, no capability-improvement claim without independent evaluation','optimizer_resume_supported':False})
    finally:trace_file.close()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',required=True);args=p.parse_args()
    try:train(args.plan)
    except Exception as error:
        print(json.dumps({'event':'onpolicy_error','message':str(error)}),flush=True)
        raise
