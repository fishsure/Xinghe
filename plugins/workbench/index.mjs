import {readFileSync} from 'node:fs';
import {fileURLToPath} from 'node:url';
import path from 'node:path';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'../..');
export const name='ai4ai-workbench';
export const inject=['connection'];

export function apply(ctx){
  async function forward(url,request,body){
    const token=readFileSync(path.join(root,'state/control-token'),'utf8').trim();
    try{
      const response=await fetch(`http://127.0.0.1:3090${url}`,{
        method:body===undefined?'GET':'POST',
        headers:{'Authorization':`Bearer ${token}`,'Content-Type':'application/json','Idempotency-Key':request.headers.get('Idempotency-Key')||''},
        body:body===undefined?undefined:JSON.stringify(body),
        signal:AbortSignal.any([request.signal,AbortSignal.timeout(15000)]),
      });
      return new Response(await response.text(),{status:response.status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store'}});
    }catch(error){
      if(request.signal.aborted)throw error;
      return Response.json({error:'训练控制服务暂时不可用，请检查服务状态。'},{status:503});
    }
  }
  ctx.connection.fetch.register({
    path:'/api/ai4ai-catalog',
    methods:['GET'],
    requestBody:'buffered',
    fetch:request=>forward('/api/catalog',request),
  });
  ctx.connection.fetch.register({path:'/api/ai4ai-workbench',methods:['GET'],requestBody:'buffered',fetch:request=>{
    const run=new URL(request.url).searchParams.get('run_id');
    const round=new URL(request.url).searchParams.get('round');
    if(run&&!/^run-[a-f0-9]{12}$/.test(run))return Response.json({error:'Invalid run ID'},{status:400});
    if(round&&!/^[1-3]$/.test(round))return Response.json({error:'Invalid round'},{status:400});
    const query=new URLSearchParams();if(run)query.set('run_id',run);if(round)query.set('round',round);
    return forward('/api/workbench'+(query.size?'?'+query:''),request);
  }});
  ctx.connection.fetch.register({path:'/api/ai4ai-action',methods:['POST'],requestBody:'buffered',fetch:async request=>{
    let data;
    try{const text=await request.text();if(text.length>65536)throw Error();data=JSON.parse(text);}catch{return Response.json({error:'Invalid request body'},{status:400});}
    if(!data||typeof data!=='object'||Array.isArray(data))return Response.json({error:'JSON object required'},{status:400});
    const routes={research_plan:'/api/literature/plan',research_start:'/api/literature',research_read:'/api/literature/read',research_decision:'/api/literature/decision',weights_inspect:'/api/weights/inspect',plan:'/api/plan',start:'/api/runs',experiment_plan:'/api/experiments/plan',experiment_start:'/api/experiments',campaign_plan:'/api/campaigns/plan',campaign_start:'/api/campaigns'};
    if(data.operation==='cancel'){
      if(!/^run-[a-f0-9]{12}$/.test(data.run_id||''))return Response.json({error:'Invalid run ID'},{status:400});
      return forward(`/api/runs/${data.run_id}/cancel`,request,{});
    }
    const endpoint=Object.hasOwn(routes,data.operation)?routes[data.operation]:undefined;
    if(!endpoint)return Response.json({error:'Unsupported operation'},{status:400});
    if(!data.arguments||typeof data.arguments!=='object'||Array.isArray(data.arguments))return Response.json({error:'Training arguments must be an object'},{status:400});
    return forward(endpoint,request,data.arguments);
  }});
}
