const assert=require('node:assert/strict'),fs=require('node:fs'),{JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const p='a'.repeat(32),other='b'.repeat(32),created='2026-11-30T12:00:00Z';
const source={url:'https://www.pinterest.com/pin/123/',preview_url:'https://i.pinimg.com/winter.jpg',preview_origin:'search_index',title:'Winter reference'};
const result={image_discovery:true,element_search:true,groups:[{label:'Winter landscape',purpose:'Background',source_ids:['S1'],unknowns:[]},{label:'Scarf',purpose:'Clothing',source_ids:['S2'],unknowns:[]}],sources:{S1:source,S2:{...source,url:'https://www.pixiv.net/en/artworks/456',preview_url:'https://i.pximg.net/scarf.jpg',title:'Scarf reference'}},findings:[],unknowns:[],trace:[]};
const fixture={token:'token',provider:'chatgpt',projects:[{id:p,name:'Winter',created},{id:other,name:'Other',created}],notes:[],files:[],versions:[],checks:[],delivery_rules:[],proposals:[],events:[],assistant_runs:[],reference_images:[],reference_searches:[],drafts:[],research_runs:[{id:'run1',project:p,mode:'reference',task:'Winter and scarf',created,result:JSON.stringify(result)}],trash:[]};
const settle=async()=>{for(let n=0;n<8;n++)await new Promise(r=>setTimeout(r,0));};
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/?widget=references',runScripts:'outside-only'}),w=dom.window,q=s=>w.document.querySelector(s);w.scrollTo=()=>{};
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};w.HTMLDialogElement.prototype.close=function(){this.open=false;};
 let change;const ctx={project:p,language:'en',owner:'',revision:0},calls=[],opened=[];
 const emit=()=>change(JSON.stringify(ctx));
 w.artflowNative={changed:{connect:fn=>change=fn},context:fn=>fn(JSON.stringify(ctx)),acquire:fn=>{if(ctx.owner&&ctx.owner!=='references')return fn(false);ctx.owner='references';emit();fn(true);},release:()=>{ctx.owner='';emit();},selectProject:(id,fn)=>{ctx.project=id;emit();fn(true);},setLanguage:lang=>{ctx.language=lang;emit();},openPanel:kind=>opened.push(kind)};
 w.fetch=async(url,options)=>{
  if(options){const data=JSON.parse(options.body);calls.push({url,data});if(url==='/api/reference-save-candidate')fixture.reference_images.push({...source,id:'saved1',project:p,platform:'pinterest',thumbnail:'',created});return {ok:true,json:async()=>({status:'completed'})};}
  return {ok:true,json:async()=>structuredClone(fixture)};
 };
 w.eval(fs.readFileSync('static/app.js','utf8')+'\n'+fs.readFileSync('static/widget-shell.js','utf8'));await settle();
 assert.equal(w.document.body.dataset.activeView,'references');assert(!q('#image-candidates').hidden);assert(q('#widget-saved-references').hidden);
 assert.equal(q('#image-candidates').querySelectorAll('.reference-group').length,2);assert.equal(q('#image-candidates').querySelectorAll('img').length,2);
 q('#image-candidates .image-button').click();assert(q('#image-dialog').open);assert.equal(q('#image-dialog-preview').src,source.preview_url);q('#close-image').click();assert(!q('#image-dialog').open);
 const save=[...q('#image-candidates').querySelectorAll('button')].find(b=>b.textContent==='Save to this project');save.click();await settle();
 assert.deepEqual(calls[0],{url:'/api/reference-save-candidate',data:{project:p,language:'en',run_id:'run1',source_id:'S1'}});
 q('#widget-saved-tab').click();assert(!q('#widget-saved-references').hidden);assert(q('#image-candidates').hidden);assert.equal(q('#image-results img').src,source.preview_url);
 q('#reference-filter').value='pixiv';q('#reference-filter').dispatchEvent(new w.Event('change'));assert(!q('#image-results img'));q('#reference-filter').value='all';q('#reference-filter').dispatchEvent(new w.Event('change'));
 await w.eval('refresh()');assert(!q('#widget-saved-references').hidden,'Polling preserves saved tab');
 fixture.research_runs.push({...fixture.research_runs[0],id:'run2'});await w.eval('refresh()');assert(!q('#image-candidates').hidden,'New chat research switches to new results');
 q('#image-query').value='Scarf textures';q('#image-search-form').dispatchEvent(new w.Event('submit',{cancelable:true}));await settle();
 const search=calls.find(c=>c.url==='/api/research');assert.equal(search.data.text,'Scarf textures');assert.equal(search.data.preference,'preferred');assert.equal(search.data.image_discovery,true);
 ctx.owner='chat';emit();await settle();const before=calls.length;q('#image-search-form').dispatchEvent(new w.Event('submit',{cancelable:true}));await settle();assert.equal(calls.length,before);ctx.owner='';emit();await settle();
 ctx.language='zh';emit();await settle();assert.equal(q('#widget-results-tab').textContent,'搜索结果');assert.match(q('#widget-saved-tab').textContent,/已收藏参考/);
 ctx.project=other;emit();await settle();assert.equal(q('#image-results').querySelectorAll('img').length,0);assert.equal(q('#image-candidates').querySelectorAll('img').length,0);
 ctx.project=p;emit();await settle();assert.equal(q('#image-candidates').querySelectorAll('img').length,2);
 w.eval("showView('notes')");assert.deepEqual(opened,['notes']);assert.equal(w.document.body.dataset.activeView,'references');
 assert(!calls.some(c=>c.url==='/api/approve'||c.url==='/api/preview'));dom.window.close();
 console.log('PASS: reference window groups, image zoom, explicit save, platform filtering, chat synchronization, direct AI search, busy lock, bilingual UI and project isolation.');
})().catch(e=>{console.error(e);process.exitCode=1;});
