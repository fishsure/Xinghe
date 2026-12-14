function isEditRun(run){return run?.plan.method==='edit';}
const editOperationNames={scale_columns:'局部列缩放',project_out:'移除指定方向',set_values:'指定数值改写'};
function WeightEditPanel({run,compact=false}){
  if(!isEditRun(run))return null;
  const report=run.edit_result,progress=run.edit_progress,ops=run.plan.edit_ops||[],evaluation=run.evaluation;
  return h('section',{className:(compact?'atr-card ':'awb-card ')+'awb-edit-card','aria-label':'直接权重编辑详情'},
    h('div',{className:'awb-card-title'},h('span',null,'直接权重编辑'),h('span',{className:'awb-label'},'EXPERIMENTAL · 无梯度')),
    h('p',null,'来源 · '+run.plan.edit_source.id),
    h('div',{className:'awb-edit-stats'},h('div',null,h('small',null,'实际改动'),h('strong',null,report?report.changed_elements.toLocaleString():progress?.changed_elements?.toLocaleString()||'—'),h('small',null,report?`${(report.changed_fraction*100).toFixed(8)}% 模型参数`:'以导出后存储数值为准')),h('div',null,h('small',null,'参数变化 L2'),h('strong',null,report?report.delta_l2.toExponential(3):progress?.delta_l2?.toExponential(3)||'—'),h('small',null,'优化器更新 · 0'))),
    h('div',{className:'awb-merge-progress'},h('strong',null,progress?`导出检查 · ${progress.completed_tensors} / ${progress.total_tensors} 张量`:'等待权重检查'),h('span',null,report?'编辑与导出已验证':phaseNames[run.stage]||run.stage)),
    h('div',{className:'awb-meter'},h('i',{style:{width:(progress?.percent||0)+'%'}})),
    h('div',{className:'awb-edit-ops'},ops.map((op,i)=>h('details',{key:i,open:!compact},h('summary',null,`${i+1}. ${editOperationNames[op.op]||op.op}`),h('code',null,op.tensor),h('p',null,op.reason),h('small',null,op.columns?`列 ${op.columns.join(', ')} · ${op.op==='scale_columns'?'保留比例 '+op.factor:'投影强度 '+op.strength}`:`${op.entries.length} 个指定数值`),report?.tensor_edits.filter(t=>t.tensor===op.tensor).map(t=>h('p',{key:t.tensor},`实际变化 ${t.changed_elements.toLocaleString()} 个数值 · 相对变化 ${(t.relative_delta*100).toFixed(4)}%`))))),
    report&&h('div',{className:'awb-edit-checks'},h('span',null,report.sources_read_only_verified?'✓ 原权重 SHA-256 未变化':'等待来源检查'),h('span',null,report.unselected_weights_unchanged_verified?'✓ 未选权重逐张量保持一致':'等待导出检查'),h('span',null,'✓ 已保存稀疏前后差异补丁')),
    evaluation&&h('div',{className:'awb-edit-decision'},h('strong',null,evaluation.accepted?'候选通过本次小样本检查':'保留原模型'),h('p',null,`开发检查 ${evaluation.development.baseline.correct}/${evaluation.development.baseline.count} → ${evaluation.development.candidate.correct}/${evaluation.development.candidate.count} · 回归检查 ${evaluation.guard.baseline.correct}/${evaluation.guard.baseline.count} → ${evaluation.guard.candidate.correct}/${evaluation.guard.candidate.count}`),h('small',null,`达到生成上限 ${evaluation.truncated.baseline} → ${evaluation.truncated.candidate} / ${evaluation.truncated.count} 条`)),
    h('p',{className:'awb-muted'},'CPU 直接改写，NPU 仅用于前后推理。12 道算术题只用于小样本检查；权重改动不代表能力提升。'),
    !compact&&h('p',{className:'awb-muted'},'当前支持 Qwen3 MLP 输出矩阵的显式操作，需要 Agent 提出具体修改。尚未实现 MIT 实验中的任意 Python 权重编程、自动定位推理循环，也未复现其 Qwen3.5 测试结果。'));
}
