import hashlib,json,unittest
from unittest.mock import patch
import test_control
from ai4ai.paper_sources import paper_id,checked_url,sections,is_full_text,PaperHTML,obtain_paper
QUOTE='Students sample from their own policy during distillation.'
TEXT='# Introduction\n'+'Background only. '*80+'\n## 2 Method\n'+QUOTE+'\n'+'Method body and assumptions. '*180+'\n## 3 Experiments\n'+'Use independent evaluation and inspect the limitations. '*180+'\n## Limitations\nSmall experiments do not establish general improvement.'
def seed_review(control,methods=None):
    run=control.start({'method':'research','objective':'Investigate math training','paper_ids':['2609.30652'],'methods':methods or ['sft','rl','opd']},'research-fixture');rid=run['run_id'];root=control.root/'runs'/rid;(root/'papers').mkdir();(root/'papers/2609.30652.txt').write_text(TEXT)
    record={'paper_id':'2609.30652','title':'Fixture paper','url':'https://arxiv.org/abs/2609.30652','source_url':'https://huggingface.co/papers/2609.30652.md','reading_level':'full_text_available','content_sha256':hashlib.sha256(TEXT.encode()).hexdigest(),'sections':sections(TEXT),'characters':len(TEXT)}
    (root/'literature.json').write_text(json.dumps({'papers':[record],'state':'awaiting_review'}));run.update(status='succeeded',stage='awaiting_research_review');control.save(run);return rid
def read_methods(control,rid):
    for index in [1,2]:control.read_research_paper({'run_id':rid,'paper_id':'2609.30652','section':index})
def advice(rid,order=None):
    order=order or ['opd','sft']
    return {'run_id':rid,'summary':'Test a bounded distillation hypothesis before supervised tuning.','method_order':order,'recommendations':[{'method':m,'hypothesis':'Check whether this method improves the local pilot.','reason':'The source motivates a controlled experiment, not a guaranteed gain.','local_adaptation':'Keep existing engine and paired evaluation unchanged.','evidence':[{'paper_id':'2609.30652','quote':QUOTE}]} for m in order],'limitations':['Synthetic source fixture; no claim about real scientific results.']}
class LiteratureTests(unittest.TestCase):
    write_config=test_control.ControlTests.write_config
    setUp=test_control.ControlTests.setUp
    def test_chapter_reads_include_subsections(self):
        text='## Experimental Setup\n### Models\nmodels body\n### Training\ntraining body\n## Results\nresults body'
        indexed=sections(text);self.assertIn('training body',text[indexed[0]['start']:indexed[0]['end']]);self.assertNotIn('results body',text[indexed[0]['start']:indexed[0]['end']])
    def test_fixed_hosts_and_canonical_ids(self):
        for url in ['http://arxiv.org/html/2609.30652','https://arxiv.org.evil.test/','https://root@arxiv.org/','https://127.0.0.1/','https://arxiv.org:3090/']:
            with self.assertRaises(ValueError):checked_url(url)
        for identity in ['../../keys','2613.1234','2609.1234/../../file',None]:
            with self.assertRaises(ValueError):paper_id(identity)
        self.assertEqual(paper_id('2609.30652v2'),'2609.30652v2')
        from ai4ai.paper_sources import ScholarlyRedirect
        with self.assertRaises(ValueError):ScholarlyRedirect().redirect_request(None,None,302,'redirect',{},'https://127.0.0.1/private')
    def test_full_text_availability_does_not_follow_length_alone(self):
        self.assertTrue(is_full_text(TEXT));self.assertFalse(is_full_text('Abstract '*2000));parser=PaperHTML();parser.feed('<head>secret</head><h2>Method</h2><p>body</p><script>execute</script>');self.assertIn('## Method',''.join(parser.parts));self.assertNotIn('execute',''.join(parser.parts))
        with patch('ai4ai.paper_sources.fetch',side_effect=TimeoutError):item=obtain_paper({'paper_id':'2609.30652','url':'https://arxiv.org/abs/2609.30652','abstract':'Abstract'},1)
        self.assertEqual(item['reading_level'],'metadata_only');self.assertEqual(item['text'],'Abstract')
    def test_empty_retrieval_cannot_report_success(self):
        from scripts import research_literature as worker
        target=self.root/'runs'/'owned';target.mkdir(parents=True)
        plan=target/'plan.json';plan.write_text(json.dumps({'max_runtime_seconds':30,'paper_ids':['2609.30652'],'queries':[],'max_papers':1,'objective':'test'}))
        empty={'paper_id':'2609.30652','title':'ID only','text':'','characters':0,'reading_level':'metadata_only'}
        with patch.object(worker,'ROOT',self.root.resolve()),patch.object(worker,'obtain_paper',return_value=empty),patch('builtins.print'):
            with self.assertRaisesRegex(ValueError,'No readable'):worker.research(plan)
    def test_bounds_cpu_only_and_cancel(self):
        self.resources['chips']=[];plan=self.control.research_plan({'objective':'Math','queries':['on policy distillation']});self.assertEqual(plan['devices'],'cpu');self.assertEqual(plan['steps'],0)
        for extra in [{'max_papers':5},{'max_runtime_seconds':181},{'methods':['edit']},{'paper_ids':['../../x']},{'command':'execute'}]:
            with self.assertRaises(ValueError):self.control.research_plan({'objective':'Math',**extra})
        run=self.control.start({'method':'research','objective':'Math'},'cancel-research');self.control.cancel(run['run_id']);self.control.execute(self.control.get(run['run_id']));self.assertIsNone(self.control.active_process)
    def test_read_ranges_and_evidence_are_verified_before_freezing(self):
        rid=seed_review(self.control)
        with self.assertRaisesRegex(ValueError,'actually read'):self.control.record_literature_decision(advice(rid))
        read_methods(self.control,rid);result=self.control.record_literature_decision(advice(rid));self.assertEqual(self.control.get(rid)['stage'],'literature_reviewed');self.assertEqual(self.control.literature_summary(rid)['state'],'reviewed');self.assertEqual(result,self.control.record_literature_decision(advice(rid)))
        changed=advice(rid);changed['summary']='A different recommendation.'
        with self.assertRaisesRegex(ValueError,'immutable'):self.control.record_literature_decision(changed)
        selected=self.control.literature_for_campaign(rid,['sft']);self.assertEqual(selected['method_order'],['sft']);self.assertEqual(len(selected['recommendations']),1)
        with self.assertRaisesRegex(ValueError,'overlap'):self.control.literature_for_campaign(rid,['merge'])
        (self.root/'runs'/rid/'papers/2609.30652.txt').write_text(TEXT+'tampered')
        with self.assertRaisesRegex(ValueError,'changed'):self.control.literature_for_campaign(rid,['sft'])
        with self.assertRaisesRegex(ValueError,'changed'):self.control.read_research_paper({'run_id':rid,'paper_id':'2609.30652'})
    def test_public_reader_keeps_credential_free_proxy_only(self):
        import os
        with patch.dict(os.environ,{'HTTPS_PROXY':'http://127.0.0.1:1234','HTTP_PROXY':'http://user:password@example.test','AI4AI_GATEWAY_API_KEY':'secret'}):
            env,_=self.control.research_env()
        self.assertEqual(env['HTTPS_PROXY'],'http://127.0.0.1:1234');self.assertNotIn('HTTP_PROXY',env);self.assertNotIn('AI4AI_GATEWAY_API_KEY',env)
    def test_method_excerpt_without_experiment_reading_is_insufficient(self):
        rid=seed_review(self.control);self.control.read_research_paper({'run_id':rid,'paper_id':'2609.30652','section':1})
        with self.assertRaisesRegex(ValueError,'Experiments'):self.control.record_literature_decision(advice(rid))
    def test_abstract_only_and_unread_excerpts_rejected(self):
        rid=seed_review(self.control);read_methods(self.control,rid);bad=advice(rid);bad['recommendations'][0]['evidence'][0]['quote']='Fabricated quote about amazing local results.'
        with self.assertRaisesRegex(ValueError,'actually read'):self.control.record_literature_decision(bad)
        path=self.root/'runs'/rid/'literature.json';v=json.loads(path.read_text());v['papers'][0]['reading_level']='abstract_or_partial';path.write_text(json.dumps(v))
        with self.assertRaisesRegex(ValueError,'Abstract-only'):self.control.record_literature_decision(advice(rid))
    def test_order_changes_with_advice_but_authorization_and_budget_remain(self):
        self.cfg['max_runtime_seconds']=600;self.write_config();rid=seed_review(self.control);read_methods(self.control,rid);self.control.record_literature_decision(advice(rid,['rl','sft']))
        with patch.object(self.control,'onpolicy_options',return_value={'method':'rl'}):plan=self.control.campaign_plan({'objective':'提升数学能力','steps':1,'max_rounds':2,'patience':2,'methods':['sft','rl'],'literature_run_id':rid})
        self.assertEqual(plan['methods'],['rl','sft']);self.assertEqual(plan['total_step_budget'],2);self.assertEqual(plan['max_runtime_seconds'],600);self.assertIn('reviewing_literature',plan['phases'])
class LiteratureCampaignTests(unittest.TestCase):
    def test_campaign_orchestration_carries_citations_each_round(self):
        from test_campaigns import CampaignTests
        fixture=CampaignTests();fixture.setUp()
        try:
            rid=seed_review(fixture.control,['sft']);read_methods(fixture.control,rid);fixture.control.record_literature_decision(advice(rid,['sft']));run=fixture.execute({**fixture.args,'literature_run_id':rid})
            self.assertEqual(run['status'],'succeeded',run.get('error'));self.assertTrue(run['campaign']['sealed_test_used']);self.assertEqual([r['accepted'] for r in run['campaign']['rounds']],[True,False,True])
            for row in run['campaign']['rounds']:
                self.assertEqual(row['strategy']['literature']['run_id'],rid);self.assertEqual(row['strategy']['literature']['recommendation']['evidence'][0]['quote'],QUOTE);self.assertIn('本地反馈',row['strategy']['reason'])
            self.assertTrue((fixture.root/'runs'/run['run_id']/'literature.json').exists())
        finally:fixture.doCleanups()
if __name__=='__main__':unittest.main()
