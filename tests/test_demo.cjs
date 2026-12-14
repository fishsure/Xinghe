const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const source=fs.readFileSync(__dirname+'/../plugins/workbench/demo.js','utf8'),box={};vm.createContext(box);vm.runInContext(source+';globalThis.frame=demoFrame;globalThis.points=demoPoints;globalThis.chips=demoResourceChips;',box);
for(const duration of [60,180,300]){const start=box.frame(-10,duration),end=box.frame(duration+100,duration);assert.equal(start.elapsed,0);assert(end.complete);assert.equal(end.index,8);assert.equal(end.progress,1);assert.equal(end.stages.length,9);for(const s of end.stages)assert(Math.abs(s.progress-1)<1e-10);let previous=-1;for(let n=0;n<=duration;n++){const f=box.frame(n,duration);assert(f.index>=previous);previous=f.index;assert(f.stage.progress>=0&&f.stage.progress<=1);}for(const id of ['sft','rl','opd']){const s=end.stages.find(s=>s.id===id);const active=box.frame((s.start+s.end)/2,duration);assert.equal(active.stage.id,id);const values=box.points(id,active.stage.progress);assert(values.length>4&&values.length<16);assert(values.every(x=>Number.isFinite(x.value)));assert.equal(box.points(id,1).length,20);}}
assert.equal(box.points('sft',0).length,0);assert(!/\bfetch\s*\(|XMLHttpRequest|new WebSocket|ai4ai-action/.test(source),'Demo must not call training or network APIs');console.log('Demo timeline, curve history and network isolation passed');

const finished=box.chips(180,180);assert.equal(finished.length,8);assert(finished[0].utilization>0);assert.equal(finished[7].utilization,0);const f=box.frame(0,180);const opd=f.stages.find(s=>s.id==='opd');assert.equal(box.chips((opd.start+opd.end)/2,180).filter(c=>c.utilization>0).length,1);

// Rewinding yields the same samples; increasing playback never changes history.
for(const m of ['sft','rl','opd']){
 const whole=box.points(m,1),half=box.points(m,.5);assert.deepEqual(JSON.stringify(half),JSON.stringify(whole.slice(0,half.length)));
 assert.equal(JSON.stringify(whole),JSON.stringify(box.points(m,1)));
 let count=0;for(let i=0;i<=100;i++){let rows=box.points(m,i/100);assert(rows.length>=count);count=rows.length;}
 let rises=0,falls=0;for(let i=1;i<whole.length;i++){if(whole[i].value>whole[i-1].value)rises++;if(whole[i].value<whole[i-1].value)falls++;}assert(rises>=3&&falls>=3,m+' needs both upward and downward fluctuations');
}
console.log('Irregular fixture curves, bursts and rewind consistency passed');

vm.runInContext(';globalThis.recipe=DEMO_RECIPE;globalThis.stageConfig=demoStageConfig;',box);assert.equal(box.frame(0).stages.some(s=>s.id==='merge'),false);assert(!/模型融合|融合候选|四方法/.test(source));assert.equal(box.recipe.student,'qwen3-0.6b');assert.equal(box.recipe.teacher,'qwen3-4b');assert.equal(box.stageConfig('rl').input,'SFT checkpoint');assert.equal(box.stageConfig('opd').input,'GRPO checkpoint');assert.equal(box.stageConfig('opd').teacher_frozen,true);assert.equal(box.recipe.data.train_rows,192);assert.equal(box.recipe.rl.algorithm,'GRPO');console.log('Single student lineage, explicit recipe and no fusion passed');

assert(box.points('rl',1).every(r=>Number.isInteger(r.value*4)),'Four rollouts require quarter-step mean rewards');assert(!source.includes(' / 10 阶段'));

assert.equal(box.recipe.data.dataset,'openai/gsm8k');assert.equal(box.recipe.data.config,'main');assert.equal(box.recipe.data.training_source,'train');assert(box.recipe.data.sealed_test_source.startsWith('test'));assert(!/算术生成器|build_improvement_data/.test(source));console.log('Named GSM8K source and official split separation passed');

// Visible curves wait for the stage introduction, then finish within the stage.
for(const duration of [60,180,300]){
 for(const id of ['sft','rl','opd']){
  const stage=box.frame(0,duration).stages.find(s=>s.id===id),at=f=>box.frame(stage.start+(stage.end-stage.start)*f,duration).stages.find(s=>s.id===id);
  const early=at(.1),lateText=at(.3),training=at(.7),done=at(1);
  assert(early.textProgress<lateText.textProgress&&lateText.textProgress<1);
  assert.equal(box.points(id,early.curveProgress).length,0);assert.equal(box.points(id,lateText.curveProgress).length,0);
  assert.equal(training.textProgress,1);assert(box.points(id,training.curveProgress).length>0);
  assert.equal(box.points(id,done.curveProgress).length,20);
  const whole=box.points(id,1),partial=box.points(id,training.curveProgress);
  assert.equal(JSON.stringify(partial),JSON.stringify(whole.slice(0,partial.length)));
 }
}
console.log('Stage introductions finish before visible curves begin; seeking preserves history');
