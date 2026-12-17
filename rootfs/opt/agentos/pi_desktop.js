  // The composer stays local. Pi receives only a user-approved sentence or task type.
  const piTitles={comparison:'网页比较',expenses:'报销整理',photos:'按月整理照片'};
  let piMode=false,piTicket=null,piBusy=false,piTrigger,piContext=null;
  const piText={done:'已完成',cancelled:'已取消',rejected:'未执行',check:'待核对',undone:'已撤销',undoing:'撤销待核对',partial:'部分恢复',deferred:'稍后恢复',requested:'申请中',review:'核对中',committing:'正在写入'};
  function piBadge(){
    const el=node('span','pi-mark');
    el.innerHTML='<svg width="84%" height="84%" viewBox="0 0 32 32" aria-hidden="true"><path d="M5 12c1.3-2.4 2.8-3.1 6-3.1h15M12.3 9C12 15 12 20 9 24M20 9v11c0 4 3.3 4.8 5.6 2.5" fill="none" stroke="currentColor" stroke-width="3.6" stroke-linecap="round"/></svg>';
    el.setAttribute('aria-hidden','true');return el;
  }
  function choiceDialog(title){
    const dialog=node('dialog','pi-dialog');
    dialog.setAttribute('aria-label',title);
    const head=node('header'),body=node('div','pi-body');
    const dismiss=button('',()=>dialog.close(),'pi-dismiss');
    dismiss.setAttribute('aria-label','关闭');dismiss.append(glyph('close'));
    head.append(node('strong','',title),dismiss);
    dialog.append(head,body);document.body.append(dialog);
    dialog.addEventListener('close',()=>dialog.remove(),{once:true});
    dialog.showModal();
    return {dialog,body};
  }
  function piPaint(){
    const selected=piMode||piTicket;
    const label=selected?'Pi':'内置助手';
    piTrigger.replaceChildren(selected?piBadge():assistantFace(true),node('span','',label),glyph('arrow'));
    piTrigger.classList.toggle('active',!!selected);
    piTrigger.setAttribute('aria-label','切换助手 · '+label);
    if(piContext){
      const {kind,btn}=piContext;
      const live=piMatches(kind);
      btn.replaceChildren(live?piBadge():assistantFace(true),node('span','',live?'Pi 协作中':'内置助手'),glyph('arrow'));
      btn.classList.toggle('active',live);
      btn.setAttribute('aria-label',live?'Pi 协作中，点击切换助手':'切换助手，保留当前内容');
    }
    piPlaceholder();
  }
  function piPlaceholder(){
    input.placeholder=piTicket?'正在核对'+piTitles[piTicket.kind]+'，点 Pi 可切回内置助手':piMode?'告诉 Pi 你想比较网页、整理报销还是照片':'有问题尽管问，或告诉我你想做什么';
  }
  function piMatches(kind){
    return !!piTicket&&piTicket.kind===kind&&(!piTicket.task||piTicket.task===activeCompare);
  }
  function piMount(container,kind,task=''){
    const btn=button('',()=>piPicker({kind,task}),'pi-switch pi-inline');
    btn.setAttribute('aria-haspopup','dialog');
    piContext={kind,task,btn};
    if(piTicket&&piTicket.kind===kind&&!piTicket.task&&task)piTicket.task=task;
    container.prepend(btn);piPaint();
  }
  function piWatch(current,remaining){
    setTimeout(async()=>{
      if(!current||piTicket!==current||piBusy)return;
      if(document.querySelector('dialog[open]'))return piWatch(current,500);
      try{
        const state=await request('piDeskPoll',{id:current.id});
        if(piTicket!==current||piBusy)return;
        if(state.state==='review')return piWatch(current,state.remainingMs);
        if(document.querySelector('dialog[open]'))return piWatch(current,500);
        toast(state.error||'交接已结束，核对内容已保留');
      }catch(e){toast(e.message)}
      if(piTicket===current&&!piBusy){piTicket=null;piPaint()}
    },Math.max(250,remaining+100));
  }
  async function piStop(){
    const current=piTicket;
    if(current){
      const info=await request('piDeskCancel',{id:current.id});
      if(info.state==='done')toast('这个任务已完成，可查看交接记录');
      if(piTicket===current)piTicket=null;
    }
    piMode=false;piPaint();
  }
  async function piEffect(kind,args,normal){
    if(piBusy)throw Error('正在核对这次交接');
    if(!piTicket)return normal();
    if(!piMatches(kind))throw Error('交接任务已切换，请重新核对');
    const current=piTicket;
    piBusy=true;
    try{
      const result=await request('piDeskCommit',{id:current.id,kind,args,approved:true});
      toast('Pi 交接完成，已核验成果');
      return result;
    }finally{
      if(current===piTicket)piTicket=null;
      piMode=false;piBusy=false;piPaint();
    }
  }
  async function piHistory(){
    const rows=await request('piDeskHistory');
    const {body,dialog}=choiceDialog('交接记录');
    body.append(node('p','pi-note','仅本账户可见 · 最近 30 次'));
    if(!rows.length)body.append(node('p','pi-empty','还没有交接记录'));
    for(const item of rows){
      const line=node('section','pi-receipt');
      const file=item.result?.target;
      const title=file||piTitles[item.kind]||'选择任务';
      line.append(node('strong','',title));
      const date=new Date(Number(item.id.split('-')[0])/1000000);
      const pad=value=>String(value).padStart(2,'0');
      const stamp=date.getFullYear()+'年'+(date.getMonth()+1)+'月'+date.getDate()+'日 '+pad(date.getHours())+':'+pad(date.getMinutes());
      line.append(node('p','pi-note',(piText[item.state]||'待核对')+' · '+(item.origin==='desktop'?'桌面':'终端')+' · '+stamp));
      if(file&&item.state==='done'){
        const verify=button('复核并打开',async()=>{
          const result=await request('piDeskCheck',{id:item.id});
          if(!dialog.open)return;
          if(!result.verified){verify.textContent='内容已变化';return}
          dialog.close();await open(result.target);
        },'os-button pi-check');
        line.append(verify);
      }
      if(item.kind==='photos'&&item.result?.move&&['done','partial','deferred','undoing'].includes(item.state)){
        line.append(button('查看整理记录',()=>{dialog.close();return photoPlanner({path:'.',kind:'photo',query:'',period:'any',historyOnly:true,move:item.result.move,receipt:item.id})},'os-button'));
      }
      body.append(line);
    }
  }
  async function piInstall(info){
    const {dialog,body}=choiceDialog('为当前账户安装 Pi');
    body.append(node('p','pi-note','Pi '+info.version+' · Linux x86_64 · 可执行文件约 112 MiB'),
      node('p','pi-description','从 GitHub 下载约 44 MiB，或使用已下载的官方压缩包。安装前校验 SHA-256。对话模型单独安装。'));
    const details=node('details','pi-source');
    details.append(node('summary','','查看来源和校验值'),node('p','',info.url),node('code','',info.sha));
    const archive=node('input','os-filter pi-archive');
    archive.placeholder='离线包路径，例如 pi.tgz';
    archive.setAttribute('aria-label','相对 ~/agent 的离线包路径');
    const help='留空将联网下载，路径相对于 ~/agent。';
    const status=node('p','pi-note pi-install-status',help);
    status.id='pi-install-status';
    status.setAttribute('role','status');
    archive.setAttribute('aria-describedby',status.id);
    const submit=button('下载并安装',async()=>{
      const name=archive.value.trim();
      archive.disabled=submit.disabled=true;
      status.textContent='正在校验和安装，关闭窗口后仍会继续…';
      try{
        await request('piDeskInstall',{approved:true,archive:name,sha:info.sha});
        if(dialog.open){dialog.close();await piPicker(piContext)}
        toast('Pi 已安装到当前账户');
      }catch(e){
        status.textContent=e.message;
        if(!dialog.open)toast(e.message);
        else if(name){
          archive.disabled=false;
          archive.setAttribute('aria-invalid','true');
          archive.focus();
          archive.select();
          status.scrollIntoView({block:'nearest'});
        }
      }finally{archive.disabled=submit.disabled=false}
    },'os-button os-blue pi-install');
    archive.oninput=()=>{
      archive.removeAttribute('aria-invalid');
      status.textContent=help;
      submit.textContent=archive.value.trim()?'校验并安装':'下载并安装';
    };
    body.append(details,archive,status,submit);
  }
  async function piPicker(context=null){
    if(piBusy)return;
    const info=await request('piDeskStatus');
    if(document.querySelector('dialog[open]'))return;
    const {dialog,body}=choiceDialog('切换助手');
    const active=!!(piMode||piTicket);
    const unavailable=!info.isolationAvailable||!info.runtimeAvailable||info.architecture!=='x86_64'||!info.localOnly;
    const detail=unavailable?'需要本机 x86_64 运行环境和本账户模型':info.installing?'正在安装…':!info.installed?'按需安装 · 网页比较、报销与照片':!info.modelReady?'先设置本地对话模型':context?'接着处理「'+piTitles[context.kind]+'」':'使用本地模型处理比较、报销与照片';
    function choice(mark,name,hint,chosen,fn,cls){
      const b=button('',async()=>{dialog.close();await fn()},'pi-choice '+cls);
      const group=node('span','pi-copy');
      group.append(node('strong','',name),node('small','',hint));
      b.append(mark,group,node('span','pi-tick',chosen?'✓':''));
      b.setAttribute('aria-pressed',String(chosen));body.append(b);return b;
    }
    choice(assistantFace(true),'内置助手',piTicket?'结束本次交接，保留核对内容':'日常对话和系统操作',!active,piStop,'pi-native');
    const pick=choice(piBadge(),'Pi',detail,active,async()=>{
      if(!info.installed)return piInstall(info);
      if(piTicket)return;
      if(!info.modelReady)return window.tokenSettings('models');
      if(context)return piBegin(context.kind,null,context);
      piMode=true;piPaint();input.focus();
    },'pi-select');
    pick.disabled=unavailable||info.installing;
    body.append(node('p','pi-note',piTicket?'一次交接仅限一项任务，5 分钟后失效。':'切换保留草稿和文件。每次写入前仍需确认。'));
    const links=node('div','pi-links');
    links.append(button('交接记录',()=>{dialog.close();return piHistory()},'os-link pi-log'),
       button('本地模型',()=>{dialog.close();return window.tokenSettings('models')},'os-link'));
    body.append(links);
  }
  async function piBegin(kind,intent=null,context=null){
    if(piBusy)return false;
    const revision=generation;
    const task=context?.task||'';
    piBusy=true;
    let job,box,accepted=false;
    try{
      const message=intent?'仅将下方文字交给隔离的 Pi 和本地模型。请勿包含隐私信息。\n\n'+intent:
        '只发送任务类型「'+piTitles[kind]+'」。文件内容和编辑留在本机，写入前另行确认。';
      if(!await confirmDialog('交给 Pi 处理？',message,'确认交接'))return false;
      if(generation!==revision)return false;
      box=choiceDialog('Pi 正在准备');
      const status=node('p','pi-note','正在连接本地模型，尚未读取任务材料。');
      const cancel=button('取消交接',()=>box.dialog.close(),'os-button pi-cancel');
      box.body.append(status,cancel);
      job=await request('piDeskStart',{kind,intent,task,approved:true});
      while(box.dialog.open&&revision===generation&&job.state==='requested'){
        await new Promise(r=>setTimeout(r,240));
        job=await request('piDeskPoll',{id:job.id});
      }
      if(!box.dialog.open||revision!==generation)return false;
      box.dialog.close();
      if(job.state!=='review')throw Error(job.error||'未开始交接');
      if(!context){
        if(!await confirmDialog('Pi 建议 · '+piTitles[job.kind],'在本机选择材料并核对。本次仅处理这一项，5 分钟内有效。','继续'))return false;
        if(revision!==generation)return false;
      }
      job=await request('piDeskPoll',{id:job.id});
      if(job.state!=='review'||revision!==generation)throw Error('申请已失效，保留当前内容');
      piMode=false;piTicket={...job,task};piPaint();
      if(!context){
        const result=await (job.kind==='comparison'?compareHome():job.kind==='expenses'?expenses():findLocal({kind:'photo'}));
        if(result===false)return false;
      }
      piWatch(piTicket,job.remainingMs);
      accepted=true;
      return true;
    }finally{
      if(box?.dialog.open)box.dialog.close();
      if(!accepted&&job){
        if(piTicket?.id===job.id)piTicket=null;
        await request('piDeskCancel',{id:job.id}).catch(()=>{});
      }
      piBusy=false;piPaint();
    }
  }
