(() => {
  'use strict';
  sessionStorage.setItem("freehand.splashed","1");
  const root = __WORK__, pending = new Map();
  let sequence=0, pane, content, tools, caption, audio, playing, save, changed=false, folder='', generation=0;
  const node=(tag,cls='',text='')=>{const n=document.createElement(tag); n.className=cls; n.textContent=text; return n};
  const tap=fn=>async(...args)=>{try{await fn(...args)}catch(e){toast(e.message||String(e))}};
  function button(label,fn,cls='os-button') {
    const b=node('button',cls,label);
    b.type='button'; b.onclick=tap(fn); return b;
  }
  const request=(op,args={})=>new Promise((resolve,reject)=>{
    const id=++sequence;
    pending.set(id,{resolve,reject});
    window.webkit.messageHandlers.agentos.postMessage(JSON.stringify({id,op,args,secret:'__BRIDGE__'}));
  });
  __ICONS_JS__
  __APPS_JS__
  __TOOLS_JS__
  const pics={
    pen:'M14 5l5 5M4 20l5-1L21 7a2 2 0 0 0 0-3l-1-1a2 2 0 0 0-3 0L5 15Z',
    table:'M5 4h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM3 10h18M3 15h18M10 4v16',
    calendar:'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM8 3v4m8-4v4M3 10h18m-13 5 3 3 5-5',
    book:'M12 6Q6 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1Zm0 0v14',
    arrow:'m6 9 6 6 6-6',
    spark:'M9 4q1 7 8 8-7 1-8 8-1-7-7-8 6-1 7-8ZM18 2v6m-3-3h6m-2 11v5m-2.5-2.5h5',
    note:'M12 4H6a2 2 0 0 0-2 2v12q0 2 2 2h12q2 0 2-2v-6M16 5l3 3M10 14l3-.5 8-8-3-3-8 8Z',
    desktop:'M4 4h16q2 0 2 2v10q0 2-2 2H4q-2 0-2-2V6q0-2 2-2Zm4 17h8m-4 0v-3',
    store:'M4 8h16l1 13H3L4 8ZM8 10V7a4 4 0 1 1 8 0v3M9 15h6m-3-3v6',
    files:'M3 7V5a1 1 0 0 1 1-1h6l2 3h8a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Zm0 3h18',
    web:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0Zm-18 0h18M12 3q-8 9 0 18 8-9 0-18',
    doc:'M13 3H5v18h14V9Zm0 0v6h6m-11 4h8m-8 4h5',
    media:'M3 6a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Zm7 3 5 3-5 3Z',
    power:'M12 2v10M6 5a9 9 0 1 0 12 0',
    screen:'M2 4h20v13H2Zm6 17h8m-4-4v4M6 9h2l2-2 3 6 2-4h3',
    code:'m4 6 6 6-6 6m8 0h8',
    close:'M6 6l12 12M6 18 18 6'
  };
  function glyph(key) {
    const n=node('span','os-glyph');
    n.innerHTML='<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"><path d="'+pics[key]+'"/></svg>';
    return n;
  }
  function mark(size,full=false) {
    const el=node('span','os-mark');
    const variants=full?['__HORIZONTAL__','__HORIZONTAL_DARK__']:
        size<=32?['__MARK_SMALL__','__MARK_SMALL_DARK__']:['__MARK__','__MARK_DARK__'];
    for (const data of variants) {
      const img=node('img');
      img.alt=full?'AgentOS':'';
      img.src='data:image/svg+xml;base64,'+data;
      img.height=size;
      el.append(img);
    }
    return el;
  }
  __ASSISTANT_JS__
  __PI_DESKTOP_JS__
  function powerChoice(note,proceed){
    const {dialog,body}=choiceDialog('进度已暂存');
    dialog.classList.add('power-choice');
    const actions=node('div','power-actions');
    const wait=button('接电后再做',()=>dialog.close(),'os-button os-blue power-wait');
    actions.append(wait,button(proceed,()=>dialog.close('go'),'os-button power-go'));
    const lines=note.split('。').map(s=>s.trim()).filter(Boolean);
    const copy=node('div','power-note');
    for(const text of [lines.slice(0,2).join(' · '),lines[2],lines.slice(3).join('。')]){
      if(text)copy.append(node('p','',text+'。'));
    }
    body.append(copy,actions);
    wait.focus();
    return new Promise(resolve=>dialog.addEventListener('close',()=>resolve(dialog.returnValue==='go'),{once:true}));
  }
  function powerList(parent,kind,restore){
    const list=node('section','power-list');
    parent.append(list);
    tap(async()=>{
      const items=await request('powerPaused',{kind});
      if(!list.isConnected)return;
      for(const item of items){
        const row=node('article','power-row');
        const title=kind==='photos'?('照片 · '+(item.path==='.'?'~/agent':item.path)):('票据 '+item.paths.length+' 份 · '+item.paths[0]);
        const actions=node('div','power-actions');
        actions.append(button('继续核对',()=>restore(item),'os-button power-open'),button('移除',async()=>{
          if(!await confirmDialog('移除这份暂存？','仅移除选择记录，原件不受影响。','移除'))return;
          await request('powerForget',{kind,key:item.key});row.remove();
        },'os-link power-remove'));
        row.append(node('small','','低电量时暂存 · '+new Date(item.when*1000).toLocaleString('zh-CN',{hour12:false})),node('strong','',title),actions);
        list.append(row);
      }
    })();
  }
  __COMPARISON_JS__
  __WEB_SEARCH_JS__
  __MEDIA_JS__
  __EXPENSE_JS__
  function welcome(box,ready) {
    box.classList.add('os-home');
    box.append(assistantFace(),node('h2','','你好，我是 AgentOS'));
    compareRequest('phone-available').then(present=>{
      if(!present||!box.isConnected||box.querySelector('.cmp-arrival'))return;
      const next=button('查看手机草稿',()=>compareHome('接续手机草稿',null,null,true),'os-button cmp-arrival');
      next.prepend(glyph('doc'));
      next.append(node('span','','›'));
      box.append(next);
    }).catch(()=>{});
    const picker=document.querySelector('.os-connect');
    if(picker)picker.querySelector('span.label').textContent=ready?'管理模型':'启用 AI 对话';
    piPlaceholder();
    return box;
  }
  async function sheet(name){
    if(!await discard())return false;
    const path=await request('template',{name});
    await open(path);toast('已保存到工作文件');return path;
  }
  function homeActions(){
    const start=node('div','os-start');
    for(const [key,label,run] of [
      ['web','比较网页',()=>compareHome()],['pen','写笔记',()=>quickNote('')],['table','做预算表',()=>sheet('budget')],
      ['calendar','会议纪要',()=>sheet('minutes')],['code','写代码',()=>runApp({key:'geany',action:'open'})],
      ['book','使用指南',()=>open('使用指南.md')]]){
      const b=button(label,run,'os-short '+key);
      b.prepend(glyph(key));start.append(b);
    }
    return start;
  }
  async function quickNote(text){
    if(!await discard())return false;
    const path='笔记 '+(await request('localTime')).stamp+'.md';
    await request('save',{path,text});
    await open(path);
    if(text)toast('已保存到工作文件');return path;
  }
  function compose(s) {setInput(input.value+ (input.value?'\n':'') + s); grow(); input.focus()}
  let parentView=null,returningToParent=false;
  async function goBack(){
    if(returningToParent)return false;
    returningToParent=true;
    try{return await (parentView||hide)()}
    finally{returningToParent=false}
  }
  function backButton(label,action){
    parentView=action;
    const b=button(label,goBack,'os-button os-back');
    b.title=label+' (Esc)';
    tools.append(b);
  }
  async function discard() {
    if(changed && !await confirmDialog('文档尚未保存','要丢弃刚才的改动吗？','丢弃',{danger:true})) return false;
    if(beforeClose){await beforeClose();beforeClose=null}
    if(pane)delete pane.dataset.task;
    document.querySelector('.cmp-summary')?.remove();
    activeCompare='';activeList=null;parentView=null;
    piContext=null;
    changed=false; save=null; generation++;
    return true;
  }
  async function hide() {
    if(!await discard())return false;
    if(piTicket)await piStop();
    document.body.classList.remove('os-open'); pane.hidden=true; content.replaceChildren();
    return true;
  }
  async function panel(title) {
    if(!await discard()) return false;
    if(piTicket&&!({comparison:['比较文档','网页比较'],expenses:['报销整理'],photos:['查找本地文件','按月份整理照片']}[piTicket.kind]||[]).includes(title))await piStop();
    await request('hideWeb');
    if(view.drawer)closeDrawer();
    document.body.classList.add('os-open'); pane.hidden=false;
    caption.textContent=title; caption.title=title; tools.replaceChildren(); content.replaceChildren();
    content.className='os-content'; return true;
  }
  const base=p=>p.split('/').pop();
  const parent=p=>p.split('/').slice(0,-1).join('/');
  const join=(d,n)=>d?d+'/'+n:n;
  const isAudio=p=>/\.(ogg|mp3|wav|m4a|flac|opus)$/i.test(p);
  const isVideo=p=>/\.(webm|mp4|m4v|ogv)$/i.test(p);
  const isPic=p=>/\.(png|jpg|jpeg|webp|gif|bmp)$/i.test(p);
  const keyFor=f=>f.dir?'files':isVideo(f.name)||isAudio(f.name)?'media':'doc';
  const labelSize=n=>n>1048576?(n/1048576).toFixed(1)+' MB':n>1024?Math.round(n/1024)+' KB':n+' B';
  async function create(dir=folder) {
    const name=await askText('新建文档','输入文件名，可使用 .md、.txt、.py 或 .rs。','未命名.md');
    if (!name)return;
    if(!await discard())return;
    const path=join(dir,name);
    await request('save',{path,text:''});
    await open(path);
  }
  async function list(dir='',media=false,place=null) {
    if(!await panel(media?'媒体':'工作文件'))return;
    folder=dir;
    const stamp=generation;
    const items=await request('ls',{path:dir});
    if(stamp!==generation)return;
    const reload=()=>list(dir,media);
    if(media)tools.append(button('查找',()=>findLocal({path:dir||'.'}),'os-button os-blue open-find'),button('刷新',reload));
    else tools.append(button('新建',()=>create(dir)),button('建文件夹',async()=>{
      const name=await askText('新建文件夹','输入名称');
      if(name){await request('mkdir',{path:join(dir,name)});await reload()}
    }),button('刷新',reload));
    const crumbs=node('div','os-crumbs');
    crumbs.append(button('agent',()=>list('',media),'os-link'));
    let d='';
    for(const x of dir.split('/').filter(Boolean)){
      d=join(d,x); const next=d;
      crumbs.append(node('span','',' / '),button(x,()=>list(next,media),'os-link'));
    }
    const filter=node('input','os-filter'); filter.placeholder='搜索此文件夹';
    const rows=node('div','os-rows');
    content.append(crumbs,filter);trackBar();content.append(rows);
    if(place)filter.value=place.filter;
    let anchor;
    function draw(){
      rows.replaceChildren();
      for(const item of items){
        const {path,name}=item;
        if(!name.toLowerCase().includes(filter.value.toLowerCase()) || (media && !item.dir && keyFor(item)!=='media'))continue;
        const row=node('div','os-row');
        const b=button('',()=>{
          if(item.dir)return list(path,media);
          if(!isVideo(path))return open(path);
          const origin=captureList(filter,b,path);
          return open(path,1,()=>list(dir,media,origin),'返回列表');
        },'os-file');
        if(path===place?.path)anchor=b;
        b.append(glyph(keyFor(item)),node('span','',name),node('small','',item.dir?'':labelSize(item.size)));
        const menu=button('•••',async()=>{
          const reader=!item.dir&&/\.(?:txt|epub|pdf)$/i.test(name)?[{label:'用轻阅打开',value:'reader'}]:[];
          const act=await choose(name,null,[...reader,{label:'添加到对话',value:'chat'},{label:'重命名',value:'mv'},{label:'移到废纸篓',value:'del'}]);
          if(act==='reader')await readAndroid(path);
          if(act==='chat')compose('@'+root+'/'+path+' ');
          if(act==='mv'){
            const to=await askText('重命名','输入新名称',name);
            if(to && to!==name){await request('rename',{path,to:join(dir,to)});await reload()}
          }
          if(act==='del'&& await confirmDialog('移到废纸篓？',name,'移动')){
            const from=await request('trash',{path}); await reload();
            toast('已移到废纸篓',['撤销',tap(async()=>{await request('rename',{path:from,to:path});await reload()})]);
          }
        },'os-more');
        menu.setAttribute('aria-label',name+' 的操作'); row.append(b,menu); rows.append(row);
      }
      if(!rows.childElementCount) rows.append(node('p','os-note','没有匹配的文件'));
    }
    filter.oninput=draw; draw();restoreList(place,filter,anchor);
  }
  async function open(path,page=1,returnTo=null,backLabel='返回比较') {
    if(/\.agentos\.zip$/i.test(path))return expenses(path);
    if(isAudio(path))return playMusic(path);
    if(!await panel(base(path)))return;
    if(isVideo(path))return showVideo(path,generation,returnTo,backLabel);
    if(returnTo)backButton(backLabel,returnTo);
    folder=parent(path);
    const stamp=generation;
    const actions=returnTo&&/\.md$/i.test(path)?node('div','report-actions'):tools;
    actions.append(button('文件',()=>list(folder)),button('加到对话',()=>compose('@'+root+'/'+path+' ')));
    const editor=path.match(/\.([a-z0-9]+)$/i)?.[1].toLowerCase();

    const target=({xlsx:'libreoffice-calc',docx:'libreoffice-writer',pptx:'libreoffice-impress',pdf:'evince',
      py:'geany',rs:'geany',txt:'geany',md:'geany',png:'gimp',jpg:'gimp',jpeg:'gimp'})[editor];
    if(typeof target==='string'){
      const name=product(target).name.replace('LibreOffice ','');
      actions.append(button('用 '+name+' 打开',async()=>{
        if(changed)await save();
        await runApp({action:'open',key:target,path});
      }));
    }
    const doc=await request('read',{path,page});
    if(stamp!==generation)return;
    if(isReceipt(path)||editor==='csv'||(editor==='xlsx'&&Object.keys(doc.sheets||{}).length===1)){
      actions.append(button('整理报销',async()=>{
        if(changed){
          if(!await confirmDialog('先保存明细改动？','将以保存后的明细作为核对依据。','保存'))return;
          await save();
        }
        return expenses(path);
      },'os-button ex-start'));
    }
    if(path.endsWith('.panel.json')){
      const schema=JSON.parse(doc.text), fields=[];
      if(!Array.isArray(schema.fields)||schema.fields.length>32)throw new Error('表单最多支持 32 项');
      content.append(node('h2','',schema.title),node('p','',schema.description));
      for(const field of schema.fields){
        const label=node('label','os-field',field.label);
        const control=node(field.choices?'select':'input','os-filter');
        if(field.choices)for(const v of field.choices.slice(0,100))control.append(new Option(v,v));
        if(field.default!==undefined)control.value=field.default;
        label.append(control);content.append(label);fields.push([field.label,control]);
      }
      content.append(button('带入对话',()=>compose(schema.title+'\n'+fields.map(([k,c])=>k+' · '+c.value).join('\n')),'os-button os-blue'));
    }else if(doc.image){
      const pic=node('img','os-image'); pic.src=doc.image;pic.alt=base(path);content.append(pic);
      if(doc.pages){
        const prev=button('‹',()=>open(path,page-1)),next=button('›',()=>open(path,page+1));
        prev.disabled=page<=1;next.disabled=page>=doc.pages;
        tools.append(prev,node('small','',page+' / '+doc.pages),next);
      }
    }else if(doc.document!==undefined)content.append(node('article','os-paper',doc.document));
    else if(doc.sheets) {
      for(const [name,rows] of Object.entries(doc.sheets)){
        const table=node('table','os-table');
        const report=Object.hasOwn(doc.sheets,'核对记录')&&Object.hasOwn(doc.sheets,'分类合计');
        const currencyCol=doc.moneyColumns?.[name]??rows[0]?.findIndex(c=>/^(?:金额|报销金额|价税合计|含税金额|消费金额|合计金额|amount|total)$/i.test(c));
        for(const row of rows){
          const tr=node('tr');
          row.forEach((value,index)=>{
            const money=report&&row!==rows[0]&&index===currencyCol&&/^[0-9]{1,12}(?:\.[0-9]{1,2})?$/.test(value);
            const date=/^\d{4}-\d{2}-\d{2}$/.test(value);
            const cell=node('td',money?'os-money':date?'os-date':'',money?Number(value).toFixed(2):value);
            tr.append(cell);
          });
          table.append(tr);
        }
        const scroll=node('div','os-sheet-scroll');
        scroll.setAttribute('role','region');scroll.ariaLabel=name;scroll.tabIndex=0;
        scroll.append(table);
        content.append(node('h3','',name),scroll);
      }
    }else{
      const area=node('textarea','os-editor'); area.value=doc.text; area.spellcheck=false;
      content.classList.add('os-writing'); content.append(area);
      const saveBtn=button('保存',()=>save(),'os-button os-blue');
      saveBtn.disabled=true;
      area.oninput=()=>{changed=area.value!==doc.text;saveBtn.disabled=!changed;caption.textContent=base(path)+(changed?' •':'')};
      save=async()=>{
        const text=area.value;
        doc.revision=await request('save',{path,text,revision:doc.revision});
        doc.text=text; area.oninput();toast('已保存');
      };
      if(editor==='csv')tools.append(button('补齐一列',async()=>{
        if(changed){if(!await confirmDialog('先保存改动？','将使用保存后的表格分析样例。','保存'))return;await save()}
        await selectTable(path);
      }));
      if(/\.(md|markdown)$/i.test(path)){
        const paper=node('article','os-paper say'); paper.hidden=true;content.append(paper);
        const flip=button('预览',()=>{
          paper.hidden=!paper.hidden; area.hidden=!area.hidden; flip.textContent=area.hidden?'编辑':'预览';
          if(!area.hidden)area.focus();
          else if(!previewComparison(paper,area.value))paper.innerHTML=markdown(area.value);
        });
        tools.append(flip);
        if(doc.text)flip.click();
      }
      tools.append(saveBtn);
      if(actions!==tools){
        actions.id='report-actions';actions.hidden=true;
        const more=button('更多',()=>{
          actions.hidden=!actions.hidden;
          more.setAttribute('aria-expanded',String(!actions.hidden));
          more.textContent=actions.hidden?'更多':'收起';
        },'os-button report-more');
        more.setAttribute('aria-expanded','false');
        more.setAttribute('aria-controls',actions.id);
        actions.onclick=()=>{if(!actions.hidden)more.click()};
        tools.append(more,actions);
      }
      if(!area.hidden)area.focus();
    }
  }
  async function browse(url) {
    if(!url)url=await askText('浏览网页','输入网址，或搜索关键词。','',{action:'浏览'});
    if(!url || !await hide())return;
    if(!/^https?:\/\//i.test(url))url=/^(\S+\.\S+|localhost[:/])/.test(url)?'https://'+url:'https://www.bing.com/search?q='+encodeURIComponent(url);
    await request('web',{url});
  }
  function volume(n){
    const v=Math.min(100,Math.max(0,Number(n)))/100;
    audio.volume=v;
    for(const video of document.querySelectorAll('video'))video.volume=v;
    keep('freehand.agentos.volume',v);
  }
  async function system() {
    if(!await panel('AgentOS'))return;
    const tag=generation;
    const info=node('section','os-spec');
    const line=node('label','os-volume','播放音量');
    const slider=node('input'); slider.type='range';slider.value=audio.volume*100;
    slider.oninput=()=>volume(slider.value);line.append(slider);
    const quit=button('关闭系统',()=>window.AgentOS.shortcut('session','shutdown'));
    content.append(line,button('我的工具',()=>toolbox()),button('模型与服务',()=>openSettings('account')),button('外观',()=>openSettings('appearance')),button('语音和网络',()=>window.tokenSettings()),button(document.body.classList.contains('trial')?'结束试用':'切换用户',()=>window.tokenLogout()),info,quit);
    const [s,{profile}]=await Promise.all([request('status'),request('device',{name:'profile'})]);
    const display=profile.display;
    const inputs=Object.entries({keyboard:'键盘',pointer:'指针',touch:'触屏',stylus:'笔'}).filter(([key])=>profile.input[key]).map(([,label])=>label);
    const size=display?display.width+' × '+display.height+' · '+(display.orientation==='portrait'?'竖屏':display.orientation==='square'?'方屏':'横屏'):'未检测';
    if(generation!==tag)return;
    for(const [k,v] of [['内核','Linux '+s.kernel],['架构',profile.architecture],['系统字体',profile.fonts?.join(' · ')||'系统默认'],['显示',size],['检测到的输入设备',inputs.join(' · ')||'未检测到'],['环境','Rust '+s.rust+'  ·  Python '+s.python],['用户','UID '+s.uid],['运行中',s.tasks+' 个进程'],['可用内存',s.memory+' / '+s.ram+' MiB'],['剩余空间',s.free+' / '+s.total+' GiB'],['网络',s.net.join(' · ')||'离线']]){
      const row=node('div','',k);row.append(node('strong','',v));info.append(row);
    }
  }
  const actions={
    app:runApp,adapt:toolReceipt,android:androidReceipt,androidContinue:d=>resumeAndroid(d.key,d.revision),
    files:d=>list(d.path||''),open:d=>open(d.path),web:d=>browse(d.url),volume:d=>volume(d.value),settings:system,
    pause:()=>document.querySelectorAll('audio,video').forEach(v=>v.pause()),
    resume:()=>playback('resume'),
    install:async d=>{
      const file=await request('read',{path:d.path});
      if(!file.text)throw new Error('请选择 SKILL.md 文本');
      const text=node('pre','os-review',file.text);
      if(await confirmDialog('安装本地技能？','技能会影响之后的 Agent 会话。请先审阅 '+d.path,'确认安装',{extra:text})){
        const name=await request('install',{path:d.path,revision:file.revision});
        toast('技能已安装 · '+name);
      }
    }
  };
  const receive=(kind,d)=>{
    if(kind==='result'){
      const {resolve,reject}=pending.get(d.id)||{}; pending.delete(d.id);
      if(d.error)reject?.(new Error(d.error));else resolve?.(d.data);
    }
    if(kind==='shopError')toast(d);
    if(kind==='link')compose(d+' ');
    if(kind==='comparePage')tap(offerComparison)(true);
    if(kind==='action' && Object.hasOwn(actions,d.op))tap(actions[d.op])(d);
  };
  // Local intent only. Bind the confirmation to one actual hardware identifier.
  function levelIntent(text){
    const lead=text.replace(/^(?:请帮我|帮我|请)?(?:把|将)?/,'').replace(/[。！!]$/,'');
    const level=lead.match(/^(屏幕亮度|亮度|媒体音量|系统音量|扬声器音量|音量|麦克风音量|brightness|volume|media volume)\s*(?:调到|调至|设为|设置为|设置到|to)?\s*(-?\d{1,6})\s*[%％]?$/i);
    const mute=lead.match(/^(系统|扬声器|麦克风)?(取消静音|解除静音|静音)$/);
    if(!level&&!mute)return false;
    return adjustLevel(level,mute);
  }
  async function adjustLevel(level,mute){
    const target=(level||mute)[1]||'系统';
    const light=/亮度|brightness/i.test(target),media=/媒体|media/i.test(target);
    const mic=target.startsWith('麦克风'),kind=mic?'source':'sink';
    const value=level?Number(level[2]):mute[2]==='静音';
    if(level&&(value>100||value<(light?1:0)))throw Error(light?'亮度可设为 1–100%':'音量可设为 0–100%');
    if(media){volume(value);toast('媒体音量 '+value+'%');return true}
    const state=await request('hardware',{action:light?'lights':'sound-state'});
    if(light&&state.length>1){
      await window.tokenSettings('display');
      toast('有多个背光设备，请选择要调节的屏幕');return false;
    }
    const item=light?state[0]:state[kind].find(x=>x.selected);
    if(!item)throw Error(light?'没有可调背光，外接屏请使用机身按键':'没有默认'+(mic?'麦克风':'输出设备')+'，请检查声音设置');
    const label=light?'屏幕亮度':mic?'麦克风':'系统声音';
    const name=item.name;
    const ask=mute?(value?'静音':'取消静音'):'调到 '+value+'%';
    if(document.querySelector('dialog[open]'))return false;
    if(!await confirmDialog(label+ask+'？',(item.label||name)+' · 当前 '+item.percent+'%'+(item.muted?'，已静音':'')+
       (light?'。调整会影响这台设备的屏幕。':mic?'。这会影响使用该输入的应用。':'。会影响使用该输出的所有应用。'),'确认调整'))return false;
    const action=light?'brightness':mute?'mute':'level';
    const result=await request('hardware',{action,name,value,...(light?{}:{kind})});
    const actual=(light?result:result[kind]).find(x=>x.name===name);
    if(!actual)throw Error('设备已变化，未能确认结果，请检查设备设置');
    toast(label+' '+actual.percent+'%'+(actual.muted?' · 已静音':mute?' · 未静音':''));
    return true;
  }
  function searchInChat(query,question){
    // Keep the complete request in TokenCode when it can call tools.
    if(view.session||view.overview?.ready===true)return false;
    return webSearch(query,null,null,'',question);
  }
  function local(message) {
    let m;
    const t=message.trim();
    if((m=t.match(/^(?:(?:请帮我|请|帮我)?(?:联网|上网|在网上|网上)(?:搜索|搜|查找|查)(?:一下)?|(?:请帮我|请|帮我)?搜索网页|web search\b|search (?:the )?web(?: for)?\b)[：: \t]*(.*)$/i)))return searchInChat(m[1],t);
    const adjustment=levelIntent(t);
    if(adjustment!==false)return adjustment;
    if((m=t.match(/^(?:打开|管理|调节|设置)?(声音|音量|扬声器|麦克风|蓝牙|亮度|显示|显示器|屏幕亮度|分辨率|网络|无线网络|Wi-?Fi)(?:设置|管理)?$/i)))
      return window.tokenSettings(/声音|音量|扬声器|麦克风/.test(m[1])?'sound':m[1]==='蓝牙'?'bluetooth':/网络|Wi/i.test(m[1])?'net':'display');
    if(/^(?:请|帮我|请帮我)?(?:把这个也算上|把这(?:个|页)网页也算上|把这页也算上|将当前页加入比较|加入网页比较|把这页加入比较|把这个也加进去|compare page)[。！!]?$/i.test(t))return offerComparison(false);
    if(/^(?:请|帮我)?(?:继续|接续)(?:在)?手机(?:上|里的|上的)?(?:的)?(?:比较|网页比较|比较草稿|草稿)[。！!]?$/i.test(t))return compareHome('接续手机草稿');
    if(/^(?:比较网页|网页比较|我的比较|比较任务|compare)$/i.test(t))return compareHome();
    if(/^(?:比较示例|compare demo)$/i.test(t)){
      const [goal,fields,names]=compareSamples[0];
      return compareRequest('create',{goal:'示例 · '+goal,fields,urls:names.map(n=>'sample://'+n)}).then(compareTask);
    }
    if(/^(?:(?:请|帮我|请帮我)?(?:比较|对比)|compare\s)/i.test(t)&&/(?:网页|网站|https:\/\/)/.test(t))return compareHome(t);
    if(activeCompare&&/^(?:停止任务|暂停任务)$/.test(t)){
      const stamp=generation;
      return compareRequest(t==='停止任务'?'stop':'pause',{id:activeCompare}).then(result=>{
        if(generation===stamp)return compareTask(result,activeList);
      });
    }
    const shortcuts=new Map([
      ['返回上一级',['panel','back']],
      ['深色模式',['theme','dark']],['浅色模式',['theme','light']],['跟随系统主题',['theme','system']],
      ['窗口模式',['mode','window']],['桌面模式',['mode','window']],['全屏对话',['mode','chat']],['对话模式',['mode','chat']],
      ['屏幕键盘',['keyboard','show']],['收起键盘',['keyboard','hide']],['中文输入',['language','zh']],['英文输入',['language','us']],
      ['继续浏览',['browser','resume']],['继续浏览网页',['browser','resume']],['收起网页',['browser','hide']],['初始设置',['panel','setup']],['控制中心',['panel','center']],['语音设置',['panel','voice']],['网络设置',['panel','net']],['系统代理',['panel','net']],['ClawVPN',['panel','net']],
      ['开始听写',['dictation','start']],['结束听写',['dictation','finish']],['取消听写',['dictation','cancel']],['停止朗读',['silence','']],
      ['自动朗读',['autoread','on']],['关闭自动朗读',['autoread','off']],['切换用户',['session','switch']],['关机',['session','shutdown']]
    ]);
    const shortcut=shortcuts.get(t.replace(/^(请|帮我)?(打开|切换到|切换为|开启|进入)/,''));
    if(shortcut)return window.AgentOS.shortcut(...shortcut);
    if((m=t.match(/^朗读[ ：:]+(.{1,1000})$/)))return window.AgentOS.shortcut('speak',m[1]);
    if(/^(?:使用指南|帮助|怎么用|help)$/i.test(t))return open('使用指南.md');
    if(/^(?:写笔记|新建笔记|note)$/i.test(t))return quickNote('');
    if((m=t.match(/^(?:记下|记笔记|笔记|note)(?:\s*[:：]\s*|\s+)([\s\S]+)$/i)))return quickNote(m[1]);
    if(/^(播放示例|播放音乐|music)$/i.test(t))return open('示例/晨光.ogg');
    if(/^(示例视频|播放示例视频|video)$/i.test(t))return open('示例/画面测试.webm');
    const expense=expenseIntent(t);
    if(expense!==false)return expense;
    const search=fileIntent(t);
    if(search)return findLocal(search);
    if(/^(模型设置|下载模型|models)$/i.test(t))return window.tokenSettings('models');
    if(/^(?:打开)?(?:我的工具|工具箱|按需编程|tools)$/i.test(t))return toolbox();
    if(/^(?:查看|读取)?设备温度$/.test(t))return temperature();
    if((m=t.match(/^(?:帮我)?补[齐全]\s*(.+?\.csv)\s*(?:的\s*|\s+)(.+)$/i)))return adaptTask({action:'table',file:m[1],column:m[2].trim()});
    if(/^(?:打开|设置)?(?:日期与时间|时区|timezone)$/i.test(t))return window.AgentOS.shortcut('panel','clock');
    if(/^(?:试算差旅表|trip)$/i.test(t))return adaptTask({action:'table',file:'示例/差旅.csv',column:'金额'});
    const appAction=routeApp(t);
    if(appAction!==false)return appAction;
    // Explicit local files, media and store requests have priority over a general search.
    if((m=t.match(/^(?:请帮我|请|帮我)?(?:搜索(?:一下)?|搜一下|搜一搜|搜(?=[：: \t]|$)|查一下网页|查一下网上的)[：: \t]*(.*)$/))&&
       !/(?:本地|电脑里|手机里|文件夹|文件|文档|应用商店|聊天记录|我的|^~\/|^\/)/.test(m[1]))return searchInChat(m[1],t);
    if(/^files$/i.test(t))return list();
    if(/^browser$/i.test(t))return browse();
    if(/^(打开)?(文件|文件管理器|工作文件)$/.test(t))return list();
    if(/^(打开)?(浏览器|网页)$/.test(t))return browse();
    if(/^(打开)?(系统设置|系统信息)$/.test(t))return system();
    if(/^(写|新建)(一篇|一个)?文档$/.test(t))return create('');
    if(/^(打开)?(播放列表|媒体|音乐|视频)$/.test(t))return list('',true);
    if(/^(打开)?终端$/.test(t))return window.freehandPanels.terminal.show();
    if(/^(暂停|暂停播放)$/.test(t))return actions.pause();
    if(/^(继续播放|恢复播放)$/.test(t))return actions.resume();
    if((m=t.match(/^(?:打开|浏览|访问)?\s*(https?:\/\/\S+)$/i)))return browse(m[1]);
    if((m=t.match(/^(?:打开|播放)\s*([^<>*?]+\.[a-z0-9]{1,8})$/i)))return open(m[1]);
    return false;
  }
  function preview(path){
    if(path.startsWith('/')&&!path.startsWith(root+'/'))return false;
    const p=path.startsWith('/')?path.slice(root.length+1):path;
    if(!path.startsWith('/') && (view.state?.cwd||view.cwd)!==root)return false;
    if(/\.(csv|tsv)$/i.test(p))return false;
    tap(open)(p);
    return true;
  }
  window.AgentOS={welcome,receive,preview};
  document.addEventListener('DOMContentLoaded',()=>{
    // Keep built-in brand SVGs. Do not send linked hosts to an icon service.
    const iconForLink=window.webIcon;
    if(typeof iconForLink==='function')window.webIcon=href=>{
      const markup=iconForLink(href);
      return markup.startsWith('<img ') ? iconForLink('') : markup;
    };
    const logo=document.querySelector('#side .logo');
    const assistantLabel=node('strong','',assistantLabels[assistantState]);
    assistantLabel.setAttribute('role','status');
    logo.replaceChildren(assistantFace(true),assistantLabel);
    const buttons=[
      ['files','工作文件',()=>list()],['web','浏览网页',()=>browse()],
      ['doc','新建文档',()=>create('')],['media','媒体',()=>list('',true)],
      ['store','应用商店',()=>shop()],['code','终端',()=>window.freehandPanels.terminal.toggle()],['screen','系统',system]];
    const nav=node('nav','os-nav');
    const closeNav=()=>{if($('app').classList.contains('nav'))$('hide-side').click()};
    nav.addEventListener('click',e=>{if(e.target.closest('button'))closeNav()},true);
    nav.append(node('div','os-section','工作空间'));
    for(const [key,label,run] of buttons){
      const b=button(label,run,'os-nav-button'); b.prepend(tileArt(key,true)); b.id='os-'+key;
      nav.append(b);
    }
    const scroll=node('div','os-side-scroll');
    $('sessions').before(scroll);
    scroll.append(nav,$('sessions'));
    const main=$('dock').closest('main');
    let fitFrame=0;
    const fit=new ResizeObserver(()=>{
      // Dock visibility affects the same layout we are measuring, notably
      // when the on-screen keyboard and a review expand in the same frame.
      if(fitFrame)return;
      fitFrame=requestAnimationFrame(()=>{
        fitFrame=0;
        const room=main.clientHeight-$('composer').offsetHeight;
        main.classList.toggle('os-tight',room<375);
        main.classList.toggle('os-small',room<240);
      });
    });
    fit.observe(main);fit.observe($('composer'));
    $('dock').append(homeActions());
    const connection=button('',()=>window.tokenSettings('models'),'os-connect');
    connection.title='连接对话模型或下载本地模型';
    connection.append(glyph('spark'),node('span','label',view.overview?.ready?'管理模型':'启用 AI 对话'),glyph('arrow'));
    piTrigger=button('',()=>piPicker(piContext),'pi-switch pi-trigger');
    piTrigger.setAttribute('aria-haspopup','dialog');
    $('attach').after(piTrigger,connection);piPaint();
    const recent=node('div','os-recent');
    $('sessions').prepend(recent);
    let revision=0;
    async function refreshRecent(){
      const sequence=++revision;
      const entries=(await request('ls',{path:''})).filter(f=>!f.dir&&f.name!=='使用指南.md').sort((a,b)=>b.mtime-a.mtime);
      if(revision!==sequence)return;
      recent.replaceChildren(node('div','os-section',entries.length?'最近文件':'快速开始'));
      const examples=[['示例/旅行计划.panel.json','旅行计划','calendar'],['示例/晨光.ogg','晨光','media']];
      for(const [path,label,key] of entries.length?entries.slice(0,4).map(f=>[f.path,f.name,keyFor(f)]):examples){
        const b=button('',()=>{closeNav();return open(path)},'os-nav-button');
        b.title=path;b.append(glyph(key),node('span','',label));recent.append(b);
      }
    }
    tap(refreshRecent)();
    pane=node('section','os-pane');
    pane.hidden=true;
    new MutationObserver(()=>{if(pane.hidden)tap(refreshRecent)()}).observe(pane,{attributes:true,attributeFilter:['hidden']});
    const bar=node('div','os-pbar');caption=node('strong');tools=node('div','os-tools');
    const close=button('',hide,'os-more'); close.append(glyph('close'));close.title='收起';
    bar.append(caption,tools,close);
    content=node('div','os-content');pane.append(bar,content);document.body.append(pane);
    new ResizeObserver(()=>{
      const el=document.activeElement;
      if(!content.contains(el)||!el.matches('.cmp .netfield'))return;
      const box=content.getBoundingClientRect(),field=el.getBoundingClientRect();
      if(field.top<box.top||field.bottom>box.bottom)el.scrollIntoView({block:'nearest'});
    }).observe(content);
    playing=node('div','os-playing');playing.hidden=true;
    audio=node('audio');audio.controls=true;audio.volume=recall('freehand.agentos.volume',.8);
    for(const event of ['timeupdate','loadedmetadata','play','pause','ended','error'])audio.addEventListener(event,updateTrack);
    const dismiss=button('×',stopMusic,'os-more');
    dismiss.setAttribute('aria-label','关闭音乐');
    playing.append(node('span'),audio,dismiss);
    document.querySelector('#dock').prepend(playing);
    document.addEventListener('keydown',e=>{
      if(document.querySelector('dialog[open]'))return;
      if(e.key==='Escape'&&!e.isComposing&&!pane.hidden){
        e.preventDefault();e.stopImmediatePropagation();
        if(e.repeat)return;
        const toggle=tools.querySelector('.report-more[aria-expanded=true]');
        if(toggle){toggle.click();toggle.focus();return}
        tap(goBack)();
      }
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='s'&&save){e.preventDefault();tap(save)()}
    },true);
    let checkingChat=false;
    const intercept=e=>{
      if(e.type==='keydown' && (e.key!=='Enter'||e.isComposing||e.shiftKey))return;
      if(e.keyCode===229||view.popupItems?.length)return;
      const draft=input.value, attachments=view.images.length||view.files.length;
      if(!draft.trim()&&!attachments)return;
      if(piMode||piBusy||piTicket){
        e.stopImmediatePropagation();e.preventDefault();
        if(piBusy)return;
        if(piTicket){tap(()=>piPicker(piContext))();return}
        if(attachments){toast('Pi 只接收一句目标，请移除附件，在核对页选择材料');return}
        const key=draftKey();
        tap(async()=>{
          if(await piBegin('ask',draft.trim())&&key===draftKey()&&input.value===draft){setInput('');grow()}
        })();
        return;
      }
      const modified=e.ctrlKey||e.metaKey||e.altKey;
      const result=attachments||modified?false:local(draft);
      if(result===false){
        if(/^\s*[!/]/.test(draft))return;
        const offline=!view.session&&view.overview?.ready===false;
        const checkLink=!state||(state.acceleration.linkMode&&!state.acceleration.host&&!state.chat);
        if(!offline&&!checkLink)return;
        e.stopImmediatePropagation();e.preventDefault();
        if(checkingChat)return;
        checkingChat=true;
        const id=view.session??null, key=draftKey(), queue=e.ctrlKey||e.metaKey;
        tap(async()=>{
          try{
            const blocked=checkLink&&await request('needsLocalModel',{session:id});
            if(key!==draftKey()||draft!==input.value||!shade.hidden)return;
            if(blocked||offline)await settings('models',blocked?'link':true);
            else await send(queue?'queue':'steer');
          }finally{checkingChat=false}
        })();
        return;
      }
      e.stopImmediatePropagation();e.preventDefault();setInput('');grow();
      Promise.resolve(result).then(ok=>{
        if(ok===false&&!input.value){setInput(draft);grow()}
      }).catch(err=>{if(!input.value){setInput(draft);grow()}toast(err.message)});
    };
    // GTK WebKit may expose the native history without binding Ctrl+Z.
    input.addEventListener('keydown',e=>{
      if(!e.ctrlKey||e.metaKey||e.altKey||e.isComposing||e.keyCode===229||e.defaultPrevented)return;
      const key=e.key.toLowerCase();
      const op=key==='z'?(e.shiftKey?'redo':'undo'):key==='y'&&!e.shiftKey?'redo':null;
      if(op && document.execCommand(op)) e.preventDefault();
    },true);
    input.addEventListener('keydown',intercept,true);
    $('composer').addEventListener('submit',intercept,true);
    document.addEventListener('click',e=>{
      const link=e.target.closest('a[href]');
      if(link && /^https?:/.test(link.href) && link.origin!==location.origin){
        e.preventDefault();e.stopImmediatePropagation();tap(browse)(link.href)
      }
    },true);
    __DESKTOP_CODE__
    console.log('AgentOS workspace ready');
  });
})();
