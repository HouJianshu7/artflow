const assert=require('node:assert/strict');
const fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z',nid='a'.repeat(32);
const research={status:'completed',image_discovery:true,findings:[],unknowns:[],trace:[],sources:{S1:{url:'https://www.pinterest.com/pin/123/',preview_url:'https://i.pinimg.com/test.jpg',preview_origin:'search_index',title:'Rain'}}};
const fixture={token:'token',provider:'chatgpt',projects:[{id:'p',name:'Test',created}],
 notes:[{id:nid,project:'p',body:'雨伞高光还没画',kind:'todo',done:0,created}],files:[],proposals:[],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],
 research_runs:[{id:'r',project:'p',mode:'reference',task:'rain',created,result:JSON.stringify(research)}],
 assistant_runs:[{project:'p',user_text:'Resume',created,result:JSON.stringify({conversation_version:2,reply:'Umbrella highlights remain unfinished. ['+nid+']',sources:[{id:nid,body:'雨伞高光还没画'}],latency_ms:10,status:'completed'})},
 {project:'p',user_text:'Find images',created,result:JSON.stringify({conversation_version:2,reply:'Found a reference.',sources:[],research_id:'r',latency_ms:10,status:'completed'})},
 {project:'p',user_text:'Draft',created,result:JSON.stringify({conversation_version:2,reply:'Review the draft.',draft:'A planned rainy city study.',sources:[],latency_ms:10,status:'draft'})}]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'});
 const w=dom.window;w.scrollTo=()=>{};const calls=[];
 w.fetch=async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{status:'completed'}};};
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();
 const history=w.document.querySelector('#chat-history');
 assert.match(history.textContent,/Umbrella highlights remain unfinished\. \[1\]/);
 assert(history.querySelector('img[src="https://i.pinimg.com/test.jpg"]'));
 const save=[...history.querySelectorAll('button')].find(b=>b.textContent==='Save to this project');
 assert(save,'Inline search should provide a save button');save.click();await tick();await tick();
 const saveRequest=JSON.parse(calls.find(c=>c.url==='/api/reference-save-candidate').options.body);
 assert.equal(saveRequest.run_id,'r');assert.equal(saveRequest.source_id,'S1');assert.equal(saveRequest.language,'en');
 const use=[...history.querySelectorAll('button')].find(b=>b.textContent==='Review and use for delivery');use.click();
 assert.equal(w.document.querySelector('#description').value,'A planned rainy city study.');
 assert.equal(w.document.querySelector('#view-delivery').hidden,false);
 assert(!calls.some(c=>c.url==='/api/approve'||c.url==='/api/preview'));
 const selector=w.document.querySelector('#language');selector.value='zh';selector.dispatchEvent(new w.Event('change'));
 assert.match(history.textContent,/Umbrella highlights remain unfinished/,'Saved generated replies must not be replaced with a record list or silently translated');
 w.document.querySelector('#chat-text').value='还有什么没做？';
 w.document.querySelector('#chat-form').dispatchEvent(new w.Event('submit',{cancelable:true}));await tick();await tick();
 const chat=JSON.parse(calls.find(c=>c.url==='/api/chat').options.body);assert.equal(chat.language,'zh');
 assert.equal(chat.text,'还有什么没做？');
 dom.window.close();console.log('PASS: grounded summary, inline image/save, reviewable draft, no auto approval, new request language and preserved original text.');
})().catch(e=>{console.error(e);process.exitCode=1;});
