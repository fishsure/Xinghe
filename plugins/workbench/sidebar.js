// Bundled inside the client factory. Read only native Session events and the
// authenticated workbench API; never infer agent work from generated prose.
const RAIL_KIND='ai4ai-training-status';
const RAIL_ID='@ai4ai/training-status';
const EMPTY_WINDOW={entries:[]};
const toolNames={ai4ai_training_catalog:'查看训练能力与配置',ai4ai_training_resources:'检查设备与资源',ai4ai_plan_training:'规划训练方法',ai4ai_start_training:'提交训练任务',ai4ai_list_training:'查询训练任务',ai4ai_plan_experiment:'制定数学实验方案',ai4ai_create_experiment:'提交自动实验',ai4ai_experiment_dashboard:'分析实验状态与评测',ai4ai_training_status:'查询训练进度',ai4ai_training_logs:'读取训练日志',ai4ai_stop_training:'停止指定训练'};
Object.assign(toolNames,{ai4ai_plan_improvement:'规划多轮改进',ai4ai_start_improvement:'启动多轮改进任务',ai4ai_improvement_status:'查询多轮改进结果'});
Object.assign(toolNames,{ai4ai_inspect_weights:'只读分析模型权重',ai4ai_plan_weight_edit:'规划直接权重修改',ai4ai_start_weight_edit:'提交权重编辑候选',ai4ai_weight_edit_report:'对比权重编辑与实际推理'});
Object.assign(toolNames,{ai4ai_plan_literature_research:'规划文献调研',ai4ai_start_literature_research:'检索论文与获取正文',ai4ai_literature_status:'查看论文来源',ai4ai_read_research_paper:'阅读论文正文',ai4ai_record_literature_decision:'形成有引文的训练建议'});
const phaseDescriptions={queued:'等待执行资源，尚未开始训练。',planning:'检查实验配置和运行预算。',collecting_data:'生成、验证并划分算术数据。',baseline_eval:'对原模型执行保留题推理评测。',preparing_data:'转换并准备训练数据。',sft:'正在执行监督微调，等待训练器持续输出指标。',candidate_eval:'加载候选检查点，对同一保留题执行推理。',comparing:'对比基线与候选模型的实际结果。',completed:'本次实验已经结束，当前没有执行新的训练步骤。',failed:'任务失败，请查看错误与日志。',cancelled:'训练已停止，所属进程已结束。',interrupted:'运行被中断，需要检查记录后再决定是否重试。',cancelling:'正在停止任务并等待所属进程退出。'};

Object.assign(phaseDescriptions,{inspecting_weights:'读取权重、检查编辑范围与来源。',editing_weights:'CPU 按显式方案改写局部权重，不使用梯度或优化器。',validating_models:'检查结构、词表、张量与来源权重校验值。',merging:'CPU 正在逐张量融合两来源，不执行优化器更新。',loading_models:'准备学生、优化器及冻结参考策略或教师，尚未执行更新。',rolling_out:'学生当前策略正在真实采样并记录奖励。',teacher_scoring:'冻结教师正在对学生实际采样的 token 计算概率。',rl:'根据组内答案奖励优势执行 GRPO 更新，并约束参考策略 KL。',opd:'使用学生与冻结教师的逐 token 概率差进行在线策略蒸馏。',diagnosing:'根据开发集错误调整本轮数据、难度和学习率。',exporting:'导出独立模型版本，以便后续轮次继承。',final_eval:'只在结束时评测最终独立测试集，不再据此启动新轮次。'});

function AgentSignal({mode}){
  const points=[[50,27],[29,43],[71,43],[33,69],[67,69],[50,52]];
  return h('div',{className:'atr-signal','data-mode':mode,'aria-hidden':true},
    h('div',{className:'atr-orbit orbit-one'}),h('div',{className:'atr-orbit orbit-two'}),
    h('svg',{viewBox:'0 0 100 100',className:'atr-neural'},
      [[0,1],[0,2],[0,5],[1,3],[1,5],[2,4],[2,5],[3,5],[4,5],[3,4]].map(([a,b],i)=>h('line',{key:i,x1:points[a][0],y1:points[a][1],x2:points[b][0],y2:points[b][1]})),
      points.map(([x,y],i)=>h('circle',{key:i,cx:x,cy:y,r:i===5?6:4,style:{animationDelay:`${i*.18}s`}}))),
    h('div',{className:'atr-signal-waves'},[0,1,2,3,4].map(i=>h('i',{key:i,style:{animationDelay:`${i*.12}s`}}))));
}

function ProgressDial({value=0,total=1,label='阶段完成',status,small=false,precision=0}){
  const ratio=Math.min(1,Math.max(0,value/(total||1))),radius=42,circumference=2*Math.PI*radius;
  return h('div',{className:'atr-dial '+(small?'small ':'')+(status||''),role:'progressbar','aria-label':label,'aria-valuemin':0,'aria-valuemax':total,'aria-valuenow':value},
    h('svg',{viewBox:'0 0 100 100','aria-hidden':true},h('circle',{className:'atr-dial-track',cx:50,cy:50,r:radius}),h('circle',{className:'atr-dial-value',cx:50,cy:50,r:radius,strokeDasharray:circumference,strokeDashoffset:circumference*(1-ratio)})),
    h('div',{className:'atr-dial-copy'},h('strong',null,number(ratio*100,precision),h('span',null,'%')),h('small',null,label)));
}

const phaseGlyphs={validating_models:'compare',merging:'compare',loading_models:'data',rolling_out:'eye',teacher_scoring:'eye',rl:'bolt',opd:'bolt',planning:'grid',collecting_data:'data',baseline_eval:'eye',preparing_data:'data',sft:'bolt',candidate_eval:'eye',comparing:'compare',completed:'check',queued:'clock'};
const shortPhases={validating_models:'检查来源',merging:'权重融合',loading_models:'加载模型',rolling_out:'学生采样',teacher_scoring:'教师评分',rl:'GRPO 更新',opd:'OPD 更新',planning:'计划',collecting_data:'构建数据',baseline_eval:'基线评测',preparing_data:'准备数据',sft:'SFT 训练',candidate_eval:'候选评测',comparing:'比较决策',completed:'完成',queued:'排队'};
Object.assign(phaseGlyphs,{inspecting_weights:'eye',editing_weights:'bolt'});Object.assign(shortPhases,{inspecting_weights:'检查权重',editing_weights:'权重编辑'});
function PhaseFlow({phases,completed,stage,status}){
  return h('ol',{className:'atr-flow','aria-label':'实验阶段流程',style:{'--atr-phase-count':Math.min(8,phases.length)}},phases.map((phase,i)=>{
    const state=i<completed?'done':phase===stage?(status==='running'?'active':terminal(status)?'halted':'pending'):'pending';
    return h('li',{className:state,key:phase,'aria-current':state==='active'?'step':undefined},
      h('span',{className:'atr-flow-node',title:phaseNames[phase]||phase},h(Icon,{kind:state==='done'?'check':phaseGlyphs[phase]||'grid',size:17})),h('span',null,shortPhases[phase]||phaseNames[phase]||phase));
  }));
}

function MiniTrace({samples,deviceId,field='utilization',total=100}){
  const memory=field==='hbm_used_mb';
  const rows=samples.map(s=>({at:s.observed_at,value:s.chips.find(c=>c.id===deviceId)?.[field]})).filter(s=>Number.isFinite(s.value));
  const W=220,H=30,pad=3,limit=Number.isFinite(total)&&total>0?total:Math.max(1,...rows.map(p=>p.value));
  const coords=rows.map((p,i)=>[rows.length===1?W/2:pad+i/(rows.length-1)*(W-2*pad),H-pad-Math.min(1,Math.max(0,p.value/limit))*(H-2*pad)]);
  const label=memory?'显存（GiB）':'利用率（%）';
  return h('div',{className:'atr-mini-trace'+(memory?' memory':'')},h('small',null,label),rows.length>1?h('svg',{viewBox:`0 0 ${W} ${H}`,role:'img','aria-label':`NPU ${deviceId} ${label}，${rows.length} 个实际采样点`},
    h('title',null,rows.map(p=>`${time(p.at)} · ${memory?number(p.value/1024,2)+' GiB':number(p.value,0)+'%'}`).join('\n')),
    h('line',{x1:0,y1:H-pad,x2:W,y2:H-pad,stroke:'#dce7f5',strokeDasharray:'3 4'}),
    h('polyline',{points:coords.map(p=>p.join(',')).join(' '),fill:'none',stroke:'currentColor',strokeWidth:1.8}),
    h('circle',{cx:coords.at(-1)[0],cy:coords.at(-1)[1],r:2.3,fill:'currentColor'})):h('span',null,'实际采样点不足 2 个'));
}

function deviceActivity(chip, stale, average) {
  if (stale || !Number.isFinite(chip.utilization)) return 'unknown';
  if (average) return (chip.utilization_peak ?? chip.utilization) > 0 ? 'busy' : 'idle';
  if (chip.utilization > 0 || chip.process_ids?.length > 0) return 'busy';
  return chip.hbm_used_mb > 8192 ? 'reserved' : 'idle';
}

function ComputeBoard({resources, all, visible, assigned, choose, average, stale, deviceName}) {
  const states = all.map(chip => deviceActivity(chip, stale, average));
  const used = states.filter(state => state === 'busy').length;
  const reserved = states.filter(state => state === 'reserved').length;
  return h('div', {className:'atr-compute-board', 'data-load':stale ? 'unknown' : used ? 'busy' : 'idle'},
    h('div', {className:'atr-compute-hero'},
      h('div', {className:'atr-compute-copy'},
        h('strong', null, resources?.backend === 'ascend' ? '昇腾计算资源' : '计算设备'),
        h('div', {className:'atr-compute-count'}, all.length ? h(React.Fragment,null, all.length, h('small',null,' '+deviceName)) : '—'),
        h('span', {className:'atr-compute-status'},
          !all.length ? '等待设备采样' : stale ? '等待新的采样' :
          average ? `${used} 个设备记录到负载` : `${used} 使用中 · ${states.filter(state => state === 'idle').length} 空闲${reserved ? ' · '+reserved+' 显存占用' : ''}`)),
      resources?.backend === 'ascend' && h('figure',{className:'atr-compute-art'},
        h('img',{src:atlasDeviceImage, alt:'华为 Atlas 800I A3 机型图'}),
        h('figcaption',null,'Atlas 800I A3'))),
    all.length>0 && h('div',{className:'atr-device-map','aria-label':'点击查看任意 '+deviceName},
      all.map((chip,index) => {
        const state=states[index], task=assigned.has(chip.id);
        const status=state==='unknown'?'状态待确认':state==='reserved'?'显存占用':average?(state==='busy'?'有负载':'零负载'):(state==='busy'?'使用中':'空闲');
        const memory=Number.isFinite(chip.hbm_used_mb)?number(chip.hbm_used_mb/1024,1)+' GiB':'—';
        const utilization=Number.isFinite(chip.utilization)?number(chip.utilization,average?1:0)+'%':'—';
        return h('button',{type:'button',key:chip.id,'aria-label':`查看 ${deviceName} ${chip.id}`,'aria-pressed':visible.has(chip.id),
          'aria-description':status+'，核心 '+utilization+'，显存 '+memory+(task?'，任务设备':''),
          'data-device-state':state,'data-task':task?'':undefined,onClick:()=>choose(String(chip.id)),
          title:`${deviceName} ${chip.id} · ${status} · 核心 ${utilization} · 显存 ${memory}${task?' · 任务设备':''}`},
          h('span',{className:'atr-compute-tile-heading'},h('span',null,deviceName+' '+chip.id),h('i',{'aria-hidden':true})),
          h('span',{className:'atr-compute-tile-status'},status),
          h('span',{className:'atr-compute-tile-reading'},h('b',null,utilization),h('small',null,memory)));
      })));
}

function DeviceVisuals({resources,samples,stale,taskDevices='',average=false,compact=false}){
  const storageKey='ai4ai.rail.device-view';
  const [view,setView]=useState(()=>{try{const saved=localStorage.getItem(storageKey);return /^(task|all|\d+)$/.test(saved||'')?saved:'task';}catch{return 'task';}});
  const pickerId=React.useId();
  const all=resources?.chips||[];
  const deviceName=resources?.backend==='nvidia'?'GPU':'NPU';
  const assigned=new Set(taskDevices.split(',').filter(id=>/^\d+$/.test(id)).map(Number));
  const chips=view==='all'||view==='task'&&!assigned.size?all:view==='task'?all.filter(c=>assigned.has(c.id)):all.filter(c=>String(c.id)===view);
  const visible=new Set(chips.map(c=>c.id));
  function choose(value){setView(value);try{localStorage.setItem(storageKey,value);}catch{}}
  const missing=/^\d+$/.test(view)&&!all.some(c=>String(c.id)===view);
  return h('section',{className:'atr-card atr-device-card'},h('div',{className:'atr-title'},h('span',null,average?'任务期间设备平均':'实时设备监控'),h('small',{className:stale?'':'atr-sample-time'},h('i',{key:resources?.observed_at}),time(resources?.observed_at))),
    h(ComputeBoard,{resources,all,visible,assigned,choose,average,stale,deviceName}),
    all.length>0&&h('div',{className:'atr-device-controls'},h('label',{htmlFor:pickerId},'当前查看'),h('select',{id:pickerId,'aria-label':'选择查看的 '+deviceName,value:view,onChange:e=>choose(e.target.value)},
      h('option',{value:'task'},assigned.size?'跟随任务设备 · '+[...assigned].join(', '):'全部设备 · 未指定任务设备'),
      h('option',{value:'all'},'全部设备'),missing&&h('option',{value:view,disabled:true},deviceName+' '+view+' · 暂无采样'),
      all.map(chip=>h('option',{key:chip.id,value:String(chip.id)},deviceName+' '+chip.id+(assigned.has(chip.id)?' · 任务设备':''))))),
    assigned.size>0&&h('div',{className:'atr-device-legend'},h('span',null,h('i'),'蓝框：当前查看'),h('span',null,h('i',{className:'task'}),'橙环：任务设备')),
    taskDevices==='cpu'&&h('p',{className:'atr-footnote'},'当前任务在 CPU 上运行，仍可查看整机加速设备。'),
    !chips.length&&h('p',{className:'atr-footnote'},missing?`${deviceName} ${view} 暂无采样，保留当前选择。`:'暂未收到设备数据。'),
    chips.length>0&&h(compact?'details':'div',compact?{className:'atr-device-detail',key:view,open:/^\d+$/.test(view)}:null,
      compact&&h('summary',null,'设备详情与曲线'),
      h('div',{className:'atr-chips'},chips.map(chip=>h('div',{className:'atr-chip',key:chip.id,'data-device-id':chip.id},
      h('div',{className:'atr-device-reading'},h(ProgressDial,{value:chip.utilization,total:100,label:average?'平均利用率':'核心利用率',precision:average?1:0,small:true,status:stale?'stale':chip.utilization>0?'running':'idle'}),h('div',{className:'atr-device-memory'},h('strong',null,deviceName+' '+chip.id,assigned.has(chip.id)&&h('small',{className:'atr-device-assigned'},'任务设备')),h('small',null,average?'平均 HBM 显存':'HBM 显存'),h('b',{title:`${chip.hbm_used_mb} / ${chip.hbm_total_mb} MiB`},number(chip.hbm_used_mb/1024,2),h('span',null,' / '+number(chip.hbm_total_mb/1024,0)+' GiB')),h('div',{className:'atr-progress'},h('i',{style:{width:100*chip.hbm_used_mb/chip.hbm_total_mb+'%'}})))),
      average&&h('small',{className:'atr-footnote'},`峰值利用率 ${number(chip.utilization_peak,0)}% · 峰值显存 ${number(chip.hbm_used_mb_peak/1024,2)} GiB`),
      h(MiniTrace,{samples,deviceId:chip.id}),h(MiniTrace,{samples,deviceId:chip.id,field:'hbm_used_mb',total:chip.hbm_total_mb}))))),
    h('p',{className:'atr-footnote'},average?'运行期间真实采样的算术平均；曲线为历史轨迹。整机占用，非任务独占用量。':'点击设备只切换监控，不改变训练分配。真实整机采样，非任务独占用量。'));
}

function TaskDevices({data,run,liveSamples=[],stale,compact=false}){
  const [choice,setChoice]=useState('');
  const average=(choice||(terminal(run?.status)?'average':'live'))==='average';
  const stats=data?.resource_stats;
  const resource=average?{backend:data?.resources?.backend,observed_at:stats?.last_at,chips:(stats?.chips||[]).map(c=>({...c,hbm_total_mb:c.hbm_total_mb||data?.resources?.chips.find(d=>d.id===c.id)?.hbm_total_mb}))}:data?.resources;
  return h('div',{className:'atr-device-monitor'},
    h('div',{className:'atr-monitor-modes',role:'group','aria-label':'设备监控模式'},
      h('button',{type:'button','aria-pressed':average,onClick:()=>setChoice('average')},'任务平均'),
      h('button',{type:'button','aria-pressed':!average,onClick:()=>setChoice('live')},'实时监控')),
    average&&h('p',{className:'atr-footnote atr-stat-window'},stats?.available?`${stats.sample_count} 个实际采样 · ${time(stats.first_at)} — ${time(stats.last_at)} · 约每 5 秒采样`:'此任务没有保留的设备采样，无法计算历史平均。可切换实时监控查看当前设备。'),
    average&&!stats?.available?null:h(DeviceVisuals,{resources:resource,samples:average?data.resource_history:liveSamples,stale:!average&&stale,taskDevices:run?.plan.devices||'',average,compact}));
}
function RunHistory({runs=[],current,onSelect,label='本会话任务记录'}){
  if(!runs.length)return null;
  return h('section',{className:'atr-card atr-history','aria-label':label},
    h('div',{className:'atr-title'},h('span',null,label),h('small',null,`${runs.length} 个任务 · 点击回看`)),
    h('div',{className:'atr-history-list'},runs.map((r,i)=>h('button',{type:'button',key:r.run_id,'data-run-id':r.run_id,'aria-pressed':current===r.run_id,onClick:()=>onSelect(r.run_id)},
      h('b',null,String(i+1).padStart(2,'0')),h('span',null,h('strong',null,(r.method||'sft').toUpperCase()),h('small',null,r.run_id)),h(Pill,{status:r.status})))),
    h('p',{className:'atr-footnote'},'按创建顺序显示。切换后查看该任务自己的曲线、轨迹和日志。'));
}

function projectAgentEvents(entries){
  const calls=new Map(),recent=[],runIds=[],createdRunIds=[];let turn=0,lastAt=null,streaming=false;
  const addRun=id=>{if(/^run-[a-f0-9]{12}$/.test(id||'')){const i=runIds.indexOf(id);if(i>=0)runIds.splice(i,1);runIds.push(id);}};
  for(const entry of entries){
    const e=entry.event||entry,d=e.data||{};
    if(e.type==='turn/start'){turn=d.turn;streaming=false;}
    if(e.type==='assistant/live-chunk'&&d.chunk?.type==='text-delta')streaming=true;
    if(e.type==='request/header')streaming=false;
    if(e.type==='tool/call'){
      streaming=false;
      const call={id:d.callId,name:d.name,turn:d.turn,at:e.time,done:false,error:false};calls.set(d.callId,call);recent.push(call);lastAt=e.time;
      if(d.name?.startsWith('ai4ai_')){try{addRun(JSON.parse(d.arguments).run_id);}catch{}}
    }
    if(e.type==='tool/result'){
      const call=calls.get(d.message?.toolCallId);
      if(call){call.done=true;call.error=Boolean(d.message?.isError);call.at=e.time;lastAt=e.time;
        if(['ai4ai_create_experiment','ai4ai_start_training','ai4ai_start_improvement','ai4ai_start_weight_edit','ai4ai_start_literature_research'].includes(call.name)&&!call.error){
          for(const part of d.message?.content||[]){if(part.type==='text'){try{const id=JSON.parse(part.text).run_id;addRun(id);if(/^run-[a-f0-9]{12}$/.test(id||'')&&!createdRunIds.includes(id))createdRunIds.push(id);}catch{}}}
        }
      }
    }
    if(e.type==='turn/end'){for(const call of calls.values())if(call.turn===d.turn&&!call.done)call.ended=true;streaming=false;}
  }
  return {active:[...calls.values()].filter(c=>c.turn===turn&&!c.done&&!c.ended),recent:recent.slice(-5).reverse(),runIds,createdRunIds,lastAt,streaming,turn};
}

function railTarget(activity,chosen=''){
  const automatic=(activity.createdRunIds||[]).at(-1)||activity.runIds.at(-1)||'';
  const wanted=chosen||automatic;
  return {automatic,wanted,origin:chosen?'manual':(activity.createdRunIds||[]).includes(wanted)?'created':wanted?'queried':'none'};
}
function selectedRailRun(data,wanted){
  // The workbench defaults to the workspace's latest run. A conversation must
  // never adopt that unrelated default as its own experiment.
  return wanted&&data?.selected?.run_id===wanted?data.selected:null;
}

function TrainingRail({sessionId,useSession,useSessionStatus,useTabInfo,readBinding,openWorkbench}){
  const session=useSession(s=>s);
  const status=useSessionStatus(map=>map.get(sessionId));
  const tabInfo=useTabInfo();
  const source=readBinding(sessionId)?.eventSource;
  const windowState=React.useSyncExternalStore(cb=>source?.subscribe(cb)||(()=>{}),()=>source?.getSnapshot()||EMPTY_WINDOW);
  const activity=React.useMemo(()=>projectAgentEvents(windowState.entries),[windowState]);
  const storageKey='ai4ai.rail.run.'+sessionId;
  const [chosen,setChosen]=useState(()=>{try{return localStorage.getItem(storageKey)||'';}catch{return '';}});
  const [snapshot,setSnapshot]=useState(null),[error,setError]=useState(''),[observed,setObserved]=useState(null),[stopping,setStopping]=useState(false);
  const [deviceSamples,setDeviceSamples]=useState([]),[observedRound,setObservedRound]=useState(''),[metricField,setMetricField]=useState('train/loss');
  const {automatic,wanted,origin}=railTarget(activity,chosen);
  useEffect(()=>{try{setChosen(localStorage.getItem(storageKey)||'');}catch{setChosen('');}},[storageKey]);
  useEffect(()=>{
    if(!tabInfo.tab.visible)return;
    let disposed=false,timer;const controller=new AbortController();
    async function load(){
      try{
        const query=new URLSearchParams();if(wanted)query.set('run_id',wanted);if(observedRound)query.set('round',observedRound);
        const response=await fetch('/api/ai4ai-workbench'+(query.size?'?'+query:''),{signal:controller.signal,cache:'no-store'});
        const result=await response.json();if(!response.ok)throw Error(result.error||'无法读取训练状态');
        if(!disposed){setSnapshot({sessionId,wanted,observedRound,value:result});setObserved(Date.now());setError('');}
      }catch(e){if(!disposed&&e.name!=='AbortError')setError(e.message);}
      if(!disposed)timer=setTimeout(load,3000);
    }
    load();return()=>{disposed=true;clearTimeout(timer);controller.abort();};
  },[sessionId,wanted,observedRound,tabInfo.tab.visible]);
  useEffect(()=>setObservedRound(''),[wanted,sessionId]);
  const data=snapshot?.sessionId===sessionId&&snapshot.wanted===wanted&&snapshot.observedRound===observedRound?snapshot.value:null;
  useEffect(()=>{
    const sample=data?.resources;
    if(sample?.observed_at)setDeviceSamples(old=>old.at(-1)?.observed_at===sample.observed_at?old:[...old.slice(-39),{observed_at:sample.observed_at,chips:sample.chips.map(c=>({id:c.id,utilization:c.utilization,hbm_used_mb:c.hbm_used_mb,hbm_total_mb:c.hbm_total_mb}))}]);
  },[data?.resources]);
  const run=selectedRailRun(data,wanted),metrics=run?.metrics||[],lastMetric=metrics.filter(p=>Number.isFinite(p['train/loss'])).at(-1);
  const merging=isMergeRun(run),editing=isEditRun(run);
  const phases=run?.plan.phases||['queued','preparing_data','sft','completed'];
  const stage=run?.stage;
  const displayPhase=['failed','cancelled','interrupted','cancelling'].includes(run?.status)?run.status:stage;
  const lastPhase=(run?.events||[]).filter(e=>phases.includes(e.stage)).at(-1)?.stage;
  const phaseIndex=phases.indexOf(phases.includes(stage)?stage:lastPhase);
  const completed=run?.status==='succeeded'?phases.length:Math.max(0,phaseIndex);
  const trainingSteps=lastMetric?.step||0;
  const busy=session.running,waiting=status?.pendingInteraction;
  const mode=waiting?'waiting':session.lastAgentError?'error':busy?(activity.active.length?'tools':activity.streaming?'reply':'planning'):'idle';
  const agentLabel=waiting?'等待你的操作':session.lastAgentError?'执行遇到错误':busy?(activity.active.length?'正在调用工具':activity.streaming?'正在生成回复':'正在分析与规划'):'待命';
  const agentDetail=waiting?'请查看对话中的待处理请求。':busy?(activity.active.map(c=>toolNames[c.name]||c.name).join('、')||'当前会话正在运行，具体操作以工具事件为准。'):'当前会话没有正在执行的 Agent 操作。后台实验状态独立显示在下方。';
  const stale=error||data?.resource_error;
  const createdHere=Boolean(run&&activity.createdRunIds.includes(run.run_id));
  const sourceLabel=origin==='manual'?(terminal(run?.status)?'历史实验回看':'手动观察的实验'):createdHere?(terminal(run?.status)?'本会话实验已结束':'本会话提交的实验'):'本会话查询的已有实验';
  const submitting=activity.active.some(c=>['ai4ai_create_experiment','ai4ai_start_training','ai4ai_start_improvement','ai4ai_start_weight_edit','ai4ai_start_literature_research'].includes(c.name));
  const latestError=activity.recent.find(c=>c.turn===activity.turn&&c.error);
  async function stop(){
    if(!run||stopping)return;setStopping(true);
    try{
      const response=await fetch('/api/ai4ai-action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({operation:'cancel',run_id:run.run_id})});
      const result=await response.json();if(!response.ok)throw Error(result.error||'停止任务失败');
    }catch(e){setError(e.message);}finally{setStopping(false);}
  }
  function choose(value){setObservedRound('');setChosen(value);try{if(value)localStorage.setItem(storageKey,value);else localStorage.removeItem(storageKey);}catch{}}
  return h('aside',{className:'atr','aria-label':'训练动态','data-agent-mode':mode},
    h('header',{className:'atr-header'},h('div',null,h('div',{className:'atr-eyebrow'},'AI4AI / LIVE'),h('h2',null,'训练动态')),h('button',{className:'atr-link',onClick:()=>openWorkbench(run?.run_id)},'完整工作台',h(Icon,{kind:'external',size:14}))),
    h('section',{className:'atr-resource-first','aria-label':'训练资源'},run
      ? h(TaskDevices,{key:run.run_id,data,run,liveSamples:deviceSamples,stale,compact:true})
      : h(DeviceVisuals,{resources:data?.resources,samples:deviceSamples,stale,compact:true})),
    h('section',{className:'atr-card atr-agent','data-mode':mode},h('div',{className:'atr-title'},h('span',null,'当前会话 Agent'),h('span',{className:'atr-live '+(busy?'active':'')},h('i'),waiting?'等待交互':busy?'运行中':'空闲')),
      h('div',{className:'atr-agent-hero'},h(AgentSignal,{mode}),h('div',{className:'atr-agent-copy'},h('strong',{className:'atr-agent-state',key:agentLabel},agentLabel),h('p',null,agentDetail))),session.lastAgentError&&h('p',{className:'atr-error'},session.lastAgentError),
      h('div',{className:'atr-agent-lanes','aria-label':'Agent 活动类型'},[['planning','规划分析','grid'],['tools','调用工具','bolt'],['reply','生成回复','chat']].map(([key,label,icon])=>h('div',{key,className:mode===key?'active':''},h(Icon,{kind:icon,size:13}),h('span',null,label),mode===key&&h('i')))),
      activity.recent.length>0&&h('div',{className:'atr-last-action'},h('span',{className:'atr-action-dots','aria-label':'最近工具调用'},activity.recent.slice().reverse().map(call=>h('i',{key:call.id,className:call.error?'error':call.done?'done':call.ended?'ended':'active',title:(toolNames[call.name]||call.name)+(call.error?' · 失败':call.done?' · 已完成':call.ended?' · 已结束':' · 执行中')}))),h('span',null,toolNames[activity.recent[0].name]||activity.recent[0].name),h('time',null,time(activity.lastAt)))),
    h('div',{className:'atr-task-picker'},h('label',{htmlFor:'atr-run-'+sessionId},'实验查看范围'),h('select',{id:'atr-run-'+sessionId,value:chosen,onChange:e=>choose(e.target.value)},h('option',{value:''},automatic?'自动 · 跟随本会话实验':'本次会话 · 尚未关联实验'),wanted&&!data?.runs.some(r=>r.run_id===wanted)&&h('option',{value:wanted},wanted),(data?.runs||[]).map(r=>h('option',{key:r.run_id,value:r.run_id},(r.method||'sft').toUpperCase()+' · '+r.run_id+' · '+(statusNames[r.status]||r.status)))),h('small',null,chosen?'正在手动查看所选实验，不代表本次对话新建了任务。':automatic?'仅跟随本会话实际提交或明确查询的实验。':'本次会话没有关联实验，不自动展示工作区的旧任务。')),
    chosen&&h('button',{className:'atr-link atr-follow',onClick:()=>choose('')},automatic?'返回本会话实验':'返回本次会话状态'),
    run&&h('section',{className:'atr-run-origin '+(origin==='manual'?'manual':''),'aria-label':'实验来源说明'},h('strong',null,sourceLabel),h('small',null,run.run_id+' · '+(run.created_at?new Date(run.created_at).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}):'时间未记录')),origin==='manual'&&h('p',null,'此卡片展示你选择的实验；上方 Agent 状态属于当前对话。')),
    h(RunHistory,{runs:run?data?.related_runs:[],current:run?.run_id,onSelect:choose,label:createdHere?'本会话任务记录':'所选实验的关联记录'}),
    stale&&h('div',{className:'atr-alert',role:'status'},'状态更新异常，以下可能为上次观测。',error&&h('span',null,error)),
    !data?h('div',{className:'atr-loading'},error?'暂时无法读取训练状态':'正在读取真实训练状态…'):!run?h(React.Fragment,null,h('section',{className:'atr-card atr-unlinked','aria-label':'本次会话实验状态'},h('strong',null,wanted?'所选实验暂时不可用':submitting?'正在提交实验，等待任务编号':'本次会话尚未关联实验'),h('p',null,wanted?'尚未取得对应任务的数据；不会改为展示其他实验。':submitting?'提交成功并取得任务编号后，这里才显示对应的实验进度。':'资源查询、规划与生成回复属于上方 Agent 活动；当前不显示历史实验的完成进度。'),!wanted&&h('p',null,'如需回看旧任务，可在“实验查看范围”中明确选择。')),busy&&latestError&&h('div',{className:'atr-alert',role:'status'},'本轮有工具调用返回错误：',toolNames[latestError.name]||latestError.name,'。Agent 仍在运行。'),h('footer',{className:'atr-footer'},'当前整机实时采样 · 不代表训练已启动')):h(React.Fragment,null,
      (run.kind==='research'?h(ResearchProgress,{run}):run.kind==='campaign'?h(React.Fragment,null,h('label',{className:'atr-round-picker'},'查看轮次',h('select',{'aria-label':'右侧查看实验轮次',value:observedRound,onChange:e=>setObservedRound(e.target.value)},h('option',{value:''},'跟随当前轮'),run.campaign.rounds.map(r=>h('option',{key:r.number,value:String(r.number)},`第 ${r.number} 轮 · ${r.strategy.method.toUpperCase()}`)))),h(CampaignPanel,{run,compact:true,onRound:n=>setObservedRound(String(n))})):h('section',{className:'atr-card atr-experiment','data-status':run.status},h('div',{className:'atr-title'},h('span',null,'实验进度'),h(Pill,{status:run.status})),
        h('h3',{className:'atr-objective'},run.objective||(run.kind==='merge'?run.plan.model+' · 模型融合':run.plan.model+' · '+(run.plan.method||'sft').toUpperCase()+' 训练')),h('code',{className:'atr-run-id'},run.run_id),
        h('div',{className:'atr-experiment-hero'},h(ProgressDial,{value:completed,total:phases.length,label:'阶段完成',status:run.status}),h('div',{className:'atr-stage'},h('strong',{key:displayPhase},phaseNames[displayPhase]||displayPhase),h('small',null,phaseDescriptions[displayPhase]||'以任务实际状态与日志为准。'),h('span',{className:'atr-stage-count'},`${completed} / ${phases.length} 阶段`,h('i'),editing?`${run.edit_result?.changed_elements??run.edit_progress?.changed_elements??0} 个数值已改变 · 无优化器`:merging?`${run.merge_progress?.completed_tensors||0} / ${run.merge_progress?.total_tensors||'—'} 张量 · 无优化器`:lastMetric?`${trainingSteps} / ${run.plan.steps} 训练步`:'等待训练指标'))),
        h(PhaseFlow,{phases,completed,stage,status:run.status}),
        h('div',{className:'atr-phase-note'},'阶段完成比例 · 不代表剩余时间'),
        run.error&&h('p',{className:'atr-error'},run.error),
        !terminal(run.status)&&h('button',{className:'atr-stop',disabled:stopping||run.status==='cancelling',onClick:stop},stopping||run.status==='cancelling'?'正在停止…':'停止此实验'))),
      run.kind==='research'&&!terminal(run.status)&&h('button',{className:'atr-stop',disabled:stopping||run.status==='cancelling',onClick:stop},stopping?'正在停止…':'停止文献获取'),
      run.kind==='campaign'&&!terminal(run.status)&&h('button',{className:'atr-stop',disabled:stopping||run.status==='cancelling',onClick:stop},stopping||run.status==='cancelling'?'正在停止全部轮次…':'停止整个改进任务'),
      run.kind==='campaign'&&run.literature&&h(LiteraturePanel,{key:run.run_id,run,compact:true}),
      h('div',{className:'atr-telemetry-grid atr-training-only'},
      run.kind==='research'?h(LiteraturePanel,{key:run.run_id,run,compact:true}):merging?h(MergePanel,{run,compact:true}):editing?h(WeightEditPanel,{run,compact:true}):h('section',{className:'atr-card atr-metric-card'},h('div',{className:'atr-title'},h('span',null,'训练指标'),h('small',null,lastMetric?'实际观测':'等待训练器输出')),
        run.plan.teacher&&h('p',null,'冻结教师 · '+run.plan.teacher),
        h('div',{className:'atr-metrics'},h('div',null,h('small',null,'训练步数'),h('strong',{key:trainingSteps},lastMetric?h(React.Fragment,null,trainingSteps,h('em',null,' / '+run.plan.steps)):'—')),h('div',null,h('small',null,'最新 loss'),h('strong',{key:lastMetric?.['train/loss']},lastMetric?number(lastMetric['train/loss'],4):'—'))),
        lastMetric&&Number.isFinite(lastMetric['reward/mean'])&&h('div',{className:'atr-metrics'},h('div',null,h('small',null,Number.isFinite(lastMetric['distill/kl_k1'])?'答案奖励（仅观察）':'训练采样奖励'),h('strong',null,number(lastMetric['reward/mean'],2))),h('div',null,h('small',null,Number.isFinite(lastMetric['distill/kl_k1'])?'蒸馏 K1':'参考 KL'),h('strong',null,number(lastMetric['distill/kl_k1']??lastMetric['policy/kl'],4)))),
        run.onpolicy_rollouts?.length>0&&h('details',null,h('summary',null,`在线轨迹 · ${run.onpolicy_rollouts.length} 条 · 点击选择`),h(PolicyRollouts,{key:run.run_id+'-'+run.observed_round,rows:run.onpolicy_rollouts})),
        metrics.length>0?h(React.Fragment,null,h('label',{className:'atr-metric-picker'},'曲线指标',h('select',{'aria-label':'选择右侧曲线指标',value:metricField,onChange:e=>setMetricField(e.target.value)},['train/loss','train/grad_norm','train/lr','reward/mean','rollout/mean_length','policy/kl','distill/kl_k1','policy/entropy','model/parameter_delta'].filter(f=>f==='train/loss'||metrics.some(p=>Number.isFinite(p[f]))).map(f=>h('option',{key:f,value:f},f)))),h(Chart,{points:metrics,field:metrics.some(p=>Number.isFinite(p[metricField]))?metricField:'train/loss',title:metricField==='rollout/mean_length'?'平均响应长度（token）':'实际训练指标'})):h('p',null,'首个优化器步完成后显示真实曲线。'),
        run.evaluation&&h('div',{className:'atr-evaluation'},h('div',{className:'atr-title'},h('span',null,'保留集对比'),h('strong',null,run.evaluation.decision==='baseline_retained'?'保留基线':'候选更好')),['baseline','candidate'].map((phase,i)=>h('div',{className:'atr-score-row',key:phase},h('span',null,i?(run.kind==='campaign'&&run.evaluation.search_best_version==='base'?'保留基线':'训练后'):'基线'),h('div',{className:'atr-progress'},h('i',{style:{width:100*run.evaluation[phase].accuracy+'%'}})),h('b',null,run.evaluation[phase].correct+'/'+run.evaluation[phase].count))),h('small',null,'小样本评测不代表通用能力提升。')))),
      h('details',{className:'atr-card atr-run-logs'},h('summary',null,'当前所选任务的运行日志'),h('pre',null,run.logs?.join('\n')||'暂无日志')),
      h('section',{className:'atr-card atr-event-card'},h('div',{className:'atr-title'},h('span',null,'事件轨迹'),h('small',null,'实际事件')),h('ol',{className:'atr-feed'},(run.events||[]).slice(-4).reverse().map(e=>h('li',{key:'r'+e.seq},h('i',{className:e.status==='failed'?'failed':e.status==='succeeded'?'done':''}),h('time',null,time(e.at)),h('span',null,e.kind==='evaluation_corrected'?'评测评分已更正':phaseNames[e.stage]||e.kind)))),
        activity.recent.length>0&&h(React.Fragment,null,h('div',{className:'atr-feed-label'},'当前会话工具'),h('ol',{className:'atr-feed'},activity.recent.slice(0,3).map(c=>h('li',{key:c.id},h('i',{className:c.error?'failed':c.done?'done':c.ended?'':'active'}),h('time',null,time(c.at)),h('span',null,(toolNames[c.name]||c.name)+' · '+(c.error?'失败':c.done?'已完成':c.ended?'已结束':'执行中'))))))),
      h('footer',{className:'atr-footer'},'实验状态约 3 秒更新 · ',observed?time(observed):'等待更新')));
}

function registerTrainingRail(ctx){
  const attempted=new Set();
  const open=()=>ctx.sidebarRight.openTab(RAIL_KIND);
  ctx.effect(()=>{
    let timer,disposed=false;
    const follow=()=>{
      clearTimeout(timer);const id=ctx.sidebarRight.mounted.getSnapshot();
      if(!id||innerWidth<1100||attempted.has(id))return;
      const reveal=(remaining=12)=>{
        if(disposed||ctx.sidebarRight.mounted.getSnapshot()!==id)return;
        try{open();attempted.add(id);}catch(error){
          // The public mounted source precedes the Session store's React
          // commit. Wait briefly for that commit, never acquire a new Session.
          if(remaining)timer=setTimeout(()=>reveal(remaining-1),100);
          else console.error('AI4AI training panel could not open',error);
        }
      };
      timer=setTimeout(reveal,450);
    };
    const unsubscribe=ctx.sidebarRight.mounted.subscribe(follow);follow();
    return()=>{disposed=true;clearTimeout(timer);unsubscribe();};
  });
  function RailEntry({sessionId}){
    return h('button',{className:'atr-header-button',onClick:open,title:'显示当前会话的训练动态','aria-label':'打开训练动态'},h(Icon,{kind:'bolt',size:16}),h('span',null,'训练动态'));
  }
  ctx.effect(()=>ctx.sidebarRightTabs.register({id:RAIL_ID,kind:RAIL_KIND,title:()=> '训练动态',guide:[{id:'training',order:-20,title:()=> '训练动态',description:()=> 'Agent 状态、实验进度、曲线与设备',icon:Icon}]}));
  ctx.slots.inject('sidebar.right.pane.tab',()=>ctx.slots.register({name:'sidebar.right.pane.tab',key:RAIL_ID,inject:()=>({readBinding:id=>ctx.sessions.binding(id),openWorkbench:id=>{workbenchSelection=id||'';window.dispatchEvent(new CustomEvent('ai4ai:select-run',{detail:workbenchSelection}));ctx.layout.selectPanel('ai4ai-workbench');}})},TrainingRail));
  ctx.slots.inject('conversation.session.header.utilities',()=>ctx.slots.register({name:'conversation.session.header.utilities',id:'ai4ai-training-rail',order:-30},RailEntry));
}
