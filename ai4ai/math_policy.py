"""Auditable arithmetic curriculum and bounded, error-driven search policy.

This policy consumes development results only. Sealed-test scores never feed
round planning. It is an explicit rule-based v1, not a self-modifying agent.
"""
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

FAMILIES=('add_sub','multiplication','composition')
FAMILY_NAMES={'add_sub':'加减与进退位','multiplication':'多位数乘法','composition':'组合运算'}
SUITE='math-improvement-v1'

def question(rng,family,tier):
    if family=='add_sub':
        low,high={1:(2,99),2:(1000,99999),3:(10000,999999)}[tier]
        a,b=rng.randint(low,high),rng.randint(low,high);op=rng.choice(['+','-'])
        expression=f'{a} {op} {b}';answer=a+b if op=='+' else a-b
        solution=f'{expression} = {answer}.'
    elif family=='multiplication':
        low,high={1:(2,40),2:(111,999),3:(500,1999)}[tier]
        a,b=rng.randint(low,high),rng.randint(low,high)
        expression=f'{a} * {b}';answer=a*b;solution=f'{expression} = {answer}.'
    else:
        low,high={1:(2,20),2:(31,199),3:(100,499)}[tier]
        a,b,c,d=[rng.randint(low,high) for _ in range(4)]
        left,right=a*b,c*d;answer=left+right
        expression=f'({a} * {b}) + ({c} * {d})'
        solution=f'{a} * {b} = {left}; {c} * {d} = {right}; {left} + {right} = {answer}.'
    prompt=f'Calculate {expression}. Reply with only the integer result, prefixed by Answer:. Do not explain or show steps.'
    return {'prompt':prompt,'answer':answer,'solution':solution,'family':family,'difficulty':tier,'suite':SUITE,
            'messages':[{'role':'user','content':prompt},{'role':'assistant','content':f'Answer: {answer}'}]}

def rows(seed,count,tier,split,excluded=None,focus=None):
    rng=random.Random(seed);seen=set(excluded or []);result=[]
    while len(result)<count:
        family=rng.choices(FAMILIES,weights=[4 if f==focus else 1 for f in FAMILIES])[0] if focus else FAMILIES[len(result)%3]
        row=question(rng,family,tier)
        if row['prompt'] in seen:continue
        seen.add(row['prompt'])
        row.update(sample_id=f'{split}-{seed}-{len(result):03d}',split=split)
        result.append(row)
    return result

def write_rows(path,values):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in values))

def build_suite(directory,seed,excluded=None):
    directory=Path(directory);seen=set(excluded or []);groups={}
    for split,count,tier,offset in [('dev',48,2,11),('guard',24,1,23),('test',24,2,37)]:
        group=rows(seed+offset,count,tier,split,seen);seen.update(r['prompt'] for r in group)
        path=directory/('sealed/test.jsonl' if split=='test' else f'{split}.jsonl');write_rows(path,group)
        groups[split]={'count':count,'path':str(path.relative_to(directory)),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    manifest={'source':'AI4AI verified procedural arithmetic v1','seed':seed,'splits':groups,'development_rows':48,'guard_rows':24,'sealed_test_rows':24,'families':list(FAMILIES),'deduplicated':True,'disjoint_prompts':True,'known_source_excluded_prompts':len(excluded or []),'sealed_test_policy':'Excluded from strategy and promotion feedback; evaluated only at finalization.','scope':'Procedural arithmetic pilot, not broad mathematical reasoning.'}
    (directory/'dataset-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    return manifest

def build_round(directory,round_number,seed,focus,tier,count=192):
    directory=Path(directory);excluded=set()
    for path in [directory/'dev.jsonl',directory/'guard.jsonl',directory/'sealed/test.jsonl']:
        excluded.update(json.loads(line)['prompt'] for line in path.read_text().splitlines())
    # Also deduplicate against previous rounds, so retries do not repeat data.
    for path in (directory/'rounds').glob('round-*/train.jsonl'):
        excluded.update(json.loads(line)['prompt'] for line in path.read_text().splitlines())
    values=rows(seed+round_number*1009,count,tier,f'train-r{round_number}',excluded,focus)
    target=directory/'rounds'/f'round-{round_number}'/'train.jsonl';write_rows(target,values)
    manifest={'round':round_number,'seed':seed+round_number*1009,'train_rows':len(values),'focus':focus,'difficulty':tier,'family_counts':dict(Counter(r['family'] for r in values)),'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),'disjoint_from_all_evaluation_and_previous_training':True}
    (target.parent/'dataset-manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
    return manifest

def choose_strategy(development,stalls,round_number,method="sft"):
    groups=development['by_family']
    focus=min(FAMILIES,key=lambda family:(groups[family]['accuracy'],FAMILIES.index(family)))
    accuracy=groups[focus]['accuracy'];difficulty=1 if accuracy<.5 else 3 if accuracy>=.85 else 2
    if method=='merge':return {'policy':'error-driven-math-v1','round':round_number,'method':'merge','focus':focus,'focus_name':FAMILY_NAMES[focus],'difficulty':difficulty,'learning_rate':None,'training_rows':0,'reason':'选择融合候选，评测后决定是否继承','feedback_source':'development only; no sealed-test feedback'}
    lr=(1e-5 if method=="sft" else 5e-7)*(.5**min(stalls,2))
    return {'policy':'error-driven-math-v1','round':round_number,'method':method,'focus':focus,'focus_name':FAMILY_NAMES[focus],'difficulty':difficulty,'learning_rate':lr,'training_rows':192,
            'reason':f'使用 {method.upper()}。开发集薄弱项为{FAMILY_NAMES[focus]}（{groups[focus]["correct"]}/{groups[focus]["count"]}）；增加该类新样本，使用难度 {difficulty}。连续 {stalls} 轮未晋升，学习率设为 {lr:g}。',
            'feedback_source':'development only; sealed-test scores are not available to this policy'}

def promotion(best,candidate_dev,candidate_guard):
    for prior,candidate in [(best['development'],candidate_dev),(best['guard'],candidate_guard)]:
        for key in ['count','scorer_version','questions_sha256','generation_settings']:
            if prior.get(key)!=candidate.get(key):raise ValueError('Evaluation settings or questions changed; refusing model promotion')
    improves=candidate_dev['correct']>best['development']['correct']
    no_regression=all(candidate_guard['by_family'][f]['correct']>=best['guard']['by_family'][f]['correct'] for f in FAMILIES)
    return improves and no_regression,('开发集改善且各类回归检查未退化' if improves and no_regression else '回归检查出现退化，保留已有最佳版本' if not no_regression else '开发集未严格改善，保留已有最佳版本')
