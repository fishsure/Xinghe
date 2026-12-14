const catalogPages = [
  { id: 'ai4ai-model-market', label: '模型集市', order: -19, kind: 'models', kindIcon: 'model' },
  { id: 'ai4ai-data-platform', label: '数据平台', order: -18, kind: 'datasets', kindIcon: 'data' },
];

function catalogGroups(catalog, kind) {
  if (kind === 'datasets') return [
    ['已注册数据集', Object.entries(catalog.datasets).map(([id, item]) => ({ id, title: id, detail: item.description }))],
  ];
  return [
    ['基础模型', Object.entries(catalog.models).map(([id, item]) => ({ id, title: id, detail: item.description }))],
    ['教师模型', Object.entries(catalog.teachers).map(([id, item]) => ({ id, title: id, detail: item.description }))],
    ['训练任务导出', Object.entries(catalog.merge_sources).filter(([, item]) => item.run_id).map(([id, item]) => ({
      id, title: item.label, detail: item.model, runId: item.run_id,
    }))],
  ];
}

function WorkspaceCatalog({ page, openRun }) {
  const [catalog, setCatalog] = useState(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [query, setQuery] = useState('');
  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      setError(false);
      try {
        const response = await fetch('api/ai4ai-catalog', { signal: controller.signal, cache: 'no-store' });
        if (!response.ok) throw new Error('Catalog request failed');
        const result = await response.json();
        if (!controller.signal.aborted) setCatalog(result);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }
    load();
    return () => controller.abort();
  }, [attempt]);
  const term = query.trim().toLowerCase();
  const groups = catalog ? catalogGroups(catalog, page.kind).map(([label, entries]) => [
    label, entries.filter(item => [item.id, item.title, item.detail].some(value => value?.toLowerCase().includes(term))),
  ]) : [];
  return h('main', { className: 'ai4ai-catalog' },
    h('div', { className: 'ai4ai-catalog-content' },
      h('header', { className: 'ai4ai-catalog-header' },
        h('h1', null, page.label),
        catalog && h('input', {
          type: 'search', 'aria-label': page.kind === 'models' ? '搜索模型' : '搜索数据集',
          placeholder: page.kind === 'models' ? '搜索模型' : '搜索数据集',
          value: query, onChange: event => setQuery(event.target.value),
        })),
      error && h('div', { className: 'ai4ai-catalog-feedback', role: 'alert' },
        '暂时无法加载目录', h('button', { type: 'button', onClick: () => setAttempt(value => value + 1) }, '重试')),
      !error && !catalog && h('p', { className: 'ai4ai-catalog-feedback', role: 'status' }, '正在加载目录…'),
      catalog && (groups.some(([, entries]) => entries.length)
        ? groups.filter(([, entries]) => entries.length).map(([label, entries]) =>
          h('section', { key: label },
            h('h2', null, label),
            h('ul', null, entries.map(item => h('li', { key: item.id },
              h('div', null, h('strong', null, item.title), item.detail && h('p', null, item.detail)),
              item.runId && h('button', { type: 'button', onClick: () => openRun(item.runId) }, '查看任务'))))))
        : h('p', { className: 'ai4ai-catalog-feedback', role: 'status' }, term ? '没有匹配的条目' : '暂无已注册条目'))));
}

const engineTabs = [
  {
    id: 'ai4ai-data-processing',
    label: '数据处理',
    rows: [
      {title: '数据集目录', icon: 'data', detail: '查看已注册的数据集和用途。', action: '打开数据平台', panel: 'ai4ai-data-platform'},
      {title: '训练数据准备', icon: 'grid', detail: '训练任务运行时校验样本字段，并按引擎要求转换数据。'},
    ],
  },
  {
    id: 'ai4ai-fine-tuning',
    label: '微调算法',
    rows: [
      {title: 'SFT', icon: 'grid', detail: '使用示范答案对模型做监督微调。'},
      {title: 'RL', icon: 'bolt', detail: '使用 GRPO 和可验证的数学答案奖励更新模型。'},
      {title: 'Agentic RL', icon: 'tools', detail: '在多步任务中使用工具调用轨迹与任务结果训练。', status: '待接入'},
    ],
    action: '打开训练工作台',
  },
  {
    id: 'ai4ai-model-evaluation',
    label: '模型评测',
    rows: [
      {title: '基线与候选对比', icon: 'compare', detail: '查看训练前后的任务结果和逐题推理样本。'},
      {title: '多轮改进评测', icon: 'eye', detail: '查看开发集、回归集与最终封存测试的结果。'},
    ],
    action: '打开训练工作台',
  },
];

function EngineTab({tab, openPanel}) {
  return h('section', {className:'ai4ai-engine-tab', 'aria-label':tab.label},
    h('ul', {className:'ai4ai-engine-rows'}, tab.rows.map(row =>
      h('li', {key:row.title, className:'ai4ai-engine-row', 'data-action':row.action ? '' : undefined},
        h('span', {className:'ai4ai-engine-icon', 'aria-hidden':true},
          h(Icon, {kind:row.icon, size:22})),
        h('div', {className:'ai4ai-engine-main'},
          h('div', {className:'ai4ai-engine-heading'},
            row.action
              ? h('button', {type:'button', className:'ai4ai-engine-open', 'aria-label':row.action, onClick:() => openPanel(row.panel)}, row.title)
              : h('h3', null, row.title),
            row.status && h('span', {className:'ai4ai-engine-status'}, row.status)),
          h('p', null, row.detail)),
        row.action && h('svg', {width:16, height:16, className:'ai4ai-engine-chevron', 'aria-hidden':true},
          h('use', {href:'#dsw-icon-chevron-right-outline-regular'}))))),
    tab.action && h('button', {type:'button', className:'ai4ai-engine-workbench', onClick:() => openPanel('ai4ai-workbench')},
      tab.action, h(Icon, {kind:'arrow', size:14})));
}

function registerCatalogNavigation(ctx) {
  ctx.slots.inject('plugins.tab', function* () {
    for (const [index, tab] of engineTabs.entries()) {
      yield ctx.slots.register({
        name:'plugins.tab', id:tab.id, label:tab.label, order:index,
        inject:() => ({tab, openPanel:id => ctx.layout.selectPanel(id)}),
      }, EngineTab);
    }
  });
  const openRun = id => {
    workbenchSelection = id;
    window.dispatchEvent(new CustomEvent('ai4ai:select-run', { detail: id }));
    ctx.layout.selectPanel('ai4ai-workbench');
  };
  ctx.slots.inject('main', function* () {
    for (const page of catalogPages) {
      yield ctx.slots.register({ name: 'main', key: page.id, inject: () => ({ page, openRun }) }, WorkspaceCatalog);
    }
  });
  ctx.slots.inject('sidebar.panellist', function* () {
    for (const { id, label, order, kindIcon } of catalogPages) {
      yield ctx.slots.register({ name: 'sidebar.panellist', id, label, order }, ({size}) => h(Icon,{kind:kindIcon,size}));
    }
    yield ctx.slots.register({
      name: 'sidebar.panellist', id: 'plugins', label: '工具引擎', order: 0, priority: -10,
    }, ({size}) => h(Icon,{kind:'tools',size}));
  });
}
