const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const created='2026-11-30T12:00:00Z';
const result={status:'partial',element_search:true,image_discovery:true,findings:[],unknowns:[],trace:[],
 groups:[{id:'G1',label:'Winter scenery',purpose:'Landscape reference',source_ids:[],unknowns:[]},
         {id:'G2',label:'JK uniform',purpose:'Clothing reference',source_ids:['S1'],unknowns:[]},
         {id:'G3',label:'Scarf',purpose:'Accessory reference',source_ids:['S2'],unknowns:[]}],
 sources:{S1:{url:'https://www.pinterest.com/pin/11/',title:'Uniform',preview_url:'https://i.pinimg.com/11.jpg',preview_origin:'search_index'},
          S2:{url:'https://www.pinterest.com/pin/22/',title:'Scarf',preview_url:'https://i.pinimg.com/22.jpg',preview_origin:'search_index'}}};
const fixture={token:'t',provider:'chatgpt',projects:[{id:'p',name:'Test',created}],notes:[],files:[],proposals:[],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],trash:[],
 research_runs:[{id:'r',project:'p',mode:'reference',task:'Winter, uniform, scarf',result:JSON.stringify(result),created}],
 assistant_runs:[{project:'p',user_text:'Find references',created,result:JSON.stringify({conversation_version:2,status:'partial',reply:'Images for two groups.',research_id:'r',sources:[],latency_ms:1})}]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window;w.scrollTo=()=>{};const calls=[];
 w.fetch=async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{ok:true}};};
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();
 for(const root of ['#image-candidates','#chat-history']){
  const groups=[...w.document.querySelectorAll(root+' .reference-group')];assert.equal(groups.length,3);
  assert.match(groups[0].textContent,/Other groups remain useful/);
  assert.equal(groups[0].querySelectorAll('img').length,0);
  assert.equal(groups[1].querySelectorAll('img').length,1);assert.equal(groups[2].querySelectorAll('img').length,1);
  assert.match(groups[1].textContent,/Reference element: JK uniform/);
  assert(!w.document.querySelector(root).textContent.includes('No displayable images this time.'));
 }
 const groups=w.document.querySelectorAll('#chat-history .reference-group');
 [...groups[2].querySelectorAll('button')].find(b=>b.textContent==='Save to this project').click();await tick();await tick();
 const save=JSON.parse(calls.find(c=>c.url==='/api/reference-save-candidate').options.body);
 assert.equal(save.source_id,'S2');assert.equal(save.run_id,'r');
 const language=w.document.querySelector('#language');language.value='zh';language.dispatchEvent(new w.Event('change'));
 assert.match(w.document.querySelector('#image-candidates').textContent,/参考要素：JK uniform/);
 dom.window.close();console.log('PASS: separate groups, partial success, image labels, correct saved source, chat parity and bilingual labels.');
})().catch(e=>{console.error(e);process.exitCode=1;});
