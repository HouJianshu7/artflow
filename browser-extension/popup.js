let capture=null,lang=localStorage.getItem('language')==='zh'?'zh':'en',statusKey='loading';
const words={
 heading:['Bring references back','把参考图带回来'],loading:['Reading images on this page…','正在读取当前页图片……'],
 ready:['{count} references ready. Choose which ones to save in ArtFlow.','已找到 {count} 张参考图，到 ArtFlow 中选择要保存的图片。'],
 unsupported:['Open a Pinterest search/Pin or a Pixiv tag/artwork page, then click this extension again.','请打开 Pinterest 搜索／Pin 页或 Pixiv 标签／作品页，再点击扩展。'],
 empty:['No loaded reference images found. Scroll the page to load images, then reopen this extension.','没有找到已加载的参考图片。请滚动页面加载图片，再重新打开扩展。'],
 failed:['Could not read this page. Use a normal Pinterest or Pixiv reference page and reopen the extension.','无法读取当前页。请在普通浏览器打开 Pinterest 或 Pixiv 参考页后重试。'],
 send:['Bring to ArtFlow →','带回 ArtFlow →'],download:['Save reference file (backup)','保存参考文件（备用）'],
 settings:['Local workspace address','本机工作台地址'],address:['ArtFlow URL (loopback only)','ArtFlow 地址（仅限本机）'],
 badAddress:['Use an HTTP localhost or 127.0.0.1 address, for example http://127.0.0.1:8765/.','请填写本机 HTTP 地址，例如 http://127.0.0.1:8765/。'],
 sent:['Opened ArtFlow. Review the images and choose a project there.','已打开 ArtFlow，请在那里选择项目并导入图片。'],
 privacy:['Runs only when you click. Reads reference links, titles and thumbnail URLs; no cookies, passwords, account forms or browsing history.','仅在你点击时运行。只读取参考链接、标题和缩略图地址，不读取 Cookie、密码、账户表单或浏览历史。']};
const text=key=>words[key][lang==='zh'?1:0].replace('{count}',capture?.items.length||0);
function render(){document.documentElement.lang=lang==='zh'?'zh-CN':'en';for(const id of ['heading','send','download','privacy'])document.getElementById(id).textContent=text(id);document.getElementById('status').textContent=text(statusKey);document.getElementById('settings-label').textContent=text('settings');document.getElementById('address-label').textContent=text('address');document.getElementById('language').value=lang;}
function workspaceAddress(value){const u=new URL(value);if(u.protocol!=='http:'||!['127.0.0.1','localhost'].includes(u.hostname)||u.username||u.password||u.pathname!=='/'||u.search||u.hash)throw Error('address');return u.origin+'/';}
document.getElementById('address').value=localStorage.getItem('workspace')||'http://127.0.0.1:8765/';
document.getElementById('language').onchange=e=>{lang=e.target.value;localStorage.setItem('language',lang);render();};
document.getElementById('send').onclick=async()=>{
 if(!capture)return;
 let base;try{base=workspaceAddress(document.getElementById('address').value.trim());}catch{statusKey='badAddress';render();return;}
 try{localStorage.setItem('workspace',base);await chrome.tabs.create({url:base+'#capture='+encodeURIComponent(JSON.stringify(capture))});statusKey='sent';}catch{statusKey='failed';}render();
};
document.getElementById('download').onclick=()=>{
 if(!capture)return;const blob=new Blob([JSON.stringify(capture,null,2)],{type:'application/json'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='artflow-references.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),10000);
};
render();
(async()=>{
 try{
  const [tab]=await chrome.tabs.query({active:true,currentWindow:true});
  // Fail before script injection on Google sign-in, account or unrelated pages.
  const url=new URL(tab?.url||'');
  if(url.protocol!=='https:'||!['pinterest.com','www.pinterest.com','pixiv.net','www.pixiv.net'].includes(url.hostname)){statusKey='unsupported';render();return;}
  const [{result}]=await chrome.scripting.executeScript({target:{tabId:tab.id},func:collectArtFlowReferences});
  if(result?.error){statusKey=result.error;render();return;}
  if(result?.format!=='artflow-reference-capture'||!result.items?.length)throw Error('result');
  capture=result;statusKey='ready';
  for(const item of capture.items.slice(0,12)){const img=document.createElement('img');img.src=item.preview_url;img.alt=item.title||'Reference';img.referrerPolicy='no-referrer';document.getElementById('previews').append(img);}
  document.getElementById('send').disabled=false;document.getElementById('download').disabled=false;
 }catch{statusKey='failed';}render();
})();
