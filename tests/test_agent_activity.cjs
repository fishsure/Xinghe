// Tests the native event projection without a browser, model or training job.
const fs=require('node:fs');
const vm=require('node:vm');
const assert=require('node:assert/strict');
const path=require('node:path');
const sandbox={};vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(path.join(__dirname,'../plugins/workbench/sidebar.js'),'utf8')+';globalThis.project=projectAgentEvents;globalThis.target=railTarget;globalThis.selected=selectedRailRun;',sandbox);
const event=(type,data,time=1000)=>({event:{type,data,time}});
const call=(id,name,args={})=>event('tool/call',{callId:id,name,arguments:JSON.stringify(args),turn:1});
const result=(id,value,isError=false)=>event('tool/result',{message:{toolCallId:id,isError,content:[{type:'text',text:JSON.stringify(value)}]}});
const runId='run-123456abcdef';
let entries=[event('turn/start',{turn:1}),call('create','ai4ai_create_experiment')];
assert.equal(sandbox.project(entries).active.length,1);
entries.push(result('create',{run_id:runId}));
assert.equal(sandbox.project(entries).active.length,0);
assert.equal(sandbox.project(entries).runIds[0],runId);
assert.equal(sandbox.project(entries).recent[0].done,true);
entries.push(call('bad','ai4ai_training_status',{run_id:'../../secret'}));
assert.equal(sandbox.project(entries).runIds.length,1);
entries.push(event('turn/end',{turn:1}));
assert.equal(sandbox.project(entries).active.length,0);
assert.equal(sandbox.project(entries).recent[0].ended,true);
entries=[event('turn/start',{turn:1}),call('list','ai4ai_list_training'),result('list',{run_id:runId})];
assert.equal(sandbox.project(entries).runIds.length,0,'Listing global tasks must not silently associate them');
entries.push(call('query','ai4ai_experiment_dashboard',{run_id:runId}),result('query',{},true));
assert.equal(sandbox.project(entries).runIds[0],runId);
assert.equal(sandbox.project(entries).recent[0].error,true);
entries=[event('turn/start',{turn:1}),call('create','ai4ai_create_experiment'),result('create',{run_id:runId},true)];
assert.equal(sandbox.project(entries).runIds.length,0,'Failed creation must not associate a task');
entries=[event('turn/start',{turn:1}),call('improve','ai4ai_start_improvement'),result('improve',{run_id:runId})];
assert.equal(sandbox.project(entries).runIds[0],runId,'A created improvement task must follow its conversation');

entries=[event('turn/start',{turn:1}),call('edit','ai4ai_start_weight_edit'),result('edit',{run_id:runId})];
assert.equal(sandbox.project(entries).runIds[0],runId,'A direct weight edit must follow its conversation');

// Workspace defaults must never become a conversation's experiment.
entries=[event('turn/start',{turn:1}),call('catalog','ai4ai_training_catalog'),result('catalog',{}),call('resources','ai4ai_training_resources'),result('resources',{}),call('list','ai4ai_list_training'),result('list',{runs:[{run_id:runId}]})];
let activity=sandbox.project(entries),target=sandbox.target(activity);
assert.equal(target.wanted,'');assert.equal(target.origin,'none');
assert.equal(sandbox.selected({selected:{run_id:runId}},target.wanted),null,'Read-only resource queries must not show an old workspace experiment');
const otherId='run-abcdef123456';
entries=[event('turn/start',{turn:1}),call('first','ai4ai_start_training'),result('first',{run_id:runId}),call('second','ai4ai_start_training'),result('second',{run_id:otherId}),call('query-old','ai4ai_training_status',{run_id:runId}),result('query-old',{})];
activity=sandbox.project(entries);target=sandbox.target(activity);
assert.equal(target.wanted,otherId,'A later comparison query must not replace the newest created task');assert.equal(target.origin,'created');
target=sandbox.target(activity,runId);assert.equal(target.wanted,runId);assert.equal(target.origin,'manual');
assert.equal(sandbox.selected({selected:{run_id:otherId}},runId),null,'Mismatched snapshots must not render under the selected ID');
assert.equal(sandbox.selected({selected:{run_id:runId}},runId).run_id,runId);
entries=[event('turn/start',{turn:1}),call('query','ai4ai_training_status',{run_id:runId}),result('query',{})];
target=sandbox.target(sandbox.project(entries));assert.equal(target.origin,'queried');assert.equal(target.wanted,runId);

console.log('Agent activity projection passed');

entries=[event('turn/start',{turn:1}),call('research','ai4ai_start_literature_research'),result('research',{run_id:runId})];
assert.equal(sandbox.project(entries).createdRunIds[0],runId,'Research follows only the session that created it');
