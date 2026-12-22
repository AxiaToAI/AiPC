(() => {
'use strict';
const boot=JSON.parse(document.getElementById('initial').textContent); const auth=boot.ticket;
let data=boot.view, where='overview', filter='', cat='', loaded=false, lastChecks=[], log=[];
const fallbacks={'desktop.workspace':'Agent workspace', 'desktop.available':'Available tools', 'desktop.localonly':'Local only', 'desktop.connection_hint':'Connect to inspect the tools exposed by this profile.', 'desktop.session':'Session', 'desktop.connected':'Connected', 'desktop.disconnected':'Not connected', 'desktop.pin':'Always on top','desktop.minimize':'Minimize','desktop.close':'Close window','desktop.light':'Light','desktop.dark':'Dark','desktop.time':'Time','desktop.value':'Value'};
const id=s=>document.getElementById(s), t=(key)=>data.strings[key]||fallbacks[key]||key;
const node=(tag,text='',cls='')=>{let e=document.createElement(tag);if(text!=='')e.textContent=String(text);if(cls)e.className=cls;return e};
let channel=null;const pending=new Map();let seq=0;
function bindChannel(){const native=window.chrome?.webview;if(!native||typeof native.postMessage!=='function'||typeof native.addEventListener!=='function')return null;if(channel!==native){channel=native;channel.addEventListener('message',e=>{const m=e.data;if(m?.type!=='aipc-v1'||!pending.has(m.id))return;const callback=pending.get(m.id);pending.delete(m.id);callback(m.error?null:m.result)})}return channel}
const call=(name,...args)=>new Promise(resolve=>{const native=bindChannel();if(!native||(!loaded&&name!=='status')){resolve(null);return}const id=++seq;const timeout=setTimeout(()=>{pending.delete(id);resolve(null)},name==='status'?800:35000);pending.set(id,r=>{clearTimeout(timeout);resolve(r)});try{native.postMessage({type:'aipc-v1',id,method:name,args,ticket:auth})}catch(_){pending.delete(id);clearTimeout(timeout);resolve(null)}});
const sections={overview:'desktop.overview',catalog:'tui.catalog',diagnostics:'menu.doctor',activity:'desktop.activity',settings:'title.setup'};
const descriptions={catalog:'desktop.catalog_desc',diagnostics:'desktop.diag_desc',activity:'desktop.activity_desc',settings:'desktop.settings_desc'};
let current={state:'idle',count:0,error:''}, connectionPending=false, statusEpoch=0;
function refreshStatus(s){
 if(s)current=s;syncWindow();let b=id('connect'),active=current.state==='connected',busy=connectionPending||['connecting','stopping'].includes(current.state);
 b.disabled=busy||!loaded;id('connectText').textContent=t(active?'menu.stop':busy?'act.start.checking':'menu.run');
 document.documentElement.dataset.live=String(active);id('serverState').textContent=t(active?'desktop.connected':'desktop.disconnected');
 id('connState').textContent=current.error?t('act.error')+': '+current.error:(active?(current.profile?current.profile+' · ':'')+current.count+' MCP':'');
}
function syncWindow(){
  const b=id('maximizeButton'),max=current.maximized===true;
  b.setAttribute('aria-pressed',String(max));b.disabled=!loaded;
  document.documentElement.dataset.maximized=String(max);
}
function controls(){
 document.documentElement.lang=localeCode(data.lang);document.documentElement.dir=dirFor(data);
 document.documentElement.dataset.atmosphere=data.theme==='dark'?'dusk':'dawn';
 for(const [x,k] of [['localStatus','desktop.localonly'],['connectionLabel','desktop.connection'],['lede','desktop.connection_hint'],['pcLabel','desktop.available'],['searchWord','tui.search'],['settingsHead','desktop.session'],['profileLabel','desktop.profile'],['modeLabel','desktop.consent']])id(x).textContent=t(k);
 id('workTitle').textContent='AiPC Core';id('profile').textContent=profileText(data.profile);id('modeValue').textContent=data.mode;id('release').textContent=data.version;
 id('homeQuery').placeholder=t('tui.search');id('pcCount').textContent=String(data.tools.length);const pf=id('profileInspect');pf.title=t('desktop.profile')+': '+profileText(data.profile);pf.setAttribute('aria-label',pf.title);id('pcCaption').textContent='MCP / stdio';id('pcButton').setAttribute('aria-label',t('desktop.inspect'));
 let tags=id('cats');tags.replaceChildren();let allowed=new Set(data.tools.map(x=>x[1]));for(let label of ['Workspace','Developer','Vision'])if(allowed.has(label)){let b=action(label,()=>{cat=label;profileFilter='full';filter='';route('catalog')});b.className='tag';const n=data.tools.filter(x=>x[1]===label).length;b.append(node('span',n,'tag-total'));tags.append(b)}
 for(const [x,k] of [['settingsButton','title.setup'],['pinButton','desktop.pin'],['minimizeButton','desktop.minimize'],['maximizeButton','misc.enlarge'],['closeButton','desktop.close']]){id(x).setAttribute('aria-label',t(k));id(x).title=t(k)}
 id('navTrail').textContent=t(sections[where]);id('settingsButton').textContent=t('title.setup');const forward=node('span','','ic ic-arrow');forward.setAttribute('aria-hidden','true');id('settingsButton').append(forward);
 for(const b of document.querySelectorAll('button[data-page]')){let label=t(sections[b.dataset.page]);b.title=label;b.setAttribute('aria-label',label);b.lastElementChild.textContent=label}refreshStatus();clock()}
function clock(){let d=new Date();let format;try{format=new Intl.DateTimeFormat(data.lang.replace('_','-'),{weekday:'short',day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}catch(_){format=new Intl.DateTimeFormat('en',{hour:'2-digit',minute:'2-digit'})}id('clockLine').textContent=format.format(d)}
function action(text,handler){let b=node('button',text);b.type='button';b.addEventListener('click',handler);return b}
function table(parent,heading,records){let tb=node('table');let header=node('thead'),row=node('tr');heading.forEach(x=>row.append(node('th',x)));header.append(row);tb.append(header);let body=node('tbody');records.forEach(record=>{let r=node('tr');record.forEach(x=>r.append(node('td',x)));body.append(r)});tb.append(body);parent.append(tb)}
/* Operator-only views. The catalogue is a read-only, cached index; opening a
 * record never executes the tool and selecting a profile filter never saves it. */
function norm(input) {
  return String(input || '').normalize('NFKD').replace(/\p{M}+/gu,'')
    .toLowerCase().replace(/[_./-]+/g,' ').replace(/\s+/g,' ').trim();
}
function localeCode(code) { return String(code).replace(/_/g,'-'); }
function dirFor(view) {
  if(typeof view.rtl==='boolean')return view.rtl?'rtl':'ltr';
  try {const loc=new Intl.Locale(localeCode(view.lang));return loc.getTextInfo?.().direction||loc.textInfo?.direction||'ltr'} catch(_){return 'ltr'}
}
let catalogCacheSource=null, catalogCache=[], profileFilter='full', inspected='';
function indexCatalog() {
  if(catalogCacheSource!==data.tools) {
    catalogCacheSource=data.tools;
    catalogCache=data.tools.map((row,i)=>({row,i,id:norm(row[0]),body:norm([row[0],row[1],row[2],row[3].join(' '),row[4]].join(' '))}));
  }
  return catalogCache;
}
const countFor=(p)=>p==='full'?data.tools.length:Array.isArray(data.profileTools?.[p])?data.profileTools[p].length:null;
function profileText(p){const count=countFor(p);return count===null?p:p+'  ·  '+count}
function bdi(text){let n=node('bdi',text);n.dir='auto';return n;}
function wrapField(key,input) {
  let slot=node('label','','field-stack');slot.append(node('span',t(key),'field-kicker'),input);return slot;
}
/* Both catalog filters are local select-only comboboxes. Retain focus on the
 * trigger, distinguish highlight from selection, and never call the bridge. */
let openFilter=null;
function glassFilter(key,name,values,selected,onPick) {
  const field=node('div','','field-stack'), label=node('label',t(key),'field-kicker');
  const box=node('div','','filter-glass'), trigger=node('button','','filter-trigger');
  const labelId=name+'Label', listId=name+'List';
  label.htmlFor=name;label.id=labelId;trigger.id=name;trigger.type='button';
  trigger.setAttribute('role','combobox');trigger.setAttribute('aria-haspopup','listbox');
  trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-controls',listId);
  trigger.setAttribute('aria-labelledby',labelId);
  const caption=node('bdi','','filter-value'),arrow=node('span','','filter-chevron');
  caption.dir='auto';arrow.setAttribute('aria-hidden','true');trigger.append(caption,arrow);
  const pop=node('div','','filter-pop'),list=node('div','','filter-list');
  pop.hidden=true;list.id=listId;list.setAttribute('role','listbox');list.setAttribute('aria-labelledby',labelId);
  pop.append(list);box.append(trigger,pop);field.append(label,box);
  let picked=Math.max(0,values.findIndex(([v])=>v===selected)), cur=picked,typed='',lastKey=0;
  let opts=values.map(([value,text],i)=>{
    const item=node('div','','filter-option');item.id=name+'Option'+i;item.dataset.value=value;
    item.setAttribute('role','option');item.setAttribute('aria-selected',String(i===picked));
    item.append(bdi(text));item.addEventListener('pointerdown',e=>e.preventDefault());
    item.addEventListener('click',()=>commit(i));list.append(item);return item;
  });
  const control={box,close}; caption.textContent=values[picked][1];
  function mark(i) {
    cur=i;const item=opts[i];opts.forEach((op,n)=>op.dataset.active=String(n===i));
    trigger.setAttribute('aria-activedescendant',name+'Option'+i);
    // Scroll only the popup; avoid moving the page or changing the window view.
    if(item.offsetTop<list.scrollTop)list.scrollTop=item.offsetTop;
    else if(item.offsetTop+item.offsetHeight>list.scrollTop+list.clientHeight)list.scrollTop=item.offsetTop+item.offsetHeight-list.clientHeight;
  }
  function show(){
    if(openFilter===control)return;
    if(openFilter)openFilter.close();openFilter=control;pop.hidden=false;trigger.setAttribute('aria-expanded','true');
    const r=trigger.getBoundingClientRect?.(),work=trigger.closest?.('.work')?.getBoundingClientRect();
    if(r&&work){
      const below=Math.max(0,work.bottom-r.bottom-12),above=Math.max(0,r.top-work.top-12),up=below<190&&above>below;
      pop.dataset.up=String(up);list.style.maxHeight=Math.min(249,up?above:below)+'px';
    }
    mark(picked);
  }
  function close(){
    pop.hidden=true;openFilter=null;typed='';trigger.setAttribute('aria-expanded','false');trigger.removeAttribute('aria-activedescendant');
  }
  function commit(i){
    const changed=picked!==i;picked=i;caption.textContent=values[i][1];
    opts.forEach((op,n)=>op.setAttribute('aria-selected',String(i===n)));close();trigger.focus();
    if(changed)onPick(values[i][0]);
  }
  trigger.addEventListener('click',()=>openFilter===control?close():show());
  trigger.addEventListener('keydown',e=>{
    if(e.ctrlKey||e.metaKey||e.altKey||e.isComposing)return;
    const wasOpen=openFilter===control,k=e.key;
    if(k==='Tab'){if(wasOpen)close();return}
    if(k==='Escape'){if(!wasOpen)return;e.preventDefault();e.stopPropagation();close();return}
    if(k===' '||k==='Enter'){e.preventDefault();if(wasOpen)commit(cur);else show();return}
    let dir=k==='ArrowDown'?1:k==='ArrowUp'?-1:0;
    if(dir||k==='Home'||k==='End'){
      e.preventDefault();if(!wasOpen)show();
      mark(k==='Home'?0:k==='End'?opts.length-1:Math.max(0,Math.min(opts.length-1,cur+(wasOpen?dir:0))));return;
    }
    if([...k].length===1&&norm(k)){
      e.preventDefault();if(!wasOpen)show();
      const now=Date.now(),ch=norm(k);typed=now-lastKey<600?typed+ch:ch;lastKey=now;
      let query=[...typed].every(c=>c===ch)?ch:typed;
      for(let d=0;d<opts.length;d++){const i=(cur+(query.length===1?1:0)+d)%opts.length;if(norm(values[i][1]).startsWith(query)){mark(i);break}}
    }
  });
  return field;
}
function dismissFilter(e){if(openFilter&&!openFilter.box.contains(e.target))openFilter.close()}
document.addEventListener('pointerdown',dismissFilter);document.addEventListener('focusin',dismissFilter);
const categoryGlyphs={'Audio':'audio','Browser':'browser','Catalog':'catalog','Developer':'code','Diagnostics':'pulse','Files & system':'files','Human & debug':'human','Mouse & keyboard':'input','Network & machine':'nodes','Semantic':'text','Video':'video','Vision':'vision','Workspace':'space'};
function categoryIcon(category){const mark=node('span','','tool-mark');mark.dataset.shape=categoryGlyphs[category]||'catalog';mark.setAttribute('aria-hidden','true');return mark;}
function renderCatalog(body,focus){
  let bar=node('div','','catalog-controls'),q=node('input');q.type='search';q.value=filter;q.placeholder=t('tui.search');q.setAttribute('aria-label',t('tui.search'));q.id='toolSearch';q.maxLength=128;
  const cats=[...new Set(data.tools.map(x=>x[1]))].sort();
  const c=glassFilter('desktop.category','catalogCategory',[['',t('desktop.all')],...cats.map(x=>[x,x])],cat,v=>{cat=v;results()});
  const pf=glassFilter('desktop.profile','catalogProfile',['full',...data.profiles.filter(p=>p!=='full'&&Array.isArray(data.profileTools?.[p]))].map(p=>[p,profileText(p)]),profileFilter,v=>{profileFilter=v;results()});
  bar.append(wrapField('tui.search',q),c,pf);body.append(bar);
  const split=node('div','','catalog-split'),left=node('section','','catalog-results'),count=node('div','','field-kicker catalog-count'),rows=node('div','','catalog-rows'),inspector=node('section','','tool-inspector');
  rows.id='catalogRows';inspector.id='catalogInspector';count.setAttribute('aria-live','polite');count.id='catalogCount';left.append(count,rows);split.append(left,inspector);body.append(split);
  let entries=[],buttons=[];
  function inspect(index,move=false){
    const row=entries[index]?.row;if(!row)return;
    const before=buttons.find(b=>b.getAttribute?.('aria-current')==='true');
    if(before){before.removeAttribute('aria-current');before.tabIndex=-1;}
    // A standalone focus state for keyboard users, never activates native tools.
    const active=buttons[index];if(active){active.setAttribute('aria-current','true');active.tabIndex=0;if(move)active.focus()}
    inspected=row[0];inspector.replaceChildren();let cap=node('div','','inspector-cap');cap.append(categoryIcon(row[1]),bdi(row[1]));inspector.append(cap);
    const heading=node('h3',row[0],'tool-name');heading.dir='ltr';inspector.append(heading,node('p',row[4],'tool-description'));
    const access=node('div','','metadata-line');access.append(node('span',t('desktop.access'),'field-kicker'),bdi(row[2]));access.dataset.access=row[2];inspector.append(access);
    inspector.append(node('h4',t('tui.arguments'),'field-kicker'));let sig=node('pre',row[0]+'('+row[3].join(', ')+')','signature');sig.dir='ltr';inspector.append(sig);
    const ps=data.profiles.filter(p=>data.profileTools?.[p]?.includes(row[0]));if(ps.length){inspector.append(node('h4',t('desktop.profile'),'field-kicker'));const chips=node('div','','profile-chips');ps.forEach(p=>chips.append(bdi(p)));inspector.append(chips)}
  }
  function results(){
    filter=q.value.slice(0,128);
    const allowed=profileFilter==='full'?null:new Set(data.profileTools?.[profileFilter]||[]);
    const query=norm(filter),parts=query.split(' ').filter(Boolean);
    const score=(r)=>r.id===query?0:r.id.startsWith(query)?1:parts.every(w=>r.id.includes(w))?2:3;
    entries=indexCatalog().filter(r=>(!cat||r.row[1]===cat)&&(!allowed||allowed.has(r.row[0]))&&parts.every(w=>r.body.includes(w)));
    if(query)entries.sort((a,b)=>score(a)-score(b)||a.i-b.i);
    rows.replaceChildren();buttons=[];count.replaceChildren(node('span',t('desktop.available')),node('bdi',entries.length===data.tools.length?data.tools.length:entries.length+' / '+data.tools.length,'result-total'));
    entries.forEach(({row},i)=>{let b=action('',()=>inspect(i));b.className='tool-result';b.tabIndex=-1;b.setAttribute('aria-label',row[0]+' · '+row[1]);b.append(bdi(row[0]),node('span',row[1],'tool-cat'),categoryIcon(row[1]));
      b.addEventListener('keydown',e=>{const step=e.key==='ArrowDown'?1:e.key==='ArrowUp'?-1:0;if(step){e.preventDefault();inspect(Math.max(0,Math.min(entries.length-1,i+step)),true)}});buttons.push(b);rows.append(b)});
    if(entries.length){let i=entries.findIndex(r=>r.row[0]===inspected);inspect(i<0?0:i)}else{inspected='';rows.append(node('p',t('tui.no_matches'),'empty'));inspector.replaceChildren(node('p',t('desktop.no_result'),'empty'))}
  }
  q.addEventListener('input',results);q.addEventListener('keydown',e=>{if(e.key==='ArrowDown'&&entries.length){e.preventDefault();inspect(0,true)}});results();if(focus)q.focus();
}
// A single editable name/code combobox. A search or a dismissed popup never
// changes the draft language; no settings are persisted before pressing Save.
function languageField(selected,onPick) {
  const name='languageSearch',field=node('div','','field-stack'),label=node('label',t('title.lang'),'field-kicker');
  label.htmlFor=name;label.id='languageLabel';
  const box=node('div','','filter-glass lang-glass'),face=node('div','','lang-face'),needle=node('input'),chev=node('button','','lang-disclosure'),cap=node('span','','filter-chevron'),lens=node('span','','ic ic-lens');
  lens.setAttribute('aria-hidden','true');cap.setAttribute('aria-hidden','true');chev.type='button';chev.tabIndex=-1;chev.setAttribute('aria-label',t('title.lang'));chev.append(cap);
  needle.id=name;needle.type='text';needle.maxLength=100;needle.autocomplete='off';needle.spellcheck=false;needle.setAttribute('role','combobox');needle.setAttribute('aria-labelledby','languageLabel');needle.setAttribute('aria-autocomplete','list');needle.setAttribute('aria-haspopup','listbox');needle.setAttribute('aria-expanded','false');needle.setAttribute('aria-controls','languageOptions');needle.dir='auto';
  const pop=node('div','','filter-pop'),list=node('div','','filter-list');pop.hidden=true;list.id='languageOptions';list.setAttribute('role','listbox');list.setAttribute('aria-labelledby','languageLabel');
  face.append(lens,needle,chev);pop.append(list);box.append(face,pop);field.append(label,box);
  let english=null,local=null;
  try {english=new Intl.DisplayNames(['en'],{type:'language'});local=new Intl.DisplayNames([localeCode(data.lang)],{type:'language'})}catch(_){}
  const records=data.languages.map(([code,native])=>{let ex='',lx='';try{const tag=localeCode(code);ex=english?.of(tag)||'';lx=local?.of(tag)||''}catch(_){}return {code,native,lookup:norm([code,native,ex,lx].join(' '))}});
  let chosen=selected,active=-1,hits=[],nodes=[];const ctl={box,close};
  const display=()=>{const r=records.find(x=>x.code===chosen);return r?r.native+'  ·  '+r.code:chosen};
  function show(query='') {
    if(openFilter&&openFilter!==ctl)openFilter.close();
    openFilter=ctl;pop.hidden=false;box.dataset.open='true';needle.setAttribute('aria-expanded','true');needle.value=query;
    needle.placeholder=t('tui.search');const r=face.getBoundingClientRect?.(),w=face.closest?.('.work')?.getBoundingClientRect();
    if(r&&w){const above=Math.max(0,r.top-w.top-12),below=Math.max(0,w.bottom-r.bottom-12),up=below<190&&above>below;pop.dataset.up=String(up);list.style.maxHeight=Math.min(249,up?above:below)+'px'}
    filter();
  }
  function mark(i){
    active=i;nodes.forEach((op,n)=>op.dataset.active=String(n===i));const item=nodes[i];
    if(!item){needle.removeAttribute('aria-activedescendant');return}
    needle.setAttribute('aria-activedescendant','langOpt-'+hits[i].code);
    if(item.offsetTop<list.scrollTop)list.scrollTop=item.offsetTop;
    else if(item.offsetTop+item.offsetHeight>list.scrollTop+list.clientHeight)list.scrollTop=item.offsetTop+item.offsetHeight-list.clientHeight;
  }
  function filter(){
    const terms=norm(needle.value).split(' ').filter(Boolean);
    hits=records.filter(r=>terms.every(t=>r.lookup.includes(t)));list.replaceChildren();list.scrollTop=0;
    nodes=hits.map((r,i)=>{
      const item=node('div','','filter-option lang-option');item.id='langOpt-'+r.code;item.dataset.value=r.code;item.setAttribute('role','option');item.setAttribute('aria-selected',String(r.code===chosen));
      const n=bdi(r.native);n.lang=localeCode(r.code);const code=node('span',r.code,'lang-code');code.dir='ltr';item.append(n,code);
      item.addEventListener('pointerdown',e=>e.preventDefault());item.addEventListener('click',()=>commit(i));list.append(item);return item;
    });
    if(!hits.length)list.append(node('p',t('tui.no_matches'),'empty'));
    const i=hits.findIndex(r=>r.code===chosen);mark(hits.length?(i>=0?i:0):-1);
  }
  function close(){pop.hidden=true;openFilter=null;box.dataset.open='false';needle.setAttribute('aria-expanded','false');needle.removeAttribute('aria-activedescendant');needle.placeholder=t('tui.search');needle.value=display()}
  function commit(i){if(i<0||!hits[i])return;chosen=hits[i].code;onPick(chosen);close();needle.focus()}
  needle.value=display();needle.placeholder=t('tui.search');
  needle.addEventListener('focus',()=>needle.select?.());
  needle.addEventListener('click',()=>{if(openFilter!==ctl)show()});
  needle.addEventListener('input',()=>{openFilter===ctl?filter():show(needle.value)});
  chev.addEventListener('pointerdown',e=>e.preventDefault());chev.addEventListener('click',()=>{needle.focus();openFilter===ctl?close():show()});
  needle.addEventListener('keydown',e=>{
    if(e.ctrlKey||e.metaKey||e.altKey||e.isComposing)return;const k=e.key,was=openFilter===ctl;
    if(k==='Escape'&&was){e.preventDefault();e.stopPropagation();close();return}
    if(k==='Tab'){if(was)close();return}
    if(k==='Enter'){e.preventDefault();if(!was)show();else if(active>=0)commit(active);return}
    if(k==='ArrowDown'||k==='ArrowUp'||(was&&!needle.value&&(k==='Home'||k==='End'))){
      e.preventDefault();if(!was)show();
      if(hits.length){mark(k==='End'?hits.length-1:k==='Home'?0:Math.max(0,Math.min(hits.length-1,active+(was?(k==='ArrowDown'?1:-1):0))))}
    }
  });
  return field;
}
/* @@ADAPTIVE_JS@@ */
function renderSettings(body) {
  let chosen=data.lang,pickedProfile=data.profile,pickedTheme=data.theme;
  const form=node('div','','settings-form'),grid=node('div','','settings-grid');
  const lang=languageField(chosen,v=>{chosen=v});lang.className+=' settings-language';
  const profile=glassFilter('desktop.profile','settingsProfile',data.profiles.map(p=>[p,profileText(p)]),pickedProfile,v=>{pickedProfile=v});
  const theme=glassFilter('title.theme','settingsTheme',[['light',t('desktop.light')],['dark',t('desktop.dark')]],pickedTheme,v=>{pickedTheme=v});
  grid.append(lang,profile,theme);form.append(grid,node('p',t('desktop.profile_hint'),'settings-hint'));body.append(form);
  const foot=node('div','','settings-save'),result=node('span','','desk-state');result.setAttribute('aria-live','polite');const save=action(t('desktop.save'),async()=>{
    save.disabled=true;const res=await call('save_preferences',chosen,pickedProfile,pickedTheme);if(res?.strings){data=res;controls();route('settings',false);id('sheetBody').append(node('p',t('desktop.saved'),'notice'))}else{save.disabled=false;result.textContent=t('act.error')}
  });save.id='settingsSave';foot.append(save,result);form.append(foot);
  if(typeof adapterTabs==='function')adapterTabs(body,form);
}

function route(page,focus=true){if(!Object.hasOwn(sections,page))return;if(openFilter)openFilter.close();where=page;document.documentElement.dataset.page=page;id('navTrail').textContent=t(sections[page]);id('sheetNumber').textContent=String(Object.keys(sections).indexOf(page)+1).padStart(2,'0')+' / 05';let home=page==='overview';id('overviewPane').hidden=!home;id('sheet').hidden=home;document.querySelectorAll('button[data-page]').forEach(x=>{x.classList.toggle('is-active',x.dataset.page===page);if(x.dataset.page===page)x.setAttribute('aria-current','page');else x.removeAttribute('aria-current')});if(home){if(focus)id('connect').focus();return}id('sheetTitle').textContent=t(sections[page]);id('sheetLede').textContent=t(descriptions[page]);let body=id('sheetBody');body.replaceChildren();if(focus)id('sheet').focus();
if(page==='catalog'){renderCatalog(body,focus);}else if(page==='diagnostics'){
 const surface=node('section','','system-panel'),checks=action(t('desktop.check'),async()=>{let result=await call('checks');if(result){lastChecks=result;if(where==='diagnostics')route(where,false)}});surface.append(checks);body.append(surface);if(lastChecks.length)table(surface,[t('desktop.environment'),t('act.status.title'),t('desktop.value')],lastChecks.map(([n,v,z])=>[n,t(v?'desktop.ok':'desktop.issue'),z]));else {const summary=node('dl','','local-summary');for(const [k,v] of [['desktop.profile',data.profile],['desktop.consent',data.mode],['desktop.available',String(data.tools.length)]]){let row=node('div');row.append(node('dt',t(k)),node('dd',v));summary.append(row)}surface.append(summary)}
}else if(page==='activity'){
 let rows=node('div'),surface=node('section','','system-panel');surface.append(action(t('desktop.refresh'),refresh),rows);body.append(surface);async function refresh(){let result=await call('activity');if(where!==page)return;if(result)log=result;rows.replaceChildren();if(log.length)table(rows,[t('desktop.time'),'MCP',t('act.status.title')],log.map(x=>[x[0],x[1],t(x[2]?'desktop.ok':'desktop.issue')]));else rows.append(node('p',t('desktop.no_events')))}refresh();
}else if(page==='settings'){renderSettings(body);
}}
id('connect').addEventListener('click',async()=>{if(!loaded||connectionPending||['connecting','stopping'].includes(current.state))return;const method=current.state==='connected'?'disconnect_local':'connect_local';connectionPending=true;++statusEpoch;refreshStatus();try{const reply=await call(method);if(reply)current=reply}finally{connectionPending=false;refreshStatus();schedulePoll(0)}});const allTools=()=>{cat='';profileFilter='full';filter='';route('catalog')};id('profileInspect').onclick=()=>{cat='';filter='';profileFilter=data.profileTools?.[data.profile]?data.profile:'full';route('catalog')};id('homeForm').addEventListener('submit',e=>{e.preventDefault();cat='';profileFilter='full';filter=id('homeQuery').value.trim().slice(0,128);route('catalog')});id('pcButton').onclick=allTools;id('brand').onclick=()=>route('overview');id('settingsButton').onclick=()=>route('settings');id('pinButton').onclick=async()=>{let pinned=await call('toggle_pin');if(pinned!==null)id('pinButton').setAttribute('aria-pressed',String(pinned))};id('minimizeButton').onclick=()=>call('minimize');id('maximizeButton').onclick=async e=>{if(!e.isTrusted||!loaded)return;let b=id('maximizeButton');b.disabled=true;const res=await call('toggle_maximize');if(typeof res==='boolean')current.maximized=res;syncWindow()};id('closeButton').onclick=()=>call('close');document.querySelectorAll('button[data-page]').forEach(b=>b.onclick=()=>route(b.dataset.page));
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();allTools()}else if(e.key==='Escape')route('overview')});document.addEventListener('dragover',e=>e.preventDefault());document.addEventListener('drop',e=>e.preventDefault());
// A WebView2 object alone does not establish a trusted native connection.
// Probe repeatedly during startup; controls become live only after a real
// authenticated status response. This also tolerates late channel injection.
let polling=false,statusTimer=null;
function schedulePoll(delay){
  if(statusTimer!==null){clearTimeout(statusTimer);statusTimer=null}
  if(document.hidden)return;
  const busy=!loaded||connectionPending||['connecting','stopping'].includes(current.state);
  statusTimer=setTimeout(()=>{statusTimer=null;return poll()},delay??(busy?125:1200));
}
async function poll(){
  if(document.hidden||polling)return;
  if(connectionPending){schedulePoll(125);return}
  polling=true;const epoch=statusEpoch;
  try{const wasLoaded=loaded,reply=await call('status');if(epoch!==statusEpoch)return;
    loaded=!!(reply&&typeof reply.state==='string'&&['idle','connecting','connected','stopping'].includes(reply.state)&&Number.isInteger(reply.count));
    refreshStatus(loaded?reply:null);
    if(!wasLoaded&&loaded&&where==='settings'&&typeof settingsTab!=='undefined'&&settingsTab==='integrations'){route('settings',false)}
  }finally{polling=false;schedulePoll()}
}
document.addEventListener('visibilitychange',()=>schedulePoll(0));
controls();poll();setInterval(clock,30000);
})();
