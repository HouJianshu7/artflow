const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z';
const draft={versions:[{file_id:'file-a',name:'final.png',label:'Final v2',remark:'Final export',previous:{label:'Draft v1'},quote:'Final v2'}],rule_changes:[{field:'width',value:'640',quote:'640 pixels'}],previous_requirements:{width:320},requirements:{width:640,format:'PNG'},prepare_after_confirm:true,delivery_request:'Check the final export and wait for approval.',warnings:[]};
const fixture={token:'token',provider:'chatgpt',projects:[{id:'p',name:'Test',created},{id:'q',name:'Other',created}],notes:[],files:[],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],research_runs:[],trash:[],proposals:[],delivery_setups:[],assistant_runs:[]};
const tick=()=>new Promise(r=>setTimeout(r,0));
const settle=async()=>{for(let i=0;i<8;i++)await tick();};
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window,q=s=>w.document.querySelector(s);w.scrollTo=()=>{};
 const calls=[];let failSecond=true;
 w.fetch=async(url,options)=>{
  if(!options)return {ok:true,json:async()=>structuredClone(fixture)};
  const data=JSON.parse(options.body);calls.push({url,data});
  if(url==='/api/chat-upload'){
   if(data.name==='second.png'&&failSecond)throw Error('Temporary upload failure');
   const file={id:data.name==='final.png'?'file-a':'file-b',name:data.name,project:'p',size:3,sha256:'a'.repeat(64),created};fixture.files.push(file);
   fixture.assistant_runs.push({id:data.request_id,project:'p',user_text:'',created,result:JSON.stringify({system_event:true,conversation_version:2,reply:'Attachment saved.',attachments:[file],sources:[],status:'completed'})});
   return {ok:true,json:async()=>({file_id:file.id})};
  }
  if(url==='/api/chat'){
   fixture.delivery_setups=[{id:'setup-a',project:'p',status:'pending',payload:JSON.stringify(draft),created}];
   fixture.assistant_runs.push({id:data.request_id,project:'p',user_text:data.text,created,result:JSON.stringify({conversation_version:2,reply:'Review the settings.',setup_id:'setup-a',tool:'configure_delivery',status:'awaiting_setup_confirmation',sources:[]})});
  }
  if(url==='/api/confirm-setup'){fixture.delivery_setups[0].status='confirmed';fixture.delivery_rules=[{project:'p',requirements:JSON.stringify({width:640,format:'PNG'})}];}
  return {ok:true,json:async()=>({status:'completed'})};
 };
 w.eval(fs.readFileSync('static/app.js','utf8'));await settle();
 const file=name=>({name,size:3,arrayBuffer:async()=>new Uint8Array([1,2,3]).buffer});
 w.testFiles=[file('final.png'),file('second.png')];w.eval('queueChatFiles(testFiles)');
 assert.equal(q('#chat-attachments').children.length,2);assert.match(q('#chat-attachments').textContent,/file contents stay local/);
 [...w.document.querySelectorAll('#projects button')].find(n=>n.textContent==='Other').click();assert(q('#chat-attachments').hidden);
 [...w.document.querySelectorAll('#projects button')].find(n=>n.textContent==='Test').click();assert.equal(q('#chat-attachments').children.length,2);
 q('#chat-text').value='Final v2, width 640 pixels; prepare after confirmation.';q('#chat-form').dispatchEvent(new w.Event('submit',{cancelable:true}));await settle();
 assert.equal(calls.filter(c=>c.url==='/api/chat').length,0,'A failed attachment prevents submitting an incomplete model request');
 assert.equal(q('#chat-text').value,'Final v2, width 640 pixels; prepare after confirmation.');assert.match(q('#chat-attachments').textContent,/will not save a duplicate/);
 const failedId=calls.at(-1).data.request_id;failSecond=false;q('#chat-form').dispatchEvent(new w.Event('submit',{cancelable:true}));await settle();
 assert.equal(calls.filter(c=>c.url==='/api/chat-upload'&&c.data.name==='final.png').length,1,'Successfully uploaded attachment is not uploaded again');
 assert.equal(calls.filter(c=>c.url==='/api/chat-upload'&&c.data.name==='second.png').at(-1).data.request_id,failedId,'Retry retains ambiguous upload id');
 const sent=calls.find(c=>c.url==='/api/chat').data;assert.deepEqual(sent.attachment_ids,['file-a','file-b']);assert.equal(sent.content,undefined);assert.equal(q('#chat-text').value,'');assert(q('#chat-attachments').hidden);
 assert.equal(q('#chat-history').querySelectorAll('.attachment-receipt').length,2);
 const card=()=>q('#chat-history .delivery-setup');assert.match(card().textContent,/Draft v1 → Final v2/);assert.match(card().textContent,/Exact width: 640 px/);
 const count=calls.length;card().querySelector('[data-confirm-setup]').click();await settle();assert.equal(calls.length,count,'Unchecked settings confirmation cannot execute');
 card().querySelector('input').click();q('#language').value='zh';q('#language').dispatchEvent(new w.Event('change'));assert(card().querySelector('input').checked);assert.match(card().textContent,/确认并准备交付/);
 card().querySelector('[data-confirm-setup]').click();await settle();assert.deepEqual(calls.at(-1),{url:'/api/confirm-setup',data:{project:'p',language:'zh',id:'setup-a',confirmed:true}});
 assert.match(card().textContent,/设置已确认/);assert.equal(card().querySelector('[data-confirm-setup]'),null);assert(!calls.some(c=>c.url==='/api/approve'),'Confirming settings is not package approval');
 fixture.delivery_setups[0].status='stale';await w.eval('refresh()');assert.match(card().textContent,/设置草稿已过期/);assert.equal(card().querySelector('[data-confirm-setup]'),null);
 w.testFiles=[file('remove.png')];w.eval('queueChatFiles(testFiles)');q('#chat-attachments button').click();assert(q('#chat-attachments').hidden);
 const before=calls.length;w.testFiles=[{name:'too-big.png',size:16*1024*1024}];w.eval('queueChatFiles(testFiles)');assert(q('#chat-attachments').hidden);assert.equal(calls.length,before);
 dom.window.close();console.log('PASS: chat attachments, project isolation, partial-failure retry, metadata-only chat, bilingual immutable setup card, consent gate and stale controls.');
})().catch(e=>{console.error(e);process.exitCode=1;});
