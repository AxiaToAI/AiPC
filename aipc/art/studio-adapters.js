/* Read-only catalog views. Only explicit buttons commit a chosen ID, copy a
 * preview, or allow the public catalog check. No MCP tool is callable here. */
let settingsTab='appearance', adapterDraft=null, adapterEpoch=0;
function adapterTabs(body,form){
  if(!data.adaptive)return;
  const a=data.adaptive,L=a.labels||{},label=k=>L[k]||k;
  const bar=node('div','','adapter-tabs');bar.setAttribute('role','group');bar.setAttribute('aria-label',t('title.setup'));
  const main=node('section','','adapter-panel');main.id='adapterPanel';
  function tab(k,txt){let b=action(label(txt),()=>activate(k));b.setAttribute('aria-controls',k==='appearance'?'appearancePanel':'adapterPanel');b.id=k==='appearance'?'appearanceTab':'integrationTab';return b}
  form.id='appearancePanel';const first=tab('appearance','appearance'),second=tab('integrations','integrations');bar.append(first,second);
  body.insertBefore(bar,form);body.append(main);
  function activate(k){settingsTab=k;form.hidden=k!=='appearance';main.hidden=k!=='integrations';first.setAttribute('aria-pressed',String(!form.hidden));second.setAttribute('aria-pressed',String(!main.hidden));++adapterEpoch;
    if(k==='integrations')renderAdapters(main);else main.replaceChildren()}
  activate(settingsTab);
}
function renderAdapters(main){
  const token=adapterEpoch,meta=data.adaptive,L=meta.labels,label=k=>L[k]||k;
  const live=()=>token===adapterEpoch&&where==='settings'&&settingsTab==='integrations'&&main.isConnected;
  if(!adapterDraft)adapterDraft={model:meta.model||'auto',client:meta.client||'auto'};
  const draft=adapterDraft;
  const locale=(()=>{try{return Intl.getCanonicalLocales(data.lang)[0]}catch(_){return 'en'}})();
  main.replaceChildren();
  const top=node('div','','adapter-main'),left=node('div','','adapter-picker-group');
  const foot=node('div','','adapter-save'),notice=node('span','','desk-state');notice.id='adapterStatus';notice.setAttribute('aria-live','polite');
  const save=action(t('desktop.save'),async e=>{if(!e.isTrusted||!loaded)return;save.disabled=true;const res=await call('adapter_save',draft.model,draft.client);
    if(!live())return;if(res?.labels){data.adaptive=res;notice.textContent=t('desktop.saved')}else notice.textContent=t('act.error');checkDirty()});
  save.id='adapterSave';foot.append(save,notice);
  function checkDirty(){save.disabled=!loaded||(draft.model===data.adaptive.model&&draft.client===data.adaptive.client)}
  const preview=node('div','','adapter-preview');preview.id='adapterDetails';
  const picker=node('section','','adapter-browser');picker.id='adapterBrowser';picker.hidden=true;
  const values={};let searchEpoch=0,detailEpoch=0,updateEpoch=0,timer;
  function choose(kind,ident){draft[kind]=ident;picker.hidden=true;notice.textContent='';values[kind].idNode.textContent=ident;
    values[kind].nameNode.textContent=ident==='auto'?label('auto'):ident;values[kind].button.setAttribute('aria-expanded','false');values[kind].button.focus();
    checkDirty();showDetails()}
  function selector(kind,heading,icon){
    const group=node('div','','adapter-card'),title=node('span',label(heading),'little'),button=action('',()=>openPicker(kind));button.className='adapter-select';button.id=kind==='model'?'modelPicker':'clientPicker';
    button.setAttribute('aria-haspopup','dialog');button.setAttribute('aria-expanded','false');button.setAttribute('aria-controls','adapterBrowser');
    const glyph=node('span','','ic '+icon);glyph.setAttribute('aria-hidden','true');
    const info=node('span','','adapter-selection'),nameNode=node('strong',draft[kind]==='auto'?label('auto'):draft[kind]),idNode=node('bdi',draft[kind]);idNode.dir='ltr';info.append(nameNode,idNode);
    const chevron=node('span','','adapter-chevron');chevron.setAttribute('aria-hidden','true');button.append(glyph,info,chevron);title.id=kind+'Label';button.setAttribute('aria-labelledby',title.id+' '+kind+'Chosen');nameNode.id=kind+'Chosen';group.append(title,button);values[kind]={button,idNode,nameNode};
    left.append(group)}
  selector('model','choose_model','ic-pc');selector('client','choose_client','ic-catalog');
  // A non-modal, keyboard-operable picker. Focus returns to its opener after selection.
  function openPicker(kind){
    if(!live())return;++searchEpoch;clearTimeout(timer);picker.hidden=false;picker.replaceChildren();let offset=0;
    for(const k of ['model','client'])values[k].button.setAttribute('aria-expanded',String(k===kind));
    picker.setAttribute('role','dialog');picker.setAttribute('aria-label',label(kind==='model'?'choose_model':'choose_client'));
    const title=node('h3',label(kind==='model'?'models':'clients')),close=action('',()=>closePicker());close.className='adapter-close';close.setAttribute('aria-label',t('desktop.close'));close.append(node('span','','ic ic-x'));
    const head=node('header','','adapter-subhead');head.append(title,close);
    const search=node('input');search.type='search';search.id='adapterSearch';search.maxLength=96;search.autocomplete='off';search.placeholder=label('search');search.setAttribute('aria-label',label('search'));
    const list=node('div','','adapter-results');list.id='adapterResults';const nav=node('div','','adapter-paging');
    const prev=action(label('previous'),()=>{offset=Math.max(0,offset-8);query()}),next=action(label('next'),()=>{offset+=8;query()}),count=node('output');count.id='adapterCount';nav.append(prev,count,next);
    const auto=action(label('auto'),()=>choose(kind,'auto'));auto.className='adapter-auto';auto.setAttribute('aria-pressed',String(draft[kind]==='auto'));
    picker.append(head,search,auto,list,nav);
    function closePicker(){++searchEpoch;clearTimeout(timer);picker.hidden=true;values[kind].button.setAttribute('aria-expanded','false');values[kind].button.focus()}
    picker.onkeydown=e=>{if(e.key==='Escape'){e.preventDefault();e.stopPropagation();closePicker()}else if(['ArrowDown','ArrowUp'].includes(e.key)){
      const bs=Array.from(list.querySelectorAll('button'));if(!bs.length)return;let i=bs.indexOf(document.activeElement);i=e.key==='ArrowDown'?Math.min(bs.length-1,i+1):Math.max(0,i<0?bs.length-1:i-1);
      e.preventDefault();bs[i].focus()}}
    async function query(){const rev=++searchEpoch,needle=search.value.trim().slice(0,96);prev.disabled=next.disabled=true;
      const r=await call('adapter_search',kind==='model'?'models':'clients',needle,String(offset));if(!live()||picker.hidden||rev!==searchEpoch)return;
      list.replaceChildren();const arr=Array.isArray(r?.items)?r.items:[];for(const row of arr){
        let b=action('',()=>choose(kind,row.id));b.className='adapter-result';b.setAttribute('aria-pressed',String(draft[kind]===row.id));
        const cell=node('span'),nm=node('strong',row.name),sub=node('bdi',row.id);sub.dir='ltr';cell.append(nm,sub);const st=node('small',label(row.status||'unknown'));b.append(cell,st);list.append(b)}
      if(!arr.length)list.append(node('p',r?label('empty'):t('desktop.disconnected'),'adapter-muted'));
      if(kind==='model'&&needle&&/^[A-Za-z0-9][A-Za-z0-9._:/@+~-]{0,95}$/.test(needle)&&r&&r.total===0){
        const b=action(label('unknown')+' · '+needle,()=>choose('model',needle));b.className='adapter-result';list.append(b)}
      const total=Number(r?.total)||0;count.textContent=total?(offset+1)+'–'+Math.min(offset+arr.length,total)+' / '+total:'0';
      prev.disabled=!r||offset<=0;next.disabled=!r||r.next==null;}
    search.addEventListener('input',()=>{offset=0;++searchEpoch;clearTimeout(timer);timer=setTimeout(query,120)});
    search.focus();query();
  }
  function line(parent,k,v){let a=node('div');a.append(node('dt',label(k)),node('dd',v));parent.append(a)}
  function marked(s){return [true,false].includes(s)?label(s?'yes':'no'):label('not_listed')}
  function snippet(name,value,hint){
    const el=node('details','','adapter-snippet'),summary=node('summary',label(name));el.append(summary);
    if(hint)el.append(node('p',hint,'adapter-muted'));
    if(!value)return el;
    const box=node('textarea');box.value=value;box.readOnly=true;box.rows=4;box.dir='ltr';box.setAttribute('aria-label',label(name));box.spellcheck=false;
    const copy=action(label('copy'),async e=>{if(!e.isTrusted)return;try{
      // Write the already-visible text only. Never read or poll the clipboard.
      if(navigator.clipboard?.writeText)await navigator.clipboard.writeText(box.value);
      else{box.focus();box.select();if(!document.execCommand('copy'))throw Error()}
      copy.textContent=label('copied')
    }catch(_){box.focus();box.select();copy.textContent=label('select_copy')}});
    copy.className='adapter-copy';el.append(box,copy);return el}
  async function showDetails(){
    const rev=++detailEpoch;preview.setAttribute('aria-busy','true');let x=await call('adapter_preview',draft.model,draft.client);
    if(!live()||rev!==detailEpoch)return;preview.removeAttribute('aria-busy');preview.replaceChildren();
    if(!x){preview.append(node('p',t('desktop.disconnected'),'adapter-muted'));return}
    values.model.nameNode.textContent=x.model==='auto'?label('auto'):x.modelName;values.client.nameNode.textContent=x.client==='auto'?label('auto'):x.clientName;
    const head=node('div','','adapter-subhead');head.append(node('h3',label('compatibility')),node('span',label(x.modelStatus),'adapter-badge'));preview.append(head);
    const dl=node('dl','','adapter-specs');for(const k of ['native_tools','vision','structured_output'])line(dl,k,marked(x.caps[k]));line(dl,'context',x.context?new Intl.NumberFormat(locale).format(x.context):label('not_listed'));preview.append(dl);const p=node('p',label('active_profile')+': '+x.activeProfile+' · '+label('example_profile')+': '+x.profile,'adapter-muted');preview.append(p);

    preview.append(snippet('prompt',x.prompt,label('limits')),snippet('config',x.config,x.config?[label(x.clientStatus),x.format,x.profile].filter(Boolean).join(' · '):label('manual_only')));
    if(x.source||x.clientSource){const info=node('details','','adapter-snippet adapter-sources');info.append(node('summary',label('source')));for(const src of [x.source,x.clientSource].filter(Boolean))info.append(node('p',src,'adapter-source'));preview.append(info)}
  }
  const updates=node('section','','adapter-updates'),header=node('div','','adapter-subhead'),state=node('p','','adapter-muted');state.id='metadataStatus';state.setAttribute('aria-live','polite');
  const run=action(label('check'),e=>{if(e.isTrusted&&loaded)refresh('check')});run.id='metadataCheck';run.className='adapter-copy';run.disabled=!loaded;
  const autoLabel=node('label','','adapter-toggle'),auto=node('input');auto.type='checkbox';auto.setAttribute('role','switch');auto.id='metadataAuto';auto.disabled=!loaded;
  auto.addEventListener('change',e=>{if(!e.isTrusted||!loaded)return;refresh(auto.checked?'enable':'disable')});autoLabel.append(auto,node('span',label('auto_check')));
  header.append(node('h3',label('metadata')),autoLabel,run);updates.append(header,state,node('p',label('continuous'),'adapter-muted'));
  async function refresh(which){const rev=++updateEpoch;
    if(which!=='status'){run.disabled=true;auto.disabled=true}
    let s=await call('adapter_updates',which);if(!live()||rev!==updateEpoch)return;
    if(!s){auto.disabled=true;run.disabled=!loaded;state.textContent=t('desktop.disconnected');return}
    run.disabled=s.running||!loaded;auto.disabled=!loaded;auto.checked=!!s.enabled;
    const key=s.running?'checking':s.last_result==='cooldown'?'cooldown':['offline','invalid_response','cache_error'].includes(s.last_result)?'offline':s.last_checked?(s.stale?'offline':'ready'):'never';
    const dt=s.last_checked?new Intl.DateTimeFormat(locale,{dateStyle:'short',timeStyle:'short'}).format(new Date(s.last_checked*1000)):'';
    const diff=s.added_since_previous==null?'':(s.added_since_previous||s.removed_since_previous?label('delta')+': +'+s.added_since_previous+' / −'+s.removed_since_previous:label('unchanged'));state.textContent=[s.source,label(key),dt?label('checked')+': '+dt:'',dt?label('cached')+': '+s.count:'',diff].filter(Boolean).join(' · ');
    if(s.running)setTimeout(()=>{if(live())refresh('status')},1300)}
  left.append(foot);top.append(left,preview);main.append(top,picker,updates);checkDirty();showDetails();refresh('status');
}

