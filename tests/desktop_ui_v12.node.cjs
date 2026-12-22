/* Offline contract test for the actual desktop JS; no WebView bridge or filesystem tools. */
'use strict';
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const assert = require('node:assert/strict'), test = require('node:test');
const art = path.join(__dirname, '../aipc/art');
function page(overrides={}) {
  const ids = {}, tabs = [], listeners = {}, ticks = [], nativeWindow = {};
  const statusTimers = new Map();
  function timer(fn,delay){
    if([0,125,1200].includes(delay)){const key=Symbol('status poll');statusTimers.set(key,[fn,delay]);return key}
    return setTimeout(fn,delay)
  }
  function clearTimer(key){if(typeof key==='symbol')statusTimers.delete(key);else clearTimeout(key)}
  const nextDelay=()=>Array.from(statusTimers.values(),entry=>entry[1]);
  const poll=async()=>{await Promise.resolve();const entry=statusTimers.entries().next().value;assert.ok(entry,'scheduled status poll');statusTimers.delete(entry[0]);return entry[1][0]()};
  class E {
    constructor(tag) { this.tag = tag; this.children = []; this.textContent = ''; this.dataset = {}; this.value = ''; this.events = {}; this.attrs = {}; this.classList = {toggle:()=>{}}; }
    // textContent assignment removes element children per the DOM API.
    set textContent(value) {this._text=String(value);if(this.children)this.children.length=0}
    get textContent() {return this._text||''}
    append(...items) {this.children.push(...items)}
    replaceChildren(...items) {this.children=items}
    insertBefore(child,before) {const i=this.children.indexOf(before);this.children.splice(i<0?this.children.length:i,0,child)}
    get isConnected() {return true}
    setAttribute(k,v) {this.attrs[k]=String(v)}
    removeAttribute(k) {delete this.attrs[k]}
    getAttribute(k) {return this.attrs[k]}
    contains(el) {return this===el||this.children.some(c=>c.contains?.(el))}
    get lastElementChild() {return this.children.at(-1)}
    set id(v) {ids[v]=this}
    focus() {this.focused=true}
    addEventListener(k,v) {this.events[k]=v}
  }
  const html=new E('html'), body=new E('body');html.append(new E('head'),body);
  const doc = {documentElement:html,getElementById:v=>ids[v],createElement:k=>new E(k),querySelectorAll:selector=>{
    if(selector==='button[data-page]')return tabs;
    if(selector==='[data-page]')return Object.hasOwn(html.dataset,'page')?[html,...tabs]:tabs;
    return [];
  },addEventListener:(k,v)=>listeners[k]=v};
  const template = fs.readFileSync(path.join(art,'studio-shell.html'),'utf8');
  for(const [,tag,field] of template.matchAll(/<(\w+)[^>]*? id="([^"]+)"/g)) new E(tag).id=field;
  for(const [,name] of template.matchAll(/data-page="([^"]+)"/g)){const b=new E('button');b.dataset.page=name;b.append(new E('span'),new E('span'));tabs.push(b)}
  body.append(ids.brand,ids.overviewPane,ids.sheet,...tabs);
  ids.initial.textContent=JSON.stringify({ticket:'not-live',view:{lang:'en',theme:'light',version:'1.2.0',profile:'compact',mode:'ask',strings:{'tui.search':'Search','tui.catalog':'Catalog','desktop.profile':'Tool profile'},languages:[['en','English'],['ru','Русский']],profiles:['compact','minimal'],tools:[['list_entries','Workspace','read',['path'],'Read entries'],['color_region','Vision','read',['area'],'Read display colors']],profileTools:{compact:['list_entries'],minimal:['color_region'],full:['list_entries','color_region']},...overrides}});
  vm.runInNewContext(fs.readFileSync(path.join(art,'studio-ui.js'),'utf8').replace('/* @@ADAPTIVE_JS@@ */',fs.readFileSync(path.join(art,'studio-adapters.js'),'utf8')),{document:doc,window:nativeWindow,setInterval:(fn,delay)=>ticks.push([fn,delay]),setTimeout:timer,clearTimeout:clearTimer,Intl,Date});
  return {ids,tabs,listeners,ticks,nativeWindow,html,body,poll,nextDelay,doc};
}
test('real overview script binds card, filter, tabs, profile options and keyboard without a privileged bridge',()=>{
  const {ids,tabs,listeners} = page();
  assert.equal(ids.workTitle.textContent,'AiPC Core');
  assert.equal(ids.pcCount.textContent,'2');
  assert.equal(ids.connect.disabled,true);
  assert.equal(ids.modeValue.textContent,'ask');
  assert.equal(tabs[1].lastElementChild.textContent,'Catalog');
  ids.cats.children[0].events.click();
  assert.equal(ids.overviewPane.hidden,true);
  assert.equal(ids.catalogRows.children.length,1);
  assert.match(ids.catalogRows.children[0].children[0].textContent,/list_entries/);
  assert.match(ids.catalogInspector.children[1].textContent,/list_entries/);
  ids.catalogCategory.events.click();ids.catalogCategoryOption0.events.click();ids.toolSearch.value='colors';ids.toolSearch.events.input();
  assert.match(ids.catalogInspector.children[1].textContent,/color_region/);
  ids.catalogProfile.events.click();ids.catalogProfileOption1.events.click();
  assert.equal(ids.catalogRows.children[0].tag,'p');
  ids.profileInspect.onclick();assert.equal(ids.catalogRows.children.length,1);assert.equal(ids.catalogProfileOption1.getAttribute('aria-selected'),'true');
  tabs.find(b=>b.dataset.page==='settings').onclick();
  ids.languageSearch.events.click();assert.equal(ids.languageOptions.children.length,2);
  assert.equal(ids.settingsProfileList.children.length,2);
  listeners.keydown({key:'Escape'});
  assert.equal(ids.overviewPane.hidden,false);
});
test('late native channel is retried and only a valid roundtrip enables connect',async()=>{
  const gui=page();
  await Promise.resolve();
  assert.equal(gui.ids.connect.disabled,true);
  let onMessage, calls=0, valid=false;
  gui.nativeWindow.chrome={webview:{
    addEventListener:(type,fn)=>{assert.equal(type,'message');onMessage=fn},
    postMessage:msg=>{assert.equal(msg.method,'status');calls++;onMessage({data:{type:'aipc-v1',id:msg.id,result:valid?{state:'idle',count:0,error:''}:{state:'maybe'}}})}
  }};
  const poll=gui.poll;
  await poll();assert.equal(gui.ids.connect.disabled,true);
  valid=true;await poll();assert.equal(gui.ids.connect.disabled,false);assert.equal(calls,2);
});
test('large language list searches native name, English alias or tag; no implicit save',()=>{
  const langs=[['en','English'],['de','Deutsch'],['ar','العربية'],['zh-Hant','繁體中文'],...Array.from({length:125},(_,i)=>['x-'+i,'Test '+i])];
  const {ids,tabs}=page({languages:langs});tabs.find(b=>b.dataset.page==='settings').onclick();
  ids.languageSearch.events.click();assert.equal(ids.languageOptions.children.length,129);
  for(const [text,code] of [['german','de'],['阿',null],['العربية','ar'],['zh hant','zh-Hant']]){
    ids.languageSearch.value=text;ids.languageSearch.events.input();
    const matches=ids.languageOptions.children.filter(x=>x.getAttribute('role')==='option').map(x=>x.dataset.value);
    if(code)assert.deepEqual(matches,[code]);else assert.deepEqual(matches,[]);
    assert.ok(!ids.languageCount);
  }
  ids.languageOptions.children[0].events.click();
  assert.match(ids.languageSearch.value,/zh-Hant$/);
});

test('home search submits typed value to catalog without invoking native tools',()=>{
 const {ids}=page();ids.homeQuery.value='display colors';ids.homeForm.events.submit({preventDefault(){}});assert.equal(ids.toolSearch.value,'display colors');assert.equal(ids.catalogRows.children.length,1);assert.match(ids.catalogInspector.children[1].textContent,/color_region/);
});

test('catalog comboboxes keep uncommitted highlights local; confirm, cancel and outside dismiss work',()=>{
  const {ids,tabs,listeners}=page();tabs.find(b=>b.dataset.page==='catalog').onclick();
  const c=ids.catalogCategory,p=ids.catalogProfile;const key=(el,k)=>el.events.keydown({key:k,preventDefault(){},stopPropagation(){}});
  key(c,'Enter');key(c,'End');assert.equal(c.getAttribute('aria-expanded'),'true');
  assert.equal(ids.catalogCategoryOption0.getAttribute('aria-selected'),'true');assert.equal(ids.catalogRows.children.length,2);
  key(c,'Escape');assert.equal(c.getAttribute('aria-expanded'),'false');assert.equal(ids.catalogRows.children.length,2);
  key(c,'Enter');key(c,'w');key(c,'Enter');assert.equal(ids.catalogRows.children.length,1);assert.equal(ids.catalogCategoryOption2.getAttribute('aria-selected'),'true');
  c.events.click();p.events.click();assert.equal(c.getAttribute('aria-expanded'),'false');assert.equal(p.getAttribute('aria-expanded'),'true');
  listeners.pointerdown({target:ids.toolSearch});assert.equal(p.getAttribute('aria-expanded'),'false');
});

test('window toggle requires trusted click, polls native state and never toggles while loading',async()=>{
 const gui=page();let cb;const calls=[];let max=false;
 gui.nativeWindow.chrome={webview:{addEventListener:(_type,fn)=>cb=fn,postMessage:m=>{calls.push(m.method);const result=m.method==='status'?{state:'idle',count:0,maximized:max}:(max=!max);cb({data:{type:'aipc-v1',id:m.id,result}})}}};
 const button=gui.ids.maximizeButton,poll=gui.poll;await Promise.resolve();
 await button.onclick({isTrusted:true});assert.equal(calls.length,0);
 await poll();await button.onclick({isTrusted:false});assert.deepEqual(calls,['status']);
 await button.onclick({isTrusted:true});assert.equal(button.getAttribute('aria-pressed'),'true');
 await button.onclick({isTrusted:true});assert.equal(button.getAttribute('aria-pressed'),'false');
});
test('draft preferences are local until Save and the native payload uses chosen IDs',async()=>{
 const gui=page();let cb;let saved=null;
 gui.nativeWindow.chrome={webview:{addEventListener:(_t,fn)=>cb=fn,postMessage:m=>{let result=null;if(m.method==='status')result={state:'idle',count:0};if(m.method==='save_preferences')saved=Array.from(m.args);cb({data:{type:'aipc-v1',id:m.id,result}})}}};
 await Promise.resolve();await gui.poll();
 gui.tabs.find(x=>x.dataset.page==='settings').onclick();gui.ids.languageSearch.events.click();gui.ids['langOpt-ru'].events.click();
 gui.ids.settingsProfile.events.click();gui.ids.settingsProfileOption1.events.click();gui.ids.settingsTheme.events.click();gui.ids.settingsThemeOption1.events.click();
 assert.equal(saved,null);await gui.ids.settingsSave.events.click();assert.deepEqual(saved,['ru','minimal','dark']);
});

test('two successful saves preserve the routed HTML body, translated navigation and a working Home',async()=>{
  const gui=page();let cb;const writes=[];
  const base=JSON.parse(gui.ids.initial.textContent).view;
  gui.nativeWindow.chrome={webview:{
    addEventListener:(_type,fn)=>{cb=fn},
    postMessage:m=>{
      const result=m.method==='status'?{state:'idle',count:0}:(()=>{
        assert.equal(m.method,'save_preferences');
        const [lang,profile,theme]=m.args;writes.push([lang,profile,theme]);
        return {...base,lang,profile,theme,strings:{...base.strings,'desktop.overview':lang==='ru'?'Обзор':'Overview','desktop.saved':'OK','title.setup':'Settings'}};
      })();
      cb({data:{type:'aipc-v1',id:m.id,result}});
    }
  }};
  await Promise.resolve();await gui.poll();
  const home=gui.tabs.find(x=>x.dataset.page==='overview'), settings=gui.tabs.find(x=>x.dataset.page==='settings');
  for(const [lang,theme,themeIndex] of [['ru','dark',1],['en','light',0]]){
    settings.onclick();assert.equal(gui.html.dataset.page,'settings');
    gui.ids.languageSearch.events.click();gui.ids['langOpt-'+lang].events.click();
    gui.ids.settingsTheme.events.click();gui.ids['settingsThemeOption'+themeIndex].events.click();
    await gui.ids.settingsSave.events.click();
    assert.ok(gui.body.contains(gui.ids.sheet),'saving a routed view must not replace the document body');
    assert.ok(gui.body.contains(home),'navigation controls must survive Save');
    assert.equal(gui.html.lang,lang);assert.equal(gui.html.dataset.atmosphere,theme==='dark'?'dusk':'dawn');
    assert.equal(home.getAttribute('aria-label'),lang==='ru'?'Обзор':'Overview');
    home.onclick();assert.equal(gui.html.dataset.page,'overview');assert.equal(gui.ids.overviewPane.hidden,false);
  }
  assert.deepEqual(writes,[['ru','compact','dark'],['en','compact','light']]);
});

test('adaptive selection is a draft; browsing templates never writes config or opts into a public check', async()=>{
 const labels=Object.fromEntries(['integrations','appearance','empty','save','search','auto'].map(k=>[k,k]));
 const q=page({adaptive:{model:'auto',client:'auto',labels}});
 const seen=[];let respond;
 q.nativeWindow.chrome={webview:{addEventListener(_,fn){respond=fn},postMessage(m){
   seen.push([m.method,...m.args]); let r;
   if(m.method==='status')r={state:'idle',count:0};
   if(m.method==='adapter_preview')r={model:m.args[0],client:m.args[1],modelName:'An example',clientName:'Auto',modelStatus:'unknown',clientStatus:'unknown',caps:{},context:null,prompt:'Local instructions',config:'',profile:'workspace',activeProfile:'compact'};
   if(m.method==='adapter_updates')r={enabled:false,running:false,last_checked:null,count:0,source:'OpenRouter',last_result:'idle'};
   if(m.method==='adapter_search')r={total:10,next:8,items:[{id:'sample/demo',name:'Demo',status:'documented',group:'Company'}]};
   if(m.method==='adapter_save')r={model:m.args[0],client:m.args[1],labels};
   respond({data:{type:'aipc-v1',id:m.id,result:r}});
 }}};
 await new Promise(r=>setImmediate(r));await q.poll();
 const settings=q.tabs.find(b=>b.dataset.page==='settings');settings.onclick();q.ids.integrationTab.events.click();await new Promise(r=>setImmediate(r));
 assert.equal(q.ids.adapterSave.disabled,true);q.ids.modelPicker.events.click();await new Promise(r=>setImmediate(r));
 q.ids.adapterResults.children[0].events.click();await new Promise(r=>setImmediate(r));assert.equal(q.ids.adapterSave.disabled,false);
 assert.equal(seen.some(a=>a[0]==='adapter_save'||(a[0]==='adapter_updates'&&a[1]!=='status')),false);
 q.ids.adapterSave.events.click({isTrusted:false});await new Promise(r=>setImmediate(r));assert.equal(seen.some(a=>a[0]==='adapter_save'),false);
 await q.ids.adapterSave.events.click({isTrusted:true});assert.deepEqual(seen.filter(x=>x[0]==='adapter_save'),[['adapter_save','sample/demo','auto']]);
 assert.equal(seen.some(a=>a[0]==='connect_local'),false);
});


test('status poll is fast only during startup/transitions, single-flight, suspended while hidden',async()=>{
  const gui=page();let cb,state='idle',hold=false,pending, statusCalls=0,commands=[];
  gui.nativeWindow.chrome={webview:{addEventListener:(_,fn)=>cb=fn,postMessage:m=>{
    const reply=()=>cb({data:{type:'aipc-v1',id:m.id,result:{state,count:state==='connected'?12:0,error:''}}});
    if(m.method==='status'){statusCalls++;if(hold){assert.equal(pending,undefined);pending=reply;return}}
    else if(m.method==='connect_local'){commands.push(m.method);state='connecting'}
    else if(m.method==='disconnect_local'){commands.push(m.method);state='stopping'}
    else assert.fail(m.method);
    reply()
  }}};
  await Promise.resolve(); assert.deepEqual(gui.nextDelay(),[125]);
  await gui.poll();assert.deepEqual(gui.nextDelay(),[1200]);
  await gui.ids.connect.events.click();assert.deepEqual(gui.nextDelay(),[0]);
  await gui.poll();assert.deepEqual(gui.nextDelay(),[125]);assert.equal(gui.ids.connect.disabled,true);
  state='connected';await gui.poll();assert.deepEqual(gui.nextDelay(),[1200]);assert.equal(gui.ids.connect.disabled,false);
  await gui.ids.connect.events.click();await gui.poll();assert.deepEqual(gui.nextDelay(),[125]);
  state='idle';await gui.poll();assert.deepEqual(gui.nextDelay(),[1200]);
  assert.deepEqual(commands,['connect_local','disconnect_local']);
  gui.doc.hidden=true;gui.listeners.visibilitychange();assert.deepEqual(gui.nextDelay(),[]);
  gui.doc.hidden=false;gui.listeners.visibilitychange();assert.deepEqual(gui.nextDelay(),[0]);
  hold=true; const inflight=gui.poll();await Promise.resolve();await Promise.resolve();
  assert.ok(pending);const count=statusCalls;
  gui.listeners.visibilitychange();await gui.poll();assert.equal(statusCalls,count);
  hold=false;pending();pending=undefined;await inflight;assert.deepEqual(gui.nextDelay(),[1200]);
});
