window.__ModuleLoader__.load({id:'@ai4ai/harness-workbench',factory:(require)=>{
  const React=require('react');
  const {useState,useEffect,useRef}=React;
  const h=React.createElement;
  const CSS=__AI4AI_WORKBENCH_CSS__;
  const atlasDeviceImage=require.asset('__AI4AI_ATLAS_ASSET__');
  let workbenchSelection='';
  const statusNames={queued:'排队中',running:'执行中',cancelling:'停止中',cancelled:'已停止',interrupted:'已中断',succeeded:'已完成',failed:'失败'};
  const phaseNames={queued:'等待资源',planning:'制定计划',collecting_data:'构建与验证数据',baseline_eval:'基线推理评测',preparing_data:'处理训练数据',sft:'SFT 训练',candidate_eval:'候选模型评测',comparing:'比较与决策',completed:'实验完成',stopped:'停止',failed:'失败',cancelled:'已停止',interrupted:'已中断'};
  Object.assign(phaseNames,{validating_models:'验证融合输入',merging:'CPU 权重融合',loading_models:'加载学生与冻结模型',rolling_out:'学生在线采样',teacher_scoring:'教师逐 token 评分',rl:'RL / GRPO 更新',opd:'OPD 蒸馏更新',diagnosing:'诊断弱点与调整策略',exporting:'导出可继承模型',final_eval:'最终独立测试'});
  Object.assign(phaseNames,{inspecting_weights:'读取与检查权重',editing_weights:'直接改写权重'});
  Object.assign(phaseNames,{searching_literature:'检索相关论文',reading_literature:'获取论文正文',awaiting_research_review:'等待阅读与建议',literature_reviewed:'文献建议已形成',reviewing_literature:'采纳文献建议'});
  const terminal=s=>['succeeded','failed','cancelled','interrupted'].includes(s);
  const number=(n,d=2)=>Number.isFinite(n)?n.toFixed(d):'—';
  const time=s=>s?new Date(s).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',second:'2-digit'}):'—';
  __AI4AI_LUCIDE__
  function Pill({status,children}){return h('span',{className:`awb-pill ${status||''}`},h('i'),children||statusNames[status]||status);}
  function Empty({title='暂无数据',children}){return h('div',{className:'awb-empty'},h(Icon,{kind:'grid',size:24}),h('strong',null,title),children&&h('p',null,children));}
  function Chart({points=[],field='train/loss',title='训练 loss',color='#1768c5',xKey='step',unit='step'}){
    const rows=points.filter(p=>Number.isFinite(p[field])&&Number.isFinite(p[xKey]));
    if(!rows.length)return h('section',{className:'awb-card awb-chart'},h('div',{className:'awb-card-title'},title),h(Empty,{title:'尚无观测值'},'指标产生后会显示；历史任务不会补造数据。'));
    const W=500,H=190,L=48,R=16,T=15,B=32;
    let min=Math.min(...rows.map(p=>p[field])),max=Math.max(...rows.map(p=>p[field]));
    const nonnegative=min>=0;
    const spread=max-min||Math.max(Math.abs(max)*.1,field.includes('/lr')?1e-7:.1);min-=spread*.12;max+=spread*.12;if(nonnegative)min=Math.max(0,min);
    const xmin=Math.min(...rows.map(p=>p[xKey])),xmax=Math.max(...rows.map(p=>p[xKey]));
    const xy=p=>[rows.length===1?(L+W-R)/2:L+(p[xKey]-xmin)/(xmax-xmin||1)*(W-L-R),T+(max-p[field])/(max-min)*(H-T-B)];
    const coords=rows.map(p=>xy(p).join(',')).join(' ');
    return h('section',{className:'awb-card awb-chart'},h('div',{className:'awb-card-title'},h('span',null,title),h('strong',{style:{color}},number(rows.at(-1)[field],field.includes('lr')?6:4))),
      h('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':`${title}，${rows.length} 个真实观测点`},
        [0,.5,1].map((t,i)=>h('g',{key:i},h('line',{x1:L,x2:W-R,y1:T+t*(H-T-B),y2:T+t*(H-T-B),stroke:'#e8edf4',strokeDasharray:'4 5'}),h('text',{x:L-9,y:T+t*(H-T-B)+4,textAnchor:'end',fill:'#8390a6',fontSize:13},field.includes('/lr')?(max-t*(max-min)).toExponential(1):number(max-t*(max-min),2)))),
        rows.length>1&&h('polyline',{points:coords,fill:'none',stroke:color,strokeWidth:2.6,strokeLinejoin:'round'}),
        rows.map((p,i)=>{const [x,y]=xy(p);return h('circle',{key:i,cx:x,cy:y,r:rows.length>40?2:4,fill:color,stroke:'#fff',strokeWidth:1.6},h('title',null,`${unit} ${p[xKey]} · ${number(p[field],5)}`));}),
        h('text',{x:L,y:H-8,fill:'#8390a6',fontSize:11},`${unit} ${xmin}`),h('text',{x:W-R,y:H-8,textAnchor:'end',fill:'#8390a6',fontSize:11},`${unit} ${xmax}`)),
      h('div',{className:'awb-chart-note'},`${rows.length} 个观测点${rows.length===1?' · 单点不足以构成趋势':''}`));
  }
  function Pipeline({run}){
    if(!run)return null;
    const phases=run.plan.phases||['queued','preparing_data','sft','completed'];
    const previous=(run.events||[]).filter(e=>phases.includes(e.stage)).at(-1)?.stage;
    const index=phases.indexOf(phases.includes(run.stage)?run.stage:previous);
    return h('section',{className:'awb-card awb-pipeline'},h('div',{className:'awb-card-title'},h('span',null,'实验进度'),h(Pill,{status:run.status})),
      h('div',{className:'awb-phases'},phases.map((phase,i)=>{
        const failed=run.status==='failed'&&i===index;
        const done=run.status==='succeeded'||i<index;
        const active=i===index&&!terminal(run.status);
        return h('div',{key:phase,className:`awb-phase ${done?'done':''} ${active?'active':''} ${failed?'bad':''}`},h('span',{className:'awb-phase-dot'},done?h(Icon,{kind:'check',size:13}):i+1),h('span',null,phaseNames[phase]||phase),active&&h('small',null,'当前阶段'));
      })),run.error&&h('div',{className:'awb-error'},run.error));
  }
  function Evaluation({report,run}){
    if(!report)return h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},run?.kind==='edit'?'编辑前后算术检查':'独立评测对比'),h(Empty,{title:['experiment','campaign','edit'].includes(run?.kind)?'等待前后检查完成':'此任务未进行独立评测'},run?.kind==='campaign'?'多轮任务结束时才显示最终独立测试结果；开发集进展见上方多轮概览。':'训练 loss 降低不等于能力提升；自动数学实验会比较同一保留集上的前后输出。'));
    return h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},run?.kind==='edit'?'编辑前后算术检查':'独立评测对比',h('span',{className:'awb-label'},`${report.baseline.count} 题 · greedy`)),
      ['baseline','candidate'].map((phase,i)=>h('div',{className:'awb-score',key:phase},h('div',null,h('span',null,i?(run?.kind==='campaign'?(report.search_best_version==='base'?'保留版本（原始基线）':'搜索最佳模型'):run?.kind==='edit'?'编辑后':run?.kind==='merge'?'融合后':'训练后'):'基线模型'),h('strong',null,number(report[phase].accuracy*100,1)+'%')),h('div',{className:'awb-meter'},h('i',{style:{width:Math.max(report[phase].accuracy*100,1)+'%',background:i?'#ed821a':'#1768c5'}})))),
      h('div',{className:'awb-decision'},h('strong',null,report.decision==='baseline_retained'?'保留基线模型':'候选模型在本次小样本上更好'),h('p',null,`准确率变化 ${report.accuracy_delta>0?'+':''}${number(report.accuracy_delta*100,1)} 个百分点。样本量较小，不作为通用能力提升或统计显著性的证据。`),report.scoring_correction&&h('p',null,'评分已更正：重新解析原始输出中的最终答案，原评分留存于审计记录。'),report.scorer_version&&h('small',null,'评分器 '+report.scorer_version)));
  }
  function DeviceStrip({data,run}){
    const [samples,setSamples]=useState([]);
    useEffect(()=>{const sample=data?.resources;if(sample?.observed_at)setSamples(old=>old.at(-1)?.observed_at===sample.observed_at?old:[...old.slice(-39),sample]);},[data?.resources]);
    if(!data)return h('section',{className:'awb-card'},h(Empty,{title:'正在读取设备与任务状态'}));
    const resources=data.resources;
    return h('section',{className:'awb-device-section'},h(TaskDevices,{key:run?.run_id||'none',data,run,liveSamples:samples,stale:data.resource_error}),resources&&h('div',{className:'awb-resource-foot'},h('span',null,`当前剩余磁盘 ${number(resources.free_disk_gb,0)} GiB`),h('span',null,`当前进程 / 线程 ${resources.pid_budget?.current?.toLocaleString()||'—'} / ${resources.pid_budget?.max?.toLocaleString()||'不限'}`),h('span',null,'设备查看不会预留训练资源')));
  }
  function Trajectories({rows=[],candidateLabel='候选推理'}){
    const [sample,setSample]=useState('');
    const ids=[...new Set(rows.map(r=>r.sample_id))];
    const active=ids.includes(sample)?sample:ids[0];
    if(!rows.length)return h(Empty,{title:'还没有推理样本'},'自动数学实验会记录真实提示、生成文本、答案验证、耗时与 token 数。普通 SFT 任务不会生成这些样本。');
    return h('div',null,h('div',{className:'awb-toolbar'},h('label',null,'样本 ',h('select',{value:active,onChange:e=>setSample(e.target.value)},ids.map(id=>h('option',{value:id,key:id},id))))),
      h('div',{className:'awb-trace-pair'},['baseline','candidate'].map(phase=>{
        const row=rows.find(r=>r.sample_id===active&&r.phase===phase);
        return h('section',{className:'awb-card',key:phase},h('div',{className:'awb-card-title'},phase==='baseline'?'基线推理':candidateLabel,row&&h(Pill,{status:row.correct?'succeeded':'failed'},row.correct?'答案正确':'答案错误')),
          row?h(React.Fragment,null,h('div',{className:'awb-prompt'},row.prompt),h('pre',{className:'awb-completion'},row.completion),h('div',{className:'awb-trace-meta'},`参考答案 ${row.answer} · 提取答案 ${row.predicted??'未提取'} · ${row.generated_tokens} tokens · ${row.latency_seconds}s`),h('small',{className:'awb-muted'},'显示模型实际输出，不等同于完整内部思考过程。')):h(Empty,{title:'等待该阶段生成'}));
      })));
  }
  function Methods({methods}){return h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},'方法接入进度'),h('div',{className:'awb-methods'},methods.map(m=>h('div',{key:m.id},h('strong',null,m.name),h('span',{className:`awb-label ${m.state}`},m.state==='available'?'可用':m.state==='experimental'?'研究中':'待接入'),h('p',null,m.detail)))));}
  __AI4AI_MERGING__
  function PolicySummary({run}){
    const item=run.campaign?.rounds.find(r=>r.number===run.observed_round);const report=run.onpolicy_result||item?.onpolicy_result;
    const method=item?.strategy.method||run.plan.method;
    if(!['rl','opd'].includes(method))return null;
    const last=run.metrics.at(-1);
    return h('section',{className:'awb-card awb-policy-summary'},h('div',{className:'awb-card-title'},method.toUpperCase()+' 在线策略训练',h('span',{className:'awb-label'},report?'已验证模型导出':'以实际观测为准')),h('dl',{className:'awb-dl'},h('dt',null,'优化器更新'),h('dd',null,`${report?.optimizer_steps??last?.step??0} / ${run.plan.steps}`),h('dt',null,method==='opd'?'教师状态':'参考策略状态'),h('dd',null,report?.frozen_auxiliary_verified?'保持冻结，检查通过':'等待训练检查'),report&&h(React.Fragment,null,h('dt',null,'参数变化（norm 向量）'),h('dd',null,report.parameter_delta_l2.toExponential(3)))),h('p',{className:'awb-muted'},method==='opd'?'教师对学生实际采样逐 token 评分；答案奖励仅用于观察，K1 有限样本估计可为负。':'使用分组答案奖励优势；零方差组跳过，无有效组时明确停止。'),h('p',{className:'awb-muted'},'训练信号与参数变化不代表独立能力提升。完整在线轨迹见“推理轨迹”。'));
  }
  function PolicyRollouts({rows=[]}){
    const [selected,setSelected]=useState('');const row=rows.find(r=>r.trace_id===selected)||rows.at(-1);
    if(!row)return h(Empty,{title:'等待学生在线采样'},'采样后显示真实生成内容、奖励和逐 token 训练信号。');
    return h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},'在线采样与训练信号',h('span',{className:'awb-label'},row.method.toUpperCase())),h('select',{'aria-label':'选择在线采样轨迹',value:row.trace_id,onChange:e=>setSelected(e.target.value)},rows.map(r=>h('option',{key:r.trace_id,value:r.trace_id},`step ${r.step} · ${r.trace_id} · reward ${r.reward}`))),h('p',{className:'awb-prompt'},row.prompt),h('pre',{className:'awb-completion'},row.completion),h('div',{className:'awb-trace-meta'},`答案 ${row.answer} · 提取 ${row.predicted??'未提取'} · ${row.generated_tokens} tokens · ${row.latency_seconds}s · ${row.used_for_update===true?'参与更新':row.used_for_update===false?'零方差组，跳过更新':row.scored?'已评分，未记录更新':'等待评分'}`),h('p',null,`奖励 ${row.reward} ${row.reward_used_for_training?'用于 GRPO':'仅用于观察，不参与 OPD 优化'} · 平均优势 ${number(row.advantage,4)}`),row.teacher&&h('p',null,'冻结教师：'+row.teacher),row.token_advantages&&h('details',null,h('summary',null,'逐 token 概率与优势'),h('pre',{className:'awb-completion'},JSON.stringify({token_ids:row.response_token_ids,tokens:row.response_tokens,student_log_probs:row.student_log_probs,teacher_log_probs:row.teacher_log_probs,reference_log_probs:row.reference_log_probs,token_advantages:row.token_advantages},null,2))),h('small',{className:'awb-muted'},'学生当前策略真实采样；生成文本不等于完整内部思考过程。'));
  }
  __AI4AI_DEMO__
  __AI4AI_LITERATURE__
  __AI4AI_EDITING__
  __AI4AI_CAMPAIGN__
  __AI4AI_TRAINING_RAIL__
  __AI4AI_CASES__
  __AI4AI_CATALOG__
  function Workbench({navigateChat,caseRead,useCaseDraft,openDemo}){
    const [data,setData]=useState(null),[selected,setSelected]=useState(()=>{try{return workbenchSelection||localStorage.getItem('ai4ai.workbench.run')||'';}catch{return '';}}),[tab,setTab]=useState('overview'),[error,setError]=useState(''),[formOpen,setFormOpen]=useState(false),[actionBusy,setActionBusy]=useState(false),[formError,setFormError]=useState('');
    const [mode,setMode]=useState('campaign'),[objective,setObjective]=useState('持续提升模型的数学能力，在预算内进行多轮训练与对照评测。'),[model,setModel]=useState(''),[steps,setSteps]=useState(8),[devices,setDevices]=useState('0');
    const [literatureId,setLiteratureId]=useState(''),[researchQuery,setResearchQuery]=useState('on policy distillation mathematical reasoning');
    const [rounds,setRounds]=useState(3),[patience,setPatience]=useState(2),[minutes,setMinutes]=useState(30),[observedRound,setObservedRound]=useState('');
    const [methods,setMethods]=useState(['sft','rl','opd']),[teacher,setTeacher]=useState(''),[rollouts,setRollouts]=useState(4),[tokens,setTokens]=useState(64);
    const [editSource,setEditSource]=useState(''),[editTensor,setEditTensor]=useState(''),[editOp,setEditOp]=useState('scale_columns'),[editColumns,setEditColumns]=useState('0'),[editFactor,setEditFactor]=useState(.99),[editReason,setEditReason]=useState(''),[editExtra,setEditExtra]=useState(''),[editPreview,setEditPreview]=useState(null);
    const [mergePrimary,setMergePrimary]=useState(''),[mergeSource,setMergeSource]=useState(''),[mergeAlgorithm,setMergeAlgorithm]=useState('linear'),[mergeAlpha,setMergeAlpha]=useState(.5),[suiteSeed,setSuiteSeed]=useState(()=>crypto.getRandomValues(new Uint32Array(1))[0]&0x7fffffff);
    const dialog=useRef(null),busy=useRef(false),retry=useRef(new Map());
    const refreshRef=useRef(()=>{});
    useEffect(()=>{const select=e=>{if(e.detail===''||/^run-[a-f0-9]{12}$/.test(e.detail)){setSelected(e.detail);setObservedRound('');}};window.addEventListener('ai4ai:select-run',select);return()=>window.removeEventListener('ai4ai:select-run',select);},[]);
    useEffect(()=>{
      let dead=false,timer;const controller=new AbortController();
      async function load(){
        try{
          const query=new URLSearchParams();if(selected)query.set('run_id',selected);if(observedRound)query.set('round',observedRound);
          const response=await fetch(`api/ai4ai-workbench${query.size?'?'+query:''}`,{signal:controller.signal,cache:'no-store'});
          const result=await response.json();if(!response.ok)throw Error(result.error||'无法连接工作台');
          if(!dead){setData(result);setError('');setModel(old=>old||Object.keys(result.catalog.models)[0]||'');setTeacher(old=>old||Object.keys(result.catalog.teachers||{})[0]||'');setMergeSource(old=>old||Object.keys(result.catalog.merge_sources||{}).find(id=>!id.startsWith('model:'))||'');setMinutes(old=>Math.min(old,Math.floor(result.catalog.limits.max_runtime_seconds/60)));}
        }catch(e){if(!dead&&e.name!=='AbortError')setError(e.message);}
        if(!dead)timer=setTimeout(load,3000);
      }
      refreshRef.current=()=>{clearTimeout(timer);load();};load();
      return()=>{dead=true;controller.abort();clearTimeout(timer);};
    },[selected,observedRound]);
    useEffect(()=>{if(formOpen&&dialog.current&&!dialog.current.open)dialog.current.showModal();},[formOpen]);
    const run=data?.selected;
    useEffect(()=>{workbenchSelection=selected;try{if(selected)localStorage.setItem('ai4ai.workbench.run',selected);else localStorage.removeItem('ai4ai.workbench.run');}catch{}},[selected]);
    const running=data?.runs.filter(r=>['running','cancelling'].includes(r.status)).length||0;
    async function action(operation,args){
      const signature=JSON.stringify({operation,arguments:args});
      const mutating=operation==='start'||operation==='experiment_start'||operation==='campaign_start'||operation==='research_start';
      if(mutating&&!retry.current.has(signature))retry.current.set(signature,'ui-'+crypto.randomUUID());
      const response=await fetch('api/ai4ai-action',{method:'POST',headers:{'Content-Type':'application/json','Idempotency-Key':mutating?retry.current.get(signature):'preview'},body:signature});
      const result=await response.json();if(!response.ok)throw Error(result.error||'请求失败');if(mutating)retry.current.delete(signature);return result;
    }
    async function submit(e){
      e.preventDefault();if(busy.current)return;busy.current=true;setActionBusy(true);setFormError('');
      try{
        const args={model,steps:Number(steps),devices};if(['campaign','experiment','merge','edit'].includes(mode))args.objective=objective;else args.dataset=mode==='sft'?'math-demo':'math-onpolicy-demo';
        if(['rl','opd'].includes(mode))Object.assign(args,{method:mode,rollouts:Number(rollouts),max_new_tokens:Number(tokens),...(mode==='opd'?{teacher}: {})});
        if(mode==='campaign')Object.assign(args,{...(literatureId?{literature_run_id:literatureId}:{}),methods,rollouts:Number(rollouts),max_new_tokens:Number(tokens),...(methods.includes('opd')?{teacher}:{}),max_rounds:Number(rounds),patience:Number(patience),max_runtime_seconds:Math.round(Number(minutes)*60)});
        if(mode==='merge'||mode==='campaign'&&methods.includes('merge'))Object.assign(args,{merge_primary:mergePrimary||'model:'+model,merge_source:mergeSource,merge_algorithm:mergeAlgorithm,merge_alpha:Number(mergeAlpha),seed:suiteSeed});
        if(mode==='edit'){const columns=editColumns.split(',').map(v=>Number(v.trim()));const op={op:editOp,tensor:editTensor||data?.catalog.edit_targets?.[model]?.[0]?.tensor,reason:editReason,...(editOp==='set_values'?{entries:JSON.parse(editExtra)}:{columns,...(editOp==='scale_columns'?{factor:Number(editFactor)}:{direction:JSON.parse(editExtra),strength:Number(editFactor)})})};Object.keys(args).forEach(k=>delete args[k]);Object.assign(args,{method:'edit',model,objective,devices,edit_source:editSource||'model:'+model,edit_ops:[op],seed:suiteSeed,max_new_tokens:96});}
        if(mode==='merge')Object.assign(args,{steps:1,methods:['merge'],max_rounds:1,patience:1,max_runtime_seconds:Math.round(Number(minutes)*60)});
        if(mode==='research'){Object.keys(args).forEach(k=>delete args[k]);Object.assign(args,{objective,queries:[researchQuery||objective],max_papers:3,max_runtime_seconds:120,methods:methods.length?methods:['sft']});}
        const operations=mode==='research'?['research_plan','research_start']:(mode==='campaign'||mode==='merge')?['campaign_plan','campaign_start']:mode==='experiment'?['experiment_plan','experiment_start']:['plan','start'];
        await action(operations[0],args);
        const result=await action(operations[1],args);
        setSelected(result.run_id);setObservedRound('');setTab('overview');dialog.current.close();setFormOpen(false);
      }catch(e){setFormError(e.message);}finally{busy.current=false;setActionBusy(false);}
    }
    async function stop(){
      if(!run||busy.current)return;busy.current=true;setActionBusy(true);
      try{
        const response=await fetch('api/ai4ai-action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation:'cancel',run_id:run.run_id})});
        const result=await response.json();if(!response.ok)throw Error(result.error||'停止失败');refreshRef.current();
      }catch(e){setError(e.message);}finally{busy.current=false;setActionBusy(false);}
    }
    const merging=isMergeRun(run),editing=isEditRun(run);
    const metric=run?.metrics?.filter(p=>'train/loss'in p).at(-1);
    const tabs=[['overview','总览'],['curves','训练曲线'],['trajectories','推理轨迹'],['literature','文献依据'],['data','数据与方案'],['artifacts','产物'],['logs','运行日志']];
    let content;
    if(!run)content=h(Empty,{title:'从一个目标开始'},'点击“新建实验”，或在 Harness 对话中要求创建数学能力实验。已有任务会自动出现在这里。');
    else if(tab==='literature')content=h(LiteraturePanel,{key:run.run_id,run});
    else if(run.kind==='research'&&['overview','curves','trajectories','data'].includes(tab))content=h(React.Fragment,null,h(ResearchProgress,{run}),h(LiteraturePanel,{key:run.run_id,run}));
    else if(tab==='overview')content=h(React.Fragment,null,h(MergePanel,{run}),h(WeightEditPanel,{run}),h(PolicySummary,{run}),run.kind==='campaign'&&h(CampaignPanel,{run,onRound:number=>setObservedRound(String(number))}),h('div',{className:'awb-chart-grid'},h(Chart,{points:run.metrics,field:merging?'merge/progress':editing?'edit/progress':'train/loss',unit:merging||editing?'张量':'step',title:merging?'融合张量进度（%）':editing?'权重编辑与导出检查（%）':run.kind==='campaign'?`第 ${run.observed_round||0} 轮训练 loss`:'训练 loss'}),h(Evaluation,{report:run.evaluation,run})),h(Methods,{methods:data.methods}));
    else if(tab==='curves'){
      const ids=run.plan.devices.split(',').map(Number);
      const history=(data.resource_history||[]).map((r,i)=>{const chips=r.chips.filter(c=>ids.includes(c.id));return {step:i,utilization:chips.length?chips.reduce((s,c)=>s+c.utilization,0)/chips.length:NaN};});
      content=h('div',{className:'awb-chart-grid'},...['edit/progress','edit/delta_l2','edit/changed_elements','merge/progress','merge/delta_l2','reward/mean','rollout/mean_length','policy/kl','distill/kl_k1','policy/entropy','policy/clip_fraction','model/parameter_delta'].filter(field=>run.metrics.some(p=>Number.isFinite(p[field]))).map(field=>h(Chart,{key:field,points:run.metrics,field,unit:field.startsWith('merge/')||field.startsWith('edit/')?'张量':'step',title:({'edit/progress':'权重导出与检查（%）','edit/delta_l2':'实际权重变化 L2','edit/changed_elements':'实际改动参数数量','merge/progress':'实际融合张量进度（%）','merge/delta_l2':'实际融合参数变化 L2','reward/mean':'采样答案奖励（OPD 仅观察）','rollout/mean_length':'平均响应长度（token）','policy/kl':'相对冻结参考策略 KL','distill/kl_k1':'蒸馏 sampled reverse-KL K1','policy/entropy':'学生策略熵','policy/clip_fraction':'策略裁剪比例','model/parameter_delta':'实际参数变化（范数向量 L2）'})[field],color:field.includes('distill')?'#ed821a':'#1768c5'})),!merging&&!editing&&h(Chart,{points:run.metrics,title:'训练 loss'}),!merging&&!editing&&h(Chart,{points:run.metrics,field:'train/grad_norm',title:'梯度范数',color:'#ed821a'}),!merging&&!editing&&h(Chart,{points:run.metrics,field:'train/lr',title:'学习率'}),h(Chart,{points:history,field:'utilization',title:'任务分配设备平均利用率（历史，%）',unit:'采样'}));
    }else if(tab==='trajectories')content=h(React.Fragment,null,(run.onpolicy_rollouts?.length>0||run.kind==='onpolicy')&&h(PolicyRollouts,{key:run.run_id+'-policy-'+run.observed_round,rows:run.onpolicy_rollouts}),run.kind==='campaign'&&h('p',{className:'acp-trajectory-note'},`第 ${run.observed_round||0} 轮开发集推理：父版本与本轮候选。此数据参与策略选择，不是最终独立测试。`),run.kind!=='onpolicy'&&h(Trajectories,{key:run.run_id+'-'+run.observed_round,rows:run.trajectories,candidateLabel:editing?'编辑后推理':merging?'融合后推理':'训练后推理'}));
    else if(tab==='logs')content=h('section',{className:'awb-card awb-logs'},h('div',{className:'awb-card-title'},'真实运行日志',h('small',null,'最近 100 行 · 自动刷新')),h('pre',null,run.logs.length?run.logs.join('\n'):'日志尚未产生。'));
    else if(tab==='data')content=h('div',{className:'awb-chart-grid'},h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},'数据来源与划分'),run.dataset_manifest?h(React.Fragment,null,h('p',null,run.dataset_manifest.source),h('div',{className:'awb-data-counts'},h('strong',null,run.kind==='campaign'?(run.campaign.rounds.find(r=>r.number===run.observed_round)?.strategy.training_rows??run.plan.data_generation.training_rows_per_round):run.dataset_manifest.train_rows,h('small',null,run.kind==='campaign'?'每轮新训练样本':'训练样本')),h('strong',null,run.kind==='edit'?run.dataset_manifest.heldout_rows:run.dataset_manifest.development_rows||run.dataset_manifest.heldout_rows,h('small',null,run.kind==='campaign'?'开发集（策略反馈）':run.kind==='edit'?'前后检查题目（开发 + 回归）':'保留评测样本')),run.kind==='campaign'&&h('strong',null,24,h('small',null,'回归集 / 最终独立测试各'))),h('p',{className:'awb-muted'},run.kind==='edit'?'本任务不生成训练数据。6 道开发题与 6 道回归题均进行前后推理，已知来源数据参与去重；这只是小规模算术检查。':run.kind==='campaign'?'融合轮次不生成训练数据；训练轮次的新数据与全部评测题、前轮训练题不重复。开发集 48 题与回归集 24 题用于选择；最终测试 24 题只在结束时使用。当前仍是算术试验。':'训练与保留集提示不重复，生成随机种子独立，答案由整数运算验证。当前范围为算术，不代表广泛数学能力。'),h('details',null,h('summary',null,'查看来源清单与校验值'),h('pre',null,JSON.stringify(run.dataset_manifest,null,2)))):h(Empty,{title:'注册数据集'},`此任务使用 ${run.plan.dataset}；未运行自动数据收集。`)),h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},'执行方案'),h('dl',{className:'awb-dl'},Object.entries({方法:run.plan.methods?.join(' → ')||run.plan.method?.toUpperCase()||run.plan.recipe||'SFT',模型:run.plan.model,数据:run.plan.dataset,训练步数:run.plan.steps,设备:run.plan.devices,时间预算:run.plan.max_runtime_seconds+' 秒'}).map(([k,v])=>h(React.Fragment,{key:k},h('dt',null,k),h('dd',null,String(v))))),h('p',{className:'awb-muted'},run.plan.warning)));
    else if(tab==='artifacts')content=h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},'任务产物',h('small',null,'路径相对于 AI4AI 仓库')),run.artifacts.length?h('div',{className:'awb-artifacts'},run.artifacts.map(a=>h('div',{key:a.path},h('code',null,a.path),h('span',null,a.bytes>1024**2?number(a.bytes/1024**2,1)+' MiB':Math.ceil(a.bytes/1024)+' KiB')))):h(Empty,{title:'尚未生成产物'}));
    return h('div',{className:'awb'},
      h('header',{className:'awb-header'},h('div',null,h('div',{className:'awb-eyebrow'},'AI4AI / EXPERIMENT WORKSPACE'),h('h1',null,'训练工作台'),h('p',null,'从目标到实验，让每一步都有记录。')),
        h('div',{className:'awb-header-actions'},h('button',{className:'awb-button demo-entry',onClick:openDemo},'流程体验'),h('button',{className:'awb-button ghost',onClick:()=>navigateChat(run?.run_id)},h(Icon,{kind:'chat'}),'对话'),h('button',{className:'awb-button primary',onClick:()=>{setFormOpen(true);setFormError('');setSuiteSeed(crypto.getRandomValues(new Uint32Array(1))[0]&0x7fffffff);}},h(Icon,{kind:'play'}),'新建实验'))),
      h(StarterCases,{variant:'workbench',loadContext:()=>data?Promise.resolve({catalog:data.catalog,selected:data.selected}):caseRead('',false),onUse:useCaseDraft}),
      error&&h('div',{className:'awb-error'},'连接异常：',error,'。以下为上次收到的数据，不代表当前状态。'),
      h('div',{className:'awb-summary'},h('div',null,h('small',null,'正在运行'),h('strong',null,running),h('span',null,'个任务')),h('div',null,h('small',null,'当前阶段'),h('strong',null,run?phaseNames[run.stage]||run.stage:'等待目标')),h('div',null,h('small',null,run?.kind==='research'?'获取论文':merging?'融合张量进度':editing?'权重改动数量':run?.kind==='campaign'?`第 ${run.observed_round||0} 轮 loss`:'最新训练 loss'),h('strong',null,run?.kind==='research'?String(run.literature?.papers?.length||0):merging?`${run.merge_progress?.completed_tensors||0} / ${run.merge_progress?.total_tensors||'—'}`:editing?(run.edit_result?.changed_elements??run.edit_progress?.changed_elements??'—'):metric?number(metric['train/loss'],4):'—'),h('span',null,run?.kind==='research'?'CPU 检索 · 不训练':merging?'CPU 融合 · 无优化器步':editing?'直接改写 · 0 优化器步':metric?'step '+metric.step:'尚无观测值')),h('div',null,h('small',null,'自动策略'),h('strong',null,'受预算约束'),h('span',null,run?.kind==='research'?'来源 → 正文阅读 → 引文建议':editing?'一个显式修改方案 · 前后算术检查':run?.kind==='campaign'?`最多 ${run.plan.max_rounds} 轮 · 当前第 ${run.campaign.current_round} 轮`:run?.kind==='onpolicy'?`${run.plan.method.toUpperCase()} · 在线采样与模型导出`:'一个候选 · 独立评测后再决策'))),
        h(RunHistory,{runs:data?.related_runs,current:run?.run_id,onSelect:id=>{setSelected(id);setObservedRound('');}}),
      h(DeviceStrip,{data,run}),
      h('div',{className:'awb-layout'},h('main',{className:'awb-main'},
        h('section',{className:'awb-task-header'},h('div',null,h('h2',null,run?.objective||(run?.kind==='merge'?'模型融合任务':'训练任务')),h('small',null,run?.run_id||'尚未选择任务')),h('select',{'aria-label':'选择训练任务',value:run?.run_id||'',onChange:e=>{setData(null);setSelected(e.target.value);setObservedRound('');}},!data?.runs.length&&h('option',{value:''},'暂无任务'),data?.runs.map(r=>h('option',{key:r.run_id,value:r.run_id},`${(r.method||'sft').toUpperCase()} · ${r.run_id} · ${statusNames[r.status]||r.status}`)))),
        selected&&h('button',{className:'atr-link',onClick:()=>{setSelected('');setObservedRound('');}},'跟随工作区最新任务'),
        run?.kind==='campaign'?h('div',{className:'acp-round-bar'},h('span',null,`后台多轮任务 · 第 ${run.campaign.current_round}/${run.plan.max_rounds} 轮 · ${phaseNames[run.stage]||run.stage}`),h('select',{'aria-label':'查看实验轮次',value:observedRound,onChange:e=>setObservedRound(e.target.value)},h('option',{value:''},'自动跟随当前轮'),run.campaign.rounds.map(r=>h('option',{key:r.number,value:String(r.number)},`查看第 ${r.number} 轮 · ${statusNames[r.status]||r.status}`)))):run?.kind==='research'?null:h(Pipeline,{run}),h('div',{className:'awb-tabs',role:'tablist'},tabs.map(([id,label])=>h('button',{key:id,role:'tab','aria-selected':tab===id,onClick:()=>setTab(id)},label))),h('div',{className:'awb-tab-content',role:'tabpanel'},content)),
        h('aside',{className:'awb-assistant'},h('section',{className:'awb-card'},h('div',{className:'awb-card-title'},'任务控制',run&&h(Pill,{status:run.status})),run?h(React.Fragment,null,h('dl',{className:'awb-dl'},h('dt',null,'模型'),h('dd',null,run.kind==='research'?'未加载模型':run.plan.model),h('dt',null,'设备'),h('dd',null,run.plan.devices==='cpu'?'CPU':'NPU '+run.plan.devices),h('dt',null,'步数预算'),h('dd',null,run.kind==='research'?'0 · 只读文献':run.plan.total_step_budget===0?'0 · 仅融合':run.kind==='campaign'?`${run.plan.steps} / 轮，共最多 ${run.plan.total_step_budget}`:run.plan.steps),h('dt',null,'开始时间'),h('dd',null,time(run.started_at)),h('dt',null,'结束时间'),h('dd',null,time(run.finished_at)),h('dt',null,'日志更新'),h('dd',null,time(run.log_last_updated)),h('dt',null,'时间预算'),h('dd',null,Math.round(run.plan.max_runtime_seconds/60)+' 分钟')),!terminal(run.status)&&h('button',{className:'awb-button danger',onClick:stop,disabled:actionBusy||run.status==='cancelling'},h(Icon,{kind:'stop'}),run.status==='cancelling'?'正在回收进程…':'停止此任务')):h('p',{className:'awb-muted'},'新建一个实验，或在左侧会话中发出训练指令。')),
          h('section',{className:'awb-card awb-event-card'},h('div',{className:'awb-card-title'},'实验事件',h('small',null,'持久化记录')),run?.events.length?h('ol',{className:'awb-events'},run.events.slice(-18).reverse().map(e=>h('li',{key:e.seq},h('i'),h('div',null,h('strong',null,e.kind==='evaluation_corrected'?'评测评分已更正':phaseNames[e.stage]||e.kind),h('small',null,`${time(e.at)} · ${statusNames[e.status]||e.status||''}`),e.message&&h('p',null,e.message),e.error&&h('p',{className:'awb-event-error'},e.error))))):h(Empty,{title:'暂无阶段事件'},run?'历史任务未记录阶段时间；实际日志仍可查看。':'创建任务后自动记录。')),
          h('section',{className:'awb-card awb-note'},h('strong',null,'继续用自然语言控制'),h('p',null,'在 Harness 对话中可以创建实验、查看状态或停止指定任务。任务独立于浏览器和聊天运行。'),h('button',{className:'awb-button ghost',onClick:()=>navigateChat(run?.run_id)},h(Icon,{kind:'chat'}),'打开 Harness 对话')))),
      formOpen&&h('dialog',{ref:dialog,className:'awb-dialog',onCancel:()=>setFormOpen(false),onClose:()=>setFormOpen(false)},h('form',{onSubmit:submit},h('header',null,h('h2',null,'新建训练实验'),h('button',{type:'button','aria-label':'关闭',onClick:()=>{dialog.current.close();setFormOpen(false);}},h(Icon,{kind:'close',size:18}))),
        h('label',null,'执行方式',h('select',{'aria-label':'执行方式',value:mode,onChange:e=>setMode(e.target.value)},h('option',{value:'research'},'文献调研 · 检索正文后由 Agent 阅读形成建议'),h('option',{value:'campaign'},'多轮自动改进 · 最佳模型继承 + 独立测试'),h('option',{value:'experiment'},'单轮数学实验 · 数据 + 训练 + 前后评测'),h('option',{value:'sft'},'仅 SFT · 使用已注册的示例数据'),h('option',{value:'rl'},'RL / GRPO · 在线采样 + 整数答案奖励'),h('option',{value:'opd'},'OPD · 学生在线采样 + 冻结教师评分'),h('option',{value:'edit'},'直接权重编辑（实验）'),h('option',{value:'merge'},'模型融合实验 · 两个来源 + 前后评测'))),
        ['campaign','experiment','merge','edit','research'].includes(mode)&&h('label',null,'你的目标',h('textarea',{'aria-label':'你的目标',value:objective,onChange:e=>setObjective(e.target.value),rows:3,required:true,maxLength:2000})),
        mode!=='research'&&h('div',{className:'awb-form-grid'},h('label',null,'模型',h('select',{'aria-label':'模型',value:model,onChange:e=>{setModel(e.target.value);setEditSource('');setEditTensor('');setEditPreview(null);}},Object.keys(data?.catalog.models||{}).map(id=>h('option',{value:id,key:id},id)))),h('label',null,'NPU 设备',h('input',{'aria-label':'NPU 设备',value:devices,onChange:e=>setDevices(e.target.value),required:true,placeholder:'0'})),!['merge','edit'].includes(mode)&&h('label',null,mode==='campaign'?'每轮训练步数':'训练步数',h('input',{'aria-label':mode==='campaign'?'每轮训练步数':'训练步数',type:'number',value:steps,onChange:e=>setSteps(e.target.value),min:1,max:mode==='rl'||mode==='opd'||mode==='campaign'&&methods.some(m=>m==='rl'||m==='opd')?Math.min(20,data?.catalog.limits.max_steps||20):data?.catalog.limits.max_steps||100,required:true})),h('div',{className:'awb-budget'},h('small',null,'最长运行预算'),h('strong',null,Math.round((data?.catalog.limits.max_runtime_seconds||1800)/60)+' 分钟'))),
        mode==='edit'&&h('section',{className:'awb-edit-form'},h('h3',null,'直接权重编辑'),h('p',{className:'awb-muted'},'建议先在对话中要求 Agent 读取权重并提出具体假设。这里执行显式修改；不自动寻找推理缺陷。'),
          h('div',{className:'awb-form-grid'},h('label',null,'编辑来源',h('select',{'aria-label':'编辑来源',value:editSource||'model:'+model,onChange:e=>{setEditSource(e.target.value);setEditPreview(null);}},Object.entries(data?.catalog.merge_sources||{}).filter(([id,s])=>s.model===model).map(([id,s])=>h('option',{key:id,value:id},s.label)))),
          h('label',null,'目标权重',h('select',{'aria-label':'目标权重',value:editTensor||data?.catalog.edit_targets?.[model]?.[0]?.tensor||'',onChange:e=>{setEditTensor(e.target.value);setEditPreview(null);},required:true},(data?.catalog.edit_targets?.[model]||[]).map(t=>h('option',{key:t.tensor,value:t.tensor},t.tensor+' · '+t.shape.join(' × '))))),
          h('label',null,'修改方式',h('select',{'aria-label':'修改方式',value:editOp,onChange:e=>setEditOp(e.target.value)},Object.entries(editOperationNames).map(([id,label])=>h('option',{key:id,value:id},label)))),
          editOp!=='set_values'&&h('label',null,'列索引（逗号分隔）',h('input',{'aria-label':'编辑列索引',value:editColumns,onChange:e=>setEditColumns(e.target.value),required:true})),
          editOp!=='set_values'&&h('label',null,editOp==='scale_columns'?'保留比例':'投影强度',h('input',{'aria-label':'编辑强度',type:'number',min:editOp==='scale_columns'?0:.001,max:editOp==='scale_columns'?2:1,step:.001,value:editFactor,onChange:e=>setEditFactor(e.target.value),required:true}))),
          editOp!=='scale_columns'&&h('label',null,editOp==='project_out'?'诊断方向向量（JSON 数组）':'数值修改（JSON：[[行,列,新值]]）',h('textarea',{'aria-label':'编辑数值',value:editExtra,onChange:e=>setEditExtra(e.target.value),required:true,rows:4})),
          h('label',null,'修改理由与预期效果',h('textarea',{'aria-label':'修改理由',value:editReason,onChange:e=>setEditReason(e.target.value),required:true,maxLength:1000,rows:3})),
          h('button',{type:'button',className:'awb-button ghost',disabled:actionBusy,onClick:async()=>{setFormError('');try{const value=await action('weights_inspect',{source:editSource||'model:'+model,tensor:editTensor||data.catalog.edit_targets[model][0].tensor,columns:editColumns.split(',').map(v=>Number(v.trim()))});setEditPreview(value);}catch(e){setFormError(e.message);}}},'只读查看权重'),
          editPreview&&h('details',{open:true},h('summary',null,'实际权重采样（未执行推理或编辑）'),h('pre',null,JSON.stringify({tensor:editPreview.tensor,columns:editPreview.columns,column_stats:editPreview.column_stats,sample_rows:editPreview.sample_rows,values:editPreview.values},null,2))),
          h('p',{className:'awb-muted'},'单独导出模型和改动补丁；默认每个目标张量变化上限 5%，总涉及参数不超过模型的 1%。完成后使用 6 道开发题和 6 道回归题对照检查，不改善时保留原模型。')),
        mode==='research'&&h('label',null,'文献检索词',h('input',{'aria-label':'文献检索词',value:researchQuery,onChange:e=>setResearchQuery(e.target.value),maxLength:500,required:true})),
        mode==='campaign'&&h('div',{className:'lit-review-picker'},h('label',null,'关联文献建议（可选）',h('select',{'aria-label':'关联文献建议',value:literatureId,onChange:e=>setLiteratureId(e.target.value)},h('option',{value:''},'不关联 · 使用原有方法顺序'),(data?.catalog.literature_reviews||[]).filter(r=>r.ready).map(r=>h('option',{key:r.run_id,value:r.run_id},r.run_id+' · '+r.objective)))),h('p',null,'已完成的建议会调整下方允许方法的优先顺序；步数、预算和评测门槛由本次配置决定。'),h('button',{type:'button',className:'awb-button',onClick:()=>{dialog.current.close();setFormOpen(false);useCaseDraft(buildStarterCases({catalog:data?.catalog}).find(c=>c.id==='literature').prompt);}},'先让 Agent 检索阅读并规划训练')),
        mode==='campaign'&&h('fieldset',{className:'awb-method-picker'},h('legend',null,'允许的训练方法（按此顺序尝试，晋升后继续该方法）'),['sft','rl','opd','merge'].map(m=>h('label',{key:m,style:{display:'inline-flex',alignItems:'center',gap:6,marginRight:18}},h('input',{type:'checkbox',checked:methods.includes(m),onChange:e=>setMethods(old=>e.target.checked?['sft','rl','opd','merge'].filter(x=>old.includes(x)||x===m):old.filter(x=>x!==m))}),m.toUpperCase()))),
        (['rl','opd'].includes(mode)||mode==='campaign'&&methods.some(m=>m==='rl'||m==='opd'))&&h('div',{className:'awb-form-grid'},(mode==='opd'||mode==='campaign'&&methods.includes('opd'))&&h('label',null,'冻结教师',h('select',{'aria-label':'冻结教师',value:teacher,onChange:e=>setTeacher(e.target.value),required:true},Object.keys(data?.catalog.teachers||{}).map(id=>h('option',{key:id,value:id},id)))),h('label',null,'每题采样数',h('input',{'aria-label':'每题采样数',type:'number',min:2,max:8,value:rollouts,onChange:e=>setRollouts(e.target.value)})),h('label',null,'每条采样 token 上限',h('input',{'aria-label':'每条采样 token 上限',type:'number',min:16,max:256,value:tokens,onChange:e=>setTokens(e.target.value)}))),
        (mode==='merge'||mode==='campaign'&&methods.includes('merge'))&&h('div',{className:'awb-merge-config'},h('div',{className:'awb-form-grid'},h('label',null,'主来源',h('select',{'aria-label':'主来源',value:mergePrimary||'model:'+model,onChange:e=>setMergePrimary(e.target.value),required:true},Object.entries(data?.catalog.merge_sources||{}).map(([id,s])=>h('option',{key:id,value:id},s.label)))),h('label',null,'第二来源',h('select',{'aria-label':'第二来源',value:mergeSource,onChange:e=>setMergeSource(e.target.value),required:true},h('option',{value:''},'请选择已注册模型或任务导出'),Object.entries(data?.catalog.merge_sources||{}).map(([id,s])=>h('option',{key:id,value:id},s.label)))),h('label',null,'融合算法',h('select',{'aria-label':'融合算法',value:mergeAlgorithm,onChange:e=>setMergeAlgorithm(e.target.value)},h('option',{value:'linear'},'线性加权'),h('option',{value:'slerp'},'SLERP 球面插值'))),h('label',null,mergeAlgorithm==='slerp'?'SLERP 插值位置 t':'第二来源比例',h('input',{'aria-label':'第二来源比例',type:'number',min:.01,max:.99,step:.01,value:mergeAlpha,onChange:e=>setMergeAlpha(e.target.value),required:true}))),h('p',{className:'awb-muted'},'只允许结构、词表和张量形状一致的来源；融合使用 CPU，不执行优化器更新。评测使用新的随机种子。多轮任务会将主来源作为起始基线。')),
        mode==='campaign'&&h('div',{className:'acp-budget-input'},h('label',null,'最多轮数',h('input',{'aria-label':'最多轮数',type:'number',min:1,max:3,required:true,value:rounds,onChange:e=>{setRounds(e.target.value);setPatience(old=>Math.min(old,Number(e.target.value)||1));}})),h('label',null,'连续未晋升停止轮数',h('input',{'aria-label':'连续未晋升停止轮数',type:'number',min:1,max:Number(rounds)||3,required:true,value:patience,onChange:e=>setPatience(e.target.value)})),h('label',null,'总时间预算（分钟）',h('input',{'aria-label':'总时间预算（分钟）',type:'number',min:5,max:Math.floor((data?.catalog.limits.max_runtime_seconds||1800)/60),required:true,value:minutes,onChange:e=>setMinutes(e.target.value)}))),
        h('div',{className:'awb-plan-notice'},h('strong',null,mode==='research'?'文献检索与正文获取':mode==='edit'?'显式权重编辑 · 零梯度 / 零优化器':mode==='merge'?'模型融合与独立评测':mode==='campaign'?'多轮算术改进 · 错误驱动规则策略 v1':mode==='experiment'?'当前自动配方：算术能力试验':mode==='rl'?'RL / GRPO 在线训练':mode==='opd'?'OPD 在线策略蒸馏':'SFT 示例任务'),h('p',null,mode==='research'?'获取最多 3 篇公开论文，预算 120 秒，不占用 NPU。完成后请在对话中让 Agent 读取方法和实验章节，核对引用并形成训练建议。网页只提交检索，不会自动分析或启动训练。':mode==='edit'?'对原模型执行小样本推理，直接编辑指定权重并导出独立候选，再以相同生成设置进行对照检查。需要你或 Agent 提出具体修改，当前不自动定位推理循环。':mode==='merge'?'评测主来源基线，执行真实权重融合并导出模型，再在同一开发集及回归集上比较。未改善时保留主来源；最终独立测试只用于采纳检查。':mode==='campaign'?`最多 ${rounds} 轮，训练轮次构建 192 条新样本，融合轮次不执行训练。使用 48 题开发集与 24 题回归检查选择模型；结束时才使用另 24 题独立测试。继承开发集最佳模型，连续 ${patience} 轮未晋升时提前停止；独立测试未确认改善时最终保留原始基线。`:mode==='experiment'?'生成并验证 64 条训练样本，使用独立的 8 道保留题进行前后推理评测，只训练一个候选。结果不更好时保留基线。':['rl','opd'].includes(mode)?'使用整数可验证数学样本。GRPO 使用同题分组奖励优势；OPD 使用学生采样 token 上的教师概率信号。每批采样只更新一次，教师保持冻结。此模式导出模型与采样记录，不自动进行独立评测。':'使用 math-demo 的 8 条示例。此模式只验证训练，不生成独立评测或推理轨迹。'),h('small',null,'RL / OPD 当前支持单 NPU、≤2B Qwen3 学生、每轮最多 20 步；OPD 需要本地教师权重。融合支持同结构 Qwen3；权重编辑仅支持 Qwen3 MLP 的显式操作。不保证能力提升。')),
        formError&&h('div',{className:'awb-error'},formError),h('footer',null,h('span',null,'启动前会检查设备、磁盘和进程预算。'),h('button',{type:'submit',className:'awb-button primary',disabled:actionBusy||!model},actionBusy?'正在预检…':'预检并启动')))));
  }
  function apply(ctx){
    ctx.effect(installLucideIcons);
    registerTrainingRail(ctx);
    registerCatalogNavigation(ctx);
    const starterCases=registerStarterCases(ctx);
    ctx.effect(()=>{const style=document.createElement('style');style.textContent=CSS;style.dataset.ai4aiWorkbench='';document.head.append(style);return()=>style.remove();});
    ctx.slots.inject('main',()=>ctx.slots.register({name:'main',key:'ai4ai-workbench',inject:()=>({openDemo:()=>ctx.layout.selectPanel('ai4ai-demo'),caseRead:starterCases.read,useCaseDraft:starterCases.useInNewDraft,navigateChat:(runId)=>{
      if(runId&&ctx.get('uiWorkspace'))return ctx.uiWorkspace.startSession(undefined,{prompt:`请结合 AI4AI 任务 ${runId} 的实际状态、指标和评测结果，帮我分析下一步。先查询任务，不要自动启动新训练。`,whenDraftExists:'append'});
      ctx.layout.selectPanel(null);
    }})},Workbench));
    ctx.slots.inject('sidebar.panellist',()=>ctx.slots.register({name:'sidebar.panellist',id:'ai4ai-workbench',order:-20,label:'训练工作台'},Icon));
    ctx.slots.inject('main',()=>ctx.slots.register({name:'main',key:'ai4ai-demo',inject:()=>({exitDemo:()=>ctx.layout.selectPanel('ai4ai-workbench')})},RecordingDemo));
    ctx.slots.inject('sidebar.panellist',()=>ctx.slots.register({name:'sidebar.panellist',id:'ai4ai-demo',order:-19,label:'流程体验'},()=>h(Icon,{kind:'play'})));
    const demoRequested=window.location.hash==='#ai4ai-demo';
    if(demoRequested||new URLSearchParams(window.location.search).has('workbench')||window.location.hash==='#ai4ai-workbench')ctx.effect(()=>{
      let pending,finished=false;
      const panel=demoRequested?'ai4ai-demo':'ai4ai-workbench';
      const open=()=>{if(!finished)ctx.layout.selectPanel(panel);};
      const unsubscribe=ctx.layout.panelInfo.subscribe(()=>{
        if(!finished&&ctx.layout.panelInfo.getSnapshot().activePanelId!==panel){
          clearTimeout(pending);pending=setTimeout(open,300);
        }
      });
      const finish=()=>{if(finished)return;finished=true;clearTimeout(pending);unsubscribe();window.removeEventListener('pointerdown',finish);window.removeEventListener('keydown',finish);};
      pending=setTimeout(open,500);
      const deadline=setTimeout(finish,8000);
      window.addEventListener('pointerdown',finish,{once:true});window.addEventListener('keydown',finish,{once:true});
      return()=>{clearTimeout(deadline);finish();};
    });
  }
  return {inject:['slots','layout','uiWorkspace','sidebarRight','sidebarRightTabs','sessions','conversation'],apply};
}});
