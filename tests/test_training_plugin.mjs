// Compile the authored tool DSL with the actual installed Harness runtime.
import {existsSync} from 'node:fs';
import assert from 'node:assert/strict';
if(!existsSync(new URL('../harness-runtime/package.json',import.meta.url))){console.log('Native tool schema check requires the workspace Harness runtime');process.exit(0);}
const {apply}=await import('../plugins/training/index.mjs');
const registered=[];apply({tools:{register:tool=>registered.push(tool)}});
for(const name of ['ai4ai_inspect_weights','ai4ai_plan_weight_edit','ai4ai_start_weight_edit','ai4ai_weight_edit_report','ai4ai_plan_literature_research','ai4ai_start_literature_research','ai4ai_literature_status','ai4ai_read_research_paper','ai4ai_record_literature_decision'])assert(registered.some(tool=>tool.name===name),name);
assert.equal(new Set(registered.map(tool=>tool.name)).size,registered.length);
console.log('Native training tool schemas passed');
