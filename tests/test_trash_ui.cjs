const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z',project={id:'p',name:'Test artwork',created},note={id:'n',project:'p',body:'Test note',kind:'todo',done:0,created};
let fixture={token:'token',provider:'chatgpt',projects:[project],notes:[note],files:[],proposals:[],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],research_runs:[],assistant_runs:[],trash:[]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window;w.scrollTo=()=>{};const calls=[];
 w.fetch=async(url,options)=>{if(options){const data=JSON.parse(options.body);calls.push({url,data});
  if(url==='/api/trash-note'){fixture.notes=[];fixture.trash=[{kind:'note',id:'n',project:'p',project_name:project.name,label:note.body,created}];}
  if(url==='/api/restore-note'){fixture.notes=[note];fixture.trash=[];}
  if(url==='/api/trash-project'){fixture.projects=[];fixture.notes=[];fixture.trash=[{kind:'project',id:'p',project:'p',project_name:project.name,label:project.name,created}];}
  if(url==='/api/restore-project'){fixture.projects=[project];fixture.notes=[note];fixture.trash=[];}
 }return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{ok:true,id:'p'}};};
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();
 w.document.querySelector('#note-detail button').click();await tick();await tick();
 assert.equal(w.document.querySelector('#notes').children.length,0);
 assert.match(w.document.querySelector('#trash-list').textContent,/Test note/);
 w.document.querySelector('#trash-list button').click();await tick();await tick();
 assert.match(w.document.querySelector('#notes').textContent,/Test note/);
 w.document.querySelector('#delete-project').click();await tick();await tick();
 assert.equal(w.document.querySelector('#workspace').hidden,true);
 assert.equal(w.document.querySelector('#delete-project').hidden,true);
 assert.match(w.document.querySelector('#trash-list').textContent,/Test artwork/);
 const language=w.document.querySelector('#language');language.value='zh';language.dispatchEvent(new w.Event('change'));
 assert.equal(w.document.querySelector('#trash-list button').textContent,'恢复');
 w.document.querySelector('#trash-list button').click();await tick();await tick();
 assert.equal(w.document.querySelector('#workspace').hidden,false);
 assert.equal(w.document.querySelector('#delete-project').hidden,false);
 assert.equal(calls.at(-1).data.project,'p');assert.equal(calls.at(-1).data.language,'zh');
 dom.window.close();console.log('PASS: note and project trash/restore, last-project empty state, restore target and bilingual controls.');
})().catch(e=>{console.error(e);process.exitCode=1;});
