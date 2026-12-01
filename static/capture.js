// Normal-browser handoff. Nothing is saved until the user chooses Import selected.
let pendingCapture=null,captureSelection=new Set(),captureProject='';
function parseCapture(value){
 if(typeof value==='string'){
  if(value.length>256*1024)throw Error(t('采集文件过大，最多 256 KB。'));
  try{value=JSON.parse(value);}catch{throw Error(t('采集内容无效，请重新采集或选择扩展导出的 JSON 文件。'));}
 }
 if(!value||value.format!=='artflow-reference-capture'||value.version!==1||!Array.isArray(value.items)||value.items.length<1||value.items.length>48)throw Error(t('请选择 ArtFlow 采集扩展导出的参考文件。'));
 if(Object.keys(value).some(k=>!['format','version','items','page_url','query'].includes(k)))throw Error(t('采集文件包含不支持的字段。'));
 if(value.query!==undefined&&(typeof value.query!=='string'||value.query.length>250))throw Error(t('采集内容无效，请重新采集或选择扩展导出的 JSON 文件。'));
 const items=[],seen=new Set();
 for(const row of value.items){
  try{
   if(!row||typeof row!=='object'||Object.keys(row).some(k=>!['url','preview_url','title'].includes(k))||typeof row.url!=='string'||typeof row.preview_url!=='string'||(row.title!==undefined&&typeof row.title!=='string')||(row.title||'').length>250||row.url.length>2048||row.preview_url.length>2048)throw Error();
   const source=new URL(row.url),image=new URL(row.preview_url);
   const platform=['www.pinterest.com','pinterest.com'].includes(source.hostname)?'pinterest':['www.pixiv.net','pixiv.net'].includes(source.hostname)?'pixiv':null;
   const match=source.pathname.match(platform==='pinterest'?/^\/pin\/(\d+)\/?$/:/^(?:\/en)?\/artworks\/(\d+)\/?$/);
   if(!platform||!match||source.protocol!=='https:'||source.username||source.password||source.port||image.protocol!=='https:'||image.username||image.password||image.port||!image.hostname.endsWith(platform==='pinterest'?'.pinimg.com':'.pximg.net'))throw Error();
   const url=platform==='pinterest'?'https://www.pinterest.com/pin/'+match[1]+'/':'https://www.pixiv.net/artworks/'+match[1];
   if(!seen.has(url)){seen.add(url);items.push({url,preview_url:image.href,title:row.title||''});}
  }catch{throw Error(t('采集文件中的图片记录无效。'));}
 }
 return {format:'artflow-reference-capture',version:1,query:value.query||'',items};
}
function acceptCapture(value){
 const parsed=parseCapture(value);pendingCapture=parsed;captureSelection=new Set(parsed.items.map(x=>x.url));captureProject=current||'';
 showView('references');if(state)renderCapturePreview();
 if(state&&!state.projects.length)message(t('请先创建一个项目，再导入参考图片。'),true);
}
function consumeCaptureFragment(){
 if(!location.hash.startsWith('#capture='))return;
 const raw=location.hash.slice(9);
 history.replaceState(null,'',location.pathname+location.search);
 try{if(raw.length>768*1024)throw Error(t('采集文件过大，最多 256 KB。'));acceptCapture(decodeURIComponent(raw));}
 catch(e){message(e instanceof URIError?t('采集内容无效，请重新采集或选择扩展导出的 JSON 文件。'):e.message,true);}
}
function updateCaptureCount(){
 if(!pendingCapture)return;
 $('#capture-status').textContent=t('已选 {count} / {total} 张参考图片。',{count:captureSelection.size,total:pendingCapture.items.length});
 $('#capture-save').disabled=busy||!captureSelection.size||!captureProject;
}
function renderCapturePreview(){
 const panel=$('#capture-panel');panel.hidden=!pendingCapture;if(!pendingCapture||!state)return;
 const select=$('#capture-project');select.replaceChildren();
 if(!state.projects.some(p=>p.id===captureProject))captureProject=current||state.projects[0]?.id||'';
 for(const p of state.projects){const option=el('option',p.name);option.value=p.id;select.append(option);}select.value=captureProject;
 const grid=$('#capture-cards');grid.replaceChildren();
 for(const source of pendingCapture.items){
  const card=el('article',undefined,'reference-card capture-card'),label=el('label'),check=el('input');
  check.type='checkbox';check.checked=captureSelection.has(source.url);check.setAttribute('aria-label',t('收藏此参考：')+(source.title||t('未命名参考')));
  check.onchange=()=>{check.checked?captureSelection.add(source.url):captureSelection.delete(source.url);updateCaptureCount();};
  label.append(check,el('span',source.title||t('未命名参考')));card.append(label);
  const button=el('button',undefined,'image-button');button.type='button';button.setAttribute('aria-label',t('放大图片：')+(source.title||t('未命名参考')));
  const img=el('img');img.src=source.preview_url;img.alt=source.title||t('参考图片');img.loading='lazy';img.referrerPolicy='no-referrer';
  img.onerror=()=>button.replaceWith(el('p',t('图片暂不可用，请查看原始来源'),'preview-missing'));
  button.append(img);button.onclick=()=>openImage(source);card.append(button);
  const link=el('a',t('查看原始来源 ↗'),'source-link');link.href=source.url;link.target='_blank';link.rel='noopener noreferrer';card.append(link);grid.append(card);
 }
 updateCaptureCount();
}
function setupCaptureControls(){
 $('#capture-project').onchange=e=>{captureProject=e.target.value;updateCaptureCount();};
 $('#capture-all').onclick=()=>{if(!pendingCapture)return;captureSelection=new Set(pendingCapture.items.map(x=>x.url));renderCapturePreview();};
 $('#capture-none').onclick=()=>{captureSelection.clear();renderCapturePreview();};
 $('#capture-cancel').onclick=()=>{pendingCapture=null;captureSelection.clear();renderCapturePreview();message(t('已取消导入，没有保存图片。'));};
 $('#capture-save').onclick=async()=>{
  if(busy||!pendingCapture)return;
  if(!captureSelection.size||!captureProject)return message(t('请先选择目标项目和至少一张图片。'),true);
  const project=captureProject,capture={...pendingCapture,items:pendingCapture.items.filter(x=>captureSelection.has(x.url))};
  $('#capture-status').textContent=t('正在导入参考图片……');
  const result=await act('reference-batch',{project,capture});
  if(result){pendingCapture=null;captureSelection.clear();current=project;render();message(t('已保存 {count} 张参考图片，重复来源已合并。',{count:result.count}));}
  else updateCaptureCount();
 };
 $('#capture-file').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{if(file.size>256*1024)throw Error(t('采集文件过大，最多 256 KB。'));acceptCapture(await file.text());$('#capture-file-error').textContent='';}
  catch(error){$('#capture-file-error').textContent=error.message;message(error.message,true);}finally{e.target.value='';}
 };
 window.addEventListener('hashchange',consumeCaptureFragment);
}

async function importLocalReferences(files){
 if(busy||!current)return;
 const project=current;
 for(const file of files){
  if(!['image/png','image/jpeg','image/webp'].includes(file.type)||file.size>3*1024*1024){message(t('请选择不超过 3 MB 的 PNG、JPEG 或 WebP 图片。'),true);continue;}
  const image=await new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(reader.result.split(',')[1]);reader.onerror=reject;reader.readAsDataURL(file);});
  await act('reference-local',{project,image,title:file.name||'Reference'});
 }
}
function setupSimpleReferences(){
 $('#reference-local-files').onchange=e=>{importLocalReferences(Array.from(e.target.files));e.target.value='';};
 const view=$('#view-references');
 view.addEventListener('dragover',e=>{if(e.dataTransfer.types.includes('Files'))e.preventDefault();});
 view.addEventListener('drop',e=>{if(e.dataTransfer.files.length){e.preventDefault();importLocalReferences(Array.from(e.dataTransfer.files));}});
 document.addEventListener('paste',e=>{
  if(view.hidden||/INPUT|TEXTAREA/.test(e.target.tagName)||e.target.isContentEditable)return;
  const files=Array.from(e.clipboardData.files);if(files.length){e.preventDefault();importLocalReferences(files);return;}
  const text=e.clipboardData.getData('text/plain').trim();
  if(/^https:\/\/(www\.)?(pinterest\.com\/pin\/|pixiv\.net\/(en\/)?artworks\/)/.test(text)){$('#reference-url').value=text;e.preventDefault();}
 });
}
