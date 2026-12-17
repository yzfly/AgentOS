  const products=__APP_CATALOG__;
  const appNames=a=>[a.name,a.id,...a.aliases];
  const norm=s=>s.toLowerCase().replace(/\s/g,'');
  const product=s=>products.find(a=>appNames(a).some(t=>norm(t)===norm(s)));
  const appTasks=new Map();
  const badge=a=>{const b=node('span','shop-icon');b.append(tileArt(a.id));return b};
  async function multi(initial=''){
    if(!await panel('应用多开'))return false;
    const id=generation;
    const products=await request('apps');
    if(generation!==id)return;
    const supported=products.items.filter(a=>a.installed&&a.multi);
    const list=node('div','multi-list'),intro=node('section','multi-intro');
    intro.append(node('h2','','把工作和生活分开'),node('p','','同一应用可以同时打开多个实例。网页分别登录，本机应用分别保存文件和设置。'));
    const add=node('div','multi-add'),selector=node('select','multi-selector');
    selector.setAttribute('aria-label','选择应用');
    for(const a of supported)selector.append(new Option(a.name,a.id,false,a.id===initial));
    const copy=node('p','multi-copy'),notice=node('div','multi-notice');
    notice.setAttribute('role','status');
    const hint=()=>{
      const a=supported.find(a=>a.id===selector.value);
      copy.textContent=!a?'请先安装 Geany、计算器，或添加一款网页应用。':a.kind==='web'?'每个实例有自己的登录信息和网站数据。':(a.id==='geany'?'每个实例在独立目录里打开 notes.txt。':'每个实例独立保存计算器配置。')+'仅限离线使用。';
    };
    selector.onchange=hint;
    hint();
    const create=button('新建实例',async()=>{
      const key=selector.value;
      const name=(await askText('新建 '+product(key).name+' 实例','为它起个名字，例如「工作」或「个人」。最多 16 个字。','',{action:'创建'}))?.trim();
      if(name)await change({key,name},'create');
    },'shop-get multi-create');
    create.disabled=!supported.length;
    add.append(selector,create);
    intro.append(add,copy);
    tools.append(button('应用商店',()=>shop()));
    content.append(intro,notice,list);
    let busy=false;
    async function change(p,action){
      if(busy)return;
      const {key,name}=p;
      if(action==='open'&&!await hide())return;
      busy=true;
      notice.textContent=action==='open'?'正在打开 '+name+'…':'';
      try{
        const result=await request('instance',{action,key,name});
        if(action==='open')return
        if(action==='create')notice.textContent='已创建「'+name+'」。只有你可以操作，授权后助手才能打开或关闭。';
        if(action==='stop'&&result.status==='close-requested')notice.textContent='已请求关闭，请在应用中确认是否保存。';
      }catch(e){if(action==='open'){await multi(key);toast(e.message)}else notice.textContent=e.message}
      finally{busy=false;if(generation===id)await draw()}
    }
    async function draw(){
      const all=await request('instance',{action:'list'});
      if(generation!==id)return;
      const rows=[];
      for(const p of all){
        const a=product(p.key),active=p.status==='running',stopped=p.status==='stopped';
        const row=node('div','shop-row multi-row'),label=node('div','shop-copy');
        row.dataset.name=p.name;row.dataset.key=p.key;
        const title=node('strong','',p.name);
        const status=node('small',active?'multi-live':'',active?'运行中':stopped?'已关闭':'启动中');
        title.append(status);
        label.append(title,node('span','',a.name+' · '+(p.allowed?'助手可操作':'仅本人')));
        const open=button(active?'切换':'打开',()=>change(p,'open'),'shop-get');
        open.disabled=p.status==='starting';
        const more=button('•••',async()=>{
          const actions=[{label:p.allowed?'撤销助手权限':'允许助手操作',value:p.allowed?'revoke':'allow'}];
          if(active)actions.push({label:'关闭实例',value:'stop'});
          if(stopped)actions.push({label:'删除实例',value:'remove'});
          const desc='助手权限仅用于打开、切换和请求关闭此实例。';
          const name=a.name+' · '+p.name;
          const action=await choose(name,desc,actions);
          if(!action)return;
          if(action==='remove'&&!await confirmDialog('删除「'+name+'」？','此实例内的文件、配置和登录数据都将删除，无法恢复。其他实例会保留。','永久删除',{danger:true}))return;
          if(action==='stop'&&!await confirmDialog('关闭「'+name+'」？','请先保存正在编辑的内容。','关闭实例'))return;
          await change(p,action);
        },'os-more');
        more.setAttribute('aria-label',a.name+' · '+p.name+' 的权限和管理');
        row.append(badge(a),label,open,more);
        rows.push(row);
      }
      list.replaceChildren(...rows);
      if(!rows.length)list.append(node('p','os-note','还没有实例。新建后可以在这里切换，并分别设置助手权限。'));
    }
    await draw();
    const sync=async()=>{
      if(generation!==id)return;
      if(!busy&&!document.hidden&&!document.querySelector('dialog[open]')&&!list.contains(document.activeElement))await draw();
      if(generation===id)setTimeout(sync,3000);
    };
    setTimeout(sync,3000);
  }
  async function shop(initial='',scope='精选'){
    if(!await panel('应用商店'))return false;
    const id=generation;
    const search=node('input','os-filter shop-query');
    search.type='search';search.placeholder='搜索名称或用途，例如 表格、修图、代码';search.value=initial;
    search.setAttribute('aria-label','搜索应用');
    tools.append(button('多开',()=>multi()),button('应用窗口',()=>request('appResume')),button('我的应用',()=>{scope='我的';search.value='';draw()}));
    const tabs=node('div','shop-tabs'),hero=node('div','shop-hero'),head=node('div','shop-summary'),rows=node('div','shop-list');
    const message=node('div','shop-message');
    message.setAttribute('role','status');
    const clear=()=>{if(generation===id)message.textContent=''};
    hero.append(node('h2','','让助手帮你打开应用'),node('p','','试试「打开腾讯文档」或「我想写代码」'));
    const art=node('div','shop-art');
    for(const a of [products[1],products[14],products[0]])art.append(badge(a));
    hero.append(art);
    content.append(search,tabs,hero,message,head,rows);
    let data=await request('apps');
    function draw(){
      if(generation!==id)return;
      const q=norm(search.value);
      const filter=a=>scope==='精选'||scope==='我的'&&a.installed||scope==='原生'&&a.kind==='native'||scope==='网页'&&a.kind==='web'||a.category===scope;
      const items=data.items.filter(a=>filter(a)&&norm([...appNames(a),a.summary,a.category].join(' ')).includes(q));
      if(!q&&scope==='精选'){
        const picks=['tencent-docs','geany','galculator','github','kdocs','libreoffice-calc','bilibili','gimp','amap'];
        const rank=a=>picks.includes(a.id)?picks.indexOf(a.id):100;
        items.sort((a,b)=>rank(a)-rank(b));
      }
      tabs.replaceChildren();
      for(const t of ['精选','我的','原生','网页','Android','办公','创作','影音','沟通','开发','工具']){
        const b=button(t,()=>{if(t==='Android')return androidStore();scope=t;draw()},'shop-tab');
        b.classList.toggle('selected',scope===t);
        tabs.append(b);
      }
      hero.hidden=!!q||scope!=='精选';
      head.textContent=items.length+' 款应用  ·  原生版全机共享，网页版按账户添加';
      rows.replaceChildren();
      for(const a of items){
        const row=node('div','shop-row'),intro=node('div','shop-copy');
        row.dataset.id=a.id;
        const title=node('strong','',a.name);
        title.append(node('small','',a.kind==='native'?(a.offline?'原生 · 可离线安装':'原生'):'网页版'));
        const detail=node('span','',a.summary);
        intro.append(title,detail);
        const action=async how=>{
          clear();
          const update=s=>{b.disabled=true;detail.textContent=s;if(generation===id)message.textContent=a.name+' · '+s};
          try{
            const ok=await runApp({action:how,key:a.id},update);
            if(!ok)clear();
          }catch(e){update(e.message)}
          finally{if(generation===id){data=await request('apps');draw()}}
        };
        const b=button(a.installed?'打开':a.kind==='web'?'添加':'安装',()=>action(a.installed?'open':'install'),'shop-get');
        if(appTasks.has(a.id)){b.disabled=true;b.textContent='处理中'}
        row.append(badge(a),intro,b);
        const more=button('•••',async()=>{
          const web=a.kind==='web';
          const details=web?'由 '+new URL(a.url).hostname+' 提供。需要网络，部分功能须登录。移除入口后保留网站数据。':
            'Alpine Linux · '+a.id+(a.installed?'  '+a.version:'')+'。应用以当前账户运行，可以读写本人的文件。'+(data.owner?'':'系统安装由首位用户管理。');
          const choices=[{label:a.installed?'打开':web?'添加并打开':'安装并打开',value:'open'}];
          if(a.installed&&a.multi)choices.push({label:'应用多开',value:'multi'});
          if(a.installed&&(web||data.owner)){
            if(!web)choices.push({label:'检查更新',value:'update'});
            choices.push({label:web?'移除入口':'从系统卸载',value:'remove'});
          }
          const how=await choose(a.name,details,choices);
          if(how==='multi')return multi(a.id);
          if(how)await action(how);
        },'os-more');
        more.setAttribute('aria-label',a.name+' 的详情和管理');row.append(more);rows.append(row);
      }
      if(!items.length)rows.append(node('p','os-note',scope==='我的'?'还没有匹配的应用。点「精选」浏览商店。':'没有匹配项，试试其他名称或用途。'));
    }
    search.oninput=()=>{clear();if(search.value)scope='精选';draw()};
    draw();
  }
  async function runApp(d,progress=()=>{}){
    const {key,action,query='',path='',ticket}=d;
    const receipt=async status=>{if(ticket)await request('appReceipt',{ticket,status})};
    if(action==='show'){const ok=await shop(query);await receipt(ok===false?'cancelled':'store');return ok}
    if(appTasks.has(key)){await receipt('busy');throw Error('这款应用正在处理中')}
    appTasks.set(key,true);
    try{
      const data=await request('apps'),a=data.items.find(x=>x.id===key);
      if(!a)throw Error('没有找到应用');
      const web=a.kind==='web',task=action==='open'&&!a.installed?'install':action;
      if(task!=='open' && !(task==='install'&&a.installed)){
        if(!web&&!data.owner)throw Error('请由首位用户安装或管理原生应用');
        if(task==='remove'||!web){
          const verb=task==='remove'?(web?'移除':'卸载'):task==='update'?'更新':'安装';
          if(task==='remove'&&key==='libreoffice-writer'&&data.items.some(x=>x.installed&&['libreoffice-calc','libreoffice-impress'].includes(x.id)))throw Error('Calc 或 Impress 依赖 Writer，请先卸载这些应用');
          const office=['libreoffice-calc','libreoffice-impress'].includes(key);
          const note=web?'移除本人的应用入口，保留网站数据。':
            (task==='remove'?'所有账户都将无法再使用它，个人文件保留。':(a.offline&&task==='install'?'使用系统提供的离线包。':'将从 Alpine 仓库下载应用和依赖。')+(office?'同时安装或保留必需的 Writer 组件。':'')+'所有账户共享安装，应用以当前用户权限运行。');
          if(!await confirmDialog(verb+' '+a.name+'？',note,verb,{danger:task==='remove'})){
            await receipt('cancelled');return false
          }
        }
        progress('正在处理…');
        if(!web)toast('正在处理 '+a.name+'，可继续使用桌面');
        let r=await request('appManage',{key,action:task});
        while(r.state==='busy'){
          progress(r.message);await new Promise(resolve=>setTimeout(resolve,1100));
          r=await request('appProgress',{key});
        }
        if(r.state!=='done')throw Error(r.message||'任务中断，请重试');
        progress(r.message);toast(a.name+' · '+r.message);
      }
      if(action==='open'){
        if(!await hide()){await receipt('cancelled');return false}
        await request('hideWeb');
        await request('appOpen',{key,query,path});
      }
      await receipt(action==='open'?(web?'navigation requested':'process started'):'done');
      return true;
    }catch(e){await receipt('error '+e.message);throw e}
    finally{appTasks.delete(key)}
  }
  function routeApp(t){
    const s=t.replace(/^(?:请)?(?:帮我|给我|麻烦你)?\s*/,'').replace(/[。！!]$/,'');
    if(/^(?:启用|启动)(?:安卓|Android)(?:环境|支持)?$/i.test(s))return androidSwitch('enable');
    if(/^(?:停用|关闭)(?:安卓|Android)(?:环境|支持)?$/i.test(s))return androidSwitch('disable');
    if(/^android$/i.test(s))return androidStore();
    const resume=s.match(/^继续(轻阅|个人便笺|工作便笺)(分身)?$/);
    if(resume)return resumeAndroid({'轻阅':'reader','个人便笺':'personal','工作便笺':'work'}[resume[1]]+(resume[2]?'@2':''));
    const memo=t.trim().match(/^(工作|个人)便笺(分身)?(?:记下|添加)[ ：:]*([\s\S]+)$/);
    if(memo)return androidQuick((memo[1]==='工作'?'work':'personal')+(memo[2]?'@2':''),memo[3]);
    const book=s.match(/^(?:用|使用)\s*轻阅(分身)?\s*(?:打开|阅读|读)\s*(.+\.(?:txt|pdf|epub))$/i);
    if(book)return readAndroid(book[2],'reader'+(book[1]?'@2':''));
    const reader=s.match(/^(安装|打开|启动|创建|卸载|移除)\s*(?:安卓|Android)?\s*轻阅(分身)?$/i);
    if(reader&&(reader[2]||!['创建','移除'].includes(reader[1]))){
      const key=reader[2]?'reader@2':'reader';
      if(/^(?:打开|启动)$/.test(reader[1]))return androidQuick(key);
      return androidManageReader(key,/^(?:卸载|移除)$/.test(reader[1])?'remove':'install');
    }
    const mobile=s.match(/^打开(?:安卓|Android)\s*(轻阅|工作便笺|个人便笺)(分身)?$/i);
    if(mobile)return androidQuick({'轻阅':'reader','工作便笺':'work','个人便笺':'personal'}[mobile[1]]+(mobile[2]?'@2':''));
    if(/^(?:打开|管理|查看)?(?:安卓|Android)\s*(?:应用|应用商店)$/i.test(s))return androidStore();
    if(/^(?:打开|管理|查看)?(?:应用多开|多开|应用实例|多开管理|instances|multi)$/i.test(s))return multi();
    const named=s.match(/^(?:打开|切换到|启动)\s*(.+?)\s*的\s*([\w\u3400-\u9fff-]{1,16})\s*实例$/);
    if(named){
      const app=product(named[1]);
      if(app)return hide().then(ok=>ok&&request('instanceOpen',{key:app.id,name:named[2]}));
    }
    if(/^(?:打开|进入|看看)?(?:应用商店|软件商店|应用中心|应用市场|apps|store|app store)$/i.test(s))return shop();
    if(/^(?:打开|查看)?(?:已安装的?应用|我的应用)$/i.test(s))return shop('','我的');
    if(/^(?:返回|打开|切回)应用窗口$/.test(s))return request('appResume');
    let m=s.match(/^(?:在)?应用商店(?:里)?(?:搜索|找|搜)\s*(.+)$/);
    if(m)return shop(m[1]);
    m=s.match(/^(?:在|用|去)(.{1,24}?)(?:上|里)?(?:搜索|搜一下|搜|查找|查一下|查)\s*(.+)$/);
    if(m){
      const a=product(m[1]);
      if(a?.search)return runApp({key:a.id,action:'open',query:m[2]});
    }
    m=s.match(/^(?:用|使用)\s*(.{1,30}?)\s*打开\s*(.+\.[A-Za-z0-9]{1,9})$/);
    if(m){
      const a=product(m[1]);
      if(a?.files)return runApp({key:a.id,action:'open',path:m[2]});
    }
    m=s.match(/^(下载并安装|安装并打开|安装|打开|启动|运行|更新|卸载|添加|移除|open |install |remove |update )\s*(.+)$/i);
    if(m){
      const a=product(m[2]);
      if(a)return runApp({key:a.id,action:({'下载并安装':'install','安装':'install','添加':'install','更新':'update','卸载':'remove','移除':'remove',install:'install',update:'update',remove:'remove'})[m[1].trim().toLowerCase()]||'open'});
      if(/^(安装|下载并安装|install )/i.test(s)&&!view.overview?.ready)return shop(m[2]);
    }
    const task=s.replace(/^(我想要?|我要|我需要|想要?|帮我)/,'');
    const template=task.replace(/^(做|创建|生成|写|新建|制作)(一份|一张|一个|个)?/,'').replace(/模板$/,'');
    const type=({'预算表':'budget','家庭预算表':'budget','月度预算表':'budget','会议纪要':'minutes','周报':'weekly','项目周报':'weekly'})[template];
    if(typeof type==='string')return sheet(type);
    const pick=({'写代码':'geany','编写代码':'geany','修图':'gimp','编辑图片':'gimp','画流程图':'excalidraw','剪音频':'audacity','剪辑音频':'audacity','做表格':'libreoffice-calc','做一个表格':'libreoffice-calc','做PPT':'libreoffice-impress','写一份文档':'libreoffice-writer','用计算器':'galculator'})[task];
    if(typeof pick==='string')return runApp({key:pick,action:'open'});
    return false;
  }

  let androidBusy=false;
  const androidVerbs={install:'安装',update:'更新',remove:'卸载',open:'打开',stop:'结束运行',append:'添加草稿',read:'送到轻阅'};
  async function androidManageReader(key,action){
    const data=await request('androidList');
    const app=data.items.find(a=>a.key===key);
    if(!app){await androidStore();throw Error(data.reason||'请先确认已安装轻阅主应用')}
    return androidAction(action,app,'',true);
  }
  async function readAndroid(path,key){
    const data=await request('androidList');
    const options=data.items.filter(a=>a.canRead&&a.installed&&!a.error);
    if(!options.length){
      await androidStore();
      throw Error(data.reason||'请先在支持文件传送的环境中安装轻阅');
    }
    if(!key){
      key=options.length===1?options[0].key:await choose('用哪个轻阅打开？',path,options.map(a=>({label:a.name,value:a.key})));
      if(!key)return false;
    }
    const app=options.find(a=>a.key===key);
    if(!app)throw Error('请先在安卓应用中安装所选的轻阅实例');
    return androidAction('read',app,path,false);
  }
  async function androidQuick(key,text=''){
    const data=await request('androidList');
    const app=data.items.find(a=>a.key===key);
    if(!app||app.error||!app.installed){await androidStore();throw Error(app?.error||data.reason||'请先安装应用，再试一次')}
    return androidAction(text?'append':'open',app,text,!!text);
  }
  async function androidSwitch(action,agent=false,notice=null){
    if(androidBusy||document.querySelector('dialog[open]'))throw Error('请先完成当前操作');
    const state=await request('androidStatus');
    if(!state.supported)throw Error('此设备没有可启停的 Android 环境');
    const on=action==='enable',verb=on?'启用':'停用';
    if(state.enabled===on)return state;
    if(state.busy||androidBusy)throw Error('请等待当前操作结束');
    androidBusy=true;
    try{
      const extra=node('section','adapt-check');
      extra.append(node('strong','',on?'仅供当前账户使用':'保留应用和已保存的数据'),
          node('p','',on?'Android 在这台电脑的独立环境中运行，首次启动需要一些时间。应用仍需你单独确认安装。':'运行中的 Android 应用将退出，未保存的内容会丢失。重新启用后可以继续使用。'));
      if(!await confirmDialog((agent?'允许助手':'')+verb+' Android？',on?'使用本机资源，退出账户后自动停止。':'请先保存正在编辑的内容。',verb,{extra,danger:!on}))return false;
      const tag=generation;
      const progress=notice||node('div','adapt-progress');
      progress.setAttribute('role','status');
      progress.textContent=on?'正在启动 Android，请稍候…':'正在关闭 Android 应用…';
      if(!notice)document.body.append(progress);
      let result;
      try{result=await request('androidSession',{action})}
      finally{if(!notice)progress.remove();else progress.textContent=''}
      toast('Android 已'+verb);
      if(tag===generation&&(notice||!agent))await androidStore();
      return result;
    }finally{androidBusy=false}
  }
  async function androidStore(){
    if(!await panel('Android 应用'))return false;
    const tag=generation;
    tools.append(button('应用商店',()=>shop()),button('刷新',androidStore));
    const notice=node('p','multi-notice','正在核对应用和运行状态…');
    notice.setAttribute('role','status');
    content.append(notice);
    const data=await request('androidList');
    if(generation!==tag)return false;
    const intro=node('section','multi-intro');
    intro.append(node('h2','',data.available?'在桌面里使用 Android 应用':'此设备暂时无法运行 Android 应用'),
      node('p','',data.available?(data.multi?'分身和主应用共用安装包，分别保存数据。切回对话后，两份应用都能留在后台。':'工作和个人便笺分别安装，各自保存内容。切回对话后，应用可留在后台。'):data.reason||'请检查专用运行环境。'),
      node('p','multi-copy',data.available?'本地预览 · 每次助手操作由你确认':'可以返回应用商店使用原生或网页应用。'));
    if(data.localPreview){
      intro.replaceChildren(node('h2','','本机 Android 应用'),
        node('p','','确认安装后，系统会在本机启动 Android。返回对话后，可以继续原来的窗口。'),
        node('p','multi-copy',data.persistent?'离线体验 · 已保存的便笺仅在当前账户可见，重启后仍保留。':'离线体验 · 仅限测试便笺 · 退出账户后清空'));
    }
    const k=data.session?.kernel;
    if(!data.available&&!data.session?.supported&&!data.items.length&&k){
      intro.classList.add('android-check');
      const title=node('h2','','Android 运行环境未就绪');
      const fallback=node('p','',data.reason==='尚未配置此账户的专用 Android 运行环境'
        ?'此账户还没有 Android 运行环境，暂时无法安装 APK。可以先使用原生应用或网页版。':data.reason||'请检查当前账户的 Android 配置。');
      const actions=node('div','android-fallback');
      for(const [scope,icon] of [['原生','desktop'],['网页','web']]){
        const b=button(scope+'应用',()=>shop('',scope));
        b.prepend(glyph(icon));actions.append(b);
      }
      const checks=node('dl','android-checks');
      const row=(label,value)=>checks.append(node('dt','',label),node('dd','',value));
      row('处理器',k.machine==='aarch64'?'ARM64':k.machine);
      row('系统通信 · Binder',k.ipcVerifiedThisBoot?'收发已验证':k.binderfs?'支持，未验证':'未检测到 BinderFS');
      row('Android 环境',k.runtimeConfigured?'请检查连接':'未配置');
      intro.replaceChildren(title,fallback,actions);
      content.replaceChildren(intro,checks,notice);
      notice.textContent='';
      return true;
    }
    if(data.session?.supported){
      const on=data.session.enabled;
      if(!on)intro.replaceChildren(node('h2','','在这里运行 Android 应用'),
        node('p','','启用后即可安装应用、创建分身。每个账户的应用和数据分开保存。'),
        node('p','multi-copy','首次使用按需启动 · 退出账户自动停止'));
      const toggle=button(on?'停用 Android':'启用 Android',async()=>{
        try{await androidSwitch(on?'disable':'enable',false,notice)}
        catch(e){notice.textContent=e.message}
      },on?'os-button android-toggle':'os-button ink android-toggle');
      toggle.style.marginTop='14px';
      intro.append(toggle);
    }
    content.replaceChildren(intro,notice);
    notice.textContent='';
    for(const app of data.items){
      const row=node('div','shop-row multi-row android-app'),copy=node('div','shop-copy');
      row.dataset.android=app.key;
      copy.append(node('strong','',app.name),node('span','',app.error||(
        (app.installed?'版本 '+app.version:app.next?(app.clone?'独立数据 · 共用版本 ':'离线安装包 ')+app.next:'暂不可安装')+
        (app.canRead&&!app.clone?' · ARM64 · '+(app.installed?'可接收文档':'19.9 MiB'):'')+(app.running?' · 运行中':'')+(app.installed&&app.next?' · 可更新':''))));
      row.append(badge({id:'android-'+(app.source||app.key)}),copy);
      content.append(row);
      if(app.error||(!app.installed&&!app.next))continue;
      async function act(action){
        if(androidBusy)return;
        notice.textContent='';
        try{
          let text='';
          if(action==='append'){
            text=await askText('写入'+app.name,'将追加到便笺末尾，核对后再点击保存。','',{action:'添加草稿'});
            if(!text)return;
          }
          const result=await androidAction(action,app,text,false,notice);
          if(result&&generation===tag&&action!=='open')await androidStore();
        }catch(e){notice.textContent=e.message}
      }
      row.append(button(app.installed?'打开':app.clone?'创建分身':'安装',()=>act(app.installed?'open':'install'),'shop-get'));
      if(app.installed){
        const menu=button('•••',async()=>{
          const choices=[];
          if(app.managed&&app.source!=='reader')choices.push({label:'添加草稿',value:'append'});
          if(app.running)choices.push({label:'结束运行',value:'stop'});
          if(app.next)choices.push({label:'更新到 '+app.next,value:'update'});
          if(app.managed&&!app.hasClone)choices.push({label:app.clone?'移除分身':'卸载',value:'remove'});
          const action=await choose(app.name,app.package+' · '+app.version,choices);
          if(action)await act(action);
        },'os-more');
        menu.setAttribute('aria-label','管理 '+app.name);
        if(app.running||app.managed)row.append(menu);
      }
    }
    return true;
  }
  async function androidAction(action,app,text,agent,notice){
    if(androidBusy||document.querySelector('dialog[open]'))throw Error('请先完成当前操作');
    if(!app||app.error)throw Error(app?.error||'找不到此应用');
    if(action!=='install'&&!app.installed)throw Error('请先安装应用');
    if(action==='install'&&app.installed)throw Error('已安装此应用');
    if(['install','update'].includes(action)&&!app.next)throw Error('没有可用的安装版本');
    if(action==='remove'&&app.hasClone)throw Error('请先移除分身，再卸载主应用');
    if(action==='remove'&&!app.managed)throw Error('此应用由运行环境管理');
    androidBusy=true;
    try{
      const verb=app.clone&&action==='install'?'创建分身':app.clone&&action==='remove'?'移除分身':androidVerbs[action];
      const show=action==='open'||action==='append'||action==='read';
      let record;
      if(action==='read'){
        if(!app.canRead)throw Error('此应用不支持接收文档');
        record=await request('androidAction',{action:'reviewRead',key:app.key,text});
      }
      if(agent||!show||record){
        const note={install:app.clone?'共用主应用的 '+app.next+' 版安装包。分身从空白数据开始，不会复制账号或文件。':'使用已核对的本地安装包 '+app.next+'。独立保存数据。',update:'更新到 '+app.next+(app.hasClone?'。主应用与分身将一起更新并退出，请先保存两边的草稿。':'，运行中的应用会退出。请先保存草稿。'),
          remove:app.clone?'仅删除分身及其所有数据，无法撤销。主应用的数据会保留。':'此应用和它保存的全部数据都会删除，无法撤销。',open:'本次只允许打开这个应用。',stop:'关闭此应用并停止其进程。未保存的内容会丢失。',
          read:'轻阅会把这份文档保存到自己的书架。工作文件中的原件保持不变。',
          append:'将以下文字追加到当前便笺。请核对后在应用中点击保存。'}[action];
        const extra=node('section','adapt-check');
        const book=app.canRead&&(record||action==='install');
        if(book){
          const heading=node('div','book-heading');
          const body=node('div','');
          const subtitle=record?labelSize(record.size)+' · '+app.name+' · 只读副本':app.clone?'与主应用共用安装包':'ARM64 · 19.9 MiB · 离线安装包';
          body.append(node('strong','',record?record.path:app.name+'  '+app.next),node('small','',subtitle));
          heading.append(badge({id:'android-reader'}),body);
          extra.append(heading);
        }else extra.append(node('small','',(app.clone?'分身 · ':app.hasClone?'主应用 · ':'')+app.package));
        if(!book&&(action==='install'||action==='update'))extra.append(node('p','','SHA-256  '+app.sha256));
        if(action==='install'&&app.canRead&&!app.clone){
          extra.append(node('p','','当前环境离线运行。轻阅声明了联网、通知、后台播放和请求安装软件包等权限。'));
        }
        if(book){
          const digest=node('details','book-proof');
          digest.append(node('summary','',record?'查看文件校验信息':'查看安装包校验信息'),
              node('small','',app.package),node('code','','SHA-256  '+(record?record.sha256:app.sha256)));
          extra.append(digest);
        }else if(text)extra.append(node('pre','os-review',text));
        const title=(agent?'允许助手':'')+(record?'将副本发送给':verb)+'「'+app.name+'」？';
        if(app.localPreview&&action==='install')extra.append(node('p','',app.persistent?'应用和已保存的便笺会保留在当前账户。卸载将删除该账户的应用数据。':'本次体验仅在当前登录期间有效。退出后，便笺与应用数据都会清空。'));
        if(!await confirmDialog(title,note,verb,{extra,danger:['stop','remove'].includes(action)}))return false;
      }
      if(show&&!await hide())return false;
      if(notice)notice.textContent=app.localPreview&&action==='install'?'正在启动 Android 并安装便笺，首次使用可能需要几分钟…':'正在'+verb+'…';
      const result=await request('androidAction',{key:app.key,action,text,revision:app.revision,approved:record?.sha256});
      if(show&&result===false)toast('已取消打开'+app.name);
      if(!show)toast(app.name+' · '+verb+'完成');
      return result;
    }finally{androidBusy=false}
  }
  async function resumeAndroid(key,revision,agent=false){
    if(androidBusy||document.querySelector('dialog[open]'))throw Error('请先完成当前操作');
    androidBusy=true;
    try{
      const item=(await request('androidStatus')).resume;
      if(!item||item.key!==key||(revision&&revision!==item.revision))throw Error('找不到这个窗口，请从应用商店打开');
      if(document.querySelector('dialog[open]'))throw Error('请先完成当前操作');
      if(agent){
        const extra=node('section','adapt-check');
        extra.append(node('small','','只返回原窗口，不会重新发送文件或添加草稿。'));
        if(!await confirmDialog('允许助手继续使用「'+item.name+'」？','将在桌面显示上次离开的页面。','继续使用',{extra}))return false;
      }
      return await request('androidAction',{action:'resume',key,revision:item.revision});
    }finally{androidBusy=false}
  }
  async function androidReceipt({action,key,text,ticket}){
    let status;
    try{
      let result;
      if(action==='show')result=await androidStore();
      else if(action==='status')result=await request('androidStatus');
      else if(action==='resume')result=await resumeAndroid(key,null,true);
      else if(action==='enable'||action==='disable')result=await androidSwitch(action,true,content.querySelector('.android-toggle')?content.querySelector('.multi-notice'):null);
      else{
        const data=await request('androidList');
        if(action==='list')result=data;
        else{
          if(!data.available)throw Error(data.reason||'Android 运行环境不可用');
          const item=data.items.find(x=>x.key===key);
          const tag=generation;
          const row=item?.localPreview&&content.querySelector('.android-app[data-android="personal"]');
          const notice=row?content.querySelector('.multi-notice'):null;
          result=await androidAction(action,item,text,true,notice);
          if(result&&row?.isConnected&&generation===tag&&['install','stop','remove'].includes(action)){
            await androidStore();
          }
        }
      }
      status=result===false?'cancelled':JSON.stringify(result);
    }catch(e){status='error '+e.message;toast(e.message)}
    await request('appReceipt',{ticket,status});
  }
