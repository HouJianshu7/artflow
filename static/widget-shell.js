/* Optional component UI. Window controls cannot approve business actions. */
(()=>{
 if(!widgetKind)return;
 document.body.classList.add('desktop-widget');document.body.dataset.widget=widgetKind;
 const names={chat:'创作助手',notes:'创作备忘',versions:'作品版本',references:'图片参考'};
 let bridge=null,context={project:'',language:'en',owner:'',revision:0},localWorking=false,connected=false,applying=false,polling=false,lastSignature='';
 const head=el('div',undefined,'widget-header'),projects=el('select');projects.id='widget-project';projects.setAttribute('aria-label',t('切换作品项目'));
 const manage=el('button',t('新建项目'),'secondary');manage.type='button';
 const locale=$('#language');head.append(projects,locale,manage);
 const navigation=el('nav',undefined,'widget-navigation');navigation.setAttribute('aria-label',t('组件入口'));
 const buttons={};for(const [kind,name] of Object.entries(names)){const b=el('button',t(name),'secondary');b.type='button';b.onclick=()=>open(kind);buttons[kind]=b;navigation.append(b);}
 const full=el('button',t('完整工作台'),'text-button');full.type='button';full.onclick=()=>open('workspace');navigation.append(full);
 const form=el('form');form.id='widget-new-project';form.hidden=true;const input=el('input');input.required=true;input.maxLength=120;input.setAttribute('aria-label',t('新作品名称'));input.placeholder=t('新作品名称');const create=el('button',t('创建项目'));form.append(input,create);
 const connection=el('p',t('正在连接桌面组件…'),'widget-connection');connection.setAttribute('role','status');
 const main=$('main');main.prepend(head,navigation,form,connection);
 if(widgetKind==='notes'){
  const shell=$('#view-notes .notes-shell'),controls=el('details',undefined,'widget-note-tools'),label=el('summary');label.dataset.i18n='筛选、搜索与新建';label.textContent=t('筛选、搜索与新建');controls.append(label);
  for(const selector of ['.section-head','.notes-toolbar','.note-filters'])controls.append(shell.querySelector(selector));shell.prepend(controls);
 }
 const referenceTabs=new Map();let referenceUI=null;
 if(widgetKind==='references'){
  const shell=$('#view-references .reference-workspace'),search=el('details',undefined,'widget-reference-search'),summary=el('summary');summary.dataset.i18n='让助手找参考图';summary.textContent=t('让助手找参考图');search.append(summary,$('#image-search-form'));
  const tabs=el('div',undefined,'widget-reference-tabs');tabs.setAttribute('role','tablist');
  const results=el('button'),saved=el('button');results.type=saved.type='button';results.id='widget-results-tab';saved.id='widget-saved-tab';
  for(const [button,panel] of [[results,'image-candidates'],[saved,'widget-saved-references']]){button.setAttribute('role','tab');button.setAttribute('aria-controls',panel);tabs.append(button);}
  const board=el('section');board.id='widget-saved-references';board.setAttribute('role','tabpanel');board.setAttribute('aria-labelledby',saved.id);board.append(shell.querySelector('.board-heading'),$('#image-results'));
  const candidates=$('#image-candidates');candidates.setAttribute('role','tabpanel');candidates.setAttribute('aria-labelledby',results.id);
  shell.prepend(search,tabs,candidates,board);
  referenceUI={search,results,saved,board,candidates};
  results.onclick=()=>{referenceTabs.get(current).tab='results';updateReferenceTabs();};saved.onclick=()=>{referenceTabs.get(current).tab='saved';updateReferenceTabs();};
 }
 const versionView=el('div',undefined,'workspace-view');versionView.id='view-versions';versionView.dataset.view='versions';versionView.hidden=widgetKind!=='versions';const versionList=el('section');versionList.id='widget-versions';versionView.append(versionList);$('#workspace').append(versionView);
 const widgetText={disconnected:'桌面连接尚未就绪，请稍候或重新打开组件。',busy:'另一个组件正在处理，请稍候。'};
 const call=(method,...args)=>new Promise((resolve,reject)=>{if(!bridge)return reject(Error(t(widgetText.disconnected)));bridge[method](...args,resolve);});
 function open(kind){if(bridge)bridge.openPanel(kind);else if(kind==='workspace')window.open('/','_blank');else location.href='/?widget='+kind;}
 function signature(snapshot){const result={project:current,token:snapshot.token,projects:snapshot.projects};for(const [key,rows] of Object.entries(snapshot))if(Array.isArray(rows)&&key!=='projects')result[key]=rows.filter(r=>r.project===current);return JSON.stringify(result);}
 async function selectProject(pid){
  if(localWorking&&context.owner!==widgetKind)return;
  if(bridge&&!await call('selectProject',pid))return message(t(widgetText.busy),true);
  current=pid;render();
 }
 projects.onchange=()=>{if(!busy&&!context.owner)selectProject(projects.value);else projects.value=current||'';};
 manage.onclick=()=>{form.hidden=!form.hidden;if(!form.hidden)input.focus();};
 form.onsubmit=async e=>{e.preventDefault();if(await act('project',{name:input.value})){input.value='';form.hidden=true;}};
 const originalRender=render;
 render=function(){originalRender();update();};
 function update(){
  if(!state)return;
  projects.replaceChildren();for(const p of state.projects){const option=el('option',p.name);option.value=p.id;projects.append(option);}projects.value=current||'';
  projects.setAttribute('aria-label',t('切换作品项目'));manage.textContent=t('新建项目');create.textContent=t('创建项目');input.placeholder=t('新作品名称');input.setAttribute('aria-label',t('新作品名称'));
  for(const [kind,b] of Object.entries(buttons)){b.textContent=t(names[kind]);b.setAttribute('aria-current',kind===widgetKind?'page':'false');}
  full.textContent=t('完整工作台');$('#empty').textContent=t('创建项目，开始使用桌面组件。');
  connection.textContent=connected?(context.owner&&context.owner!==widgetKind?t(widgetText.busy):''):t('独立组件预览；桌面启动器可启用窗口联动。');connection.hidden=connected&&!context.owner;
  if(widgetKind==='versions')renderVersions();
  if(widgetKind==='references')updateReferenceTabs();
  lastSignature=signature(state);
  setBusy(busy||!!context.owner,true);
  if(bridge&&connected&&!applying){
   if(current!==context.project&&(!context.project||!state.projects.some(p=>p.id===context.project)))bridge.selectProject(current||'',()=>{});
   if(widgetKind==='chat'&&current)bridge.observe(current,state.notes.filter(n=>n.project===current).length,state.files.filter(f=>f.project===current).length,(state.reference_images||[]).filter(r=>r.project===current).length+(state.research_runs||[]).filter(r=>r.project===current&&r.mode==='reference'&&JSON.parse(r.result).image_discovery).length);
  }
 }
 function updateReferenceTabs(){
  const latest=(state.research_runs||[]).filter(r=>r.project===current&&r.mode==='reference'&&JSON.parse(r.result).image_discovery).at(-1),count=(state.reference_images||[]).filter(r=>r.project===current).length;
  let selection=referenceTabs.get(current);
  if(!selection){selection={tab:latest?'results':'saved',run:latest?.id,count};referenceTabs.set(current,selection);referenceUI.search.open=!latest&&!count;}
  if(!selection.count&&count&&!latest)referenceUI.search.open=false;
  if(latest?.id&&latest.id!==selection.run){selection.tab='results';selection.run=latest.id;referenceUI.search.open=false;}
  selection.count=count;
  referenceUI.results.textContent=t('搜索结果');referenceUI.saved.textContent=t('已收藏参考')+' · '+count;
  const results=selection.tab==='results';referenceUI.results.setAttribute('aria-selected',String(results));referenceUI.saved.setAttribute('aria-selected',String(!results));referenceUI.candidates.hidden=!results;referenceUI.board.hidden=results;
 }
 function renderVersions(){
  versionList.replaceChildren();const files=state.files.filter(f=>f.project===current).slice().reverse(),rule=state.delivery_rules.find(r=>r.project===current);
  const summary=el('div',undefined,'widget-version-summary');summary.append(el('h2',t('作品版本')),el('small',t('{count} 个文件',{count:files.length})));
  if(rule){const requirements=JSON.parse(rule.requirements);summary.append(el('p',t('已确认规格：')+Object.entries(requirements).map(([k,v])=>requirementText(k,v)).join(' · '),'muted'));}
  else summary.append(el('p',t('尚未确认交付规格。'),'muted'));
  versionList.append(summary);
  if(!files.length)versionList.append(el('p',t('在对话窗添加附件，版本状态会显示在这里。'),'empty-board'));
  for(const [index,file] of files.entries()){
   const row=el('article',undefined,'widget-file');row.dataset.fileId=file.id;const version=state.versions.find(v=>v.id===file.id);
   row.append(el('h3',file.name),el('p',version?.label||t('未标记版本'),'widget-version-label'));if(version?.remark)row.append(el('p',version.remark));
   row.append(el('small',(index===0?t('最新上传')+' · ':'')+date(file.created)+' · '+(file.size/1024).toFixed(1)+' KB'));
   const check=state.checks.filter(c=>c.file_id===file.id).at(-1);
   if(check){const report=JSON.parse(check.result);row.append(el('p',t('最近一次检查：')+t(({pass:'规格检查通过',fail:'规格不符',invalid:'文件无效',unsupported:'暂不支持'})[report.status]||report.status)+(report.facts?' · '+report.facts.width+' × '+report.facts.height:''),'widget-check'));row.append(el('small',date(check.created)));}
   else row.append(el('p',t('尚未检查'),'muted'));
   versionList.append(row);
  }
  const proposal=state.proposals.filter(p=>p.project===current).at(-1);
  if(proposal){const block=el('div',undefined,'widget-delivery');block.append(el('strong',t('最近交付：')+t(statuses[proposal.status])),el('small',date(proposal.created)));const show=el('button',t('在对话中查看交付'),'secondary');show.onclick=()=>open('chat');block.append(show);versionList.append(block);}
  versionList.append(el('p',t('最近检查记录仅代表当时的结果；交付时会按已确认规格重新检查。'),'muted'));
 }
 async function applyContext(raw){
  const next=typeof raw==='string'?JSON.parse(raw):raw,previous=context;context=next;connected=true;
  applying=true;
  try{
   if(current!==next.project&&next.project){current=next.project;if(state)render();}
   if(language!==next.language)switchLanguage(next.language);
   if(state)update();
  }finally{applying=false;}
  if(previous.revision!==next.revision&&!busy)await poll();
 }
 async function poll(){
  if(polling||busy||document.hidden)return;polling=true;
  try{const response=await fetch('/api/state',{cache:'no-store'});if(!response.ok)throw Error();const snapshot=await response.json();if(signature(snapshot)!==lastSignature){state=snapshot;if(!state.projects.some(p=>p.id===current))current=state.projects[0]?.id;render();}}
  catch{connection.hidden=false;connection.textContent=t('服务暂时无法连接，已保存的记录不会丢失。');}
  finally{polling=false;}
 }
 window.desktopUI={
  acquire:async()=>{if(!bridge)throw Error(t(widgetText.disconnected));if(!await call('acquire'))throw Error(t(widgetText.busy));},
  localBusy:value=>{localWorking=value;if(!value&&bridge){bridge.release();setBusy(!!context.owner&&context.owner!==widgetKind,true);}},
  selectProject,
  languageChanged:next=>{if(bridge&&!applying&&next!==context.language)bridge.setLanguage(next);},
  navigate:view=>open(({overview:'chat',notes:'notes',delivery:'versions',versions:'versions',approvals:'chat',references:'references'})[view]||'workspace:'+view)
 };
 function connect(){if(bridge||!window.artflowNative)return;bridge=window.artflowNative;bridge.changed.connect(raw=>applyContext(raw).catch(()=>{}));bridge.context(raw=>applyContext(raw).then(()=>{if(state)update();}).catch(()=>{}));}
 window.addEventListener('artflow-native-ready',connect);connect();
 const timer=setInterval(poll,1500);window.addEventListener('pagehide',()=>clearInterval(timer));document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll();});
 if(state)update();showView(activeView,false);
})();
