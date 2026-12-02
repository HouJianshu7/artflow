const assert=require('node:assert/strict'),fs=require('node:fs');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const source={url:'https://www.pixiv.net/artworks/123',preview_url:'https://embed.pixiv.net/artwork.php?illust_id=123&mdate=456',preview_title:'Original Pixiv title',read:true,preview_origin:'public_page_metadata'};
const result={image_discovery:true,element_search:true,findings:[],sources:{S1:source},groups:[{label:'Snow',purpose:'Landscape',source_ids:['S1'],unknowns:[]}],trace:[],unknowns:[]};
const fixture={token:'t',projects:[{id:'p',name:'Test'}],notes:[],files:[],proposals:[],events:[],checks:[],delivery_rules:[],versions:[],reference_images:[],reference_searches:[],drafts:[],trash:[],assistant_runs:[],session_plans:[],delivery_setups:[],research_runs:[{id:'r',project:'p',mode:'reference',task:'Snow',result:JSON.stringify(result)}]};
const tick=()=>new Promise(r=>setTimeout(r,0));
(async()=>{
 const dom=new JSDOM(fs.readFileSync('static/index.html','utf8'),{url:'http://localhost:8765/',runScripts:'outside-only'}),w=dom.window,calls=[];w.scrollTo=()=>{};
 w.HTMLDialogElement.prototype.showModal=function(){this.open=true;};
 w.fetch=async(url,options)=>{if(options)calls.push({url,data:JSON.parse(options.body)});return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{status:'completed'}};};
 w.eval(fs.readFileSync('static/app.js','utf8'));await tick();await tick();
 assert(w.safeImage(source.preview_url));
 for(const url of [source.preview_url+'&illust_id=123',source.preview_url+'&next=https://evil.test',source.preview_url.replace('artwork.php','other.php'),source.preview_url.replace('embed.pixiv.net','evil.pixiv.net'),source.preview_url.replace('https:','http:'),source.preview_url+'#x'])assert(!w.safeImage(url),url);
 const card=w.document.querySelector('#image-candidates .reference-card');assert(card);assert.equal(card.querySelector('img').src,source.preview_url);
 card.querySelector('.image-button').click();assert(w.document.querySelector('#image-dialog').open);assert.equal(w.document.querySelector('#image-dialog-preview').src,source.preview_url);
 [...card.querySelectorAll('button')].find(b=>b.textContent==='Save to this project').click();await tick();await tick();
 assert.equal(calls.find(c=>c.url==='/api/reference-save-candidate').data.source_id,'S1');
 dom.window.close();console.log('PASS: official Pixiv metadata preview, bounded endpoint, zoom and explicit candidate save.');
})().catch(e=>{console.error(e);process.exitCode=1;});
