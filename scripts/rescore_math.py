"""Regrade saved completions without inference; preserve an audit of old scores."""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ai4ai.control import Control,atomic_json,utc
from evaluate_math import parse_answer,SCORER_VERSION

def rescore(run_id):
    if not re.fullmatch(r'run-[a-f0-9]{12}',run_id):raise ValueError('Invalid run ID')
    control=Control(ROOT);run=control.get(run_id)
    if run['status']!='succeeded' or run.get('kind')!='experiment':raise ValueError('Only completed experiments can be regraded')
    directory=ROOT/'runs'/run_id
    report=json.loads((directory/'evaluation.json').read_text())
    if report.get('scorer_version')==SCORER_VERSION:return report
    prior=re.sub(r'[^A-Za-z0-9_-]','_',str(report.get('scorer_version','legacy')))[:80]
    audit=directory/'scoring-audit'/(prior+'-to-'+SCORER_VERSION);audit.mkdir(parents=True,exist_ok=True)
    for name in ['baseline.jsonl','candidate.jsonl','baseline.summary.json','candidate.summary.json','evaluation.json','result.json']:
        if (audit/name).exists():raise ValueError('Audit exists; inspect before retrying a partial rescore')
        shutil.copy2(directory/name,audit/name)
    for phase in ['baseline','candidate']:
        rows=[json.loads(line) for line in (directory/f'{phase}.jsonl').read_text().splitlines() if line.strip()]
        for row in rows:
            row['predicted']=parse_answer(row['completion'])
            row['correct']=row['predicted']==row['answer']
            row['scorer_version']=SCORER_VERSION
        temp=directory/f'{phase}.jsonl.tmp'
        temp.write_text(''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in rows))
        temp.replace(directory/f'{phase}.jsonl')
        summary=json.loads((directory/f'{phase}.summary.json').read_text())
        summary.update(count=len(rows),correct=sum(row['correct'] for row in rows),accuracy=sum(row['correct'] for row in rows)/len(rows),scorer_version=SCORER_VERSION)
        atomic_json(directory/f'{phase}.summary.json',summary);report[phase]=summary
    gain=report['candidate']['accuracy']-report['baseline']['accuracy']
    report.update(accuracy_delta=gain,decision='candidate_better_on_pilot' if gain>0 else 'baseline_retained',best_model=(f'runs/{run_id}/checkpoints/global_step_{run["plan"]["steps"]}/model_world_size_1_rank_0.pt' if gain>0 else run['plan']['model_path']),scorer_version=SCORER_VERSION,rescored_at=utc(),scoring_audit=str(audit.relative_to(ROOT)),scoring_correction='Saved completions regraded with explicit final-answer extraction and display-wrapper support. Original scores preserved in a versioned scoring-audit directory. No inference or training repeated.')
    atomic_json(directory/'evaluation.json',report)
    run['evaluation']=report;control.save(run);atomic_json(directory/'result.json',run)
    baseline,candidate=report['baseline'],report['candidate']
    control.event(run_id,'evaluation_corrected',{'status':'succeeded','stage':'completed','message':f'按 {SCORER_VERSION} 对原始输出重新评分：基线 {baseline["correct"]}/{baseline["count"]}、候选 {candidate["correct"]}/{candidate["count"]}。决策 {report["decision"]}；原评分保存在版本审计目录。'})
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('run_id');args=parser.parse_args()
    print(json.dumps(rescore(args.run_id),ensure_ascii=False))
