
  let lastComparison='';
  async function offerComparison(visible,agent=false){
    if(document.querySelector('dialog[open]')||pane.querySelector('.cmp-handoff'))return false;
    const info=await request('offerPage',{visible});
    if(!await panel('加入网页比较')){
      await request('forgetPage',{token:info.token});
      return false;
    }
    const stamp=generation;
    beforeClose=()=>request('forgetPage',{token:info.token});
    const records=(await compareRequest('list')).filter(x=>!['done','reading','writing'].includes(x.phase));
    if(generation!==stamp)return false;
    const main=node('section','cmp cmp-handoff');
    const source=node('div','cmp-origin');
    const addr=node('div');
    addr.append(node('strong','',new URL(info.url).hostname),node('div','cmp-url',info.url));
    source.append(glyph('web'),addr);
    main.append(node('div','cmp-state',agent?'助手请求 · 等你确认':'当前网页'),node('h2','','把这页加到哪里？'),source);
    if(info.clipped)main.append(node('p','','已去掉网址参数和页内位置，请核实地址是否仍然对应这份资料。'));
    const label=node('label','cmp-field','比较任务');
    const target=node('select','netfield');
    label.append(target);
    for(const row of records){
      const title=row.goal+' · '+row.count+' 页';
      target.add(new Option(title,row.id));
    }
    target.add(new Option('新建比较',''));
    if(compareDraft?.urls?.some(u=>u.trim()))target.add(new Option('继续未提交的草稿','draft'));
    if(records.some(r=>r.id===lastComparison))target.value=lastComparison;
    else if(records.length===1&&!compareDraft)target.value=records[0].id;
    else if([...target.options].some(o=>o.value==='draft'))target.value='draft';
    else target.value='';
    const [gl,g]=taskField('目标','','例如，比较两座展馆');
    const [fl,f]=taskField('比较项','','例如，门票、开放时间');
    const intro=node('p');
    const hint=node('div','cmp-snapshot-hint');
    if(info.snapshot){
      hint.append(node('p','','快照只读本次加载的静态正文，可能含登录后的信息。请先确认页面可以公开。摘录仅保存在本账户。'));
    }else{
      hint.classList.add('cmp-snapshot-blocked');
      hint.append(node('strong','','本页无法读取快照'),node('p','',info.snapshotReason||'请回到浏览器核对网页。'));
    }
    const explanation=node('p','','只加网址不会读取正文。不要添加包含个人信息或密钥的地址。');
    const present=node('p','cmp-address-exists','这条网址已在比较中。可以返回任务核对其他来源。');
    present.hidden=true;
    const actions=node('div','cmp-buttons');
    const back=button('回到网页',async()=>{
      if(await hide())await request('device',{name:'browser',value:'resume'});
    },'os-button cmp-return');
    const action=async mode=>{
      if(stamp!==generation)return;
      const id=target.value;
      const row=records.find(r=>r.id===id);
      const goal=row?.goal||g.value.trim();
      const fields=row?.fields||splitTerms(f.value);
      if(mode==='address'&&!row){
        const draft=id==='draft'?compareDraft:{goal,fields,urls:[]};
        const urls=[...new Set([...draft.urls.map(u=>u.trim()).filter(Boolean),info.url])];
        if(urls.length>8)throw Error('每个任务最多 8 页');
        compareDraft={...draft,urls};
        return compareHome('',compareDraft);
      }
      if(!goal||!fields.length)throw Error('请填写目标和比较项');
      let replaceSnapshot;
      if(mode==='snapshot'){
        if(row){
          const task=await compareRequest('get',{id:row.id});
          if(stamp!==generation||target.value!==id)return;
          if(row.revision!==task.log.length)throw Error('任务已变化，请重新选择');
          if(task.refreshFailures?.[info.url])replaceSnapshot=task.sources.find(x=>x.url===info.url)?.snapshot;
        }
        const warning=replaceSnapshot?'将替换这页更新失败前的旧快照，需要重新核对原文。':'';
        if(!await confirmDialog(replaceSnapshot?'用当前网页替换旧快照？':'允许读取这页快照？','加入「'+goal+'」 · '+info.url+'。'+warning+'这次只读已加载的网页正文，可能包含登录后信息。确认内容公开后再允许，不发起新访问。','允许本次'))return;
      }
      if(stamp!==generation)return;
      address.disabled=capture.disabled=true;
      try{
        const data=await request('usePage',{id:row?.id,revision:row?.revision,token:info.token,mode,goal,fields,replaceSnapshot,url:info.url,allow:mode==='snapshot'});
        if(stamp===generation)await compareTask(data);
      }catch(e){
        if(stamp===generation){
          hint.textContent=e.message+'。请回到网页重新选择。';
          hint.setAttribute('role','alert');back.focus();
        }
      }
    };
    const address=button('只加网址',()=>action('address'),'os-button cmp-address');
    const capture=button('读取本页快照',()=>action('snapshot'),comparePrimary+' cmp-capture');
    const resume=button('查看比较',()=>compareTask(target.value),comparePrimary+' cmp-existing');
    let checking=0;
    const update=async()=>{
      const seq=++checking;
      const row=records.find(r=>r.id===target.value);
      intro.textContent=row?taskLabels[row.phase]+' · '+row.fields.join('、'):target.value==='draft'?'加入草稿后，可继续编辑目标和网址。':'也可以先只加网址，稍后补齐比较项。';
      gl.hidden=fl.hidden=target.value!=='';
      capture.hidden=!info.snapshot||target.value==='draft';
      present.hidden=resume.hidden=true;
      explanation.hidden=address.hidden=address.disabled=false;
      if(info.snapshot||!row)return;
      address.disabled=true;
      try{
        const task=await compareRequest('get',{id:row.id});
        if(stamp!==generation||seq!==checking)return;
        address.disabled=false;
        if(task.urls.includes(info.url)){
          present.hidden=resume.hidden=false;
          explanation.hidden=address.hidden=true;
        }
      }catch{
        if(stamp===generation&&seq===checking)intro.textContent='未能确认任务状态，请重新选择比较任务。';
      }
    };
    target.onchange=update;update();
    actions.append(capture,address,resume,back);
    main.append(label,intro,gl,fl,hint,explanation,present,actions);
    content.append(main);
    return true;
  }
  const compareRequest=(action,data={})=>request('comparison',{...data,action});
  const taskLabels={collecting:'再加一页',ready:'等你授权',reading:'正在读取',denied:'未获授权',paused:'已暂停',stopped:'已停止',review:'等你核对',done:'已完成'};
  const compareSamples=[
    ['北岸通票',['日票','开放时间'],['north','notice']],
    ['两座展馆',['门票','停车费'],['gallery','museum']],
    ['海湾渡轮',['首班','票价'],['public','member']]
  ];
  let previousComparison=null,compareDraft=null,activeCompare='',activeList=null,beforeClose=null;
  // Local draft only. No navigation or permission is inferred from an instruction.
  function comparisonIntent(query){
    const urls=[];
    const raw=query.replace(/https:\/\/[^\s，。、；！？「」“”<>"（）]+/gi,text=>{
      let url=text;
      // Keep parameters and balanced parentheses such as wiki article names intact.
      while(url.endsWith(')')&&url.split(')').length>url.split('(').length)url=url.slice(0,-1);
      if(!urls.includes(url))urls.push(url);
      return ' ';
    });
    const goal=raw.replace(/\s+/g,' ').replace(/\s+([，。、；])/g,'$1')
      .replace(/\s+(?:和|与|and)(?=\s+(?:on|by|for)\b|[，。、；]|$)/gi,'')
      .replace(/([。！？])[，。、；]+/g,'$1').replace(/[，、； ]+$/,'').trim();
    const marker=raw.match(/(?:重点关注|关注|比较项|对比项|关心|重点看|重点比较|重点对比|(?:\bcompare\b.*?\s)(?:on|by|for)\b)[：:\s]*/i);
    if(!marker)return {goal,urls,fields:[]};
    const list=raw.slice(marker.index+marker[0].length)
      .split(/[。；！？;\n]|\.(?=\s|$)|[,，]\s*(?=请|不要|先别|别|无需|不用|不必|不许|不想|不需要|禁止|只需|do not|don't)/i,1)[0];
    const fields=[];
    for(const part of splitTerms(list)){
      const quoted=part.match(/^(?:「(.+)」|“(.+)”|"(.+)")$/);
      if(quoted){fields.push(quoted[1]||quoted[2]||quoted[3]);continue}
      const items=part.split(/\s+and\s+|以及|\s+[和与]\s+|[和与](?=价格|费用|单价|票价|门票|日票|停车费|时间|开放时间|营业时间|服务|地址|交通|评分|距离|运费|售后|保修|续航|重量|尺寸)/i);
      for(const item of items)if(item.trim())fields.push(item.trim());
    }
    return {goal,urls,fields:[...new Set(fields)]};
  }
  function splitTerms(value){return value.split(/[,，、\n]/).map(x=>x.trim()).filter(Boolean)}
  function taskField(label,initial='',hint='',rows=0){
    const group=node('label','cmp-field',label);
    const field=node(rows?'textarea':'input','netfield');
    field.placeholder=hint;field.value=initial;
    if(rows)field.rows=rows;
    group.append(field);
    return [group,field];
  }
  const comparePrimary='os-button os-blue';
  async function compareHome(query='',preset=null,place=null,previewIncoming=false,searchState=null){
    const fromPhone=query==='接续手机草稿';
    if(fromPhone)query='';
    if(!await panel('网页比较'))return false;
    const stamp=generation;
    activeCompare='';
    if(piMatches('comparison'))piMount(content,'comparison');
    const main=node('section','cmp');
    const tabs=node('div','cmp-buttons');
    const history=node('section','cmp-history');
    const card=node('section','cmp-form');
    const heading=node('h2','','想比较什么？');
    const summary=node('p','',query?'先核对比较项和网址。确认后才读取公开网页，不登录、不提交表单。':'提供公开网页，我会按关键词摘录原文，保留链接和访问时间。无需下载模型。');
    main.append(heading,summary,card,history);
    content.append(main);
    const initial=place?.form||preset||(query?{...comparisonIntent(query),fromRequest:true}:compareDraft)||{};
    const [gl,g]=taskField('目标',initial.goal||'','例如，比较两座展馆的参观费用',
      initial.fromRequest&&initial.goal.length>12?2:0);
    const [fl,f]=taskField('比较项',initial.rawFields??(initial.fields||[]).join('、'),'例如，门票、停车费');
    const [ul,u]=taskField('网页 · 每行一个',(initial.urls||[]).join('\n'),'粘贴 2 至 8 个 HTTPS 地址',3);
    const [noteBox,note]=taskField('我的判断',initial.notes||'','保留手机上写下的判断',3);
    note.maxLength=8000;
    function read(){return {goal:g.value,fields:splitTerms(f.value),urls:u.value.split('\n'),...(initial.notes?{notes:note.value}:{})}}
    const draft=()=>({...read(),rawFields:f.value,fromRequest:!!initial.fromRequest});
    if(query&&!place&&!preset){
      if(compareDraft?.edited)previousComparison=compareDraft;
      compareDraft=draft();
    }
    card.oninput=()=>{compareDraft={...draft(),edited:true}};
    if(searchState)backButton('返回搜索',()=>{
      if(stamp!==generation)return;
      return webSearch(searchState.query,draft(),searchState);
    });
    const inputs=[g,f,u];
    let search,anchor;
    // Only plain values survive navigation. Task permissions and history are fetched anew.
    function remember(id,source){
      return {form:draft(),filter:search?.value||'',id,scroll:content.scrollTop,
        offset:source?source.getBoundingClientRect().top-content.getBoundingClientRect().top:null,
        guide:guide.open,resume:!!main.querySelector('.cmp-resume'),fromResume:source?.classList.contains('cmp-resume'),
        ranges:inputs.map(el=>[el.selectionStart,el.selectionEnd,el.selectionDirection,el.scrollTop])};
    }
    async function start(d,example=false){
      const origin=example?remember():null;
      const t=await compareRequest('create',d);
      if(generation!==stamp)return;
      if(!example){compareDraft=previousComparison;previousComparison=null}
      await compareTask(t,origin);
    }
    tabs.append(button('查看授权单',()=>start(read()),comparePrimary));
    const transfer=node('section','cmp-phone');
    const phoneButton=button('接续手机草稿',async()=>{
      if(transfer.childElementCount){transfer.replaceChildren();return}
      const names=await compareRequest('phone-list');
      if(stamp!==generation)return;
      const list=node('section'),review=node('section');
      const close=()=>{
        transfer.replaceChildren();
        card.hidden=heading.hidden=summary.hidden=false;
        phoneButton.focus();
      };
      const session=names.includes('@phone');
      list.append(node('h2','','从手机接续'),node('p','',session?
        '这份草稿只在本次开机可用。接续后可在历史记录中找回任务。':names.length?
        '选择要预览的本地草稿。内容来自外部文件，请核实来源。':
        '在手机上点「比网页 → 在电脑上继续」，将导出的 .agentos-compare.json 文件放进 ~/agent，再刷新。'));
      if(!names.length)list.append(button('刷新',()=>{transfer.replaceChildren();phoneButton.click()}));
      const files=node('div','cmp-list');
      let incoming,version=0;
      for(const name of names){
        const temporary=name==='@phone';
        const item=button(temporary?'本次启动收到的草稿':name,async()=>{
          const requestId=++version;
          const plan=await compareRequest('phone-preview',{name});
          if(stamp!==generation||!list.isConnected||requestId!==version)return;
          const actions=node('div','cmp-buttons');
          const confirm=button('确认接续',async()=>{
            if(confirm.disabled)return;
            confirm.disabled=true;
            try{
              const origin=remember();
              const t=await compareRequest('phone-import',{name,sha:plan.sha,allow:true});
              if(stamp===generation)await compareTask(t,origin);
            }finally{confirm.disabled=false}
          },comparePrimary+' cmp-accept');
          actions.append(confirm,button('返回选择',()=>{review.replaceChildren();list.hidden=false;item.focus()}));
          const details=node('section','cmp-plan');
          details.append(node('strong','','比较项'),node('div','',plan.fields.join(' · ')),
            node('strong','','来源 · '+plan.urls.length+' 页'),...plan.urls.map(url=>node('div','cmp-url',url)),
            node('strong','','手机上的判断'),node('div','cmp-notes',plan.notes||'未填写'));
          review.replaceChildren(node('div','cmp-state',temporary?'本次启动收到 · 仅本人可见':'手机草稿 · 尚未授权'),
            node('h2','',plan.goal),details,
            node('p','','请核实来源和判断。接续只保留任务，不访问网页。重复接续将打开电脑上的最新进度。'),actions);
          list.hidden=true;
          review.tabIndex=-1;
          review.focus({preventScroll:true});
          review.scrollIntoView({block:'start'});
        },'os-button cmp-item cmp-phone-file'+(temporary?' cmp-incoming':''));
        if(temporary){incoming=item;item.prepend(glyph('doc'))}
        files.append(item);
      }
      list.append(files,button('返回网页比较',close));
      card.hidden=heading.hidden=summary.hidden=true;
      transfer.replaceChildren(list,review);
      list.scrollIntoView({block:'nearest'});
      if(incoming&&previewIncoming){previewIncoming=false;incoming.click()}
    },'os-button cmp-connect');
    tabs.append(phoneButton,button('联网找网页',()=>webSearch('',draft()),'os-button cmp-search'));
    const examples=node('div','cmp-buttons cmp-examples');
    for(const [goal,fields,names] of compareSamples){
      const b=button(goal,()=>start({goal:'示例 · '+goal,fields,urls:names.map(n=>'sample://'+n)},true));examples.append(b);
    }
    if(previousComparison){
      const restore=button('切换到上次编辑的草稿',async()=>{
        if(stamp!==generation)return;
        const current={...draft(),edited:true};
        compareDraft=previousComparison;
        previousComparison=current;
        await compareHome('',compareDraft);
      },'os-button cmp-switch-draft');
      tabs.append(restore);
    }
    card.before(transfer);
    card.append(gl,fl,ul);
    if(initial.notes){card.append(noteBox);inputs.push(note)}
    card.append(tabs,node('h3','','离线示例'),examples);
    const guide=node('details','cmp-guide');
    guide.append(node('summary','','能做什么'));
    main.append(guide);
    const [records,entries]=await Promise.all([compareRequest('list'),compareRequest('guide')]);
    if(stamp!==generation)return;
    const resume=records.find(row=>row.phase==='review'||row.phase==='paused');
    if(resume&&(place?place.resume:!query&&!preset&&!compareDraft)){
      const label=resume.phase==='review'?'继续核对':'查看暂停的任务';
      const link=button(label+' · '+resume.goal,()=>compareTask(resume.id,remember(resume.id,link)),'os-button cmp-item cmp-resume');
      link.title=resume.goal;
      if(place?.fromResume&&place.id===resume.id)anchor=link;
      card.before(link);
    }
    if(records.length){
      const [searchBox,field]=taskField('最近的比较',place?.filter||'','搜索任务与成果');
      search=field;inputs.push(field);
      const rows=node('div','cmp-list');
      const filter=()=>{
        rows.replaceChildren();
        for(const t of records.filter(t=>(t.goal+' '+(t.files[0]?.path||'')).includes(search.value))){
          const row=button(t.goal+' · '+taskLabels[t.phase],()=>compareTask(t.id,remember(t.id,row)),'os-button cmp-item');
          if(place?.id===t.id&&!anchor)anchor=row;
          rows.append(row);
        }
      };
      search.oninput=filter;filter();history.append(searchBox,rows);
      tools.append(button('历史',()=>{history.scrollIntoView();search.focus()}));
    }
    for(const entry of entries){
      const item=node('p','',entry.input+' → '+entry.output+'。'+entry.cost+'。'+entry.error+'。核对方式为'+entry.check+'。');
      guide.append(node('strong','',entry.title+' · '+entry.source+' v'+entry.version+' · '+entry.status+' · 权限 '+entry.level),item);
    }
    if(fromPhone)phoneButton.click();
    if(place){
      guide.open=place.guide;
      inputs.forEach((el,i)=>{
        const range=place.ranges[i];
        if(!range)return;
        el.setSelectionRange(...range.slice(0,3));el.scrollTop=range[3];
      });
      if(anchor){
        anchor.focus({preventScroll:true});
        const offset=Math.max(0,Math.min(place.offset,content.clientHeight-anchor.offsetHeight));
        content.scrollTop+=anchor.getBoundingClientRect().top-content.getBoundingClientRect().top-offset;
      }else content.scrollTop=place.scroll;
    }
  }

  async function compareTask(value,origin=null,position=null){
    const previous=generation;
    const t=typeof value==='string'?await compareRequest('get',{id:value}):value;
    if(previous!==generation||!await panel('比较文档'))return false;
    activeList=origin;
    const stamp=generation;
    const current=()=>stamp===generation;
    activeCompare=t.id;
    lastComparison=t.id;
    if(piTicket?.task&&piTicket.task!==t.id)await piStop();
    let reviewedLog=t.log;
    const call=(action,args={})=>compareRequest(action,{id:t.id,...args});
    const next=async(action,args={})=>{
      const result=action==='write'?await piEffect('comparison',{id:t.id,log:reviewedLog,name:args.name},()=>call(action,args)):await call(action,args);
      if(action==='edit')dirty=false;
      if(current())await compareTask(result,origin,action==='edit'?{field:t.fields[activeField],page:selectedPage,scroll:content.scrollTop}:null);
    };
    const toList=()=>compareHome('',null,origin);
    backButton(origin?.id?'返回列表':'全部任务',toList);
    pane.dataset.task=taskLabels[t.phase];
    const main=node('section','cmp cmp-task');
    content.append(main);
    const state=node('div','cmp-state',taskLabels[t.phase]);
    state.setAttribute('role','status');
    main.append(state,node('h2','',t.goal));
    const done=t.phase==='done',review=t.phase==='review';
    const failures=t.refreshFailures||{};
    const retained=t.sources.filter(x=>!x.excluded&&failures[x.url]);
    const retryable=t.retryableUrls||[];
    if(review)piMount(content,'comparison',t.id);
    const summary=node('section','cmp-summary');
    summary.append(node('span','',taskLabels[t.phase]),node('strong','',t.goal),
      node('p','',t.sources.length+' / '+t.urls.length+' 页 · '+(done?'文档已保存':review?'请核对引用并写下你的判断':'只读公开资料，保留原件')));
    // The summary and the narrow layout share one choice and the same snapshots.
    const compact=node('div','cmp-compact');
    const fieldViews=[];
    let activeField=Math.max(0,t.fields.indexOf(position?.field));
    const jump=[];
    function switchField(i){
      activeField=i;
      for(const {tabs,lines} of fieldViews){
        tabs.forEach((b,j)=>b.setAttribute('aria-pressed',String(i===j)));
        lines.replaceChildren();
        t.sources.forEach((source,index)=>{
          if(source.excluded)return;
          const cell=source.values[i],missing=source.cells[i]==='未找到';
          const text=source.error||(failures[source.url]?'旧快照 · ':'')+cell;
          const item=button('',()=>jump[index](activeField),'cmp-jump');
          item.disabled=!!source.error;
          item.title=source.title+' · '+text;
          item.setAttribute('aria-label',source.title+'，'+t.fields[i]+'，'+text+
            (source.error?'':missing?'，查看正文':'，看原文'));
          item.append(node('span','',source.title),node('strong',missing?'cmp-absent':'',text));
          if(!source.error)item.append(node('span','cmp-chevron','›'));
          lines.append(item);
        });
        if(!lines.childElementCount)lines.append(node('p','','已排除全部来源，请在下方恢复。'));
      }
    }
    function fieldView(parent){
      const group=node('div','cmp-switch');
      group.setAttribute('role','group');group.setAttribute('aria-label','切换比较项');
      const tabs=t.fields.map((field,i)=>button(field,()=>switchField(i),'cmp-term'));
      group.append(...tabs);
      const lines=node('div','cmp-values');
      lines.setAttribute('aria-live','polite');
      const block=node('div','cmp-by-field');
      block.append(group,lines);parent.append(block);
      fieldViews.push({tabs,lines});
    }
    if(review){
      fieldView(summary);fieldView(compact);switchField(activeField);
    }
    function openReport(){
      const position={scroll:content.scrollTop,page:selectedPage,field:t.fields[activeField]};
      return open(t.files.at(-1).path,1,()=>compareTask(t.id,origin,position));
    }
    if(done)summary.append(button('打开成果',openReport));
    if(t.phase==='reading')summary.append(button('停止',()=>next('stop')));
    $('dock').prepend(summary);
    const demo=t.urls.some(x=>x.startsWith('sample:'));
    const when=x=>new Date(x).toLocaleString('zh-CN',{hour12:false});
    const desc=node('p','',t.fields.join('  /  ')+'　·　系统本地处理');
    const progress=node('progress','cmp-progress');
    progress.max=t.urls.length;progress.value=t.sources.length;
    const counts=t.sources.filter(s=>!s.error&&!s.excluded).length;
    main.append(desc,progress,node('p','cmp-feedback','已检查 '+t.sources.length+' / '+t.urls.length+' 页，采用 '+counts+' 页。'+(demo?'示例内容为虚构资料。':'')+'不登录、不提交、不上传。'));
    const buttons=node('div','cmp-buttons');
    async function begin(retry=null,low=false,batch=null){
      const args=batch?{retryFailed:batch,revision:reviewedLog.length}:{retry};
      try{await next('begin',{urls:t.urls,allow:true,low,...args})}
      catch(e){
        if(!low&&e.message.includes('电量较低')){
          if(await powerChoice(e.message,'仍要读取')&&current())await begin(retry,true,batch);
        }else throw e;
      }
    }
    if(review&&(retained.length||retryable.length)){
      const notice=node('section','cmp-offline');
      const status=node('div','');
      status.setAttribute('role','status');
      status.append(node('strong','',retained.length?retained.length+' 页沿用旧快照':'有页面暂时无法读取'),
        node('p','',retryable.length?'可先核对已有资料。网络恢复后，可单独重试这些页面。':'可以继续核对，也可以在浏览器打开原网页，确认后替换旧快照。'));
      notice.append(status);
      if(retryable.length){
        const retryButton=button('重试 '+retryable.length+' 页',async()=>{
          if(!await confirmDialog('仅重试以下网页？',retryable.join('\n')+'\n每页只读一次，不登录、不提交。更新成功后需要重新核对该页原文，失败时保留已有资料。','允许本次'))return;
          if(!current())return;
          await flush();
          if(current())await begin(null,false,retryable);
        },'os-button cmp-retry-failed');
        notice.append(retryButton);
      }
      main.append(notice);
    }
    if(t.phase==='collecting'){
      main.append(node('h3','','已保存这页，继续添加另一页'),node('p','','可以直接打开下一页，点浏览器右上角的「更多」选「加入网页比较」。'));
      buttons.append(button('打开下一页',()=>browse(),comparePrimary),button('添加网址',async()=>{
        const url=await askText('补充来源','输入公开 HTTPS 网址，不要包含私密信息。','');
        if(url)await next('add',{url});
      }));
    }else if(t.phase==='reading'){
      buttons.append(button('暂停',()=>next('pause')),button('停止',()=>next('stop')));
      const watch=tap(async()=>{
        if(!current())return;
        const r=await call('get');
        if(!current())return;
        if(r.phase!=='reading'||r.sources.length!==t.sources.length)return compareTask(r,origin);
        setTimeout(watch,450);
      });
      setTimeout(watch,450);
    }else if(!done&&!review){
      if(t.phase==='paused'&&t.log.at(-1)?.[1]?.startsWith('电量较低'))main.append(node('p','power-note','暂停时 · '+t.log.at(-1)[1]));
      if(t.phoneSha)main.append(node('p','','从手机接续 · '+t.fields.join('、')));
      if(t.notes)main.append(node('strong','','我的判断'),node('div','',t.notes));
      if(t.sources.length===t.urls.length){
        main.append(node('h3','','已保留上次的核对进度'),
          node('p','',retained.length?retained.length+' 页仍使用旧快照。继续核对不会联网，重试前会再次询问。':'继续核对不会联网。如需更新，请单独确认要重试的页面。'));
        buttons.append(button('继续核对',()=>next('review'),comparePrimary));
      }else{
        main.append(node('h3','',t.phase==='denied'?'已保留输入，可更换来源':'允许读取以下网页？'));
        for(const url of t.urls.filter(u=>!t.sources.some(x=>x.url===u)))
          main.append(node('div','cmp-url',url));
        main.append(node('p','','仅本次读取。按系统网络设置访问公开网址，不带浏览器登录状态。示例只在本地打开。'));
        buttons.append(button('调整来源',()=>compareHome('',t)));
        if(t.sources.length&&t.sources.length<t.urls.length)buttons.append(button('撤回待查网址',()=>next('drop-pending',{urls:t.urls}),'os-button cmp-drop'));
        if(t.phase!=='denied')buttons.append(button('不允许',()=>next('deny')));
        buttons.append(button(t.sources.length?'继续读取':'允许本次',()=>begin(),comparePrimary));
      }
    }
    main.append(buttons);
    if(done){
      const file=t.files.at(-1);
      main.append(node('h3','',file.path),node('p','','写入后已读回校验 · 本次授权已结束。'));
      const actions=node('div','cmp-buttons');
      actions.append(button('打开文档',openReport,comparePrimary),button('所在文件夹',()=>list()),button('沿用比较项',()=>compareHome('',{fields:t.fields})),
        button('重新执行',async()=>{
          if(await confirmDialog('保留原件并另存？','已写入 '+t.files.map(f=>f.path).join('、')+'。本次从快照开始，可逐项重读。','另存副本'))return next('again',{copy:true});
        }));
      main.append(actions);
    }
    if(review&&t.differences.length)main.append(node('div','cmp-diff','请核对差异 · '+t.differences.join('、')));
    const pendingQuotes=t.sources.flatMap((row,index)=>row.excluded?[]:
      row.pending.map(field=>({index,field})));
    if(review&&pendingQuotes.length){
      const {index,field}=pendingQuotes[0];
      const alert=button('',()=>{switchField(t.fields.indexOf(field));return jump[index](activeField)},'cmp-check-quotes');
      alert.append(node('strong','',pendingQuotes.length+' 项需要选择原文'),
        node('span','','第 '+(index+1)+' 页 · '+field+' 匹配多行，先核对再保存'),
        node('b','','›'));
      main.append(alert);
    }
    if(review)main.append(compact);
    const [nl,notes]=taskField('我的判断',t.notes,'写下取舍或需要复查的问题',3);
    const [fl,fields]=taskField('比较项',t.fields.join('、'));
    const filename='网页比较-'+t.id.slice(0,6)+(t.files.length?'-'+(t.files.length+1):'')+'.md';
    const [nameBox,name]=taskField('新建到工作文件',t.draftName??filename);
    const edits=()=>({fields:splitTerms(fields.value),notes:notes.value,exclude:t.exclude,draftName:name.value});
    let dirty=false;
    const flush=async()=>{
      while(dirty){
        const draft=edits();
        reviewedLog=(await call('edit',draft)).log;
        dirty=JSON.stringify(draft)!==JSON.stringify(edits());
      }
    };
    if(review){
      beforeClose=flush;
      notes.oninput=fields.oninput=name.oninput=()=>{dirty=true};
      notes.maxLength=8000;
    }
    const pages=node('div','cmp-pages');
    let focusPage=()=>{};
    let selectedPage=Math.min(position?.page||0,Math.max(0,t.sources.length-1));
    for(const [index,x] of t.sources.entries()){
      const row=node('section','cmp-source');
      row.append(node('h3','',(index+1)+'　'+x.title),node('p','cmp-url',(x.url.startsWith('sample:')?'本地示例':x.url)+' · '+when(x.time)+(x.copySha256?' · 本人导入，网址未经核验，所示为导入时间':x.browser?' · 浏览器快照':'')));
      if(!x.excluded&&failures[x.url]){
        const failure=failures[x.url];
        row.append(node('p','cmp-stale','更新失败，沿用旧快照 · '+when(failure.time)+' · '+failure.error));
      }
      if(x.error||x.excluded)row.append(node('p','',x.excluded?'已排除':x.error));
      else{
        if(x.limited)row.append(node('p','','仅检查了部分正文。'));
        const excerpt=node('div','cmp-original');excerpt.hidden=true;
        const facts=[];
        let latest=0;
        async function reveal(i,fromSummary){
            const cell=x.cells[i],id=++latest;
            const same=excerpt.dataset.cell===String(i)&&!excerpt.hidden;
            if(same&&!fromSummary){
              excerpt.hidden=true;facts[i].setAttribute('aria-expanded','false');return;
            }
            const source=await call('source',{index});
            if(!current()||id!==latest)return;
            if(source.snapshot!==x.snapshot||source.url!==x.url||source.time!==x.time)throw Error('来源已更新，请重新打开任务核对');
            if(fromSummary){selectedPage=index;focusPage()}
            facts.forEach((fact,j)=>fact.setAttribute('aria-expanded',String(i===j)));
            excerpt.replaceChildren();excerpt.dataset.cell=String(i);excerpt.hidden=false;
            const candidates=x.matches[i],choice=x.choices[i];
            const hit=source.lines.indexOf(cell);
            const sample=source.lines.slice(Math.max(0,hit-1),hit<0?4:hit+2);
            excerpt.append(node('strong','',(x.copySha256?'本人导入的副本 · ':'原文快照 · ')+when(x.time)));
            if(review&&candidates.length){
              const field=t.fields[i];
              const select=async line=>{
                await flush();
                if(!current())return;
                if(!splitTerms(fields.value).includes(field))return compareTask(t.id,origin);
                const updated=await call('choose',{index,field,line,snapshot:source.snapshot});
                if(!current())return;
                await compareTask(updated,origin,{field,page:index,scroll:content.scrollTop,focus:true});
              };
              if(candidates.length>1||choice!==null){
                excerpt.append(node('strong','',field+' · 选择要引用的原文'));
                const options=node('div','cmp-lines');
                for(const n of candidates){
                  const option=button('',()=>select(n),'cmp-line');
                  option.setAttribute('aria-pressed',String(n===choice));
                  option.append(node('small','','第 '+n+' 行'+(n===choice?' · 已采用':'')),node(n===choice?'mark':'span','',source.lines[n-1]));
                  options.append(option);
                }
                excerpt.append(options);
              }else{
                for(const s of sample)excerpt.append(node(s===cell?'mark':'p','',s));
              }
              const actions=node('div','cmp-quote-actions');
              if(choice!==0)actions.append(button('标为未找到',()=>select(0),'cmp-skip-line'));
              if(choice!==null)actions.append(button('撤回选择',()=>select('auto'),'cmp-reset-line'));
              excerpt.append(actions);
            }else{
              for(const s of sample)excerpt.append(node(s===cell?'mark':'p','',s));
            }
            if(!x.url.startsWith('sample:'))excerpt.append(button('在浏览器打开',async()=>{
              if(await confirmDialog('用浏览器访问？',x.url+'。浏览器可能使用已有的登录状态。','打开网页'))await browse(x.url);
            }));
            if(fromSummary||x.pending.includes(t.fields[i])){
              facts[i].focus({preventScroll:true});
              const area=x.pending.includes(t.fields[i])?excerpt:facts[i];
              const fits=row.offsetHeight<=content.clientHeight;
              (fits?row:area).scrollIntoView({block:'center',inline:'nearest'});
            }
        }
        jump[index]=i=>reveal(i,true);
        for(const [i,cell] of x.cells.entries()){
          const fact=button('',()=>reveal(i,false),'cmp-fact');
          facts.push(fact);
          fact.setAttribute('aria-expanded','false');
          const pending=x.pending.includes(t.fields[i]);
          if(pending)fact.classList.add('cmp-unresolved');
          fact.append(node('small','',t.fields[i]),node('span','',pending?x.matches[i].length+' 条匹配':x.values[i]),
            node('small','',pending?'选原文':x.choices[i]!==null?'已选择':cell==='未找到'?'查看正文':'看原文'));
          row.append(fact);
        }
        row.append(excerpt);
      }
      if(review&&!x.excluded&&(x.error||failures[x.url])&&x.url.startsWith('https:')){
        row.append(button('手动打开此页',async()=>{
          if(await confirmDialog('用浏览器访问？',x.url+'。浏览器可能使用已有登录状态。打开后可通过「更多」加入比较。','打开网页'))await browse(x.url);
        }));
      }
      if(review){
        const opts=node('div','cmp-buttons');
        opts.append(button(x.excluded?'恢复来源':'排除此页',()=>next('edit',{...edits(),exclude:x.excluded?t.exclude.filter(u=>u!==x.url):[...t.exclude,x.url]})),
          button('重新读取',async()=>{
            if(await confirmDialog('重新读取此页？',x.url+'。只读一次，其他页面保留。成功后需重新核对本页原文。','允许本次')&&current()){await flush();if(current())await begin(x.url)}
          }));
        row.append(opts);
      }
      pages.append(row);
    }
    if(t.sources.length>1){
      const pager=node('div','cmp-pager');
      const arrows=t.sources.map((source,index)=>button('第 '+(index+1)+' 页',()=>{
        selectedPage=index;align();
      }));
      function mark(){
        arrows.forEach((b,i)=>b.setAttribute('aria-pressed',String(selectedPage===i)));
      }
      const step=()=>pages.children[1].offsetLeft-pages.children[0].offsetLeft;
      let width=0;
      function align(){
        width=pages.clientWidth;
        if(pages.scrollWidth>width)pages.scrollLeft=selectedPage*step();
        mark();
      }
      focusPage=align;
      pages.onscroll=()=>{
        if(pages.clientWidth!==width||pages.scrollWidth<=width||step()<=0)return;
        selectedPage=Math.max(0,Math.min(arrows.length-1,Math.round(pages.scrollLeft/step())));
        mark();
      };
      const observer=new ResizeObserver(()=>{
        if(!current()||!pages.isConnected){observer.disconnect();return}
        align();
      });
      observer.observe(pages);
      mark();pager.append(...arrows);main.append(pager);
    }
    main.append(pages);
    if(review){
      main.append(nl);
      const write=button('核对并保存',async()=>{
        await flush();
        if(fields.value!==t.fields.join('、')){await compareTask(t.id,origin);return}
        if(await confirmDialog('新建比较文档？','~/agent/'+name.value+'。采用 '+counts+' 页，排除 '+t.exclude.length+' 页，未读到 '+t.sources.filter(x=>x.error&&!x.excluded).length+' 页。'+(retained.length?'其中 '+retained.length+' 页将标注使用旧快照。':'')+'仅本次写入，保留原件。','保存文档'))
          if(current())await next('write',{name:name.value,allow:true});
      },comparePrimary);
      write.disabled=!counts||pendingQuotes.length>0;
      if(pendingQuotes.length)write.title='请先核对同页的多条匹配';
      const later=button('暂存并返回',async()=>{
        await flush();
        if(!current())return;
        await toList();
        toast('核对进度已保存在本账户，尚未新建文档');
      },'os-button cmp-later');
      main.append(nameBox,write,later);
      const details=node('details','cmp-guide');
      details.append(node('summary','','调整比较项或补充网页'),fl,button('重新比对',()=>next('edit',edits())),button('补充网页',async()=>{
        const last=await request('publicAddress');
        const url=await askText('补充来源','确认公开 HTTPS 网址，移除私密参数。',last);
        if(url){await flush();await next('add',{url})}
      }));
      details.append(button('去浏览器找资料',()=>browse()));
      main.append(details);
    }else if(t.notes)main.append(node('p','',t.notes));
    const ledger=node('details','cmp-guide');
    ledger.append(node('summary','','查看过程 · '+t.log.length+' 条记录'));
    for(const [timestamp,event] of t.log)ledger.append(node('p','',timestamp+'　'+event));
    main.append(ledger);
    if(position)content.scrollTop=position.scroll;
    if(position?.focus){
      focusPage();
      const target=pages.children[selectedPage]?.querySelectorAll('.cmp-fact')[activeField];
      if(target){
        target.focus({preventScroll:true});
        target.scrollIntoView({block:'center',inline:'nearest'});
      }
    }
  }

  // A comparison is a structured report. Never auto-link or interpret copied prose.
  function previewComparison(paper,text) {
    const lines=text.replace(/\r\n?/g,'\n').split('\n');
    const end='未登录、未提交、未上传。本次授权已结束。';
    const boundary=lines.indexOf('## 我的判断',4);
    if(!lines[0].startsWith('# ') || lines[2]!=='系统按关键词摘录公开正文，差异需人工判断。' ||
       !lines[4]?.startsWith('## 1 · ') || boundary<7 || lines.at(-2)!==end || lines.at(-1)!=='')return false;
    const literal=s=>s.replace(/\\([\\\x60*{}\[\]()<>!#|_~&])/g,'$1');
    const title=s=>node('h2','',literal(s));
    const report=node('div','cmp-paper');
    report.append(node('h1','',literal(lines[0].slice(2))),node('p','cmp-paper-meta',lines[2]));
    let list=null,sourceAt=-1;
    for(let i=4;i<boundary;i++){
      const line=lines[i];
      if(!line){list=null;continue}
      if(/^## \d+ · /.test(line)){
        report.append(title(line.slice(3)));
        sourceAt=i+2;list=null;continue;
      }
      if(i===sourceAt){
        const link=line.match(/^\[(来源网页|本人关联的网址)\]\(<(https:\/\/[^\s<>"\\]+)>\) · (.+)$/);
        const meta=node('p','cmp-paper-meta');
        if(link){
          try{
            const url=new URL(link[2]);
            if(!url.username&&!url.password&&!url.port&&!url.hash&&/^[a-z0-9.-]+$/i.test(url.hostname)){
              const a=node('a','',link[1]);
              a.href=url.href;
              a.rel='noreferrer noopener';
              meta.append(a,document.createTextNode(' · '+link[3]));
            }
          }catch{}
        }
        if(!meta.childNodes.length)meta.textContent=line;
        report.append(meta);
      }else if(line.startsWith('- ')){
        if(!list){list=node('ul');report.append(list)}
        list.append(node('li','',literal(line.slice(2))));
      }else{
        list=null;
        report.append(node('p','',literal(line)));
      }
    }
    report.append(title('我的判断'),node('p','cmp-paper-notes',literal(lines.slice(boundary+2,-3).join('\n'))),
                  node('p','cmp-paper-meta',end));
    paper.replaceChildren(report);
    return true;
  }
