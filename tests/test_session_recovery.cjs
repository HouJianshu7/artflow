const assert=require('node:assert/strict');
const fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const html=fs.readFileSync('static/index.html','utf8'),script=fs.readFileSync('static/app.js','utf8');
const fixture={token:'old',projects:[{id:'p',name:'Existing'}],notes:[],files:[],proposals:[],events:[],assistant_runs:[],checks:[],research_runs:[],delivery_rules:[],drafts:[],versions:[],reference_images:[],reference_searches:[]};
const tick=()=>new Promise(r=>setTimeout(r,0));
const reply=(status,data)=>({ok:status===200,status,json:async()=>data});
(async()=>{
 const dom=new JSDOM(html,{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window;
 w.scrollTo=()=>{};w.fetch=async()=>reply(200,structuredClone(fixture));w.eval(script);await tick();
 w.document.querySelector('#new-project input').value='Unsaved project name';
 w.document.querySelector('#note-form [name=body]').value='Unsaved memo';
 let posts=[],gets=0;
 w.fetch=async(url,options)=>{
  if(!options?.method){gets++;return reply(200,{...fixture,token:'new'});}
  posts.push(options);
  return posts.length===1?reply(403,{code:'session_expired'}):reply(200,{id:'created'});
 };
 const result=await w.postAction('project',{project:'p',name:'New project'});
 assert.equal(result.id,'created');assert.equal(posts.length,2);assert.equal(gets,1);
 assert.equal(posts[0].headers['X-ArtFlow-Token'],'old');assert.equal(posts[1].headers['X-ArtFlow-Token'],'new');
 assert.equal(posts[0].body,posts[1].body);
 assert.equal(w.document.querySelector('#new-project input').value,'Unsaved project name');
 assert.equal(w.document.querySelector('#note-form [name=body]').value,'Unsaved memo');
 // A repeated expiry is bounded; an origin denial or network failure is not retried.
 for(const kind of ['expired','origin','network']){
  posts=[];gets=0;
  w.fetch=async(url,options)=>{
   if(!options?.method){gets++;return reply(200,{token:'newer'});}
   posts.push(options);if(kind==='network')throw Error('Connection lost');
   return reply(403,{code:kind==='origin'?'untrusted_origin':'session_expired'});
  };
  await assert.rejects(w.postAction('approve',{id:'proposal',confirmed:true}));
  assert.equal(posts.length,kind==='expired'?2:1);assert.equal(gets,kind==='expired'?1:0);
 }
 dom.window.close();console.log('PASS: stale token renewed once, exact request preserved, drafts retained, no retry on origin or network failures.');
})().catch(e=>{console.error(e);process.exitCode=1;});
