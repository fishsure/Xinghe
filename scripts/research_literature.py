"""Collect a small auditable literature dossier; no model training or LLM keys."""
import argparse,json,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ai4ai.paper_sources import search,obtain_paper,paper_id
from engines.merge_models import atomic

def research(plan_path):
    path=Path(plan_path).resolve()
    if ROOT/'runs' not in path.parents:raise ValueError('Research plan must be owned by a workspace run')
    plan=json.loads(path.read_text());target=path.parent;papers_dir=target/'papers';papers_dir.mkdir(exist_ok=True)
    deadline=time.monotonic()+plan['max_runtime_seconds']-5;found={};queries=[];warnings=[]
    def publish(phase,**extra):
        value={'phase':phase,'found_papers':len(found),'max_papers':plan['max_papers'],**extra};atomic(target/'research-progress.json',value);print(json.dumps({'event':'research_progress',**value}),flush=True)
    publish('searching_literature')
    for identity in plan['paper_ids']:
        identity=paper_id(identity);found[identity]={'paper_id':identity,'title':identity,'authors':[],'abstract':'','published_at':None,'url':'https://arxiv.org/abs/'+identity}
    for query in plan['queries']:
        if time.monotonic()>deadline:break
        try:
            items=search(query,plan['max_papers'],deadline);queries.append({'query':query,'provider':'Hugging Face Papers','returned':len(items)})
            for item in items:
                if item['paper_id'] in found:found[item['paper_id']].update(item)
                elif len(found)<plan['max_papers']:found[item['paper_id']]=item
        except Exception as error:warnings.append({'query':query,'error':type(error).__name__})
    collected=[]
    for item in found.values():
        publish('reading_literature',collected_papers=len(collected),paper_id=item['paper_id'])
        value=obtain_paper(item,deadline);text=value.pop('text')
        # Source text lives only in ignored runtime artifacts.
        filename=value['paper_id']+'.txt';(papers_dir/filename).write_text(text)
        if value['title']==value['paper_id']:
            import re
            title=re.search(r'^Title:\s*(.+)$|^#\s+(.+)$',text,re.M)
            if title:value['title']=(title.group(1) or title.group(2)).strip()[:500]
        value['text_path']=str((papers_dir/filename).relative_to(ROOT));atomic(papers_dir/(value['paper_id']+'.json'),value);collected.append(value)
    result={'objective':plan['objective'],'queries':queries,'papers':collected,'warnings':warnings,'state':'awaiting_review','full_text_count':sum(p['reading_level']=='full_text_available' for p in collected),'scope':'Retrieved sources, not Agent interpretation. Read method/experiment sections and record cited recommendations before using them in training.'}
    atomic(target/'literature.json',result);publish('awaiting_research_review',collected_papers=len(collected),full_text_count=result['full_text_count'])
    if not collected or not any(p['characters'] for p in collected):raise ValueError('No readable scholarly sources retrieved; no literature decision can be made')

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--plan',required=True);args=parser.parse_args()
    try:research(args.plan)
    except Exception as error:
        path=Path(args.plan).resolve()
        if ROOT/'runs' in path.parents:atomic(path.parent/'research-error.json',{'error':str(error)})
        raise
