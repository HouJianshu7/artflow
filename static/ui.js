const workspaceDrafts=new Map(),noteStates=new Map(),chatUploads=new Map();
const widgetKind=['chat','notes','versions','references'].includes(new URLSearchParams(location.search).get('widget'))?new URLSearchParams(location.search).get('widget'):'';
let pendingChat=null,chatForceBottom=true,lastChatRequest=null,lastDeletedNote=null;
const launchContext=new URLSearchParams(location.hash.startsWith('#view=')?location.hash.slice(1):'');
let state, current = launchContext.get('project')||localStorage.getItem('artflow-project'), busy = false, renderedProject = null;
const $ = s => document.querySelector(s);
const labels = {todo:'待办',idea:'想法',decision:'已决定',reference:'参考备注'};
const statuses = {pending:'等待审批',approved:'已批准 · 已打包',rejected:'已拒绝',stale:'已过期 · 请重新预览'};
const actions = {project_trashed:'项目移入回收站',project_restored:'项目已恢复',note_trashed:'备忘移入回收站',note_restored:'备忘已恢复',project_created:'创建项目',note_added:'保存备忘',todo_updated:'更新待办',file_uploaded:'上传文件',preview_created:'创建交付预览',rejected:'拒绝方案',approved_and_packaged:'批准并完成打包',version_labeled:'保存版本信息',rules_confirmed:'确认交付规格',export_checked:'检查导出文件',reference_images_saved:'保存参考图片'};
function el(tag, text, cls){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;}
let lastNotice=null,dialogSource=null,noticeTimer;
function message(text,error=false){lastNotice={text,error};$('#notice').textContent=systemText(text);$('#notice').className=error?'error':'';clearTimeout(noticeTimer);if(!error)noticeTimer=setTimeout(()=>{$('#notice').textContent='';lastNotice=null;},4500);}
function date(s){return new Date(s).toLocaleString(language==='en'?'en-US':'zh-CN');}
async function refresh(){const r=await fetch('/api/state');if(!r.ok)throw Error(t('无法读取项目记录。'));state=await r.json();if(!state.projects.some(p=>p.id===current))current=state.projects[0]?.id;render();}
// Only retry a request explicitly rejected before execution. Network failures,
// other 403 responses and business failures must never trigger mutation retries.
async function postAction(action,data){
 if(window.desktopUI)await window.desktopUI.acquire();
 const body=JSON.stringify(data);
 for(let attempt=0;attempt<2;attempt++){
  const response=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-ArtFlow-Token':state.token},body});
  const result=await response.json();
  if(response.ok)return result;
  if(response.status===403&&result.code==='session_expired'){
   if(attempt)throw Error(t('服务连接已变化，请刷新页面后重试。'));
   const fresh=await fetch('/api/state',{cache:'no-store'});
   if(!fresh.ok)throw Error(t('无法更新服务连接，请刷新页面后重试。'));
   const snapshot=await fresh.json();
   if(typeof snapshot.token!=='string'||!snapshot.token)throw Error(t('无法更新服务连接，请刷新页面后重试。'));
   // Do not render here: preserve drafts, chosen files, project and approval form.
   state.token=snapshot.token;
   continue;
  }
  if(response.status===403)throw Error(t('此页面的访问来源未获允许，请从本机工作台地址打开应用。'));
  throw Error(result.error||t('操作失败，请重试。'));
 }
}
async function act(action,data={}){if(busy)return;busy=true;setBusy(true);try{const result=await postAction(action,{project:current,language,...data});if(action==='project'||action==='restore-project'){current=result.id;if(window.desktopUI)await window.desktopUI.selectProject(current);}await refresh();if(action==='preview')showView('approvals');if(action==='spec-draft')showView('delivery');if(action==='confirm-setup')fillSpecs((state.delivery_rules||[]).find(r=>r.project===current));message(action==='chat'?(result.status==='error'?t('助手暂不可用，请查看下方回复。'):t('助手已处理，请查看回复。')):({'trash-project':t('项目已移到回收站，可随时恢复。'),'restore-project':t('项目已恢复。'),'trash-note':t('备忘已移到回收站，可随时恢复。'),'restore-note':t('备忘已恢复。'),note:t('备忘已保存，下次仍会保留。'),upload:t('文件已保存，原件不会被覆盖。'),preview:t('请核对下方方案，再批准打包。'),approve:t('交付包已生成，可以下载。'),reject:t('已拒绝，没有生成交付包。')}[action]||result.message||t('已保存。')),result.status==='error');return result;}catch(e){message(e.message,true);}finally{busy=false;setBusy(false);}}
function render(){
 renderTrash();$('#delete-project').hidden=!state.projects.some(p=>p.id===current);
 localStorage.setItem('artflow-project',current||'');$('#projects').replaceChildren();
 for(const p of state.projects){const b=el('button',p.name,p.id===current?'active':'');b.onclick=()=>{if(busy)return;if(window.desktopUI){window.desktopUI.selectProject(p.id);return;}current=p.id;$('#description').value='';render();};$('#projects').append(b);}
 const project=state.projects.find(p=>p.id===current);$('#empty').hidden=!!project;$('#workspace').hidden=!project;if(!project){renderCapturePreview();$('#title').textContent=t('开始一个作品项目');$('#subtitle').textContent=t('记录现在的想法，下次从这里继续。');return;}
 if(renderedProject!==current){saveWorkspaceDrafts(renderedProject);renderedProject=current;$('#description').value='';$('#note-form').reset();$('#chat-form').reset();fillSpecs((state.delivery_rules||[]).find(r=>r.project===current));$('#spec-draft-evidence').replaceChildren();$('#description-brief').value='';$('#image-search-form').reset();$('#reference-import-form').reset();restoreWorkspaceDrafts();} $('#title').textContent=project.name;showView(activeView,false); $('#provider-notice').textContent=state.provider==='ollama'?t(' 聊天路由由本机 Ollama 处理；研究、草稿与交付规划仍使用 ChatGPT。'):t(' 你的消息通过已登录的 Codex 客户端发送给 ChatGPT；作品文件不会发送。');
 const notes=state.notes.filter(n=>n.project===current),files=state.files.filter(f=>f.project===current),todos=notes.filter(n=>n.kind==='todo'&&!n.done);
 $('#subtitle').textContent=t('{todos} 项未完成待办 · {files} 个保存文件 · 记录自动持久保存',{todos:todos.length,files:files.length});
 renderConversation(notes);
 const rule=(state.delivery_rules||[]).find(r=>r.project===current); $('#rules-status').textContent=rule?t('已确认规格：')+JSON.stringify(JSON.parse(rule.requirements)):t('尚未确认交付规格；当前可按预览打包。'); $('#resume').replaceChildren();
 if(todos.length){const list=el('ul',undefined,'resume-list');todos.forEach(n=>list.append(el('li',n.body)));$('#resume').append(list);}else $('#resume').append(el('p',t('目前没有未完成待办。随手记下下次想做的事。'),'muted'));
 const decision=notes.filter(n=>n.kind==='decision').at(-1);if(decision)$('#resume').append(el('p',t('最近决定：')+decision.body,'description'));
 renderNotes();
 const previous=new Set([...document.querySelectorAll('#files input:checked')].map(n=>n.value));$('#files').replaceChildren();
 for(const f of files){const row=el('div',undefined,'entry'),label=el('label'),c=el('input');c.type='checkbox';c.value=f.id;c.checked=previous.has(f.id);label.append(c,el('span',f.name));row.append(label,el('small',`${(f.size/1024).toFixed(1)} KB · SHA-256 ${f.sha256.slice(0,12)}…`));const version=(state.versions||[]).find(v=>v.id===f.id);if(version)row.append(el('p',version.label+' · '+version.remark,'muted'));const versionForm=el('details');versionForm.append(el('summary',t('标记版本与修改备注')));const vlabel=el('input');vlabel.placeholder=t('如：配色稿 v2');vlabel.value=version?.label||'';const parent=el('select');const empty=el('option',t('不关联前一版本'));empty.value='';parent.append(empty);for(const old of files.filter(x=>x.created<f.created)){const option=el('option',old.name);option.value=old.id;parent.append(option);}parent.value=version?.parent_id||'';const remark=el('textarea');remark.placeholder=t('你自己记录的修改内容');remark.value=version?.remark||'';const saveVersion=el('button',t('保存版本标记'),'secondary');saveVersion.onclick=()=>act('version',{id:f.id,label:vlabel.value,parent_id:parent.value,remark:remark.value});versionForm.append(vlabel,parent,remark,saveVersion);row.append(versionForm);const check=el('button',t('检查导出'),'secondary');check.onclick=()=>{act('check',{id:f.id,requirements:readSpecs()});};row.append(check);const latest=(state.checks||[]).filter(c=>c.file_id===f.id).at(-1);if(latest){const report=JSON.parse(latest.result);row.append(el('p',({pass:t('规格检查通过'),fail:t('规格不符'),invalid:t('文件无效'),unsupported:t('暂不支持')})[report.status]+(report.facts?' · '+report.facts.width+' × '+report.facts.height+' · '+report.facts.format:''),'muted'));report.issues.forEach(issue=>row.append(el('p',deliveryIssueText(issue),'warning')));}$('#files').append(row);}
 $('#proposals').replaceChildren();const proposals=state.proposals.filter(p=>p.project===current).reverse();
 if(!proposals.length)$('#proposals').append(el('p',t('勾选文件并生成预览后，在这里核对和审批。'),'muted'));
 for(const p of proposals)$('#proposals').append(proposalCard(p));
 $('#research-results').replaceChildren();$('#reference-evidence').replaceChildren();
 for(const run of (state.research_runs||[]).filter(r=>r.project===current).slice(-5).reverse()){
  const result=JSON.parse(run.result),row=el('div',undefined,'proposal');row.append(el('h3',run.task),el('small',date(run.created)+' · '+({completed:t('研究完成（请核对引用）'),partial:t('部分参考要素已找到图片'),incomplete:t('证据不足'),error:t('研究中断')})[result.status]));
  if(run.mode==='reference')row.append(referenceGallery(result));
  for(const f of result.findings){const item=el('details',undefined,'entry');item.append(el('summary',f.claim),el('p',f.purpose,'muted'),el('blockquote',f.quote));const link=el('a',f.source_id+t(' · 查看原始来源'));link.href=f.url;link.target='_blank';link.rel='noopener noreferrer';item.append(link);row.append(item);}
  result.unknowns.forEach(u=>row.append(el('p',systemText(u),'warning')));if(run.mode==='submission'){const b=el('button',t('整理为待确认交付清单'),'secondary');b.onclick=()=>act('spec-draft',{source_id:run.id});row.append(b);}
  const details=el('details');details.append(el('summary',t('检索过程与来源')));for(const t of result.trace){details.append(el('p',(t.action||'error')+'：'+(t.reason||t.error_type||'')+(t.error?' · '+t.error:''),'muted'));}row.append(details);$(run.mode==='reference'?'#reference-evidence':'#research-results').append(row);
 }
 $('#description-drafts').replaceChildren();for(const draft of (state.drafts||[]).filter(d=>d.project===current).slice(-8).reverse()){const result=JSON.parse(draft.result),row=el('div',undefined,'entry');row.append(el('small',date(draft.created)+' · '+(draft.kind==='spec'?t('投稿规格草稿'):t('作品说明草稿'))));if(result.status==='error'){row.append(el('p',result.unknowns.map(systemText).join(language==='en'?'; ':'；'),'warning'));}else if(draft.kind==='description'){row.append(el('p',result.draft,'description'));const use=el('button',t('填入说明，继续审阅'),'secondary');use.onclick=()=>{$('#description').value=result.draft;message(t('草稿已填入，尚未生成交付方案。'));};row.append(use);}else{row.append(el('p',t('提取规格：')+JSON.stringify(result.requirements),'muted'));result.checklist.forEach(t=>row.append(el('p',t,'description')));const use=el('button',t('载入规格并核对来源'),'secondary');use.onclick=()=>{fillSpecs({requirements:JSON.stringify(result.requirements),source_id:draft.source_id});$('#spec-draft-evidence').replaceChildren();for(const r of result.rules){$('#spec-draft-evidence').append(el('p',r.field+' = '+r.value+' ['+r.source_id+']','muted'),el('blockquote',r.quote));}result.checklist.forEach(t=>$('#spec-draft-evidence').append(el('p',systemText(t),'warning')));showView('delivery');$('#spec-panel').open=true;message(t('已载入待确认规格。请核对原始研究来源，编辑后勾选确认并保存。'));};row.append(use);}if(result.unknowns)result.unknowns.forEach(t=>row.append(el('p',systemText(t),'warning')));$('#description-drafts').append(row);}
 renderReferenceBoard();renderImageCandidates();renderCapturePreview();
 $('#events').replaceChildren();state.events.filter(e=>e.project===current).reverse().slice(0,30).forEach(e=>$('#events').append(el('p',date(e.created)+' · '+(actions[e.action]?t(actions[e.action]):e.action),'muted')));
}
$('#new-project').onsubmit=async e=>{e.preventDefault();if(await act('project',{name:new FormData(e.target).get('name')}))e.target.reset();};
$('#note-form').onsubmit=async e=>{e.preventDefault();if(busy)return;const result=await act('note',Object.fromEntries(new FormData(e.target)));if(result){e.target.reset();const ui=noteUI();ui.selected=result.id||state.notes.filter(n=>n.project===current).at(-1)?.id;ui.creating=false;ui.query='';ui.kind='all';$('#note-search').value='';renderNotes();}};
$('#upload').onchange=async e=>{const f=e.target.files[0];if(!f)return;if(f.size>15*1024*1024||!f.size){message(t('请选择非空且不超过 15 MB 的文件。'),true);e.target.value='';return;}try{const bytes=new Uint8Array(await f.arrayBuffer());let s='';for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));await act('upload',{name:f.name,content:btoa(s)});}catch(err){message(err.message,true);}e.target.value='';};
$('#preview').onclick=()=>act('preview',{files:[...document.querySelectorAll('#files input:checked')].map(n=>n.value),description:$('#description').value});
setupWorkspaceUI();


$('#research-form').onsubmit=async e=>{e.preventDefault();if(busy)return;$('#research-progress').textContent=t('正在检索并检查来源，可能需要几分钟……');await act('research',Object.fromEntries(new FormData(e.target)));$('#research-progress').textContent='';};

const specIds={width:'spec-width',height:'spec-height',min_width:'spec-min-width',max_width:'spec-max-width',min_height:'spec-min-height',max_height:'spec-max-height',max_bytes:'spec-max-bytes',format:'spec-format',alpha:'spec-alpha'};
function readSpecs(){const r={};for(const [key,id] of Object.entries(specIds)){const v=$('#'+id).value;if(v)r[key]=['format','alpha'].includes(key)?v:Number(v);}return r;}
function fillSpecs(rule){const r=rule?JSON.parse(rule.requirements):{};for(const [key,id] of Object.entries(specIds))$('#'+id).value=r[key]??'';$('#spec-source').value=rule?.source_id||'';$('#rules-confirm').checked=false;}
$('#save-rules').onclick=async()=>{if(!$('#rules-confirm').checked)return message(t('请先确认规格。'),true);await act('rules',{requirements:readSpecs(),source_id:$('#spec-source').value,confirmed:true});$('#rules-confirm').checked=false;};
$('#draft-description').onclick=async()=>{message(t('正在根据你提供的事实起草说明，请稍候……'));await act('description-draft',{brief:$('#description-brief').value});};

function safeImage(url){
 try{const p=new URL(url,location.origin),q=p.searchParams,keys=[...q.keys()];
 const pixiv=p.hostname==='embed.pixiv.net'&&p.pathname==='/artwork.php'&&!p.hash&&url.length<=2048&&keys.length===new Set(keys).size&&keys.every(k=>['illust_id','mdate'].includes(k))&&/^[1-9][0-9]{0,19}$/.test(q.get('illust_id')||'')&&(!q.has('mdate')||/^[0-9]{1,20}$/.test(q.get('mdate')));
 return (p.origin===location.origin&&/^\/reference-image\/[a-f0-9]{64}$/.test(p.pathname))||(p.protocol==='https:'&&!p.username&&!p.password&&(!p.port||p.port==='443')&&(/\.(pinimg\.com|pximg\.net|wikimedia\.org)$/.test(p.hostname)||pixiv));}catch{return false;}
}
function updateImageCaption(source){$('#image-dialog-caption').textContent=t('来源：')+(source.platform==='local'?t('本地参考图片'):new URL(source.url).hostname)+t(' · 参考预览不代表转载授权');}
function openImage(source){
 dialogSource=source;
 const preview=source.thumbnail?'/reference-image/'+source.thumbnail:source.preview_url;
 if(!safeImage(preview))return;
 $('#image-dialog-title').textContent=source.title||source.preview_title||t('参考图片');
 updateImageCaption(source);
 $('#image-dialog-source').href=source.url;
 const image=$('#image-dialog-preview');image.hidden=false;$('#image-dialog-error').hidden=true;
 image.onerror=()=>{image.hidden=true;$('#image-dialog-error').hidden=false;};image.src=preview;
 image.alt=source.title||source.preview_title||t('参考图片');$('#image-dialog').showModal();
}
function imageCard(source){
 const card=el('article',undefined,'reference-card'),title=source.preview_title||source.title||t('未命名参考');
 let parsed;try{parsed=new URL(source.url,location.origin);if(parsed.protocol!=='https:'&&!(source.platform==='local'&&parsed.origin===location.origin&&safeImage(source.url)))return card;}catch{return card;}
 const preview=source.thumbnail?'/reference-image/'+source.thumbnail:source.preview_url;
 const missing=el('div',t('图片暂不可用，请查看原始来源'),'preview-missing');
 if(safeImage(preview)){
  const button=el('button',undefined,'image-button');button.type='button';button.setAttribute('aria-label',t('放大图片：')+title);
  const img=el('img');img.src=preview;img.alt=title;img.loading='lazy';img.referrerPolicy='no-referrer';
  img.onerror=()=>{button.replaceWith(missing);};button.append(img);button.onclick=()=>openImage(source);card.append(button);
 }else card.append(missing);
 card.append(el('h4',title));
 const link=el('a',(source.platform==='local'?t('本地参考图片'):parsed.hostname)+' ↗','source-link');link.href=source.url;link.target='_blank';link.rel='noopener noreferrer';card.append(link);
 const note=el('button',t('记下参考点'),'text-button');note.type='button';note.onclick=()=>{if(widgetKind==='chat'){$('#chat-text').value=t('请保存一条参考备注：')+title+'\n'+source.url;resizeComposer();$('#chat-text').focus();return;}showView('notes');noteUI().creating=true;renderNotes();$('#note-form [name=kind]').value='reference';$('#note-form [name=body]').value=t('参考：')+title+t('\n来源：')+source.url+t('\n想记住的：');$('#note-form [name=body]').focus();};card.append(note);
 return card;
}
function referenceGallery(result){
 const grid=el('div',undefined,'reference-grid');
 for(const source of Object.values(result.sources||{}))grid.append(imageCard(source));
 return grid;
}
if(new URLSearchParams(location.search).get('compact')==='1'){document.body.classList.add('compact');$('#companion').textContent=t('打开完整工作台');}
$('#companion').onclick=()=>{const compact=!document.body.classList.contains('compact');const w=window.open(compact?'/?compact=1':'/','artflow-'+(compact?'companion':'workspace'),compact?'popup,width=440,height=800,resizable=yes,scrollbars=yes':'');if(!w)message(t('浏览器阻止了小窗，请允许本站弹窗。'),true);};


const viewNames={overview:'继续创作',notes:'创作备忘',references:'图片参考',submission:'投稿要求',delivery:'交付准备',approvals:'审批与归档',history:'操作记录',versions:'作品版本'};
let activeView=widgetKind?({chat:'overview',notes:'notes',versions:'versions',references:'references'})[widgetKind]:launchContext.get('view')||localStorage.getItem('artflow-view')||'overview';
function showView(view,scroll=true){
 if(widgetKind){const own=({chat:'overview',notes:'notes',versions:'versions',references:'references'})[widgetKind];if(view!==own&&scroll){window.desktopUI?.navigate(view);return;}view=own;}
 activeView=Object.hasOwn(viewNames,view)||view==='versions'?view:'overview';if(!widgetKind)localStorage.setItem('artflow-view',activeView);
 document.querySelectorAll('[data-view]').forEach(n=>n.hidden=n.dataset.view!==activeView);
 document.querySelectorAll('[data-view-target]').forEach(b=>{const active=b.dataset.viewTarget===activeView;b.classList.toggle('active',active);if(active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');});
 document.body.dataset.activeView=activeView;$('#view-label').textContent=t(viewNames[activeView]);if(scroll)window.scrollTo({top:0,behavior:'instant'});
}
function setBusy(value,remote=false){
 if(!remote)window.desktopUI?.localBusy(value);
 document.querySelectorAll('button,input[type=checkbox],input[type=file]').forEach(n=>{
  if(n.matches('[data-view-target],#companion,#close-image,.image-button,.text-button:not(#disconnect-references),#chat-latest,#note-filters button,#new-note,.note-select,#note-show-completed'))return;
  if(value&&!n.disabled){n.dataset.busyDisabled='1';n.disabled=true;}
  if(!value&&n.dataset.busyDisabled){n.disabled=false;delete n.dataset.busyDisabled;}
 });
 $('#workspace').setAttribute('aria-busy',String(value));
 if(widgetKind)document.querySelectorAll('#widget-project,#widget-new-project input,#widget-new-project button').forEach(n=>n.disabled=value);
}
function renderReferenceBoard(){
 const container=$('#image-results');container.replaceChildren();
 const filter=$('#reference-filter').value;
 const cards=(state.reference_images||[]).filter(r=>r.project===current&&(filter==='all'||r.platform===filter)).reverse();
 if(!cards.length)container.append(el('p',filter==='all'?t('还没有收藏。让助手检索后，点击候选图片上的收藏按钮。'):t('此项目还没有该平台的参考图片。'),'empty-board'));
 else{const grid=el('div',undefined,'reference-grid');cards.forEach(c=>grid.append(imageCard(c)));container.append(grid);}
 const status=$('#image-search-status');status.replaceChildren();
 const last=(state.reference_searches||[]).filter(r=>r.project===current&&((JSON.parse(r.result).method==='browser-import')||JSON.parse(r.result).count>0)).at(-1);
 if(last){const result=JSON.parse(last.result);status.append(el('p',(result.method==='browser-import'?t('从浏览器导入')+' · ':t('最近搜索：'))+last.query+t(' · 找到 ')+result.count+t(' 张参考图片'),'muted'));result.issues.forEach(issue=>status.append(el('p',deliveryIssueText(issue),'warning')));}
}
document.querySelectorAll('[data-view-target]').forEach(b=>b.onclick=()=>showView(b.dataset.viewTarget));
$('#close-image').onclick=()=>$('#image-dialog').close();
$('#reference-filter').onchange=renderReferenceBoard;
document.querySelectorAll('[data-connect]').forEach(b=>b.onclick=async()=>{if(busy)return;message(t('正在打开独立浏览器……'));await act('reference-browser',{operation:'open',platform:b.dataset.connect});});
$('#disconnect-references').onclick=()=>act('reference-browser',{operation:'close'});
$('#image-search-form').onsubmit=async e=>{
 e.preventDefault();if(busy)return;
 const form=new FormData(e.target);
 $('#image-progress').textContent=t('助手正在规划检索、调整关键词并读取来源，可能需要几分钟……');
 const result=await act('research',{text:form.get('query'),preference:form.get('preference'),mode:'reference',image_discovery:true});
 $('#image-progress').textContent='';
 if(result)message(t('检索已结束，请查看候选图片和来源限制。'),result.status==='error');
};
$('#reference-import-form').onsubmit=async e=>{e.preventDefault();if(busy)return;$('#image-progress').textContent=t('正在获取作品预览……');const result=await act('reference-import',Object.fromEntries(new FormData(e.target)));$('#image-progress').textContent='';if(result){e.target.reset();message(t('图片参考已添加。'));}};
$('#reference-research-form').onsubmit=async e=>{e.preventDefault();if(busy)return;$('#reference-research-progress').textContent=t('正在检索并核对原文……');await act('research',Object.fromEntries(new FormData(e.target)));$('#reference-research-progress').textContent='';};
localizeStatic();
$('#language').onchange=e=>switchLanguage(e.target.value);
window.addEventListener('storage',e=>{if(e.key==='artflow-language')switchLanguage(e.newValue);});
$('#companion').textContent=t(document.body.classList.contains('compact')?'打开完整工作台':'打开伴随小窗');
showView(activeView,false);
setupCaptureControls();
setupSimpleReferences();
consumeCaptureFragment();
refresh().catch(e=>message(t('连接失败，请确认本地服务已启动。')+e.message,true));

function renderImageCandidates(){
 const area=$('#image-candidates');area.replaceChildren();
 const run=(state.research_runs||[]).filter(r=>r.project===current&&r.mode==='reference'&&JSON.parse(r.result).image_discovery).at(-1);
 if(!run){area.append(el('p',t('输入需求后，助手会在这里展示候选图片。'),'muted'));return;}
 drawImageCandidates(area,run);
}
function drawImageCandidates(area,run){
 const result=JSON.parse(run.result);area.append(el('h3',t('候选图片 · 选择收藏')),el('p',run.task,'muted'));
 if(result.element_search)area.append(el('p',t('按要素分别找参考：每组只对应一个参考用途，不要求同一张图包含所有元素。'),'muted'));
 const groups=result.element_search?(result.groups||[]):[{source_ids:Object.keys(result.sources||{}),unknowns:[]}];let total=0;
 for(const group of groups){
  const section=el('section',undefined,'reference-group');
  if(group.label)section.append(el('h4',group.label),el('p',group.purpose,'muted'));
  const grid=el('div',undefined,'reference-grid');let count=0;
  for(const sid of group.source_ids){
   const source=result.sources[sid];if(!source||(!source.read&&source.preview_origin!=='search_index')||!source.preview_url||!safeImage(source.preview_url))continue;
   const host=new URL(source.url).hostname;
   if(!['pinterest.com','www.pinterest.com','pixiv.net','www.pixiv.net','commons.wikimedia.org'].includes(host))continue;
   count++;total++;const card=imageCard(source);
   if(group.label)card.append(el('p',t('参考要素：{label}',{label:group.label}),'tag'));
   if(source.preview_origin==='search_index')card.append(el('p',t('搜索索引预览，原作品页面信息仍需核对。'),'muted'));
   card.append(el('p',host==='commons.wikimedia.org'?t('其他公开来源 · Wikimedia Commons'):host,'tag'));
   const finding=(result.findings||[]).find(f=>f.source_id===sid);if(finding)card.append(el('p',finding.purpose,'muted'));
   const saved=state.reference_images.some(r=>r.project===current&&r.url===source.url);
   const save=el('button',saved?t('已收藏'):t('收藏到当前项目'));save.disabled=saved;
   save.onclick=()=>act('reference-save-candidate',{run_id:run.id,source_id:sid});card.append(save);grid.append(card);
  }
  section.append(grid);
  if(group.label&&!count&&!(group.unknowns||[]).length)section.append(el('p',t('这一组暂无可展示的图片，其他组的结果仍可使用。'),'warning'));
  (group.unknowns||[]).forEach(w=>section.append(el('p',systemText(w),'muted')));
  area.append(section);
 }
 if(!total&&!result.element_search)area.append(el('p',t('这次未找到可展示的图片。可补充描述后重试；已有收藏不会受影响。'),'warning'));
 (result.unknowns||[]).forEach(w=>area.append(el('p',systemText(w),'warning')));
 const details=el('details');details.append(el('summary',t('检索过程与来源')));
 for(const step of result.trace||[]){details.append(el('p',(step.group_label?'['+step.group_label+'] ':'')+(step.action||'error')+' · '+(step.query||step.source_id||'')+' · '+(step.reason||step.error_type||'')+(step.error?' · '+step.error:'')));for(const d of step.search_diagnostics||[])details.append(el('p',d.provider+' · '+d.domain+' · '+d.raw_count+' → '+d.accepted_count+' · '+d.status+(d.error?' · '+d.error:'')+(d.limitations?' · '+d.limitations:''),'muted'));}
 area.append(details);
}

function renderTrash(){
 const list=$('#trash-list');list.replaceChildren();
 if(!(state.trash||[]).length){list.append(el('p',t('回收站为空。'),'muted'));return;}
 for(const item of state.trash){const row=el('div',undefined,'trash-entry');row.append(el('small',t(item.kind==='project'?'项目':'备忘')+' · '+item.project_name),el('p',item.label));const restore=el('button',t('恢复'),'secondary');restore.type='button';restore.onclick=()=>act(item.kind==='project'?'restore-project':'restore-note',{project:item.project,id:item.id});row.append(restore);list.append(row);}
}
$('#delete-project').onclick=()=>{if(current)act('trash-project');};

function renderConversation(notes){
 renderChatAttachments();
 const scroller=$('#chat-scroll'),oldTop=scroller.scrollTop,atBottom=scroller.scrollHeight-scroller.clientHeight-oldTop<80;
 $('#chat-history').replaceChildren();
 for(const run of (state.assistant_runs||[]).filter(r=>r.project===current)){
  const result=JSON.parse(run.result),row=el('div',undefined,'chat-turn');
  if(!result.system_event)row.append(el('p',run.user_text,'chat-user'));const answer=el('div',undefined,'chat-answer');answer.append(el('small',t('创作助手'),'chat-role'),el('p',assistantReply(result),'chat-reply'));row.append(answer);
  for(const f of result.attachments||[]){answer.append(el('p','📎 '+f.name+' · '+(f.size/1024).toFixed(1)+' KB · '+f.id.slice(0,8),'attachment-receipt'));}
  if(result.setup_id&&result.tool!=='setup_confirmed'){const draft=(state.delivery_setups||[]).find(d=>d.id===result.setup_id&&d.project===current);if(draft)answer.append(setupCard(draft));}
  if(result.proposal_id){const proposal=state.proposals.find(p=>p.id===result.proposal_id&&p.project===current);if(proposal)answer.append(proposalCard(proposal));}
  else if(result.delivery){const card=el('section',undefined,'delivery-plan');card.append(el('h3',t('交付准备结果')));appendDeliveryDetails(card,result.delivery,result.delivery.requirements);if(result.delivery.description)card.append(el('p',result.delivery.description,'description'));(result.delivery.issues||[]).forEach(issue=>card.append(el('p',deliveryIssueText(issue),'warning')));const open=el('button',t('打开交付准备'),'secondary');open.onclick=()=>showView('delivery');card.append(open);answer.append(card);}
  const details=el('details'),summary=el('summary',t('记录依据与执行信息'));details.append(summary);
  if(result.delivery)for(const step of result.delivery.trace||[])details.append(el('p',t('交付阶段：')+t(({plan:'规划文件与说明',check:'检查文件',await_human_approval:'等待人工审批',repair:'根据检查重新规划',repair_stopped:'自动调整已停止'})[step.stage]||step.stage),'muted'));
  details.append(el('small',result.system_event?date(run.created)+' · '+t('应用执行结果'):`${date(run.created)} · ${result.model||t('所选模型')} · ${(result.latency_ms/1000).toFixed(1)} ${t('秒')} · ${result.status}`));
  (result.sources||[]).forEach((n,i)=>details.append(el('p','['+(i+1)+'] '+t('备忘 {id}：{body}',{id:n.id.slice(0,8),body:n.body}),'muted')));
  if(result.context_limited)answer.append(el('p',t('备忘较多，本次只使用了部分近期记录。请提供关键词或直接打开备忘查看。'),'warning'));
  if(result.research_id){const research=(state.research_runs||[]).find(r=>r.id===result.research_id&&r.project===current);if(research)drawImageCandidates(answer,research);}
  if(result.draft){answer.append(el('p',result.draft,'description'));const use=el('button',t('审阅并用于交付说明'),'secondary');use.onclick=()=>{if(widgetKind==='chat'){const request=t('请使用以下说明准备交付方案，检查后等待我审批：')+'\n'+result.draft;if(request.length<=2000){$('#chat-text').value=request;resizeComposer();$('#chat-text').focus();}else{window.artflowNative?.openPanel('workspace:delivery');message(t('说明较长，请在完整工作台审阅并使用该草稿。'));}return;}showView('delivery');$('#description').value=result.draft;message(t('草稿已填入，尚未生成交付方案。'));};answer.append(use);}
  (result.unknowns||[]).forEach(w=>answer.append(el('p',systemText(w),'warning')));
  for(const n of result.candidates||[]){const live=notes.find(x=>x.id===n.id);if(!live||live.done)continue;const b=el('button',t('确认完成：')+n.body,'secondary');b.onclick=()=>act('complete',{id:n.id});answer.append(b);}
  if(result.tool==='remember'&&(result.sources||[]).length){const saved=el('button',t('查看已保存备忘'),'secondary');saved.onclick=()=>{noteUI().selected=result.sources[0].id;noteUI().creating=false;noteUI().kind='all';noteUI().query='';noteUI().completed=true;renderNotes();showView('notes');};answer.append(saved);}
  answer.append(details);$('#chat-history').append(row);
 }

 const sessionRow=(state.session_plans||[]).filter(p=>p.project===current).at(-1);
 if(sessionRow)$('#chat-history').append(sessionCard(JSON.parse(sessionRow.state)));
 renderChatPending();
 const hasMessages=$('#chat-history').children.length>0;
 if(!hasMessages){const empty=el('div',undefined,'chat-empty');empty.append(el('h3',t('今天想从哪里开始？')),el('p',t('记下待办，找些参考，或接着上次的想法聊。')));$('#chat-history').append(empty);}
 $('#chat-form .chat-shortcuts').open=!hasMessages;
 if(atBottom||chatForceBottom){scroller.scrollTop=scroller.scrollHeight;chatForceBottom=false;$('#chat-latest').hidden=true;}else{scroller.scrollTop=oldTop;$('#chat-latest').hidden=false;}
}

function noteUI(){
 if(!noteStates.has(current))noteStates.set(current,{kind:'all',query:'',completed:false,selected:null,creating:false});
 return noteStates.get(current);
}
function saveWorkspaceDrafts(project){
 if(project)workspaceDrafts.set(project,{chat:$('#chat-text').value,body:$('#note-form [name=body]').value,kind:$('#note-form [name=kind]').value});
}
function restoreWorkspaceDrafts(){
 const draft=workspaceDrafts.get(current);
 $('#chat-text').value=draft?.chat||'';$('#note-form [name=body]').value=draft?.body||'';$('#note-form [name=kind]').value=draft?.kind||'todo';
 chatForceBottom=true;resizeComposer();
}
function resizeComposer(){const input=$('#chat-text');input.style.height='auto';input.style.height=Math.min(160,Math.max(56,input.scrollHeight))+'px';}
function renderChatPending(){
 if(!pendingChat||pendingChat.project!==current)return;
 const runs=(state.assistant_runs||[]).filter(r=>r.project===current);
 if(runs.length>pendingChat.count)return;
 const row=el('div',undefined,'chat-turn chat-pending');row.append(el('p',pendingChat.text,'chat-user'));
 const answer=el('div',undefined,'chat-answer');answer.append(el('small',t('创作助手'),'chat-role'),el('p',t('正在结合项目记录处理；找图可能需要几分钟……'),'chat-reply'));row.append(answer);$('#chat-history').append(row);
}
function renderNotes(){
 const ui=noteUI(),all=state.notes.filter(n=>n.project===current);
 $('#note-search').value=ui.query;$('#note-show-completed').checked=ui.completed;
 $('#note-filters').replaceChildren();
 for(const [kind,label] of Object.entries({all:'全部备忘',...labels})){
  const count=all.filter(n=>(kind==='all'||n.kind===kind)&&(ui.completed||!n.done)).length;
  const button=el('button',t(label)+' · '+count,ui.kind===kind?'active':'secondary');button.type='button';button.dataset.kind=kind;button.setAttribute('aria-pressed',String(ui.kind===kind));
  button.onclick=()=>{ui.kind=kind;ui.creating=false;renderNotes();};$('#note-filters').append(button);
 }
 const visible=all.filter(n=>(ui.kind==='all'||n.kind===ui.kind)&&(ui.completed||!n.done)&&n.body.toLocaleLowerCase().includes(ui.query.trim().toLocaleLowerCase())).reverse();
 if(!visible.some(n=>n.id===ui.selected))ui.selected=visible[0]?.id||null;
 $('#note-count').textContent=t('{count} 条备忘',{count:visible.length});$('#notes').replaceChildren();
 $('#notes-empty').hidden=!!visible.length;$('#notes-empty').textContent=t(all.length?'没有匹配的备忘，试试其他分类或关键词。':'还没有备忘，记下第一个想法吧。');
 for(const n of visible){
  const row=el('div',undefined,'note-list-row'+(n.id===ui.selected&&!ui.creating?' selected':''));
  if(n.kind==='todo'){const checkbox=el('input');checkbox.type='checkbox';checkbox.checked=!!n.done;checkbox.setAttribute('aria-label',t('完成状态：')+n.body);checkbox.onchange=()=>act('toggle',{id:n.id});row.append(checkbox);}
  const select=el('button',undefined,'note-select');select.type='button';select.setAttribute('aria-pressed',String(n.id===ui.selected&&!ui.creating));
  select.append(el('span',n.body.split('\n')[0],n.done?'note-title done':'note-title'));if(n.body.includes('\n'))select.append(el('span',n.body.split('\n').slice(1).join('\n'),'note-excerpt'));select.append(el('small',t(labels[n.kind])+' · '+date(n.created)));
  select.onclick=()=>{ui.selected=n.id;ui.creating=false;renderNotes();if(window.innerWidth<=760||document.body.classList.contains('compact'))$('#note-detail').scrollIntoView?.({block:'nearest',behavior:'smooth'});};row.append(select);$('#notes').append(row);
 }
 const selected=all.find(n=>n.id===ui.selected),detail=$('#note-detail');detail.replaceChildren();
 $('#note-editor').hidden=!ui.creating&&!!selected;detail.hidden=ui.creating||!selected;
 $('#close-note-editor').hidden=!selected;
 if(selected){
  const head=el('div',undefined,'section-head');head.append(el('span',t(labels[selected.kind]),'note-kind'));
  const menu=el('details',undefined,'note-menu');menu.append(el('summary',t('更多操作')));
  const remove=el('button',t('删除备忘'),'text-button');remove.type='button';
  remove.onclick=async()=>{if(busy)return;const result=await act('trash-note',{id:selected.id});if(result){lastDeletedNote={project:current,id:selected.id};renderNoteUndo();}};
  menu.append(remove);head.append(menu);detail.append(head,el('small',date(selected.created)),el('p',selected.body,'note-body'));
  if(selected.kind==='todo'){const label=el('label',undefined,'note-completion'),checkbox=el('input');checkbox.type='checkbox';checkbox.checked=!!selected.done;checkbox.onchange=()=>act('toggle',{id:selected.id});label.append(checkbox,el('span',t(selected.done?'已完成':'标记为已完成')));detail.append(label);}
 }else if(!ui.creating){detail.hidden=false;detail.append(el('p',t('选择一条备忘查看全文，或新建备忘。'),'muted'));}
 renderNoteUndo();if(busy)setBusy(true);
}
function renderNoteUndo(){
 const area=$('#note-undo');area.replaceChildren();
 if(!lastDeletedNote||lastDeletedNote.project!==current||!(state.trash||[]).some(n=>n.kind==='note'&&n.id===lastDeletedNote.id))return;
 area.append(el('span',t('备忘已移入回收站。')));const undo=el('button',t('撤销删除'),'text-button');undo.type='button';
 undo.onclick=async()=>{if(busy)return;const result=await act('restore-note',{id:lastDeletedNote.id});if(result){lastDeletedNote=null;renderNotes();}};area.append(undo);
}
function setupWorkspaceUI(){
 let narrow=null;const fitNavigation=()=>{const next=window.innerWidth<=760||new URLSearchParams(location.search).get('compact')==='1';if(next!==narrow){$('#project-controls').open=!next;narrow=next;}};fitNavigation();window.addEventListener('resize',fitNavigation);
 $('#new-note').onclick=()=>{noteUI().creating=true;renderNotes();$('#note-form [name=body]').focus();};
 $('#close-note-editor').onclick=()=>{noteUI().creating=false;renderNotes();};
 $('#note-search').oninput=e=>{noteUI().query=e.target.value;noteUI().creating=false;renderNotes();};
 $('#note-show-completed').onchange=e=>{noteUI().completed=e.target.checked;renderNotes();};
 $('#chat-latest').onclick=()=>{$('#chat-scroll').scrollTop=$('#chat-scroll').scrollHeight;$('#chat-latest').hidden=true;};
 $('#chat-scroll').onscroll=()=>{const n=$('#chat-scroll');$('#chat-latest').hidden=n.scrollHeight-n.clientHeight-n.scrollTop<80;};
 $('#chat-text').oninput=resizeComposer;
 $('#chat-text').onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();if(!busy)$('#chat-form').requestSubmit();}};
 $('#chat-attach').onclick=()=>{if(!busy)$('#chat-files').click();};
 $('#chat-files').onchange=e=>{queueChatFiles([...e.target.files]);e.target.value='';};
 $('#chat-form').ondragover=e=>{if(e.dataTransfer?.types?.includes('Files'))e.preventDefault();};
 $('#chat-form').ondrop=e=>{if(e.dataTransfer?.files?.length){e.preventDefault();queueChatFiles([...e.dataTransfer.files]);}};
 $('#chat-form').onsubmit=sendChatWithAttachments;
 document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>{if(busy)return;$('#chat-text').value=b.dataset.prompt;resizeComposer();$('#chat-form').requestSubmit();});
}

function appendDeliveryDetails(area,delivery,requirements,proposalStatus){
 if(requirements&&Object.keys(requirements).length)area.append(el('p',t('已确认规格：')+JSON.stringify(requirements),'muted'));
 for(const r of delivery.reasons||[]){const f=state.files.find(f=>f.id===r.file_id&&f.project===current);area.append(el('p',t('选择理由：')+(f?.name||r.file_id)+' — '+r.reason,'muted'));}
 for(const check of delivery.checks||[]){
  const names={pass:'规格检查通过',fail:'规格不符',invalid:'文件无效',unsupported:'暂不支持',unchecked:'仅校验文件完整性'};
  area.append(el('p',check.name+' · '+t(names[check.status]||check.status)+(check.facts?' · '+check.facts.width+' × '+check.facts.height+' · '+check.facts.format:''),'delivery-check'));
  for(const issue of check.issues||[])area.append(el('p',deliveryIssueText(issue),'warning'));
 }
 if((delivery.warnings||[]).length){const reminders=el('details',undefined,'planning-reminders');reminders.open=!proposalStatus||proposalStatus==='pending';reminders.append(el('summary',t('规划阶段的提醒（以当前检查和审批状态为准）')));for(const warning of delivery.warnings)reminders.append(el('p',systemText(warning),'warning'));area.append(reminders);}
 if((delivery.attempts||[]).length){const attempts=el('details',undefined,'delivery-attempts');attempts.append(el('summary',t('交付检查与调整记录')));delivery.attempts.forEach((a,i)=>{attempts.append(el('h4',t('第 {n} 次检查',{n:i+1})));for(const f of a.files||[])attempts.append(el('p',f.name));for(const r of a.selection.reasons||[])attempts.append(el('p',r.reason,'muted'));for(const c of a.checks||[])attempts.append(el('p',c.name+' · '+t(({pass:'规格检查通过',fail:'规格不符',invalid:'文件无效',unsupported:'暂不支持',unchecked:'仅校验文件完整性'})[c.status]||c.status)+(c.facts?' · '+c.facts.width+' × '+c.facts.height:'')));for(const issue of a.issues||[])attempts.append(el('p',deliveryIssueText(issue),'warning'));});for(const entry of delivery.trace||[])if(entry.stage==='repair_stopped')attempts.append(el('p',t('自动调整已停止：')+systemText(entry.reason),'warning'));area.append(attempts);}
}

function sessionCard(plan){
 const card=el('section',undefined,'session-plan');card.dataset.planId=plan.id;
 const names={ready:'可执行下一步',paused:'已暂停 · 中断点已保存',waiting_human:'等待你完成',needs_input:'需要补充信息',blocked:'已停止 · 请调整计划',running:'执行尚未确认 · 请核对结果',planning:'规划尚未确认',interrupted:'执行中断 · 请核对结果',completed:'本轮步骤已处理',pending:'待处理',failed:'未完成'};
 card.append(el('h3',t('本轮创作事务')),el('p',t(names[plan.status]||plan.status),'tag'),el('p',t('计划生成时的安排：')+plan.summary,'description'));
 if(plan.question)card.append(el('p',plan.question,'warning'));
 const list=el('ol',undefined,'session-steps');
 for(const step of plan.steps){const row=el('li');row.append(el('strong',step.title),el('small',t(({recall:'检索备忘',search_images:'找参考图',describe:'生成说明草稿',human:'由你亲自处理'})[step.tool])+' · '+t(names[step.status]||step.status)));list.append(row);}card.append(list);
 const buttons=el('div',undefined,'actions');
 const control=(label,operation,confirmed=false)=>{const b=el('button',t(label),operation==='pause_session'?'secondary':'');b.type='button';b.dataset.sessionAction=operation;b.onclick=async()=>{if(busy)return;chatForceBottom=true;$('#chat-progress').textContent=t('正在执行计划，完成后会保存结果…');await act('session-action',{id:plan.id,step_id:plan.steps[0]?.id||'',operation,confirmed,request_id:crypto.randomUUID()});$('#chat-progress').textContent='';};buttons.append(b);};
 if(plan.status==='waiting_human')control('这一步我已完成','complete_session_step',true);
 else if(!['completed','blocked','needs_input'].includes(plan.status))control(plan.status==='paused'?'继续已保存的计划':'执行下一步','continue_session');
 if(!['paused','completed','blocked','needs_input'].includes(plan.status))control('暂停并保存','pause_session');
 const revise=el('button',t('调整计划'),'secondary');revise.type='button';revise.onclick=()=>{$('#chat-text').value=t('调整当前事务计划：');resizeComposer();$('#chat-text').focus();};buttons.append(revise);card.append(buttons);
 card.append(el('p',t('每次处理一步；失败时最多调整两次。绘画和备忘完成状态不会自动改变。'),'muted'));
 if(plan.completed.length){const done=el('details');done.open=true;done.append(el('summary',t('已处理步骤与结果')));for(const step of plan.completed){done.append(el('h4',step.title),el('p',t(step.confirmed_by==='human'?'由你确认完成':'工具已返回结果，内容仍需审阅'),'muted'));appendSessionOutcome(done,step.outcome);}card.append(done);}
 if(plan.attempts.length||plan.trace.length){const history=el('details');history.append(el('summary',t('计划调整与未解决事项')));for(const attempt of plan.attempts){history.append(el('p',attempt.step.title+' · '+t(attempt.outcome.ok?'工具成功':'工具未完成'),'muted'));if(!attempt.outcome.ok)appendSessionOutcome(history,attempt.outcome);}for(const entry of plan.trace){if(entry.plan)history.append(el('p',t(entry.stage==='repair'?'根据实际失败调整：':'计划安排：')+entry.plan.summary,'muted'));else if(entry.error_type)history.append(el('p',t('执行中断：')+entry.error_type,'warning'));}card.append(history);}
 return card;
}
function appendSessionOutcome(area,outcome){
 if(!outcome)return;
 for(const n of outcome.sources||[])area.append(el('p',n.body,'description'));
 if(outcome.draft)area.append(el('p',outcome.draft,'description'));
 if(outcome.research_id){const run=(state.research_runs||[]).find(r=>r.id===outcome.research_id&&r.project===current);if(run)drawImageCandidates(area,run);}
 (outcome.unknowns||[]).forEach(s=>area.append(el('p',s,'warning')));
 if(outcome.error_type)area.append(el('p',t('执行中断：')+outcome.error_type,'warning'));
}

function proposalCard(p){const m=JSON.parse(p.manifest),row=el('div',undefined,'proposal');row.append(el('h3',t(statuses[p.status])),el('small',date(p.created)+' · '+p.id.slice(0,8)),el('p',t('目标：本机 packages/')+p.id+'.zip','muted'));const ul=el('ul');m.files.forEach((f,i)=>ul.append(el('li',`artwork/${String(i+1).padStart(2,'0')}_${f.name} · ${f.size} ${t('字节')} · ${f.sha256.slice(0,12)}…`)));ul.append(el('li',t('manifest.json（文件清单）')),el('li',t('作品说明.txt')));row.append(ul,el('p',m.description||t('（未填写作品说明）'),'description'));
 if(m.agent){row.classList.add('agent-proposal');row.append(el('p',t('助手提出方案 · 人工审批后执行'),'tag'));appendDeliveryDetails(row,m.agent,m.requirements,p.status);}
 if(m.open_todos.length)row.append(el('p',t('预览时尚未完成：\n')+m.open_todos.map(t=>'• '+t).join('\n'),'warning'));
 if(p.status==='pending'){row.append(el('p',t('此方案已固定。修改文件选择或说明后，请重新生成预览；备忘或上传变化会使方案过期。'),'muted'));const label=el('label'),check=el('input');check.type='checkbox';label.append(check,document.createTextNode(t(' 我已核对以上文件、说明及未完成待办，允许按此方案打包。')));row.append(label);const buttons=el('div',undefined,'actions'),approve=el('button',t('批准并打包')),reject=el('button',t('拒绝'),'danger');approve.onclick=()=>{if(!check.checked)return message(t('请先勾选确认，未确认不会打包。'),true);act('approve',{id:p.id,confirmed:true});};reject.onclick=()=>act('reject',{id:p.id});buttons.append(approve,reject);row.append(buttons);}
 if(p.status==='approved'){const a=el('a',t('下载交付 ZIP'),'download');a.href='/download/'+p.id;row.append(a);}if(m.agent&&p.status!=='approved'){const revise=el('button',t('修改交付方案'),'secondary');revise.type='button';revise.onclick=()=>{showView('overview');$('#chat-text').value=t('请重新准备交付方案，修改要求：');resizeComposer();$('#chat-text').focus();};row.append(revise);}
 return row;}

function deliveryIssueText(issue){const text=String(issue),pos=text.indexOf(': ');return pos<0?systemText(text):text.slice(0,pos+2)+text.slice(pos+2).split('; ').map(systemText).join('; ');}

function uploadQueue(){if(!chatUploads.has(current))chatUploads.set(current,[]);return chatUploads.get(current);}
function queueChatFiles(files){
 if(busy||!current)return;
 if(uploadQueue().length+files.length>20)return message(t('每次最多添加 20 个附件。'),true);
 if(files.some(f=>!f.size||f.size>15*1024*1024))return message(t('请选择非空且不超过 15 MB 的文件。'),true);
 files.forEach(file=>uploadQueue().push({file,id:crypto.randomUUID(),file_id:null}));renderChatAttachments();
}
function renderChatAttachments(){
 const area=$('#chat-attachments');if(!area)return;area.replaceChildren();
 const entries=chatUploads.get(current)||[];area.hidden=!entries.length;
 for(const entry of entries){const row=el('div',undefined,'attachment-chip');row.append(el('span',entry.file.name+' · '+(entry.file.size/1024).toFixed(1)+' KB'),el('small',t(entry.file_id?'已上传，重试不会重复保存':'待发送 · 文件内容仅存本机')));const remove=el('button',t('移除附件'),'text-button');remove.type='button';remove.onclick=()=>{if(busy)return;const q=uploadQueue();q.splice(q.indexOf(entry),1);renderChatAttachments();};row.append(remove);area.append(row);}
}
async function sendChatWithAttachments(e){
 e.preventDefault();if(busy)return;const text=$('#chat-text').value.trim(),project=current,entries=uploadQueue();if(!text&&!entries.length)return;
 busy=true;setBusy(true);$('#chat-text').readOnly=true;chatForceBottom=true;let result,failed=false;
 try{
  for(const entry of entries){
   if(entry.file_id)continue;
   $('#chat-progress').textContent=t('正在上传附件：')+entry.file.name;
   const bytes=new Uint8Array(await entry.file.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
   const uploaded=await postAction('chat-upload',{project,language,name:entry.file.name,content:btoa(binary),request_id:entry.id});entry.file_id=uploaded.file_id;renderChatAttachments();
  }
  if(entries.length)await refresh();
  if(text){
   const ids=entries.map(x=>x.file_id),signature=JSON.stringify(ids);
   if(!lastChatRequest||lastChatRequest.project!==project||lastChatRequest.text!==text||lastChatRequest.attachments!==signature)lastChatRequest={project,text,attachments:signature,id:crypto.randomUUID()};
   pendingChat={project,text,count:(state.assistant_runs||[]).filter(r=>r.project===project).length};$('#chat-progress').textContent=t('正在处理…');renderConversation(state.notes.filter(n=>n.project===current));
   result=await postAction('chat',{project,language,text,attachment_ids:ids,request_id:lastChatRequest.id});
   lastChatRequest=null;failed=result.status==='error';
  }
  if(!failed){chatUploads.set(project,[]);$('#chat-text').value='';}
  await refresh();message(failed?t('助手暂不可用，请查看下方回复。'):t(text?'助手已处理，请查看回复。':'附件已保存，可以继续说明版本和交付要求。'),failed);
 }catch(err){failed=true;message(err.message,true);try{await refresh();}catch{}}
 finally{
  busy=false;setBusy(false);pendingChat=null;$('#chat-text').readOnly=false;
  $('#chat-progress').textContent=failed?t('未完成发送或处理，原文已保留，可重试。'):'';
  renderConversation(state.notes.filter(n=>n.project===current));resizeComposer();if(activeView==='overview')$('#chat-text').focus({preventScroll:true});
 }
}
function setupCard(row){
 const draft=JSON.parse(row.payload),card=el('section',undefined,'delivery-setup');card.dataset.setupId=row.id;
 const labels={pending:'等待确认版本与规格',confirmed:'设置已确认',stale:'设置草稿已过期',rejected:'未采用这份设置'};
 card.append(el('h3',t(labels[row.status]||row.status)));
 for(const v of draft.versions){const file=el('div',undefined,'setup-version');file.append(el('strong',v.name+' · '+v.file_id.slice(0,8)),el('p',(v.previous?.label||t('未标记版本'))+' → '+v.label),el('p',v.remark,'muted'));card.append(file);}
 if(draft.rule_changes.length){card.append(el('h4',t('确认后的完整规格')));const list=el('ul');for(const [field,value] of Object.entries(draft.requirements))list.append(el('li',requirementText(field,value)));if(!Object.keys(draft.requirements).length)list.append(el('li',t('无技术规格限制，仅做基本有效性检查')));card.append(list);const before=el('details');before.append(el('summary',t('查看规格变化')));for(const c of draft.rule_changes)before.append(el('p',requirementText(c.field,draft.previous_requirements[c.field]??t('未设置'))+' → '+(c.value===''?t('移除此限制'):requirementText(c.field,draft.requirements[c.field]))));card.append(before);}
 if(draft.prepare_after_confirm)card.append(el('p',t('确认后继续：')+draft.delivery_request,'description'));
 for(const warning of draft.warnings)card.append(el('p',warning,'warning'));
 const evidence=el('details');evidence.append(el('summary',t('识别依据 · 你的原话')));for(const item of [...draft.versions,...draft.rule_changes])evidence.append(el('blockquote',item.quote));card.append(evidence);
 if(row.status==='pending'){
  const label=el('label'),check=el('input');check.type='checkbox';check.dataset.setupConsent=row.id;label.append(check,document.createTextNode(t('我已核对版本和规格；确认设置不代表批准打包。')));card.append(label);
  const buttons=el('div',undefined,'actions'),confirm=el('button',t(draft.prepare_after_confirm?'确认并准备交付':'确认保存设置'));confirm.type='button';confirm.dataset.confirmSetup=row.id;
  confirm.onclick=async()=>{if(busy)return;if(!check.checked)return message(t('请先勾选确认版本与规格。'),true);chatForceBottom=true;$('#chat-progress').textContent=t(draft.prepare_after_confirm?'设置确认后，正在检查并准备交付…':'正在保存设置…');await act('confirm-setup',{id:row.id,confirmed:true});$('#chat-progress').textContent='';};
  const reject=el('button',t('不采用'),'secondary');reject.type='button';reject.onclick=()=>act('cancel-setup',{id:row.id});buttons.append(confirm,reject);card.append(buttons);
 }
 const revise=el('button',t('在聊天中修改设置'),'secondary');revise.type='button';revise.onclick=()=>{$('#chat-text').value=t('调整版本或交付规格：');resizeComposer();$('#chat-text').focus();};card.append(revise);
 if(row.status==='confirmed'){const next=el('button',t('按已确认设置准备交付'),'secondary');next.type='button';next.onclick=()=>{$('#chat-text').value=t('请按当前已确认设置重新准备交付方案，检查后等待我审批。');resizeComposer();$('#chat-text').focus();};card.append(next);}
 return card;
}
function requirementText(field,value){const names={width:'精确宽度',height:'精确高度',min_width:'最小宽度',max_width:'最大宽度',min_height:'最小高度',max_height:'最大高度',max_bytes:'文件大小上限',format:'格式',alpha:'透明通道'};const unit=field.includes('width')||field.includes('height')?' px':field==='max_bytes'?' '+t('字节'):'';const shown=field==='alpha'?t(({required:'必须有透明通道',forbidden:'禁止透明通道'})[value]||value):value;return t(names[field]||field)+': '+shown+unit;}
