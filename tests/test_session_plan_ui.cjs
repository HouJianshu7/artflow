const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z',plan={id:'session',goal:'Write and review',summary:'Prepare the description, then check signature.',status:'ready',question:'',steps:[{id:'s1',title:'Draft text',tool:'describe',status:'pending'},{id:'s2',title:'Check signature',tool:'human',status:'pending'}],completed:[],attempts:[],trace:[]};
const fixture={token:'token',projects:[{id:'p',name:'Test',created}],notes:[],files:[],events:[],checks:[],proposals:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],research_runs:[],trash:[],assistant_runs:[],session_plans:[{id:plan.id,project:'p',created,state:JSON.stringify(plan)}]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window,q=s=>w.document.querySelector(s);w.scrollTo=()=>{};const calls=[];
 w.fetch=async(url,options)=>{if(options){const data=JSON.parse(options.body);calls.push({url,data});assert.equal(url,'/api/session-action');
  if(data.operation==='continue_session'){if(plan.steps[0].tool==='human')plan.status='waiting_human';else{plan.completed.push({...plan.steps.shift(),status:'completed',outcome:{ok:true,draft:'A planned winter study.'}});}}
  if(data.operation==='pause_session')plan.status='paused';
  if(data.operation==='complete_session_step'){assert.equal(data.confirmed,true);plan.completed.push({...plan.steps.shift(),confirmed_by:'human'});plan.status='completed';}
  fixture.session_plans[0].state=JSON.stringify(plan);
 }return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{status:'completed'}};};
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();
 assert(q('.session-plan'));assert.match(q('.session-plan').textContent,/This creative session/);assert.equal(calls.length,0);
 q('[data-session-action="pause_session"]').click();await tick();await tick();assert.match(q('.session-plan').textContent,/stopping point saved/);
 q('#language').value='zh';q('#language').dispatchEvent(new w.Event('change'));assert.match(q('.session-plan').textContent,/继续已保存的计划/);
 q('[data-session-action="continue_session"]').click();await tick();await tick();assert.equal(calls.at(-1).data.step_id,'s1');
 assert.match(q('.session-plan').textContent,/A planned winter study/);assert.equal(plan.completed.length,1);
 q('[data-session-action="continue_session"]').click();await tick();await tick();assert(q('[data-session-action="complete_session_step"]'));
 assert.equal(plan.completed.length,1,'Human work cannot complete automatically');
 q('[data-session-action="complete_session_step"]').click();await tick();await tick();assert.equal(calls.at(-1).data.step_id,'s2');
 await w.eval('refresh()');assert.match(q('.session-plan').textContent,/本轮步骤已处理/);assert.equal(q('[data-session-action="continue_session"]'),null);
 assert(!calls.some(c=>c.url==='/api/complete'||c.url==='/api/approve'));
 dom.window.close();console.log('PASS: session plan pause/resume, one-step execution, human-only completion, exact step target, bilingual controls, persistence and results.');
})().catch(e=>{console.error(e);process.exitCode=1;});
