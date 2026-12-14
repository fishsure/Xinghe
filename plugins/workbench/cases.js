// Prompt examples only. Selecting a case never submits a message or training job.
function buildStarterCases(context={}){
  const catalog=context.catalog||{},model=Object.keys(catalog.models||{})[0]||'一个已注册的小模型';
  const teacher=Object.keys(catalog.teachers||{})[0];
  const selected=context.selected?.run_id;
  const target=/^run-[a-f0-9]{12}$/.test(selected||'')?`任务 ${selected}`:'当前会话关联的训练任务';
  const preflight=`先查询 AI4AI 的模型、数据和设备状态，选择 ${model} 与一张可用的 NPU；如果没有空闲设备或资源不足，只说明阻塞原因，不强行启动。使用平台工具规划、提交与查询，不直接运行外部训练脚本或修改原始训练项目。`;
  const teacherText=teacher?`使用已注册的本地教师 ${teacher}`:'先选择一个已注册、与学生词表兼容的本地教师；如果没有本地教师，说明缺少条件后停止';
  return [
    {id:'resources',group:'先了解',title:'查看设备与系统状态',badge:'只读查询',detail:'看看有哪些模型、哪些设备空闲，不启动任务。',prompt:'请查询 AI4AI 当前支持的方法、已注册模型和数据集，以及所有 GPU / NPU 的实时利用率、显存占用和当前排队或运行的任务。说明适合先试哪个小案例。本次只查询，不创建任务，不启动训练。'},
    {id:'plan',group:'先了解',title:'先规划数学提升方案',badge:'仅规划',detail:'让 Agent 给出实验方案，先了解它会做什么。',prompt:`请为 ${model} 制定一个受预算约束的数学能力提升试验方案。先查询当前能力、数据和资源，再给出训练方法、步数、设备、评测方式以及目前不支持的能力。只调用规划和查询工具，不提交任务，不启动训练或权重编辑。不要将算术小样本结果等同于通用数学能力提升。`},
    {id:'sft',group:'单项试跑',title:'SFT 小试跑',badge:'将提交任务 · 3 步',detail:'看监督微调的阶段、loss 和设备占用。',prompt:`${preflight}\n\n创建一个 SFT 功能验证任务，使用已注册的 math-demo 示例数据，训练 3 步。在正式提交前调用规划工具检查配置。提交后报告实际 run_id，并查询状态和已产生的 loss。说明右侧如何切换设备、查看曲线和回看记录。只验证链路，不声称模型能力提升。`},
    {id:'rl',group:'单项试跑',title:'RL / GRPO 小试跑',badge:'将提交任务 · 1 步',detail:'看学生采样、答案奖励和真实优化器更新。',prompt:`${preflight}\n\n先规划再创建一个 RL / GRPO 任务：method=rl，数据使用 math-onpolicy-demo，1 个优化器更新，每题 4 条采样，每条最多 48 个新 token。报告实际状态、采样奖励、KL、是否发生真实更新及导出结果。如果零方差组耗尽采样预算，按实际失败报告，不把跳过更新当成成功。不要自动追加新任务或以训练奖励声称泛化改善。`},
    {id:'opd',group:'单项试跑',title:'OPD 本地教师蒸馏',badge:'将提交任务 · 1 步',detail:'看学生在线采样和冻结教师的逐 token 信号。',prompt:`${preflight}\n\n${teacherText}。先规划再创建 OPD 任务：method=opd，数据使用 math-onpolicy-demo，1 个优化器更新，每题 2 条学生采样，每条最多 48 个新 token。报告实际状态、冻结教师检查、K1 指标及导出。聊天 API 不能代替教师的逐 token 概率。不要把 K1 或采样答案奖励当成独立能力评测。`},
    {id:'merge',group:'单项试跑',title:'融合两个已有模型',badge:'将提交任务 · CPU 导出',detail:'需要两个兼容来源；看融合进度和权重差异。',prompt:`请先查询 AI4AI 的模型融合来源目录，优先找本会话已完成的 RL 与 OPD HF 导出；若本会话没有两份兼容导出，列出可用来源并让我选择，先不启动。确认来源结构、词表一致且不是同一检查点后，先规划再提交一个 CPU 线性融合任务，第二来源比例 0.5。保留原来源。报告两来源 ID、张量进度、真实参数差异和导出。本例只执行融合导出，不额外运行评测，不把非零权重变化说成能力提升。`},
    {id:'edit',group:'单项试跑',title:'直接权重编辑小试验',badge:'将提交任务 · 含前后检查',detail:'只缩放一个 MLP 输出列，核对差异与保留决定。',prompt:`${preflight}\n\n进行一次直接权重编辑功能验证：先只读查看可编辑目标和 model.layers.0.mlp.down_proj.weight 第 0 列的实际数值，再说明本例仅验证执行链路，并非已定位数学能力的因果机制。通过专用权重编辑工具，先规划再提交一个 scale_columns 操作：第 0 列保留比例 0.99，修改理由明确写功能验证，使用一个新的评测种子，每题最多 64 个新 token。不使用梯度或优化器，原权重只读。完成后查询精确改动数量、未选权重检查、稀疏补丁、12 道算术题前后结果和是否保留原模型；不自动继续编辑。若目标不存在则说明限制后停止，不盲目套用 MIT 的 Qwen3.5 修改。`},
    {id:'four-methods',group:'组合流程',title:'SFT → RL → OPD → 融合',badge:'将提交任务 · 四方法短流程',detail:'串行体验四种方法；最后融合 RL 与 OPD 导出。',prompt:`${preflight}\n\n我授权执行一次短流程功能演示，按顺序串行完成以下四步，复用同一张通过预检的 NPU：\n1. SFT：math-demo 数据，2 个训练步。\n2. RL / GRPO：math-onpolicy-demo，1 个优化器更新，每题 4 条采样，每条最多 48 个新 token。\n3. OPD：${teacherText}，math-onpolicy-demo，1 个优化器更新，每题 2 条学生采样，每条最多 48 个新 token。\n4. 使用刚才 RL 和 OPD 的两个兼容 HF 导出，做 CPU 线性融合，比例 0.5；不要把 SFT 的训练器检查点直接当成 HF 导出。\n每一步均先规划、再提交、查询到终态后进入下一步；失败或资源不足时停止并解释，不自动重试或并行挤占资源。最后汇总四个实际 run_id、各步指标、来源关系和产物，提示我在任务记录中分别回看。融合只做导出，不额外做独立评测；整个演示不证明能力提升。`},
    {id:'literature',group:'组合流程',title:'文献辅助训练',badge:'将检索阅读 · 最多 1 轮训练',detail:'先读论文、形成有引文的建议，再选择允许的训练方法。',prompt:`请使用 paper-reading skill，围绕“提升 ${model} 的数学能力”先查询目录和资源，再通过 AI4AI 文献工具规划并启动调研：检索 on-policy distillation / mathematical reasoning，最多 3 篇、120 秒，候选方法限定 [sft, opd]。获取正文后，通过 ai4ai_read_research_paper 阅读相关论文的方法和实验章节；核对适用模型、假设、对照及局限，只有摘要时不得编造训练依据。调用 ai4ai_record_literature_decision 保存你的方法优先顺序、可检验假设、本地适配和短的原文引文（每段不超过 25 个词）。\n\n${preflight}。${teacherText}。将形成建议的调研 run_id 作为 literature_run_id，先规划再启动最多 1 轮、每轮 1 步、总预算 900 秒、patience=1 的数学改进任务；只允许 [sft, opd]，在线采样每题 2 条、最多 48 个新 token，使用新评测种子。说明文献如何影响方法顺序；能力改善以本地独立评测为准。无完整证据、没有本地教师或资源不足时停在调研结果，不启动训练。不要实现论文中当前引擎尚不支持的算法，不自动追加轮次。`},
    {id:'rsi',group:'组合流程',title:'两轮自动改进',badge:'将提交任务 · 最多 2 轮 / 10 分钟预算',detail:'体验候选评测、版本保留和预算内停机。',prompt:`${preflight}\n\n为 ${model} 先规划再启动一个多轮数学改进任务：最多 2 轮，每轮最多 2 个优化器步，总预算 600 秒，连续 2 轮未晋升就停止；允许的方法按 [sft, rl, opd] 排列。${teacherText}，在线采样每题 2 条、每条最多 48 个新 token，评测使用一个新的种子。方法由当前规则策略选择，最多两轮不保证三种方法都会执行。只继承通过开发与回归检查的候选，最后查询独立测试和保留决定。本任务按预算停机，不无限循环，不把开发集分数当成独立能力结论，也不要将权重编辑加入当前不支持的自动轮换。`},
    {id:'review',group:'结果分析',title:'回看所有步骤并解释结果',badge:'只读分析',detail:'对照历史曲线、推理输出与最佳模型决定。',prompt:`请查询${target}的实际状态、指标、日志和评测，并找出同一会话中的 SFT、RL、OPD、融合或权重编辑记录。分别列出每一步 run_id 和可查看的曲线、轨迹及产物，不只解释最后一步。若有权重编辑，读取前后逐题输出和差异审计；若是多轮任务，比较各轮和最终保留模型。单个指标点就如实说明不能形成趋势。本次只查询与分析，不创建任务、不重跑训练、不重新评分。若当前会话没有关联任务，先列出可选任务让我指定。`},
  ];
}

function StarterCases({variant='header',loadContext,onUse}){
  const [open,setOpen]=useState(false),[context,setContext]=useState(null),[loading,setLoading]=useState(false),[active,setActive]=useState('resources'),[text,setText]=useState(''),[filter,setFilter]=useState('全部'),[query,setQuery]=useState(''),[notice,setNotice]=useState(''),[preserved,setPreserved]=useState(false),[busy,setBusy]=useState(false);
  const dialog=useRef(null),generation=useRef(0);
  const entries=buildStarterCases(context||{}),selected=entries.find(c=>c.id===active)||entries[0];
  useEffect(()=>{if(open&&dialog.current&&!dialog.current.open)dialog.current.showModal();},[open]);
  useEffect(()=>()=>{generation.current++;},[]);
  function close(){generation.current++;setOpen(false);}
  async function reveal(id='resources'){
    const version=++generation.current;setOpen(true);setLoading(true);setNotice('');setPreserved(false);setQuery('');setFilter('全部');setActive(id);setContext(null);setText('');
    try{const value=await loadContext();if(generation.current!==version)return;setContext(value||{});setText(buildStarterCases(value||{}).find(c=>c.id===id).prompt);}
    catch{if(generation.current!==version)return;setContext({});setText(buildStarterCases().find(c=>c.id===id).prompt);setNotice('暂时无法读取配置，命令会请 Agent 先查询实际模型和资源。');}
    finally{if(generation.current===version)setLoading(false);}
  }
  function select(entry){setActive(entry.id);setText(entry.prompt);setPreserved(false);setNotice('');}
  async function usePrompt(handling='keep'){
    if(busy||!text.trim())return;setBusy(true);setNotice('');
    try{const result=await onUse(text,handling);if(result?.status==='preserved'){setPreserved(true);setNotice('当前输入框已有草稿，内容已保留。可选择追加这条案例，或只替换草稿文字。');}
      else if(result?.status==='blocked'){setNotice('当前对话暂时不能填入，请稍后重试，或复制命令。');}
      else{close();if(result?.focus)setTimeout(result.focus,0);}}
    catch(e){setNotice(e.message||'无法填入对话，可复制命令后自行粘贴。');}finally{setBusy(false);}
  }
  async function copy(){try{await navigator.clipboard.writeText(text);setNotice('命令已复制；粘贴到对话后发送即可。');}catch{setNotice('未能自动复制，请在下方命令框中选择文字并复制。');}}
  const visible=entries.filter(c=>(filter==='全部'||c.group===filter)&&(!query||[c.title,c.detail,c.badge].join(' ').toLowerCase().includes(query.toLowerCase())));
  return h(React.Fragment,null,
    variant==='workbench'?h('section',{className:'acs-banner','aria-label':'上手案例入口'},h('div',null,h('strong',null,'从一个案例开始'),h('p',null,'选择预定义命令，查看和修改后再发给 Agent。')),h('div',{className:'acs-shortcuts'},[['resources','查看设备'],['sft','SFT 小试跑'],['four-methods','四方法短流程']].map(([id,label])=>h('button',{key:id,type:'button',onClick:()=>reveal(id)},label)),h('button',{type:'button',className:'acs-all',onClick:()=>reveal()},'全部案例 · '+entries.length))):h('button',{type:'button',className:'atr-header-button acs-launch',onClick:()=>reveal(),'aria-label':'打开上手案例'},h(Icon,{kind:'grid',size:15}),h('span',null,'上手案例')),
    open&&h('dialog',{ref:dialog,className:'acs-dialog','aria-labelledby':'acs-title',onCancel:close,onClose:close},
      h('header',null,h('div',null,h('small',null,'AI4AI / STARTER CASES'),h('h2',{id:'acs-title'},'上手案例'),h('p',null,'点击案例预览命令；填入输入框后，由你发送。')),h('button',{type:'button','aria-label':'关闭上手案例',onClick:close},h(Icon,{kind:'close',size:18}))),
      h('div',{className:'acs-filters'},h('input',{'aria-label':'搜索上手案例',placeholder:'搜索 SFT、RL、融合…',value:query,onChange:e=>setQuery(e.target.value)}),h('div',{role:'group','aria-label':'案例分类'},['全部','先了解','单项试跑','组合流程','结果分析'].map(group=>h('button',{type:'button',key:group,'aria-pressed':filter===group,onClick:()=>setFilter(group)},group)))),
      h('div',{className:'acs-body'},h('nav',{'aria-label':'预定义案例'},visible.length?visible.map(c=>h('button',{type:'button',key:c.id,'data-case-id':c.id,'aria-pressed':active===c.id,onClick:()=>select(c),disabled:loading},h('span',{className:'acs-badge '+(c.badge.startsWith('将')?'writes':'reads')},c.badge),h('strong',null,c.title),h('small',null,c.detail))):h('p',{className:'acs-empty'},'没有匹配的案例，试试其他关键词。')),
        h('section',{className:'acs-preview','aria-label':'命令预览'},h('div',{className:'acs-preview-heading'},h('h3',null,selected.title),h('span',{className:'acs-badge '+(selected.badge.startsWith('将')?'writes':'reads')},selected.badge)),h('label',null,'可修改下面的命令',h('textarea',{'aria-label':'案例命令',value:text,onChange:e=>{setText(e.target.value);setPreserved(false);},disabled:loading,placeholder:loading?'正在读取模型配置…':''})),
          notice&&h('p',{className:'acs-notice',role:'status'},notice),
          h('footer',null,h('button',{type:'button',onClick:()=>{setText(selected.prompt);setNotice('');setPreserved(false);},disabled:loading||busy},'恢复原命令'),h('button',{type:'button',onClick:copy,disabled:loading||!text.trim()},'复制命令'),h('button',{type:'button',className:'acs-primary',onClick:()=>usePrompt(),disabled:loading||busy||!text.trim()},busy?'正在填入…':variant==='workbench'?'填入新对话草稿':'填入当前对话')),
          preserved&&h('div',{className:'acs-draft-options'},h('button',{type:'button',className:'acs-primary',disabled:busy,onClick:()=>usePrompt('append')},'追加到现有草稿'),h('button',{type:'button',disabled:busy,onClick:()=>usePrompt('replace')},'替换草稿文字')),
          h('small',{className:'acs-footnote'},variant==='workbench'?'打开工作区的新对话草稿；若已有草稿，案例会追加在末尾。不会自动发送。':'不会自动发送或启动任务；已有草稿不会被直接覆盖。')))));
}

function registerStarterCases(ctx){
  const read=async(runId,keepSelected=false)=>{const response=await fetch('/api/ai4ai-workbench'+(runId?'?run_id='+encodeURIComponent(runId):''),{cache:'no-store'});if(!response.ok)throw Error('无法读取当前配置');const data=await response.json();return {catalog:data.catalog,selected:keepSelected?data.selected:null};};
  const useInNewDraft=async text=>{ctx.uiWorkspace.startSession(undefined,{prompt:text,whenDraftExists:'append'});return {status:'opening'};};
  function CaseEntry({sessionId}){
    return h(StarterCases,{loadContext:async()=>{const binding=ctx.sessions.binding(sessionId);const runId=projectAgentEvents(binding?.eventSource.getSnapshot().entries||[]).runIds.at(-1);return read(runId,Boolean(runId));},onUse:async(text,handling)=>{const binding=ctx.sessions.binding(sessionId);if(!binding)return {status:'blocked'};const status=ctx.conversation.input.requestDraftInitialization(binding,{prompt:text,whenDraftExists:handling});return {status,focus:()=>ctx.conversation.input.for(binding.ctx).focus()};}});
  }
  ctx.slots.inject('conversation.session.header.utilities',()=>ctx.slots.register({name:'conversation.session.header.utilities',id:'ai4ai-starter-cases',order:-35},CaseEntry));
  // Blank conversations hide the session header; use the native hero row.
  ctx.slots.inject('conversation.hero.options',()=>ctx.slots.register({name:'conversation.hero.options',id:'ai4ai-starter-cases-hero',order:-35},CaseEntry));
  return {read,useInNewDraft};
}
