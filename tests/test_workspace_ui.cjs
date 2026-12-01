const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z';
const reply=text=>JSON.stringify({conversation_version:2,reply:text,sources:[],status:'completed',latency_ms:10});
const fixture={token:'token',provider:'chatgpt',projects:[{id:'p',name:'Winter study',created},{id:'q',name:'Second project',created}],
 notes:[{id:'n1',project:'p',kind:'todo',body:'Finish scarf folds',done:0,created},{id:'n2',project:'p',kind:'idea',body:'Snow at dusk\nWarm windows in the distance',done:0,created},{id:'n3',project:'p',kind:'todo',body:'Uniform complete',done:1,created},{id:'n4',project:'q',kind:'idea',body:'Private second project note',done:0,created}],
 assistant_runs:[{id:'r1',project:'p',user_text:'First message',created,result:reply('First answer')},{id:'r2',project:'p',user_text:'Second message',created,result:reply('Second answer')}],
 files:[],proposals:[],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],research_runs:[],trash:[]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window,q=s=>w.document.querySelector(s);
 w.scrollTo=()=>{};const calls=[];let resolveChat,failChat=false,trashed;
 w.fetch=async(url,options)=>{
  if(!options)return {ok:true,json:async()=>structuredClone(fixture)};
  const data=JSON.parse(options.body);calls.push({url,data});
  if(url==='/api/chat'){
   await new Promise(resolve=>resolveChat=resolve);
   if(failChat)throw Error('Connection interrupted');
   fixture.assistant_runs.push({id:data.request_id,project:data.project,user_text:data.text,created,result:reply('New answer')});
  }
  if(url==='/api/toggle')fixture.notes.find(n=>n.id===data.id).done^=1;
  if(url==='/api/trash-note'){trashed=fixture.notes.find(n=>n.id===data.id);fixture.notes=fixture.notes.filter(n=>n.id!==data.id);fixture.trash=[{kind:'note',id:data.id,project:'p',project_name:'Winter study',label:trashed.body,created}];}
  if(url==='/api/restore-note'){fixture.notes.push(trashed);fixture.trash=[];}
  return {ok:true,json:async()=>({status:'completed'})};
 };
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();
 assert.deepEqual([...w.document.querySelectorAll('.chat-user')].map(n=>n.textContent),['First message','Second message']);
 assert(q('#chat-history').compareDocumentPosition(q('#chat-form'))&w.Node.DOCUMENT_POSITION_FOLLOWING,'Composer follows conversation');
 assert.equal(q('#notes').children.length,2,'Completed and other-project notes hidden');
 q('#note-filters [data-kind=idea]').click();assert.equal(q('#notes').children.length,1);assert.match(q('#note-detail').textContent,/Warm windows/);
 q('#note-search').value='unrelated';q('#note-search').dispatchEvent(new w.Event('input'));assert.equal(q('#notes').children.length,0);assert(!q('#notes-empty').hidden);
 q('#note-search').value='';q('#note-search').dispatchEvent(new w.Event('input'));q('#note-filters [data-kind=todo]').click();
 q('#note-show-completed').click();assert.equal(q('#notes').children.length,2);
 q('#note-show-completed').click();q('#notes input').click();await tick();await tick();assert.equal(q('#notes').children.length,0);
 q('#note-show-completed').click();assert.equal(q('#notes input').disabled,false,'Re-rendered completion control unlocks after save');
 q('#note-filters [data-kind=idea]').click();q('#note-detail button').click();await tick();await tick();assert.equal(q('#notes').children.length,0);
 q('#note-undo button').click();await tick();await tick();assert.match(q('#notes').textContent,/Snow at dusk/);
 q('#new-note').click();q('#note-form [name=body]').value='Unsaved note';q('#chat-text').value='Unsaved chat';
 [...w.document.querySelectorAll('#projects button')].find(n=>n.textContent==='Second project').click();assert.equal(q('#chat-text').value,'');assert.match(q('#notes').textContent,/Private second/);
 [...w.document.querySelectorAll('#projects button')].find(n=>n.textContent==='Winter study').click();assert.equal(q('#chat-text').value,'Unsaved chat');assert.equal(q('#note-form [name=body]').value,'Unsaved note');
 q('#language').value='zh';q('#language').dispatchEvent(new w.Event('change'));assert.equal(q('#new-note').textContent,'新建备忘');assert.equal(q('#note-form [name=body]').value,'Unsaved note');
 const count=calls.length;
 q('#chat-text').dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',isComposing:true,bubbles:true,cancelable:true}));
 q('#chat-text').dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',shiftKey:true,bubbles:true,cancelable:true}));assert.equal(calls.length,count,'IME and Shift+Enter never submit');
 q('#chat-text').value='New message';q('#chat-text').dispatchEvent(new w.KeyboardEvent('keydown',{key:'Enter',bubbles:true,cancelable:true}));
 assert.equal(q('.chat-pending .chat-user').textContent,'New message');assert(q('#chat-send').disabled);assert(q('#chat-text').readOnly);
 resolveChat();await tick();await tick();await tick();assert.equal(q('.chat-pending'),null);assert.equal(q('#chat-text').value,'');assert.equal(q('#chat-send').disabled,false);
 assert.equal([...w.document.querySelectorAll('.chat-user')].filter(n=>n.textContent==='New message').length,1);
 failChat=true;q('#chat-text').value='Keep on failure';q('#chat-form').dispatchEvent(new w.Event('submit',{cancelable:true}));resolveChat();await tick();await tick();
 assert.equal(q('#chat-text').value,'Keep on failure');assert.match(q('#chat-progress').textContent,/原文已保留/);assert(!q('#chat-send').disabled);
 const request=calls.at(-1).data.request_id;failChat=false;q('#chat-form').dispatchEvent(new w.Event('submit',{cancelable:true}));assert.equal(calls.at(-1).data.request_id,request,'Ambiguous network failure retries same id to prevent duplicate writes');resolveChat();await tick();await tick();
 assert(!calls.some(c=>c.url==='/api/approve'));
 dom.window.close();console.log('PASS: chronology, pending/failure/retry, IME, note filters/search/completion/undo, project-scoped drafts and bilingual controls.');
})().catch(e=>{console.error(e);process.exitCode=1;});
