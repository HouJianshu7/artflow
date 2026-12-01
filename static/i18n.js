// translations is injected from translations.json by scripts/build_ui.py.
let language = localStorage.getItem('artflow-language') === 'zh' ? 'zh' : 'en';
const reverseTranslations = new Map(Object.entries(translations).map(([zh,en])=>[en,zh]));
const formattedMessages = new Map();
function t(key, values={}) {
 const template=language==='en'?(translations[key]??key):key;
 const result=template.replace(/\{(\w+)\}/g,(match,name)=>Object.hasOwn(values,name)?String(values[name]):match);
 if(Object.keys(values).length){if(formattedMessages.size>1000)formattedMessages.clear();formattedMessages.set(result,{key,values});}
 return result;
}
// This is only used for application-generated messages, never arbitrary notes,
// project names, descriptions, source quotations or model-generated findings.
function systemText(value) {
 const text=String(value??'');
 if(formattedMessages.has(text)){const {key,values}=formattedMessages.get(text);return t(key,values);}
 const key=reverseTranslations.get(text)??text;
 if(Object.hasOwn(translations,key))return t(key);
 if(language==='zh')return text;
 const patterns=[
  [/^(Pinterest|Pixiv)：(.*)$/s,m=>m[1]+': '+systemText(m[2])],
  [/^请先点击“连接 (Pinterest|Pixiv)”，在独立窗口登录后重试。$/,m=>'Click “Connect '+m[1]+'”, sign in in the separate window, then retry.'],
  [/^内容不能为空，且最多 (\d+) 字。$/,m=>'Enter between 1 and '+m[1]+' characters.'],
  [/^(width|height|format) 不符：实际 (.*?)，要求 (.*?)。$/,m=>m[1]+' mismatch: actual '+m[2]+', required '+m[3]+'.'],
  [/^(width|height) 小于最小值。$/,m=>m[1]+' is below the minimum.'],
  [/^(width|height) 超过最大值。$/,m=>m[1]+' exceeds the maximum.'],
  [/^交付规格检查未通过：(.*?)；(.*)$/s,m=>'Delivery requirements not met: '+m[1]+'; '+m[2].split('；').map(systemText).join('; ')],
  [/^网页读取失败（HTTP (\d+)）。$/,m=>'Source request failed (HTTP '+m[1]+').']
 ];
 for(const [pattern,format] of patterns){const match=text.match(pattern);if(match)return format(match);}
 return text;
}
function localizeStatic() {
 document.documentElement.lang=language==='en'?'en':'zh-CN';
 document.title=t('ArtFlow · 创作事务工作台');
 document.querySelectorAll('[data-i18n]').forEach(n=>n.textContent=t(n.dataset.i18n));
 for(const attribute of ['placeholder','aria-label','alt','data-prompt']){
  document.querySelectorAll('[data-i18n-'+attribute+']').forEach(n=>n.setAttribute(attribute,t(n.getAttribute('data-i18n-'+attribute))));
 }
 document.querySelector('#language').value=language;
}

function assistantReply(result){
 if(result.conversation_version===2){let reply=result.reply; (result.sources||[]).forEach((n,i)=>reply=reply.replaceAll('['+n.id+']','['+(i+1)+']'));return reply;}
 if(language==='zh')return result.reply;
 if(result.tool==='remember'&&result.sources?.length)return t('已保存到当前作品：')+result.sources[0].body;
 if(result.tool==='recall'&&result.sources?.length){
  let reply=t('当前项目中找到的记录：')+'\n'+result.sources.map(n=>'• ['+t(labels[n.kind])+(n.done?' · '+t('已完成'):'')+'] '+n.body).join('\n');
  const total=result.reply.match(/显示最近 30 条，共 (\d+) 条/);
  if(total)reply+='\nShowing the latest 30 of '+total[1]+' notes. Add keywords to narrow the results.';
  return reply;
 }
 const prefix='未精确匹配你的描述。以下是当前项目的未完成待办，';
 if(result.reply.startsWith(prefix))return t(prefix)+systemText(result.reply.slice(prefix.length));
 return systemText(result.reply);
}

function switchLanguage(next){
 language=next==='zh'?'zh':'en';localStorage.setItem('artflow-language',language);window.desktopUI?.languageChanged(language);
 // Preserve drafts, file selections and approval checkboxes while rerendering
 // application labels. No API writes or automatic translation of user data.
 const controls=[...document.querySelectorAll('input,textarea,select')];
 const focused=controls.indexOf(document.activeElement);
 const saved=controls.map(n=>({value:n.value,checked:n.checked,start:n.selectionStart,end:n.selectionEnd}));
 const opened=[...document.querySelectorAll('details')].map(n=>n.open);
 const scroll={x:window.scrollX,y:window.scrollY};
 localizeStatic();if(state)render();
 const fresh=[...document.querySelectorAll('input,textarea,select')];
 fresh.forEach((n,i)=>{const old=saved[i];if(!old||n.id==='language'||n.type==='file')return;n.value=old.value;if(n.type==='checkbox')n.checked=old.checked;});
 document.querySelectorAll('details').forEach((n,i)=>{if(i<opened.length)n.open=opened[i];});
 $('#companion').textContent=t(document.body.classList.contains('compact')?'打开完整工作台':'打开伴随小窗');
 if(lastNotice)message(lastNotice.text,lastNotice.error);
 for(const id of ['chat-progress','research-progress','reference-research-progress','image-progress']){
  const n=$('#'+id);n.textContent=systemText(n.textContent);
 }
 if($('#image-dialog').open&&dialogSource)updateImageCaption(dialogSource);
 if(busy)setBusy(true);
 if(focused>=0&&fresh[focused]){const n=fresh[focused];n.focus({preventScroll:true});if(saved[focused].start!==null&&typeof n.setSelectionRange==='function')n.setSelectionRange(saved[focused].start,saved[focused].end);}
 window.scrollTo(scroll.x,scroll.y);
}
