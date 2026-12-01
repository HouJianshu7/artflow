// Runs only after a user invokes the extension on an allowed reference page.
// No forms, account information, cookies, storage or private APIs are read.
function collectArtFlowReferences(){
 const page=new URL(location.href),host=page.hostname;
 const platform=(host==='pinterest.com'||host==='www.pinterest.com')?'pinterest':
  (host==='pixiv.net'||host==='www.pixiv.net')?'pixiv':null;
 const allowed=platform==='pinterest'?/^\/(?:search\/pins\/?|pin\/\d+\/?)$/.test(page.pathname):
  platform==='pixiv'?/^(?:\/en)?\/(?:tags\/[^/]+\/artworks\/?|artworks\/\d+\/?)$/.test(page.pathname):false;
 if(page.protocol!=='https:'||page.port||!allowed)return {error:'unsupported'};
 const items=[],seen=new Set();
 function add(url,preview,title){
  try{
   const source=new URL(url,location.href),image=new URL(preview,location.href);
   const match=source.pathname.match(platform==='pinterest'?/^\/pin\/(\d+)\/?$/:/^(?:\/en)?\/artworks\/(\d+)\/?$/);
   const cdn=platform==='pinterest'?'.pinimg.com':'.pximg.net';
   const sourceHosts=platform==='pinterest'?['pinterest.com','www.pinterest.com']:['pixiv.net','www.pixiv.net'];
   if(!match||source.protocol!=='https:'||source.username||source.password||source.port||!sourceHosts.includes(source.hostname))return;
   if(image.protocol!=='https:'||image.username||image.password||image.port||!image.hostname.endsWith(cdn)||image.href.length>2048)return;
   const canonical=platform==='pinterest'?'https://www.pinterest.com/pin/'+match[1]+'/':'https://www.pixiv.net/artworks/'+match[1];
   if(seen.has(canonical)||items.length>=24)return;
   seen.add(canonical);items.push({url:canonical,preview_url:image.href,title:String(title||'').trim().slice(0,250)});
  }catch{/* Ignore malformed page data. */}
 }
 const selector=platform==='pinterest'?'a[href*="/pin/"]':'a[href*="/artworks/"]';
 for(const a of document.querySelectorAll(selector)){
  const img=a.querySelector('img');if(!img)continue;
  const rect=img.getBoundingClientRect();
  if(rect.width<40||rect.height<40||img.naturalWidth<40||getComputedStyle(img).visibility==='hidden')continue;
  add(a.href,img.currentSrc||img.src,img.alt||a.getAttribute('aria-label')||a.textContent);
 }
 // A specific artwork page may expose its preview through standard metadata.
 if(/\/(?:pin|artworks)\/\d+\/?$/.test(page.pathname)){
  const preview=document.querySelector('meta[property="og:image"]')?.content;
  if(preview)add(page.href,preview,document.querySelector('meta[property="og:title"]')?.content||document.title);
 }
 if(!items.length)return {error:'empty'};
 let query=page.searchParams.get('q')||'';
 if(platform==='pixiv'&&page.pathname.includes('/tags/')){try{query=decodeURIComponent(page.pathname.split('/tags/')[1].split('/')[0]);}catch{}}
 return {format:'artflow-reference-capture',version:1,query:query.slice(0,250),items};
}
