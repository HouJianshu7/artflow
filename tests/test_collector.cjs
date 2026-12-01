const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {JSDOM}=require('../build/i18n-check/node_modules/jsdom');
const root=path.resolve(__dirname,'..');
const collector=fs.readFileSync(path.join(root,'browser-extension/collector.js'),'utf8');
function collect(url,html){
 const dom=new JSDOM(html,{url,runScripts:'outside-only'}),w=dom.window;
 for(const img of w.document.querySelectorAll('img')){img.getBoundingClientRect=()=>({width:200,height:300});Object.defineProperty(img,'naturalWidth',{value:200});}
 w.eval(collector);const result=JSON.parse(JSON.stringify(w.collectArtFlowReferences()));dom.window.close();return result;
}
const pin='<a href="/pin/123/"><img src="https://i.pinimg.com/236x/a.jpg" alt="Rain"></a>';
let r=collect('https://www.pinterest.com/search/pins/?q=rain',pin+pin+'<a href="https://evil.test/pin/99/"><img src="https://i.pinimg.com/evil.jpg"></a>');
assert.equal(r.items.length,1);assert.equal(r.items[0].url,'https://www.pinterest.com/pin/123/');assert.equal(r.query,'rain');
assert.deepEqual(collect('https://accounts.google.com/',pin),{error:'unsupported'});
assert.deepEqual(collect('https://www.pinterest.com/settings/',pin),{error:'unsupported'});
assert.deepEqual(collect('https://www.pinterest.com/search/pins/?q=rain','<a href="/pin/123/"><img src="http://localhost/image"></a>'),{error:'empty'});
r=collect('https://www.pixiv.net/tags/rain/artworks','<a href="/artworks/456"><img src="https://i.pximg.net/c/250x250/a.jpg" alt="Rain"></a><a href="https://pixiv.com/artworks/999"><img src="https://i.pximg.net/b.jpg"></a>');
assert.equal(r.items.length,1);assert.equal(r.items[0].url,'https://www.pixiv.net/artworks/456');
// Integration: fragment -> review -> language switch -> explicit scoped import.
const capture={format:'artflow-reference-capture',version:1,query:'rain',items:[{url:'https://www.pinterest.com/pin/123/',preview_url:'https://i.pinimg.com/236x/a.jpg',title:'<script>not executable</script>'}]};
const html=fs.readFileSync(path.join(root,'static/index.html'),'utf8'),script=fs.readFileSync(path.join(root,'static/app.js'),'utf8');
const fixture={projects:[{id:'p',name:'Project A'},{id:'q',name:'Project B'}],notes:[],files:[],proposals:[],events:[],assistant_runs:[],checks:[],research_runs:[],delivery_rules:[],drafts:[],versions:[],reference_images:[],reference_searches:[],token:'test'};
const tick=()=>new Promise(resolve=>setTimeout(resolve,0));
(async()=>{
 const dom=new JSDOM(html,{url:'http://localhost:8765/#capture='+encodeURIComponent(JSON.stringify(capture)),runScripts:'outside-only'}),w=dom.window,calls=[];w.scrollTo=()=>{};
 w.fetch=async(url,options)=>{calls.push({url,options});return {ok:true,json:async()=>url==='/api/state'?structuredClone(fixture):{count:1,issues:[]}};};
 w.eval(script);await tick();
 const q=s=>w.document.querySelector(s);
 assert.equal(w.location.hash,'','Payload is removed from the address immediately');
 assert.equal(q('#capture-panel').hidden,false);
 assert.equal(q('#view-references').hidden,false);
 assert.equal(q('#capture-cards script'),null,'Captured titles must remain text');
 assert.equal(calls.filter(c=>c.options).length,0,'Opening a capture must not save it automatically');
 q('#capture-none').click();assert.equal(q('#capture-save').disabled,true);
 q('#capture-all').click();assert.equal(q('#capture-save').disabled,false);
 q('#capture-project').value='q';q('#capture-project').dispatchEvent(new w.Event('change'));
 q('#language').value='zh';q('#language').dispatchEvent(new w.Event('change'));
 assert.equal(q('#capture-project').value,'q');assert.equal(q('#capture-cards input').checked,true);
 q('#capture-save').click();await tick();await tick();
 const posted=JSON.parse(calls.find(c=>c.url==='/api/reference-batch').options.body);
 assert.equal(posted.project,'q');assert.deepEqual(posted.capture,capture);
 assert.equal(q('#capture-panel').hidden,true);
 assert.equal(q('#title').textContent,'Project B');
 assert.throws(()=>w.eval("parseCapture({format:'artflow-reference-capture',version:1,items:[{url:'https://www.pinterest.com/pin/1/',preview_url:'https://localhost/x'}]})"));
 dom.window.close();console.log('PASS: supported reference pages, domain filtering, deduplication, fragment review, safe titles, locale switch and explicit project-scoped import.');
})().catch(e=>{console.error(e);process.exitCode=1;});
