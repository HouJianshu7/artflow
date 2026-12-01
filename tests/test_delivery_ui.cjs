const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z',file={id:'f',project:'p',name:'final.png',size:100,sha256:'a'.repeat(64),created};
const manifest={project:'Test',files:[file],description:'Winter study.',open_todos:['Check signature'],requirements:{width:64},agent:{request_id:'request-prepare',goal:'Prepare delivery',language:'en',reasons:[{file_id:'f',reason:'Final version selected.'}],warnings:['No online submission.'],checks:[{file_id:'f',name:'final.png',status:'pass',facts:{width:64,height:64,format:'PNG'},issues:[]}]}};
const fixture={token:'token',provider:'chatgpt',projects:[{id:'p',name:'Test',created}],notes:[],files:[file],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],research_runs:[],trash:[],
 proposals:[{id:'proposal',project:'p',created,status:'pending',manifest:JSON.stringify(manifest)}],
 assistant_runs:[{project:'p',user_text:'Prepare delivery',created,result:JSON.stringify({conversation_version:2,reply:'Ready for your review.',status:'awaiting_approval',tool:'prepare_delivery',proposal_id:'proposal',sources:[],latency_ms:10})}]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window,q=s=>w.document.querySelector(s);w.scrollTo=()=>{};const calls=[];
 w.fetch=async(url,options)=>{if(options){const data=JSON.parse(options.body);calls.push({url,data});if(url==='/api/approve'){
  fixture.proposals[0].status='approved';fixture.assistant_runs.push({project:'p',user_text:'',created,result:JSON.stringify({conversation_version:2,system_event:true,reply:'You approved the proposal. The package is ready.',status:'completed',proposal_id:'proposal',sources:[],latency_ms:0})});
 }}return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{ok:true}};};
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();
 const card=()=>q('#chat-history .agent-proposal');
 assert.match(card().textContent,/Final version selected/);assert.match(card().textContent,/Check signature/);assert.match(card().textContent,/64 × 64/);
 assert.equal(calls.length,0,'Displaying a proposed action never executes it');
 card().querySelector('.actions button').click();await tick();assert.equal(calls.length,0,'Unchecked consent blocks approval');
 card().querySelector('label input').click();
 q('#language').value='zh';q('#language').dispatchEvent(new w.Event('change'));
 assert(card().querySelector('label input').checked,'Consent for the same fixed proposal survives language switching');
 assert.match(card().textContent,/人工审批后执行/);
 card().querySelector('.actions button').click();await tick();await tick();
 assert.equal(calls.length,1);assert.equal(calls[0].url,'/api/approve');assert.deepEqual(calls[0].data,{project:'p',language:'zh',id:'proposal',confirmed:true});
 assert(q('#chat-history a[href="/download/proposal"]'));
 assert.match(q('#chat-history').textContent,/The package is ready/);
 assert.equal(q('#chat-history').querySelectorAll('.chat-user').length,1,'Application outcome must not look like a user message');
 fixture.proposals[0].status='stale';await w.eval('refresh()');
 assert.equal(q('#chat-history .agent-proposal .actions'),null,'Stale proposal has no approval controls');
 assert.match(card().textContent,/已过期/);
 assert(!calls.some(c=>c.url==='/api/chat'||c.url==='/api/preview'));
 dom.window.close();console.log('PASS: inline proposal facts, explicit consent gate, bilingual review, exact approval target, outcome/download, stale controls.');
})().catch(e=>{console.error(e);process.exitCode=1;});
