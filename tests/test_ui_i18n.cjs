// Optional DOM integration checks: npm install --prefix build/i18n-check jsdom
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {JSDOM} = require('../build/i18n-check/node_modules/jsdom');
const root=path.resolve(__dirname,'..');
const html=fs.readFileSync(path.join(root,'static/index.html'),'utf8');
const script=fs.readFileSync(path.join(root,'static/app.js'),'utf8');
const created='2026-11-30T12:00:00Z';
const fixture={token:'test',provider:'chatgpt',projects:[{id:'p',name:'继续创作',created}],
 notes:[{id:'n',project:'p',kind:'todo',body:'保存备忘',done:0,created}],
 files:[{id:'f',project:'p',name:'作品说明.txt',size:5,sha256:'a'.repeat(64),created}],
 proposals:[{id:'proposal',project:'p',status:'pending',created,manifest:JSON.stringify({files:[{id:'f',name:'作品说明.txt',size:5,sha256:'a'.repeat(64)}],description:'我的作品说明',open_todos:['保存备忘']})}],
 events:[],assistant_runs:[],checks:[],research_runs:[],delivery_rules:[],drafts:[],versions:[],reference_images:[],reference_searches:[]};
const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
async function boot(savedLanguage,empty=false){
 const dom=new JSDOM(html,{url:'http://localhost:8765/',runScripts:'outside-only'});
 const {window:w}=dom;w.scrollTo=()=>{};
 if(savedLanguage)w.localStorage.setItem('artflow-language',savedLanguage);
 const calls=[];
 w.fetch=async (url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url==='/api/state'?(empty?{...fixture,projects:[]}:structuredClone(fixture)):{ok:true}};};
 w.eval(script);await tick();
 return {dom,w,calls};
}
function change(w,lang){const select=w.document.querySelector('#language');select.value=lang;select.dispatchEvent(new w.Event('change'));}
(async()=>{
 let {dom,w,calls}=await boot();const q=s=>w.document.querySelector(s);
 assert.equal(w.document.documentElement.lang,'en');
 assert.equal(q('[data-view-target=references]').textContent,'Image references');
 assert.equal(q('#image-query').placeholder,'For example: rainy street illustration');
 assert.equal(q('#note-form [name=kind]').value,'todo');
 assert.equal(q('#title').textContent,'继续创作','A project name matching a UI key must not be translated');
 assert.match(q('#notes').textContent,/保存备忘/,'User note stays unchanged');
 q('#note-form [name=body]').value='未保存的个人备忘';
 q('#description').value='Unsaved delivery description';
 q('#files input[type=checkbox]').checked=true;
 q('#proposals input[type=checkbox]').checked=true;
 q('#files details').open=true;
 q('#files details input').value='Draft version label';
 const initialCalls=calls.length;
 change(w,'zh');
 assert.equal(w.document.documentElement.lang,'zh-CN');
 assert.equal(q('[data-view-target=references]').textContent,'图片参考');
 assert.equal(q('#chat-send').textContent,'发送给助手');
 assert.equal(q('#title').textContent,'继续创作');
 assert.equal(q('#note-form [name=body]').value,'未保存的个人备忘');
 assert.equal(q('#description').value,'Unsaved delivery description');
 assert.equal(q('#files input[type=checkbox]').checked,true);
 assert.equal(q('#proposals input[type=checkbox]').checked,true);
 assert.equal(q('#files details').open,true);
 assert.equal(q('#files details input').value,'Draft version label');
 assert.equal(calls.length,initialCalls,'Language switching must not write data or call the model');
 w.eval("message(t('已将 {count} 张参考图片整理到当前项目。',{count:3})); busy=true; setBusy(true); document.querySelector('#image-progress').textContent=t('正在获取作品预览……');");
 change(w,'en');
 assert.equal(q('#chat-send').textContent,'Send to assistant');
 assert.match(q('#proposals').textContent,/I have reviewed/);
 assert.equal(q('#note-form [name=body]').value,'未保存的个人备忘');
 assert.equal(q('#notice').textContent,'Added 3 reference images to this project.');
 assert.equal(q('#image-progress').textContent,'Loading the artwork preview…');
 assert.equal(q('#chat-send').disabled,true,'Switching language must not unlock a busy action');
 w.eval('busy=false;setBusy(false)');
 assert.equal(q('#chat-send').disabled,false);
 assert.equal(w.eval("systemText('请选择 1–50 个不同文件。')"),'Select 1–50 distinct files.');
 assert.match(w.eval("systemText('Pinterest：未能读取搜索图片。请查看独立窗口，完成登录或原站要求后重试；也可能暂时没有匹配结果。')"),/^Pinterest: Could not read/);
 assert.equal(w.eval("systemText('width 不符：实际 20，要求 40。')"),'width mismatch: actual 20, required 40.');
 assert.match(w.eval("assistantReply({tool:'remember',reply:'已保存到当前作品：保存备忘',sources:[{body:'保存备忘'}]})"),/^Saved to this project: 保存备忘$/);
 assert.equal(q('[data-prompt]').dataset.prompt,'What is still unfinished?','Quick prompts follow the selected language');
 for(const button of w.document.querySelectorAll('[data-view-target]')){button.click();assert.equal(q('[data-view]:not([hidden])').dataset.view,button.dataset.viewTarget);}
 change(w,'zh');const remembered=w.localStorage.getItem('artflow-language');dom.window.close();
 ({dom,w}=await boot(remembered));
 assert.equal(w.document.documentElement.lang,'zh-CN','Saved language survives a new session');dom.window.close();
 ({dom,w}=await boot('unsupported',true));
 assert.equal(w.document.documentElement.lang,'en','Unknown or missing language defaults to English');
 assert.equal(w.document.querySelector('#title').textContent,'Start a creative project');
 assert.equal(w.document.querySelector('#workspace').hidden,true);
 const copy=w.document.body.cloneNode(true);copy.querySelector('#language').remove();
 assert.equal(/[\u4e00-\u9fff]/.test(copy.textContent),false,'An empty English workspace must not contain untranslated UI text');
 dom.window.close();
 console.log('PASS: English default, both directions, persisted language, unchanged user text, drafts, selections, approval consent, empty state and errors.');
})().catch(error=>{console.error(error);process.exitCode=1;});
