function isMergeRun(run){return run?.plan.method==='merge'||run?.plan.methods?.length===1&&run.plan.methods[0]==='merge'||run?.campaign?.rounds.find(r=>r.number===run.observed_round)?.strategy.method==='merge';}
function MergePanel({run,compact=false}){
  if(!isMergeRun(run))return null;
  const round=run.campaign?.rounds.find(r=>r.number===run.observed_round),plan=run.plan.method_plans?.merge||run.plan;
  const report=run.merge_result||round?.merge_result,progress=run.merge_progress;
  const spherical=(report?.algorithm||plan.merge_algorithm)==='slerp';
  const alpha=report?.alpha??round?.strategy.merge_alpha??plan.merge_alpha;
  const primary=round&&round.parent_version!=='base'?round.parent_version:run.plan.merge_primary?.id||run.plan.model;
  const source=report?.source||plan.merge_source;
  const done=report?.tensors_completed??progress?.completed_tensors??0,total=report?.total_tensors??progress?.total_tensors??0;
  return h('section',{className:(compact?'atr-card ':'awb-card ')+'awb-merge-card','aria-label':'模型融合详情'},h('div',{className:'awb-card-title'},'模型融合',h('span',{className:'awb-label'},(report?.algorithm||plan.merge_algorithm).toUpperCase()+' · CPU')),
    h('div',{className:'awb-merge-lineage'},h('div',null,h('small',null,'当前主来源'),h('strong',null,primary),h('b',null,spherical?'起点':number((1-alpha)*100,1)+'%')),h('span',{'aria-hidden':true},'＋'),h('div',null,h('small',null,'第二来源'),h('strong',null,source?.id),h('b',null,spherical?'终点':number(alpha*100,1)+'%'))),
    h('div',{className:'awb-merge-mixture',title:spherical?'SLERP 插值位置':'两来源的线性融合比例'},h('i',{style:{width:(1-alpha)*100+'%'}}),h('i',{style:{width:alpha*100+'%'}})),
    spherical&&h('p',{className:'awb-muted'},`插值位置 t = ${number(alpha,3)}，不是线性贡献比例`),
    h('div',{className:'awb-merge-progress'},h('strong',null,total?`${done} / ${total} 张量`:'等待检查输入'),h('span',null,report?'导出已验证':phaseNames[run.stage]||run.stage)),
    h('div',{className:'awb-meter'},h('i',{style:{width:(total?done/total*100:0)+'%'}})),
    h('dl',{className:'awb-dl'},h('dt',null,'实际参数变化 L2'),h('dd',null,report?report.delta_l2.toExponential(4):progress?.delta_l2?.toExponential(4)||'—'),h('dt',null,'变化参数数量'),h('dd',null,report?report.changed_elements.toLocaleString():progress?.changed_elements?.toLocaleString()||'—'),h('dt',null,'优化器更新'),h('dd',null,'0 · 权重融合不执行训练'),report&&h(React.Fragment,null,h('dt',null,'来源权重'),h('dd',null,report.sources_read_only_verified?'SHA-256 检查未变化':'未完成检查'),h('dt',null,'SLERP 回退张量'),h('dd',null,report.slerp_linear_fallback_tensors))),
    h('p',{className:'awb-muted'},'融合在 CPU 上执行，NPU 用于后续推理评测。最终是否保留由开发集、回归检查和独立测试决定。'),!compact&&h('p',{className:'awb-muted'},'参数变化统计覆盖全部已保存张量。SLERP 遇零向量或近共线张量时回退到线性插值；不保证能力提升。'));
}
