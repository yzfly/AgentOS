  // Store a bounded, per-account checkpoint. Never pass the filename back in playback status.
  const mediaClock=value=>{
    const s=Math.max(0,Math.floor(value));
    return Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
  };
  let audioRequest=0;
  function updateTrack(){
    const bar=content?.querySelector('.mini-track');
    if(!bar)return;
    bar.hidden=playing.hidden;
    if(bar.hidden)return;
    bar.querySelector('strong').textContent=base(playing.dataset.path||'');
    const total=Number.isFinite(audio.duration)?' / '+mediaClock(audio.duration):'';
    bar.querySelector('small').textContent=audio.error?'无法播放':mediaClock(audio.currentTime)+total;
    bar.querySelector('.mini-toggle').textContent=audio.paused?'播放':'暂停';
  }
  function trackBar(){
    const bar=node('div','mini-track');
    const label=node('span');
    label.append(node('strong'),node('small'));
    const close=button('×',stopMusic,'os-more');
    close.setAttribute('aria-label','关闭音乐');
    bar.append(label,button('播放',()=>audio.paused?audio.play():audio.pause(),'os-button os-blue mini-toggle'),close);
    content.append(bar);updateTrack();
  }
  const player=()=>content.querySelector('.os-video')||(!playing.hidden&&audio.src?audio:null);
  async function playback(action,seconds){
    const el=player();
    if(action==='status'){
      if(!el)return {kind:'idle'};
      return {kind:el===audio?'audio':'video',paused:el.paused,ended:el.ended,seconds:el.currentTime,
        duration:Number.isFinite(el.duration)?el.duration:null};
    }
    if(!el||el.error)return 'unavailable';
    if(action==='pause')el.pause();
    if(action==='resume')await el.play();
    if(action==='seek'||action==='restart'){
      if(!Number.isFinite(el.duration))return 'unavailable';
      el.currentTime=action==='restart'?0:Math.min(el.duration,Math.max(0,seconds));
      if(action==='restart')await el.play();
    }
    return 'requested';
  }

  async function attachPlayer(el,path,current,notice){
    let saved={seconds:0};
    try{saved=await request('mediaProgress',{path})}
    catch{if(current())toast('无法读取上次进度，将从头播放')}
    if(!current())return;
    el.dataset.version=saved.version||'';
    let active=true,ready=false,last=0,writes=Promise.resolve(),warned=false;
    const checkpoint=()=>{
      if(!saved.version||!ready||el.error||!Number.isFinite(el.duration)||el.seeking)return writes;
      const seconds=el.ended||el.currentTime<.5||el.duration-el.currentTime<.35?0:el.currentTime;
      last=performance.now();
      writes=writes.then(()=>request('saveMediaProgress',{path,version:saved.version,seconds})).catch(()=>{
        if(!warned&&current())toast('无法保存播放进度');
        warned=true;
      });
      return writes;
    };
    el.onloadedmetadata=()=>{
      if(!active||!current()||ready)return;
      ready=true;last=performance.now();
      if(saved.seconds>0&&saved.seconds<el.duration-.35){
        el.currentTime=saved.seconds;
        if(notice)notice.textContent='从 '+mediaClock(saved.seconds)+' 继续';
      }
      el.play().catch(()=>{if(active&&current()&&!el.error)toast('点播放键继续')});
    };
    el.ontimeupdate=()=>{if(active&&performance.now()-last>=10000)checkpoint()};
    el.onpause=el.onended=el.onseeked=()=>{if(active)checkpoint()};
    el.onplay=()=>{
      if(el!==audio)audio.pause();
      else content.querySelector('.os-video')?.pause();
    };
    el.onerror=()=>{
      if(!active||!current())return;
      const message='无法播放，请检查文件和编码格式';
      if(notice)notice.textContent=message;
      else toast(message);
    };
    el.releaseMedia=async()=>{
      active=false;
      el.pause();
      const written=checkpoint();
      el.onpause=el.onended=el.onseeked=el.ontimeupdate=el.onloadedmetadata=el.onplay=el.onerror=null;
      el.removeAttribute('src');el.load();
      await written;
    };
    el.src='/api/agentos/media?path='+encodeURIComponent(path);
    el.load();
  }
  async function playMusic(path){
    if(content.querySelector('.os-video')&&!await hide())return;
    if(playing.dataset.path===path&&!playing.hidden&&audio.src&&!audio.error){
      const state=await request('mediaProgress',{path});
      if(state.version===audio.dataset.version){await audio.play();return}
    }
    const token=++audioRequest;
    await audio.releaseMedia?.();
    if(token!==audioRequest)return;
    playing.dataset.path=path;
    playing.querySelector('span').textContent=base(path);
    playing.hidden=false;updateTrack();
    await attachPlayer(audio,path,()=>token===audioRequest);
  }
  async function stopMusic(){
    audioRequest++;playing.hidden=true;
    delete playing.dataset.path;updateTrack();
    await audio.releaseMedia?.();
  }
  async function showVideo(path,stamp,returnTo,backLabel){
    if(returnTo)backButton(backLabel,returnTo);
    else backButton('所在文件夹',()=>list(parent(path),true));
    const video=node('video','os-video');video.volume=audio.volume;
    video.controls=true;video.playsInline=true;
    const info=node('div','media-info');
    const caption=node('small','','本地视频');
    caption.setAttribute('role','status');
    const restart=button('从头播放',async()=>{
      if(await playback('restart')==='requested')caption.textContent='本地视频';
    },'os-button media-restart');
    info.append(caption,restart);
    const controls=node('div','media-controls');
    const toggle=button('播放',()=>video.paused?video.play():video.pause(),'os-button os-blue media-toggle');
    video.addEventListener('play',()=>{toggle.textContent='暂停'});
    video.addEventListener('pause',()=>{toggle.textContent='播放'});
    controls.append(button('后退 10 秒',()=>playback('seek',video.currentTime-10)),toggle,
      button('前进 10 秒',()=>playback('seek',video.currentTime+10)));
    content.classList.add('media-view');
    content.append(video,info,controls,button('加到对话',()=>compose('@'+root+'/'+path+' '),'os-link media-share'));
    beforeClose=()=>video.releaseMedia?.();
    await attachPlayer(video,path,()=>generation===stamp&&video.isConnected,caption);
  }

  // Preserve quoted directory names literally. Only normalize the spoken command.
  function fileIntent(text){
    if(!text||text.length>600)return null;
    const original=text.trim();
    let raw=original.replace(/^(?:麻烦(?:你)?|请)?(?:帮我|给我)?[，,\s]*/,'').replace(/[。！？!?，,. ]+$/,'');
    const area={original};
    const verb='(?:查找|找一下|找一找|找找|搜索|找|播放|放一下|放|整理|把|将)';
    const lead=raw.match(new RegExp('^('+verb+')\\s*'));
    if(lead)raw=raw.slice(lead[0].length);
    const named=raw.match(/^(?:在|从)?(?:「([^」]+)」|“([^”]+)”|"([^"]+)")\s*(?:文件夹|文件夾|目录)?\s*(?:里面|里|裡|下|中)的?\s*[，,]?\s*/);
    const current=raw.match(/^(?:在|从)?(?:这个|這個|当前|本)(?:文件夹|文件夾|目录)(?:里面|里|裡|下|中)?的?\s*[，,]?\s*/);
    const simple=raw.match(/^(?:在|从)?([^「」“”"]{1,100}?)(?:文件夹|文件夾|目录)(?:里面|里|裡|下|中)的?\s*[，,]?\s*/);
    // Treat suspected homophones as a proposal. A folder still has to be chosen.
    const uncertainScope=!named&&!current&&raw.match(/^(?:在|从)?(?:这个|這個|当前|本)文件家(?:里面|里|裡|下|中)的?\s*[，,]?\s*/);
    const scope=named||current||uncertainScope||simple;
    if(scope){
      if(uncertainScope)area.pick=true;
      else if(current){
        if(pane&&!pane.hidden&&content?.querySelector('.os-crumbs'))area.path=folder||'.';
        else area.pick=true;
      }else{
        area.path=named?(named[1]||named[2]||named[3]):simple[1].trim();
        if(!area.path||area.path==='.')area.pick=true;
      }
      raw=raw.slice(scope[0].length);
    }
    let action=lead?.[1];
    if(!action){
      const after=raw.match(new RegExp('^('+verb+')\\s*'));
      if(after){action=after[1];raw=raw.slice(after[0].length)}
    }
    raw=raw.replace(/視頻/g,'视频').replace(/上(?:个|個)?[週周]末/g,'上周末').replace(/錄/g,'录')
      .replace(/音樂/g,'音乐').replace(/檔案/g,'文件').replace(/P\s*D\s*F(?:\s*(?:文件|文档))?$/i,'PDF').trim();
    const month=raw.match(/^(照片|图片|相片)\s*按?([月越粵粤])([份分]?)(整理|分好|归类|分類|分类)(?:一下)?$/);
    if(month&&(scope||raw.includes('按'))&&/^(?:把|将|整理)$/.test(action)&&
       (uncertainScope||month[2]!=='月'||month[3]==='分')){
      if(!area.path)area.pick=true;
      return {...area,kind:'photo',period:'any',query:raw,
              suggest:{query:'',label:'按月份整理照片'}};
    }
    if(uncertainScope)return null;
    const organize=raw.match(/^(?:按月份?(?:整理|分好|归类|分类)?(?:一下)?)?(.*?)(照片|图片)(?:按月份?)?(?:整理(?:一下)?|分好|归类|分类)?$/);
    const sorting=organize&&(/按月|整理|分好|归类|分类/.test(raw)||action==='整理');
    if(!sorting&&(!action||/^(?:把|将|整理)$/.test(action)))return null;
    const match=sorting?organize:raw.match(/^(.*?)(视频|影片|音乐|音频|录音|照片|图片|PDF|视屏)$/);
    if(!match||(!action&&!/^(?:按月|照片|图片)/.test(raw)))return null;
    const kind=({视频:'video',视屏:'video',影片:'video',音乐:'audio',音频:'audio',录音:'audio',照片:'photo',图片:'photo'})[match[2]]||'pdf';
    const days=match[1].match(/上周末|昨天|今天/);
    const period=days?({'上周末':'lastWeekend',昨天:'yesterday',今天:'today'})[days[0]]:'any';
    const query=match[1].replace(/上周末|昨天|今天/,'').trim().replace(/^(?:我|自己)?(?:拍摄|录制|拍|录|下载|保存)的/,'')
      .replace(/^(?:那|这|一)(?:段|个|個|份|张|首)/,'').trim().replace(/的$/,'').trim();
    if(!scope&&/(?:文件[夹夾]|目录|[「」“”"]|里面|里的|下的|\/)/.test(match[1]))area.pick=true;
    if(kind==='pdf'&&/^(?:合筒|河同|合童|和同)$/.test(query))area.suggest={query:'合同',label:'改为「合同」'};
    else if(days&&['video','audio'].includes(kind)&&/^(?:我|自己)?(?:路|鹿|陸|陆)(?:制|製)?的(?:那|这|這|內|内)(?:段|首|个|個)?$/.test(query)){
      // The date and chosen folder remain untouched. Never discard a possible literal filename silently.
      area.suggest={query:'',label:'按「'+days[0]+'录的」查找'};
    }
    else if(kind==='video'&&/^上周路的[內内那](?:段)?$/.test(query))area.suggest={query:'',period:'lastWeekend',label:'改为上周末的视频'};
    else if(match[2]==='视屏')area.suggest={query,label:'确认是视频'};
    return {...area,kind,query,period};
  }

  function validFolder(value){
    return value!==''&&value.trim()===value&&!value.split('/').some(part=>!part||part.startsWith('.')||/[\u0000-\u001f]/.test(part));
  }
  function captureList(filter,button,path){
    return {path,filter:filter.value,range:[filter.selectionStart,filter.selectionEnd,filter.selectionDirection],
      scroll:content.scrollTop,offset:button.getBoundingClientRect().top-content.getBoundingClientRect().top};
  }
  function restoreList(place,filter,button){
    if(!place)return;
    filter.setSelectionRange(...place.range);
    if(!button){content.scrollTop=place.scroll;return}
    button.focus({preventScroll:true});
    const offset=Math.max(0,Math.min(place.offset,content.clientHeight-button.offsetHeight));
    content.scrollTop+=button.getBoundingClientRect().top-content.getBoundingClientRect().top-offset;
  }

  async function findLocal(initial={},place=null){
    if(!await panel('查找本地文件'))return false;
    const stamp=generation;
    if(piMatches('photos'))piMount(content,'photos');
    const box=node('form','local-find');
    const query=node('input','os-filter');
    query.placeholder='文件名关键词，可留空';query.maxLength=120;query.value=initial.query||'';
    query.setAttribute('aria-label','文件名关键词');
    const path=node('input','os-filter');
    path.placeholder='全部工作文件';path.value=initial.path==='.'?'':initial.path||'';path.setAttribute('aria-label','工作目录下的文件夹');
    const scope=node('label','find-scope','~/agent/');scope.append(path);
    function select(label,options,value){
      const el=node('select','os-filter');el.setAttribute('aria-label',label);
      for(const [id,name] of Object.entries(options))el.add(new Option(name,id));
      if(value)el.value=value;
      return el;
    }
    const kind=select('文件类型',{media:'影音',video:'视频',audio:'音频',photo:'照片',pdf:'PDF'},initial.kind);
    const period=select('修改时间',{any:'全部日期',today:'今天',yesterday:'昨天',lastWeekend:'上周末'},initial.period);
    const filters=node('div','find-filters');
    const run=node('button','os-button os-blue','查找');run.type='submit';
    filters.append(kind,period,run);
    const info=node('p','find-info');
    info.setAttribute('role','status');
    const rows=node('div','find-rows');
    const help='仅在本机查找所选目录及子目录，日期按修改时间。';
    const review=node('div','find-review');
    const actions=node('div','find-choices');
    let suggestion=initial.suggest,needsScope=!!(initial.pick||initial.path&&initial.path!=='.');
    const picker=node('div','find-picker');
    picker.hidden=true;
    const hint=node('span','find-hint');
    let serial=0,browseId=0;
    function ready(){
      const missing=needsScope&&!path.value;
      const invalid=path.value&&!validFolder(path.value);
      const warning=missing?'请先选择文件夹，或明确选择全部工作文件。':invalid?'请选择工作目录下的文件夹。':
        suggestion?'请确认原话，或直接修改搜索条件。':'';
      run.disabled=plan.disabled=!!warning;
      path.placeholder=needsScope?'输入文件夹名称':'全部工作文件';
      info.textContent=warning||help;
      all.hidden=!needsScope;
      actions.hidden=!suggestion;
      return !warning;
    }
    function changed(e){
      if(e?.target===path&&path.value)needsScope=true;
      if(e?.target===query||e?.target===kind||e?.target===period&&suggestion?.period)suggestion=null;
      plan.hidden=kind.value!=='photo';
      serial++;rows.replaceChildren();run.textContent='查找';
      ready();
    }
    const plan=button('按月份整理 · 查看预览',()=>{
      if(ready())return photoPlanner({kind:'photo',path:path.value||'.',query:query.value,period:period.value});
    },'os-button photo-preview');
    function choose(value){
      browseId++;picker.hidden=true;picker.replaceChildren();
      needsScope=!!value;path.value=value;changed();path.focus();
    }
    async function browse(dir){
      const id=++browseId;
      picker.hidden=false;picker.textContent='正在读取文件夹…';
      let items;
      try{items=await request('ls',{path:dir})}
      catch(e){if(id===browseId)picker.textContent=e.message;return}
      if(id!==browseId||stamp!==generation)return;
      picker.replaceChildren();
      if(dir)picker.append(button('‹ 上一级',()=>browse(parent(dir)),'os-link'),
        button('选用 '+dir,()=>choose(dir),'os-button os-blue find-use'));
      const folders=items.filter(item=>item.dir&&validFolder(item.path));
      for(const item of folders)picker.append(button(item.name+' ›',()=>browse(item.path),'os-button find-directory'));
      if(!folders.length)picker.append(node('span','find-hint','没有子文件夹'));
      picker.scrollTop=0;
    }
    const all=button('全部工作文件',()=>choose(''),'os-link find-all');
    const browseButton=button('选择文件夹',()=>{
      if(picker.hidden)return browse('');
      browseId++;picker.hidden=true;
    },'os-link find-browse');
    if(initial.original){
      hint.textContent='原话 · '+initial.original;
      review.append(hint,button('修改原话',async()=>{
        if(await hide())compose(initial.original);
      },'os-link find-edit'));
    }
    if(suggestion){
      actions.append(button(suggestion.label,()=>{
        query.value=suggestion.query;
        if(suggestion.period)period.value=suggestion.period;
        suggestion=null;changed();query.focus();
      },'os-button find-accept'),button('保留原词',()=>{suggestion=null;changed();query.focus()},'os-link find-keep'));
    }
    const dirs=node('div','find-dirs');
    dirs.append(browseButton,all);
    box.append(scope,query,filters,plan,dirs,picker,review,actions,info);
    content.append(box);trackBar();
    const paused=node('div');
    content.append(paused,rows);
    powerList(paused,'photos',item=>photoPlanner({...item,kind:'photo',powerKey:item.key}));
    box.oninput=changed;
    kind.onchange=changed;
    changed();
    async function search(saved){
      if(!ready())return;
      const id=++serial;
      const data={kind:kind.value,path:path.value||'.',period:period.value,query:query.value};
      run.disabled=true;run.textContent='查找中';rows.replaceChildren();
      let result;
      try{result=await request('findLocal',data)}
      catch(e){if(id===serial&&stamp===generation)info.textContent=e.message;return}
      finally{if(id===serial){run.disabled=false;run.textContent='查找'}}
      if(stamp!==generation||id!==serial)return;
      const date=result.start?' · '+result.start+(result.end!==result.start?' 至 '+result.end:''):'';
      const scopeName=result.scope==='.'?'~/agent':'~/agent/'+result.scope;
      info.textContent=(result.items.length?result.items.length+' 项':'没有找到匹配文件')+' · '+scopeName+' 及子目录'+date+
        ' · 修改时间（'+result.zone+'）'+(result.limited?' · 仅显示部分结果，请缩小范围':'')+(result.skipped?' · 跳过 '+result.skipped+' 项':'');
      let anchor;
      for(const item of result.items){
        const b=button('',()=>{
          const origin=captureList(query,b,item.path);
          return open(item.path,1,()=>findLocal(data,origin),'返回结果');
        },'find-item');
        const details=node('span','find-details');
        details.append(node('strong','',item.name),node('small','',(parent(item.path)||'~/agent')+' · '+item.modified));
        b.append(glyph(keyFor(item)),details,node('small','',labelSize(item.size)));
        rows.append(b);
        if(saved?.path===item.path)anchor=b;
      }
      restoreList(saved,query,anchor);
    }
    box.onsubmit=e=>{e.preventDefault();tap(search)(null)};
    if(place)await search(place);
  }

  async function photoPlanner(initial){
    if(!await panel('按月份整理照片'))return false;
    const stamp=generation;
    const current=()=>stamp===generation;
    backButton('返回查找',()=>findLocal(initial));
    if(!initial.historyOnly)piMount(content,'photos');
    const box=node('section','photo-planner');
    const status=node('p','find-info','正在检查照片…');status.setAttribute('role','status');
    const body=node('div','photo-body');
    const history=node('section','photo-history');
    const later=node('details','photo-later');
    later.hidden=true;
    const resume=node('div','photo-resume');
    box.append(history,status,resume,later,body);content.append(box);
    let working=false,restored=false,view=initial.move;
    const again=button('继续整理',()=>photoPlanner(initial),'os-button photo-again');
    async function listDeferred(){
      if(initial.historyOnly)return;
      const batches=await request('photosDeferred');
      if(!current())return;
      later.hidden=!batches.length;
      later.replaceChildren(node('summary','','稍后处理 · '+batches.length+' 批'));
      for(const batch of batches){
        const open=button('',async()=>{
          if(working||view)return;
          const note=status.textContent;
          working=true;view=batch.id;
          try{
            await showHistory();
            if(!current())return;
            later.hidden=body.hidden=true;
            status.textContent=history.childElementCount?'本批已暂存，可以重试恢复。':'记录已更新，请返回查看。';
            const back=button('返回整理',async()=>{
              if(working)return;
              working=true;view=initial.move;
              try{
                const state=await showHistory();
                if(!current())return;
                resume.replaceChildren();body.hidden=false;
                if(state==='partial'||state==='pending')status.textContent='请先处理上次未完成的撤销。';
                else status.textContent=note;
                await listDeferred();
              }finally{working=false}
            },'os-button photo-back');
            resume.replaceChildren(back);content.scrollTop=0;
          }catch(e){view=initial.move;throw e}
          finally{working=false}
        },'os-button photo-open');
        const date=new Date(Number(batch.id.split('-')[0])/1e6);
        open.append(node('span','',batch.sample),node('small','',date.toLocaleString('zh-CN',{year:'numeric',month:'long',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false})+' · '+batch.count+' 张'));
        later.append(open);
      }
    }
    async function showHistory(){
      const item=await request('photosHistory',{move:view});
      if(!current())return;
      history.replaceChildren();
      if(!item||view&&item.id!==view)return;
      const deferred=item.state==='deferred';
      const partial=item.state==='partial'||deferred;
      const choices=(item.recovery||[]).filter(r=>r.alternate);
      history.classList.toggle('photo-conflicts',partial);
      const details=node('details');
      details.open=partial;
      details.append(node('summary','',item.state==='done'?'上次整理 · '+item.rows.length+' 张':(deferred?'稍后恢复 · ':'待恢复 · ')+item.rows.length+' 张'));
      if(partial){
        const why={changed:'照片有变动，请核对原片和编辑版',missing:'该位置已找不到原片，请检查是否移走',retry:'原位置已空出，可重试撤销',
          restored:'已在原目录，重试撤销可更新记录',blocked:'请检查目录、权限或文件名'};
        for(const r of item.recovery){
          const row=node('div','photo-recovery');
          row.append(node('strong','',r.target));
          if(r.alternate)row.append(node('span','','原位置已有文件，改名移回'),node('b','',r.alternate));
          else row.append(node('span','',why[r.reason]),node('b','',r.source));
          details.append(row);
        }
      }else for(const r of item.rows)details.append(node('p','',r.target+' → '+r.source));
      const restore=async action=>{
        if(working)return;
        working=true;
        try{
          const args={move:item.id,receipt:initial.receipt,approved:true,review:item.review};
          if(action==='defer'){
            const paths=item.rows.map(r=>r.target+' → '+r.source).join('\n');
            if(!await confirmDialog('稍后恢复这 '+item.rows.length+' 张照片？','文件留在当前位置。你可以继续整理其他照片，随时从「稍后处理」重试。','稍后处理',{extra:paths})||!current())return;
            args.defer=true;
          }else if(action==='keep'){
            const paths=choices.map(r=>r.target+' → '+r.alternate).join('\n');
            if(!await confirmDialog('保留两份？','将 '+choices.length+' 张重名照片改名移回原目录，已有文件保持不变。','确认恢复',{extra:paths})||!current())return;
            args.alternates=choices;
          }
          const result=await request('piDeskUndo',args);
          if(!current())return;
          restored=true;body.replaceChildren();content.scrollTop=0;
          body.hidden=false;
          if(!initial.historyOnly)resume.replaceChildren(...(result.state==='partial'?[]:[again]));
          if(action==='defer'){
            history.replaceChildren();
            status.textContent='记录已暂存，照片位置保持不变。';
            await listDeferred();
            return;
          }
          status.textContent=result.state==='undone'?(result.recovered?'已恢复到原目录，重名照片已改名。':'已恢复原来的位置。'):'还有 '+result.rows.length+' 张待恢复。'+(result.state==='partial'?'可选「稍后处理」继续整理。':'已保留暂存记录。');
          if(result.recovered)for(const r of result.recovered)body.append(node('p','photo-saved','已移回 '+r.path));
          await showHistory();
          if(view&&!initial.historyOnly)later.hidden=true;
          else await listDeferred();
        }catch(e){
          if(current()){status.textContent=e.message;await showHistory()}
        }finally{working=false}
      };
      const undo=button(partial?'重试撤销':'撤销整理',()=>restore('undo'),'os-button photo-undo');
      if(partial){
        const actions=node('div','photo-actions');
        actions.append(undo);
        if(choices.length)actions.append(button('保留两份',()=>restore('keep'),'os-button os-blue photo-keep'));
        if(!deferred)actions.prepend(button('稍后处理',()=>restore('defer'),'os-button photo-defer'));
        history.append(details,actions);
      }else history.append(details,undo);
      return item.state;
    }
    const state=await showHistory();
    if(!current())return;
    await listDeferred();
    if(!current())return;
    if(state==='deferred'){status.textContent='本批已暂存，可以重试恢复。';return}
    if(state==='partial'||state==='pending'){
      status.textContent=state==='partial'?'可重试撤销，或选「稍后处理」继续整理。':'请先恢复上次未完成的整理。';
      return;
    }
    if(initial.historyOnly){status.textContent=history.childElementCount?'':'该次整理当前不可撤销，请先查看最近一次整理。';return}
    let plan;
    try{plan=await request('photosPreview',initial)}
    catch(error){status.textContent=error.message;return}
    if(!current()||restored)return;
    const destination=(plan.scope==='.'?'~/agent':'~/agent/'+plan.scope);
    const extra=(plan.limited?' · 范围较大，本次只列出部分照片':'')+(plan.skipped?' · 跳过 '+plan.skipped+' 项':'');
    status.textContent=destination+' 及子目录 · 按修改时间（'+plan.zone+'）'+extra;
    if(!plan.rows.length){
      status.textContent+=' · 没有待整理的照片。';
      return;
    }
    const toolbar=node('div','photo-toolbar');
    const grid=node('div','photo-grid');
    const months=plan.months||plan.rows.map(r=>r.month);
    if(plan.months)status.textContent+=' · 已恢复选择，请核对新预览';
    const targets=node('div','photo-months');
    const choices=[];
    const confirm=button('预览中',async()=>{
      if(working||confirm.disabled||!approved.length)return;
      const selected=months.slice(),rows=approved;
      working=true;confirm.disabled=true;
      try{
        const args={token:plan.token,months:selected,confirmed:rows,checkpoint:true};
        const warning=await request('photosPower',args);
        if(!current())return;
        if(warning){
          if(!await powerChoice(warning,'继续核对')){
            status.textContent='选择已暂存。接电后打开「按月份整理照片」继续。';
            content.scrollTop=0;return;
          }
          args.low=true;
        }
        if(!current())return;
        if(!await confirmDialog('移动 '+rows.length+' 张照片？','仅移动预览中勾选的项目，保留同名文件。可以撤销。','确认移动'))return;
        if(!current())return;
        args.allow=true;
        const result=await piEffect('photos',args,()=>request('photosApply',args));
        if(!current())return;
        body.replaceChildren();
        status.textContent='已移动 '+result.rows.length+' 张照片，原有文件没有被覆盖。';
        content.scrollTop=0;
        await showHistory();
      }catch(e){
        if(current()){
          status.textContent=e.message;approved=[];content.scrollTop=0;
          await showHistory();
        }
      }finally{working=false;confirm.disabled=!approved.length}
    },'os-button os-blue photo-confirm');
    const tip=node('span','','勾选照片，改月份或拖到月份上');
    toolbar.append(tip,confirm);
    body.append(toolbar,targets,grid);
    let sequence=0,approved=[],dragged=-1;
    async function refresh(){
      const n=++sequence;
      confirm.disabled=true;approved=[];
      const rows=await request('photosPlan',{token:plan.token,months});
      if(!current()||n!==sequence)return;
      approved=rows;
      const locations=new Map(rows.map(r=>[r.source,r.target]));
      for(const [index,r] of plan.rows.entries()){
        const target=locations.get(r.path);
        choices[index].target.textContent=target?'移到 '+target:'留在原处';
      }
      confirm.textContent='移动 '+rows.length+' 张';confirm.disabled=!rows.length;
    }
    for(const m of [...new Set(months)].sort().reverse()){
      const drop=node('span','photo-drop',m);
      drop.ondragover=e=>{if(dragged>=0){e.preventDefault();drop.classList.add('active')}};
      drop.ondragleave=()=>drop.classList.remove('active');
      drop.ondrop=e=>{
        e.preventDefault();drop.classList.remove('active');
        if(dragged<0||working)return;
        const choice=choices[dragged];choice.field.value=m;choice.check.checked=true;choice.update();
      };
      targets.append(drop);
    }
    for(const [index,r] of plan.rows.entries()){
      const item=node('article','photo-item');item.draggable=true;
      item.ondragstart=e=>{dragged=index;e.dataTransfer.setData('text/plain',String(index))};
      item.ondragend=()=>{dragged=-1;for(const el of targets.children)el.classList.remove('active')};
      const select=node('label','photo-select');
      const check=node('input');check.type='checkbox';check.checked=true;
      select.append(check,node('strong','',r.path));
      const field=node('select','photo-month');
      const available=new Set(plan.rows.map(item=>item.month));
      const year=Number(r.month.slice(0,4));
      for(let i=1;i<=12;i++)available.add(year+'-'+String(i).padStart(2,'0'));
      for(const m of [...available].sort().reverse())field.add(new Option(m.slice(0,4)+' 年 '+Number(m.slice(5))+' 月',m));
      check.checked=months[index]!==null;
      field.disabled=!check.checked;field.value=months[index]||r.month;
      field.setAttribute('aria-label',r.path+' 的目标月份');
      const target=node('small','photo-destination');
      const update=tap(async()=>{
        if(working)return;
        months[index]=check.checked?field.value:null;
        field.disabled=!check.checked;
        await refresh();
      });
      check.onchange=field.onchange=update;
      choices.push({field,check,target,update});
      item.append(select,field,target);grid.append(item);
    }
    await refresh();
  }
