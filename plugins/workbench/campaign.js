const campaignStopNames={max_rounds:'已达到轮次预算',no_improvement:'连续未晋升，已停止',development_ceiling:'开发集已全部答对，停止重复训练',reserved_final_evaluation_budget:'预留最终评测时间，停止新增轮次',time_budget_exhausted:'总时间预算已用完',user_cancelled:'已停止整个改进任务',service_stopped:'服务停止，任务已中断',service_restarted:'服务重启，任务已中断',resource_limit:'资源限制，已停止',execution_failed:'执行失败，保留已有版本'};
const scoreText=s=>s?`${s.correct}/${s.count}`:'—';
function CampaignPanel({run,compact=false,onRound}){
  const c=run.campaign;if(!c)return null;
  const rounds=c.rounds||[],best=c.best,final=c.final_best,active=rounds.find(r=>r.number===(run.observed_round||c.current_round)),baseline=c.baseline;
  const versions=new Map([['base',baseline],...rounds.filter(r=>r.development).map(r=>[r.version,{development:r.development,guard:r.guard}])]);
  const points=baseline?[{step:0,score:baseline.development.accuracy*100},...rounds.filter(r=>r.best_after&&versions.has(r.best_after)).map(r=>({step:r.number,score:versions.get(r.best_after).development.accuracy*100}))]:[];
  return h('section',{className:'acp '+(compact?'compact':''),'aria-label':'多轮改进'},
    h('div',{className:'acp-heading'},h('div',null,h('small',null,'AUTOMATIC IMPROVEMENT'),h('h3',null,run.plan.methods?.length===1&&run.plan.methods[0]==='merge'?'模型融合实验':'多轮自动改进')),h(Pill,{status:run.status})),
    compact&&h('p',{className:'acp-objective'},run.objective),compact&&h('code',{className:'atr-run-id acp-id'},run.run_id),
    h('div',{className:'acp-round-track'},Array.from({length:c.max_rounds},(_,i)=>{
      const row=rounds[i],live=row?.status==='running';
      return h('div',{key:i,className:live?'active':row?.status==='failed'?'failed':row?.accepted?'accepted':row?'finished':'pending'},h('i',null,live?h(Icon,{kind:'bolt',size:14}):row?.accepted?h(Icon,{kind:'check',size:12}):i+1),h('span',null,`第 ${i+1} 轮`),h('small',null,row?(row.status==='failed'?'失败回退':row.status==='cancelled'?'已停止':live?'执行中':row.accepted?'开发集晋升':'保留父版本'):'未执行'));
    })),
    h('div',{className:'acp-summary'},h('div',null,h('small',null,'当前轮 / 上限'),h('strong',null,`${c.current_round} / ${c.max_rounds}`)),h('div',null,h('small',null,'保留版本开发集'),h('strong',null,scoreText(best?.development))),h('div',null,h('small',null,c.sealed_test_used?'最终模型':'搜索最佳版本'),h('strong',null,c.sealed_test_used?final?.version||'base':best?.version||'等待基线'))),
    h('div',{className:'acp-current'},h('i',{className:run.status==='running'?'active':''}),h('span',null,run.status==='running'?`训练控制器 · ${phaseNames[run.stage]||run.stage}`:campaignStopNames[c.stop_reason]||statusNames[run.status])),
    active?.strategy&&h('details',{className:'acp-strategy',open:!compact},h('summary',null,`所选轮次策略 · ${active.strategy.method.toUpperCase()} · ${active.strategy.focus_name} · 难度 ${active.strategy.difficulty}`),h('p',null,active.strategy.reason),active.strategy.literature?.recommendation&&h('div',{className:'lit-method-order'},h('small',null,'本轮文献依据：'),active.strategy.literature.recommendation.evidence.map((e,i)=>h('a',{key:i,href:e.source_url,target:'_blank',rel:'noopener noreferrer'},e.paper_id+' · '+e.section))),h('small',null,active.strategy.method==='merge'?`${active.strategy.merge_algorithm.toUpperCase()} · 第二来源比例 ${active.strategy.merge_alpha} · 无优化器更新`:`训练样本 ${active.strategy.training_rows} · 学习率 ${active.strategy.learning_rate} · ${run.plan.steps} 步 / 轮`)),
    points.length>0&&h(Chart,{points,field:'score',title:'可保留版本开发集（%）',unit:'轮',color:'#2b9873'}),
    h('p',{className:'acp-caption'},'开发集用于选择策略；最终独立测试不参与下一轮决策。'),
    baseline?.development.truncated_count>0&&h('p',{className:'acp-caption'},`基线开发集有 ${baseline.development.truncated_count}/${baseline.development.count} 条输出达到生成上限，分数也受生成预算影响。`),
    rounds.length>0&&h('div',{className:'acp-rounds'},rounds.map(row=>h(onRound?'button':'div',{key:row.number,className:'acp-round '+(run.observed_round===row.number?'selected':''),onClick:onRound?()=>onRound(row.number):undefined,'aria-label':onRound?`查看第 ${row.number} 轮`:undefined},
      h('div',{className:'acp-lineage'},h('strong',null,`第 ${row.number} 轮 · ${row.strategy.method.toUpperCase()}`),h('span',null,`${row.parent_version} → ${row.version}`),h('b',{className:row.status==='failed'?'failed':row.accepted?'accepted':''},row.status==='running'?'执行中':row.status==='failed'?'失败':row.status==='cancelled'?'已停止':row.status==='interrupted'?'已中断':row.accepted?'开发集晋升':'未晋升')),
      h('div',{className:'acp-round-scores'},h('span',null,'开发集 '+scoreText(row.development)),h('span',null,'回归检查 '+scoreText(row.guard))),
      row.guard&&versions.get(row.parent_version)?.guard&&h('div',{className:'acp-guard-details'},Object.entries(row.guard.by_family).map(([family,group])=>{const previous=versions.get(row.parent_version).guard.by_family[family].correct;return h('span',{key:family,className:group.correct<previous?'regressed':''},({add_sub:'加减',multiplication:'乘法',composition:'组合'}[family]||family)+` ${previous} → ${group.correct}`);})),
      (row.error||row.decision_reason||!compact)&&h('p',null,row.error||row.decision_reason||row.strategy?.reason)))),
    run.evaluation&&h('div',{className:'acp-final'},h('strong',null,run.evaluation.decision==='baseline_retained'?'最终独立测试：保留原始基线':'最终独立测试：候选通过检查'),h('span',null,`基线 ${scoreText(run.evaluation.baseline)} → 搜索最佳 ${scoreText(run.evaluation.candidate)}`),h('small',null,'这是小规模程序化算术试验，不代表通用数学能力提升。')),
    !c.sealed_test_used&&h('div',{className:'acp-sealed'},h(Icon,{kind:'clock',size:13}),h('span',null,(run.stage==='final_eval'?'正在执行最终独立测试':c.sealed_test_started?'最终独立测试未完成':'最终独立测试尚未使用')+' · '+run.plan.data_generation.sealed_test_rows+' 题')),
    h('p',{className:'acp-caption'},`${run.plan.literature?'文献建议 + 本地错误反馈':'错误驱动规则策略 v1'} · 总预算 ${Math.round(run.plan.max_runtime_seconds/60)} 分钟 / ${run.plan.total_step_budget} 训练步`));
}
