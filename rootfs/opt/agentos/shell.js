    // Installed inside the private TokenCode view after the composer exists.
    let state,recording=false,speaking=false,hold,working=false,poll,automatic=false;
    const body=document.body;
    const wallpaper='__WALLPAPER__'.match(/../g).map(c=>String.fromCharCode(parseInt(c,16))).join('');
    body.style.setProperty('--wallpaper','url("data:image/svg+xml;base64,'+btoa(wallpaper)+'")');
    const setMode=enabled=>{
      body.classList.toggle('living',enabled);
      body.classList.remove('minimized','zoomed');
      mode.replaceChildren(glyph(enabled?'spark':'desktop'),node('span','',enabled?'对话模式':'窗口模式'));mode.setAttribute('aria-pressed',String(enabled));
    };
    const preference=async args=>state.prefs=await request('preference',args);
    const toggleMode=async()=>{const desktop=!body.classList.contains('living');setMode(desktop);await preference({desktop})};
    const mode=button('窗口模式',toggleMode,'os-clock os-mode');
    mode.title='切换对话与窗口模式  F2';document.querySelector('.head-tools').append(mode);
    const shelf=node('div','shelf'), shade=node('div','os-shade');
    shade.hidden=true;body.append(shelf,shade);
    const modal=node('section','preferences');modal.setAttribute('role','dialog');modal.setAttribute('aria-modal','true');
    shade.append(modal);
    const restore=()=>body.classList.remove('minimized');
    const activate=action=>async()=>{restore();await action()};
    const minimize=async()=>{if(!await hide())return;await request('hideWeb');body.classList.add('minimized')};
    const closePrefs=async()=>{setupStep=null;shade.hidden=true;clearInterval(poll);input.focus()};
    async function finishSession(kind,fromAgent=false){
      if(document.querySelector('dialog[open]'))return false;
      const trial=!!state?.trial;
      const power=trial||kind==='shutdown';
      const share=!power&&kind==='share';
      const title=trial?'结束试用？':power?'关闭 AgentOS？':share?'返回登录页申请授权？':'切换用户？';
      const detail=trial?'试用期间的文件和设置会被清除。':
        share?'退出后选择你的账户，点击「授权使用电脑加速」，请机主确认。当前应用和任务将停止。':
        '当前应用和任务将停止。已保存的文件和比较记录会留在你的账户中。';
      const stamp=generation;
      if(!await confirmDialog(title,(fromAgent?'助手请求 · ':'')+detail,power?'关机':'退出登录',{danger:power}))return false;
      // Closing a pane invalidates all its handlers. Keep them live until the user agrees.
      if(stamp!==generation||!await discard())return false;
      return request(power?'power':'logout');
    }
    window.tokenLogout=(share=false)=>finishSession(share===true?'share':'switch');
    const profile=button('',()=>{closeNav();return settings('home')},'os-profile');
    profile.title='账户和系统设置';
    const identity=node('strong'),avatar=node('span','os-avatar');
    profile.append(avatar,identity);
    const foot=document.querySelector('.side-foot');
    foot.prepend(profile);
    $('settings').title='TokenCode 设置';$('settings').setAttribute('aria-label','TokenCode 设置');
    const appBtns=[
      ['agent','对话',async()=>{await hide();await request('hideWeb');input.focus()}],
      ['files','文件',()=>list()],['web','浏览器',()=>browse()],['doc','文档',()=>create('')],
      ['media','媒体',()=>list('',true)],['code','终端',()=>window.freehandPanels.terminal.toggle()],
      ['store','应用商店',()=>shop()],['vpn','ClawVPN',()=>settings('net')],['screen','设置',()=>settings('home')]];
    pics.vpn='M12 2 3 6v6q0 6 9 10 9-4 9-10V6ZM8 12l3 3 5-6';
    for(const [id,name,fn] of appBtns){
      const b=button('',activate(fn),'dockicon '+id);b.title=name;b.ariaLabel=name;
      if(id==='agent'){
        const face=node('img','os-face');face.alt='';face.src='data:image/svg+xml;base64,__APP__';b.append(face);
      }else b.append(tileArt(id));
      shelf.append(b);
    }
    const dots=node('div','lights');
    dots.append(button('',minimize),button('',minimize),button('',()=>body.classList.toggle('zoomed')));
    ['收起到桌面','最小化','缩放窗口'].forEach((x,i)=>dots.children[i].title=x);
    document.querySelector('#head').prepend(dots);
    const modelNames={small:['Whisper Small','可选听写 · 181 MiB'],whisper:['OpenAI Whisper Tiny','默认听写 · 99 MiB'],qwen:['Qwen3-ASR 0.6B','多语言听写 · 838 MiB'],
      tts:['Qwen3-TTS 0.6B','中文与英文朗读 · 728 MiB'],chat:['Qwen3 0.6B','兼容 · 610 MiB'],
      'chat-4b':['Qwen3 4B','兼容 · 2.33 GiB'],'chat35-0.8b':['Qwen3.5 0.8B','轻量 · 508 MiB'],
      'chat35-2b':['Qwen3.5 2B','均衡 · 1.19 GiB'],'chat35-4b':['Qwen3.5 4B','增强 · 2.55 GiB']};
    const chatDownloadInfo=k=>modelNames[k][1]+(state.acceleration?.host?'。文件将保存在个人电脑上。':'。下载后供本机用户共享。');
    const primaryChat=()=>state.acceleration?.profile?.options.find(x=>x.id===state.acceleration.profile.preferred)?.key||'chat';
    const installed=k=>state.models[k]==='已安装';
    const hostedVoice=k=>state.speechHost?.includes(k);
    const twoWhispers=()=>state.prefs.speech==='whisper'&&state.prefs.voicePeer==='small';
    const canCompareVoice=()=>['whisper',twoWhispers()?'small':'qwen'].every(key=>installed(key)&&!hostedVoice(key));
    const voiceName=k=>k==='whisper'&&(hostedVoice(k)||installed('small'))?'OpenAI Whisper':modelNames[k][0];
    const voiceDetail=k=>{
      if(k==='small'){
        if(!installed('whisper'))return '先下载 Whisper Tiny，内存不足时作为备用';
        if(!installed(k))return '181 MiB · 优先用显卡，也可在语音设置中启用 CPU';
        return state.prefs.smallCpu?'显卡不可用时用 CPU，内存不足时回到 Tiny':'显卡不可用时回到 Tiny。可在语音设置启用 CPU';
      }
      if(!hostedVoice(k)&&!(k==='whisper'&&installed('small')))return modelNames[k][1];
      const last=state.acceleration?.recognition?.[k];
      if(k==='whisper'&&last)return '上次听写 · '+last.variant+' · '+last.device;
      if(!hostedVoice(k))return '已准备 Tiny 和 Small';
      const engine=k==='tts'&&state.acceleration?.tts?.host?state.acceleration.tts.device:'';
      return '个人电脑处理'+(engine?' · '+engine:'');
    };
    const check=async()=>state=await request('state');
    const requireModel=async k=>{await check();if(installed(k))return true;await settings('models');toast(state.models[k]==='暂不支持'?'当前系统未配备此模型的运行组件':'请先下载 '+modelNames[k][0]);return false};
    const line=(title,desc,...children)=>{
      const item=node('div','optionrow'),notes=node('div','optiontext');
      notes.append(node('strong','',title),node('small','',desc));item.append(notes,...children);return item;
    };
    const field=(placeholder,value='')=>{const f=node('input','netfield');f.placeholder=placeholder;f.value=value;f.spellcheck=false;return f};
    const select=(values,active,fn)=>{
      const s=node('select','netfield');
      for(const [k,v] of Object.entries(values)){const o=node('option','',v);o.value=k;s.append(o)}
      s.value=active;if(fn)s.onchange=tap(()=>fn(s.value));return s;
    };
    const idleOptions={'0':'从不','1':'1 分钟','5':'5 分钟','15':'15 分钟','30':'30 分钟'};
    const computeNames={auto:'自动',cpu:'仅 CPU',cuda:'CUDA',vulkan:'Vulkan'};
    const backends={cuda:'NVIDIA CUDA · 约 792 MiB',vulkan:'Vulkan · 约 40 MiB'};
    async function installBackend(key){
      await check();
      if(state.trial)return '安装系统后可下载';
      const v=state.acceleration?.packages?.[key];
      if(!v)return 'unsupported';
      if(v==='已安装'||v.startsWith('正在'))return v;
      if(!await confirmDialog('下载 '+computeNames[key]+' 加速组件？',backends[key]+'。从 llama.cpp 和 Debian 下载到当前账户，不更改驱动。','下载'))return false;
      return request('accelerator',{api:key});
    }
    function describeCompute(){
      const {chat,mode,loading,packages}=state.acceleration;
      if(state.acceleration.disconnected)return '个人电脑已断开，请检查启动器。';
      if(loading)return '正在加载模型，首次使用显卡可能需要几分钟。';
      if(chat?.sleeping)return '已休眠，发送下一条消息时自动唤醒。';
      if(chat?.waking)return chat.reason?.includes('恢复')?'正在恢复本地对话服务…':'正在唤醒本机模型…';
      if(chat?.layers)return chat.device+' · '+(computeNames[chat.backend]||'GPU')+(chat.native?' 原生':'')+' · '+chat.layers.join('/')+' 层';
      if(chat?.preparing||chat?.warmingBackend){
        const api=chat.warmingBackend==='vulkan'?'Vulkan':'CUDA';
        return '正在使用 CPU，'+api+' 就绪后自动接管新请求。';
      }
      if(chat?.reason?.includes('本机推理进程已恢复'))return '对话服务已恢复，当前使用 CPU。';
      if(chat?.reason?.includes('显卡推理进程已退出'))return '显卡进程已退出，当前使用 CPU。休眠后唤醒将重新检测。';
      if(chat)return '正在使用 CPU'+(chat.reason?' · '+chat.reason:'');
      if(mode==='cpu')return '下次启动将使用 CPU';
      if(!Object.keys(packages).length)return '未检测到可用显卡，将使用 CPU。';
      return Object.values(packages).includes('已安装')?'启动时按可用显存选择设备':'安装组件后可检查显卡是否支持推理';
    }
    function computeRow(box){
      if(!state.acceleration)return ()=>{};
      const hosted=state.acceleration.host;
      const apis=hosted?state.acceleration.engines:Object.keys(state.acceleration.packages);
      const selectMode=select(Object.fromEntries(['auto','cpu',...apis].map(k=>[k,computeNames[k]])),
        state.acceleration.mode,async mode=>{
          await preference({compute:mode});
          detail.textContent='已更改加速方式，请重新检测。';
          toast('下次启动本机对话模型时生效');
        });
      selectMode.ariaLabel='本机对话加速方式';
      selectMode.style.minHeight='44px';
      const row=line(hosted?'个人电脑推理':'对话加速','',selectMode);
      row.classList.add('compute-row');
      box.append(row);
      const probe=button('检测显卡',async()=>{
        probe.disabled=true;probe.dataset.busy='1';
        detail.textContent='正在检查驱动和可用显存…';
        try{
          const result=await request('gpuCheck');
          const note=result.mode==='cpu'?'已选仅 CPU。':'';
          const reason=state.trial&&Object.values(result.checks).includes('missing')?'试用时不下载组件，安装系统后可继续检查。':result.reason;
          detail.textContent=note+(reason||result.device+' · '+computeNames[result.backend]+' 可用 · 剩余 '+result.availableMiB+' MiB');
          probe.textContent='重新检测';
        }catch(error){detail.textContent='检测未完成，请稍后重试。';throw error}
        finally{probe.disabled=false;delete probe.dataset.busy}
      },'os-button gpu-test');
      const test=line(hosted?'个人电脑显卡':'设备检测','不下载模型，也不更改设置。',probe);
      const detail=test.querySelector('small');
      detail.setAttribute('role','status');
      box.append(test);
      const idle=select(idleOptions,String(state.acceleration.idleMinutes??5),async value=>{
        await preference({modelIdle:Number(value)});
        await check();refresh();
      });
      idle.ariaLabel='本机对话空闲休眠时间';
      idle.style.minHeight='44px';
      const sleepRow=line('空闲休眠','释放内存和显存，保留对话。',idle);
      sleepRow.classList.add('idle-row');
      const pause=button('立即休眠',async()=>{
        pause.disabled=true;
        try{
          const result=await request('sleepChat');
          if(result==='busy')toast('模型正在工作，请稍后重试');
          if(result==='requested')pause.textContent='释放中';
          await check();
        }finally{refresh()}
      });
      pause.style.minHeight='44px';
      pause.style.flexShrink='0';
      const active=line('本机对话','',pause);
      active.classList.add('model-activity');
      box.append(sleepRow,active);
      const packages=Object.keys(state.acceleration.packages).map(api=>{
        const b=button('下载',async()=>{
          b.disabled=true;
          try{await installBackend(api)}finally{await check();refresh()}
        });
        const item=line(computeNames[api]+' 加速组件',backends[api],b);
        box.append(item);
        return {api,b,item};
      });
      const voice=select({cpu:'仅 CPU',gpu:'GPU 优先'},state.prefs.voiceGpu?'gpu':'cpu',async v=>{
        await preference({voiceGpu:v==='gpu'});
        toast('下次朗读时生效');
      });
      voice.ariaLabel='朗读加速方式';
      voice.style.minHeight='44px';
      const speechRow=line('朗读加速','',voice);
      if(!hostedVoice('tts')&&(packages.length||state.prefs.voiceGpu))box.append(speechRow);
      function refresh(){
        const {mode,tts,chat,idleMinutes,packages:progress}=state.acceleration;
        if(document.activeElement!==idle)idle.value=String(idleMinutes??5);
        active.style.display=chat?'':'none';
        selectMode.disabled=idle.disabled=!!state.acceleration.disconnected;
        probe.disabled=selectMode.disabled||!!probe.dataset.busy;
        const inUse=state.acceleration.inUse;
        pause.disabled=!!(chat?.sleeping||chat?.waking||chat?.preparing||chat?.warmingBackend||inUse);
        pause.textContent=chat?.sleeping?'已休眠':chat?.waking?'唤醒中':(chat?.preparing||chat?.warmingBackend)?'准备中':inUse?'使用中':'立即休眠';
        active.querySelector('small').textContent=chat?.sleeping?'已释放模型占用的资源。':(chat?.preparing||chat?.warmingBackend)?'准备完成后可让模型休眠。':inUse?'当前请求结束后即可休眠。':'休眠后发消息即可唤醒。';
        voice.options[1].disabled=!Object.values(progress).includes('已安装');
        if(document.activeElement!==voice)voice.value=state.prefs.voiceGpu?'gpu':'cpu';
        speechRow.querySelector('small').textContent=tts?'上次使用 '+tts.device+(tts.reason?' · '+tts.reason:''):
          voice.options[1].disabled?'下载加速组件后可选择 GPU。':'首次使用 GPU 可能需要几分钟。';
        if(document.activeElement!==selectMode)selectMode.value=[...selectMode.options].some(o=>o.value===mode)?mode:'auto';
        row.querySelector('small').textContent=describeCompute();
        for(const {api,b,item} of packages){
          const v=progress[api]||'暂不可用';
          const busy=v.startsWith('正在');
          b.disabled=state.trial||v==='已安装'||Object.values(progress).some(x=>x.startsWith('正在'));
          b.textContent=state.trial?'安装后下载':busy?'准备中':v.startsWith('失败')?'重试':v==='已安装'?v:'下载';
          item.querySelector('small').textContent=busy||v.startsWith('失败')?v:backends[api];
        }
      }
      return refresh;
    }
    async function useLocalChat(alive=()=>true,choice){
      await request('useChat',{choice});
      if(!alive())return false;
      const base='http://127.0.0.1:17418/v1';
      const {items}=await api('/api/workbench/connections');
      const saved=items.find(c=>c.config.api_base===base&&c.config.model==='qwen'&&c.config.auth==='none'&&c.config.provider==='openai-chat');
      const config={api_base:base,model:'qwen',provider:'openai-chat',auth:'none'};
      let name='AgentOS Qwen';
      for(let i=2;items.some(c=>c.name===name);i++)name='AgentOS Qwen '+i;
      await api('/api/workbench/connection',saved?{id:saved.id,operation:'activate'}:{name,config,default:true});
      view.models=null;
      await loadOverview();
      if(!view.session){
        view.next=null;keep('next',null);drawModel();
        const home=document.querySelector('.os-home');
        if(home){home.replaceChildren();welcome(home,true)}
      }
      return true;
    }
    async function pickTime(back=closePrefs){
      clearInterval(poll);
      const now=await request('localTime',{choices:true});
      shade.hidden=false;
      const top=node('div','prefbar');
      top.append(mark(32),node('strong','','日期与时间'),node('span','grow'),button('返回',back));
      const box=node('div','prefbody time-body'),list=node('div','time-zones');
      const search=field('搜索城市或时区，例如 北京、Tokyo');
      search.type='search';search.setAttribute('aria-label','搜索时区');
      const current=node('section','time-current');
      current.append(node('strong','',now.clock.slice(0,5)),node('span','',now.city+'  ·  '+now.offset),node('small','',now.date));
      box.append(current,node('p','','仅更改你的账户。状态栏和新建文件会立即使用当地时间，其他应用重新登录后同步。'),search,list);
      const norm=s=>s.toLowerCase().replace(/[_\s]/g,'');
      const zones=Object.entries(now.choices);
      function draw(){
        const q=norm(search.value);
        list.replaceChildren();
        let count=0;
        for(const [zone,city] of zones){
          if(q&&!norm(city+zone).includes(q))continue;
          count++;
          const b=button('',async()=>{
            if(zone!==now.zone)await request('setZone',{zone});
            await back();
            toast('当前时区 · '+city);
          },'time-zone');
          b.dataset.zone=zone;
          const name=node('span');
          name.append(node('strong','',city),node('small','',zone));
          b.append(name);
          if(zone===now.zone){b.setAttribute('aria-current','true');b.append(node('span','','已选择'))}
          list.append(b);
        }
        if(!count)list.append(node('p','','没有匹配的时区，试试附近的大城市或英文名称。'));
      }
      search.oninput=draw;
      search.onkeydown=e=>{
        if(e.key==='Enter'&&!e.isComposing&&list.querySelectorAll('button').length===1){
          e.preventDefault();list.querySelector('button').click();
        }
      };
      modal.replaceChildren(top,box);
      draw();
      if(!matchMedia('(pointer:coarse)').matches)search.focus({preventScroll:true});
      poll=setInterval(async()=>{
        if(!current.isConnected||shade.hidden)return;
        const t=await request('localTime');
        current.firstChild.textContent=t.clock.slice(0,5);current.lastChild.textContent=t.date;
      },15000);
    }
    const timeLine=(time,back)=>line('日期与时间',time.city+'  ·  '+time.offset,button('选择时区',()=>pickTime(back),'os-button time-change'));
    __DEVICE_JS__
    async function settings(tab='home',draft=false){
      if(tab==='devices')tab='display';
      clearInterval(poll);await check();
      const returning=setupStep!==null;
      shade.hidden=false;modal.replaceChildren();
      const top=node('div','prefbar');
      top.append(mark(36),node('strong','','系统设置'),node('span','grow'),
        button(returning?'返回引导':'完成',returning?()=>setup(setupStep):closePrefs,'os-button'));
      const tabs=node('div','preftabs');
      for(const [id,name] of [['home','桌面'],['models','模型'],['voice','语音'],['net','网络'],['devices','设备']])
        tabs.append(button(name,()=>settings(id),(id===tab||id==='devices'&&Object.hasOwn(deviceTabs,tab)||tab==='compute'&&id==='models')?'os-button os-blue':'os-button'));
      const box=node('div','prefbody');
      modal.append(top,tabs,box);
      tabs.querySelector('.os-blue').focus({preventScroll:true});
      if(Object.hasOwn(deviceTabs,tab))return devicePage(box,tab);
      if(tab==='home'){
        box.append(node('h2','',state.trial?'正在试用 AgentOS':state.user+' 的工作空间'),
          node('p','',state.trial?'试用文件和设置将在关机后清除。':'F2 可在窗口与对话模式之间切换。'),
          line('初始设置','输入、时区、网络、模型与语音',button('打开引导',()=>setup(0))),
          timeLine(state.time,()=>settings('home')),
          line('窗口模式','顶部菜单、浮动窗口与底部程序坞',button(state.prefs.desktop?'已选择':'使用窗口',async()=>{setMode(true);await preference({desktop:true});settings('home')})),
          line('对话模式','全屏对话，文件和应用在一旁打开',button(!state.prefs.desktop?'已选择':'使用对话',async()=>{setMode(false);await preference({desktop:false});settings('home')})),
          line('离线语音与对话','系统共享模型文件，各自保留偏好与会话',button('管理模型',()=>settings('models'))),
          line('网络','当前会话 · '+(state.active||'直接连接'),button(state.hasClaw?'ClawVPN':'网络设置',()=>settings('net'))));
        box.append(button(state.trial?'结束试用':'切换用户',async()=>{await closePrefs();await window.tokenLogout()}),button('系统信息',async()=>{await closePrefs();await system()}));
      }
      if(tab==='compute'){
        const title=node('div','prefbar');
        const back=button('返回模型',()=>settings('models',draft));
        title.append(node('h2','',state.acceleration.host?'个人电脑加速':'本机加速'),node('span','grow'),back);
        box.append(title);
        const update=computeRow(box);
        box.append(node('p','',state.acceleration.shared?'当前账户已获授权。退出登录后会清除推理状态，恢复默认加速和休眠设置。文件与对话保留在你的账户中。':state.acceleration.host?'仅当前账户可用。显卡与休眠设置在本次启动期间生效。对话使用专用通道，语音独立设置。':'自动模式优先使用显卡，显存不足时使用 CPU。休眠只影响当前账户，正在生成的回答不会中断。'));
        update();
        poll=setInterval(tap(async()=>{await check();update()}),2200);
      }
      if(tab==='models'){
        box.append(node('h2','',draft?'这条消息需要对话模型':'选择对话和语音模型'),
          node('p','',draft?'草稿已保留，尚未发送。下载本机 Qwen 或连接已有服务，完成后再发送。':'模型下载后供本机用户共享，连接设置与会话各自保留。'),
          line('外部服务','使用自己的模型账户或 API 地址',button('连接模型',async()=>{await closePrefs();connect('more')})));
        if(state.acceleration?.host)box.children[1].textContent='本机 Qwen 在个人电脑上运行。对话内容通过专用通道传输。';
        if(state.trial)box.children[1].textContent='试用时可以连接已有服务。安装系统后可下载本机模型。';
        if(Object.values(state.models).every(m=>m==='暂不支持')){
          box.children[1].textContent=(draft?'草稿已保留。':'')+'此系统未配备本地模型运行组件。联网后可连接外部对话服务，也可以继续离线编辑文件。';
          return;
        }
        if(draft==='link'){
          box.firstChild.textContent='这条消息尚未发送';
          const access=state.acceleration.linkMode==='shared'
            ?'请在登录页选择你的账户，由机主授权电脑加速。'
            :'请在电脑上以共享模式启动，再由机主授权。';
          box.children[1].textContent='草稿已保留。'+access+'也可以在此启用本机 Qwen。其他模型请用于新对话。';
          const help=button('返回登录页申请授权',()=>window.tokenLogout(true));
          if(state.acceleration.linkMode==='shared')box.insertBefore(help,box.children[2]);
        }
        box.classList.add('models-settings');
        const host=state.acceleration?.host;
        const linked=state.acceleration?.profile;
        const status=node('p','model-status');
        status.setAttribute('role','status');
        const resource=node('div','model-resource');
        const location=node('span','',host?'主机对话':'本机对话');
        const memory=node('span','');
        resource.append(location,memory);
        const external=box.querySelector('.optionrow');
        box.append(resource,status);
        const controls={},actions={};
        let pendingModel='';
        const acceleration=state.acceleration&&state.models[primaryChat()]!=='暂不支持'?
          line(host?'个人电脑加速':'本机加速',describeCompute(),button('管理',()=>settings('compute',draft),'os-button compute-link')):null;
        const offerSmall=!hostedVoice('whisper')&&state.models.small&&state.models.small!=='暂不支持';
        const options=linked?.options||[{key:'chat',id:'0.6b',title:'Qwen3 0.6B',ram:0,mb:640,size:'610 MiB'}];
        for(const {key:k,title:name,id:choice,ram,mb,size} of options){
          if(choice==='qwen3-4b'&&!installed(k))continue;
          const action=button('',async()=>{
            pendingModel=k;
            status.textContent='';
            try{
              await check();
              if(!installed(k)){
                if(!await confirmDialog('下载 '+name+'？',chatDownloadInfo(k),'下载'))return;
                if(!action.isConnected)return;
                action.disabled=true;
                state.models=await request('download',{key:k});
                await check();
                return;
              }
              if(state.acceleration?.inUse||view.state?.busy)throw Error('请等回答完成后再切换');
              if(state.acceleration?.profile?.active&&state.acceleration.profile.active!==choice){
                if(!await confirmDialog('切换到 '+name+'？','所有使用本地 Qwen 的对话将在下一次提问时使用新模型。原有记录会保留。','切换'))return;
              }
              action.disabled=true;
              status.textContent='正在启动 '+name+'…';
              if(!await useLocalChat(()=>action.isConnected&&!shade.hidden,choice))return;
              await closePrefs();toast(name+' 已启用');
            }catch(e){status.textContent=e.message}
            finally{pendingModel='';refresh()}
          });
          action.dataset.chat=choice;
          const row=line(name,'',action);
          const progress=node('progress','chat-progress');
          progress.max=mb;
          progress.hidden=true;
          progress.setAttribute('aria-label',name+' 下载进度');
          row.querySelector('.optiontext').append(progress);
          box.append(row);
          actions[k]={row,action,progress,choice,ram,size};
        }
        if(acceleration)box.append(acceleration);
        box.append(external);
        box.append(node('h3','model-voice-title','听写与朗读'));
        for(const k of ['whisper',...(offerSmall?['small']:[]),'tts','qwen']){
          const name=voiceName(k),desc=modelNames[k][1];
          const b=button('下载',async()=>{b.disabled=true;try{state.models=await request('download',{key:k})}finally{refresh()}});
          const row=line(name,desc,b);box.append(row);controls[k]=b;
        }
        if(!state.trial)box.append(node('p','','模型按需下载。安装 Qwen3-ASR 需要约 1.9 GiB 临时空间。'));
        const refresh=()=>{
          const a=state.acceleration,profile=a?.profile;
          const busy=Object.values(state.models).some(x=>x.startsWith('正在'));
          memory.textContent=profile?.ramMiB!=null?'可用内存 '+(profile.ramMiB/1024).toFixed(1)+' GiB':'';
          if(acceleration)acceleration.querySelector('small').textContent=describeCompute();
          for(const [k,{row,action,progress,choice,ram,size}] of Object.entries(actions)){
            const v=state.models[k]||'暂不支持',ready=installed(k);
            const active=profile?.active===choice;
            const locked=profile?.locked&&!active;
            const blocked=['暂不支持','安装后下载','连接中断','服务未就绪'].includes(v);
            const low=profile?.ramMiB!=null&&ram>profile.ramMiB&&!active;
            const downloading=v.startsWith('正在');
            const failed=v.startsWith('失败');
            const limit=blocked||low||locked;
            const note=row.querySelector('small');
            row.hidden=!!locked;
            row.classList.toggle('chat-current',active);
            const suffix=modelNames[k][1].split(' · ')[0];
            note.textContent=failed||downloading?v:active?(a.chat?.sleeping?'休眠中 · 提问时唤醒':'运行中 · '+(a.chat?.backend?computeNames[a.chat.backend]:'正在准备')):
              low?'需要 '+(ram/1024)+' GiB 可用内存':suffix+' · '+(ready?'已安装':size)+(profile?.preferred===choice?' · 首选':'');
            const bytes=v.match(/正在下载 (\d+) MB/);
            progress.hidden=!bytes;
            if(bytes)progress.value=Math.min(Number(bytes[1]),progress.max);
            const label=blocked?v:downloading?'下载中':low?'内存不足':ready?(a?.loading||pendingModel===k?'加载中':active?'使用此模型':profile?.active?'切换':'启用对话'):failed?'重试':'下载';
            action.textContent=label;
            action.ariaLabel=label+' · '+modelNames[k][0];
            action.classList.toggle('os-blue',ready&&!active&&!limit);
            action.disabled=!!(limit||pendingModel||a?.loading||downloading||(!ready&&busy)||(ready&&a?.inUse));
          }
          for(const [k,b] of Object.entries(controls)){
            const v=state.models[k];b.disabled=installed(k)||(k==='small'&&!installed('whisper'))||busy||['服务未就绪','暂不支持','安装后下载','连接中断'].includes(v);
            b.textContent=installed(k)||['服务未就绪','暂不支持','安装后下载','连接中断'].includes(v)?v:v.startsWith('正在')?'准备中':v.startsWith('失败')?'重试':'下载';
            if(hostedVoice(k))b.textContent='已连接';
            b.title=b.textContent;b.parentNode.querySelector('small').textContent=v.startsWith('失败')||v.startsWith('正在')?v:voiceDetail(k);
          }
        };
        refresh();poll=setInterval(tap(async()=>{await check();refresh()}),1800);
      }
      if(tab==='voice'){
        if(state.models.whisper==='暂不支持'&&state.models.qwen==='暂不支持'&&state.models.tts==='暂不支持'){
          box.append(node('h2','','语音输入与朗读'),node('p','','当前系统尚未配备听写和朗读组件。可以使用点墨键盘或外接键盘输入。'));
          return;
        }
        box.classList.add('voice-settings');
        const choices={},auto=node('input'),compare=node('input','voice-pair-toggle');
        compare.type='checkbox';compare.setAttribute('aria-label','双模型听写对照');
        compare.onchange=tap(async()=>{
          compare.disabled=true;
          try{await preference({voiceCompare:compare.checked})}finally{updateVoice()}
        });
        const compareRow=line('双模型听写对照','',compare);
        const replay=node('input','voice-replay-toggle');
        replay.type='checkbox';replay.setAttribute('aria-label','临时回听原声');
        replay.onchange=tap(async()=>{
          replay.disabled=true;
          try{
            await preference({voiceReplay:replay.checked});
            if(!replay.checked)forgetVoice();
          }finally{replay.disabled=false;updateVoice()}
        });
        const replayRow=line('临时回听原声','本机听写后，最近一段原声在内存中保留 60 秒。可回听或换模型复核。编辑、发送或撤销后清除。',replay);
        const peer=select({qwen:'Qwen3-ASR',small:'Whisper Small'},state.prefs.voicePeer||'qwen',async value=>{
          peer.disabled=true;
          try{await preference({voicePeer:value})}finally{peer.disabled=false;updateVoice()}
        });
        peer.classList.add('voice-peer');
        peer.setAttribute('aria-label','第二份听写');
        const peerRow=line('第二份听写','',peer);
        const cpuSmall=node('input','voice-small-cpu');
        cpuSmall.type='checkbox';cpuSmall.setAttribute('aria-label','允许 CPU 运行 Whisper Small');
        cpuSmall.onchange=tap(async()=>{
          cpuSmall.disabled=true;
          try{await preference({smallCpu:cpuSmall.checked})}finally{cpuSmall.disabled=false;updateVoice()}
        });
        const cpuRow=line('允许 CPU 运行 Whisper Small','没有可用显卡时，听写可能更准，也会更慢。内存不足时仍用 Tiny。',cpuSmall);
        auto.type='checkbox';auto.checked=state.prefs.auto;
        auto.ariaLabel='自动朗读回答';
        auto.onchange=tap(()=>preference({auto:auto.checked}));
        box.append(node('h2','','听写'),node('p','','按住麦克风说话，松开转写，上滑松开可取消。也可点按开始，点完成结束。最长 25 秒，先看草稿再发送。'));
        for(const key of ['whisper','qwen','tts']){
          if(key==='tts')box.append(cpuRow,peerRow,compareRow,replayRow,node('h2','','朗读'));
          const action=button('',async()=>{
            if(!installed(key)){
              action.disabled=true;
              try{state.models=await request('download',{key})}finally{updateVoice()}
            }else if(key==='tts'){
              await readAloud('你好，欢迎使用智能桌面。');
            }else if(recording||working)toast('请先结束听写');
            else{await preference({speech:key});updateVoice()}
          });
          action.dataset.model=key;
          if(key==='tts')action.classList.add('voice-preview');
          const row=line(voiceName(key),modelNames[key][1],action);
          choices[key]={action,row};
          box.append(row);
        }
        box.append(line('自动朗读回答','仅在助手回答完毕后朗读',auto),node('p','',state.speechHost?.length?'标注「个人电脑处理」的项目通过专用通道传送录音或朗读文字。其他账户无法使用此通道。':'本机处理语音。下载的模型可供其他账户使用，听写与朗读偏好单独保存。'));
        const test=button('静音自检',()=>testingVoice?request('silence'):runVoiceCheck(),'os-button voice-check');
        const report=node('div','voice-report');
        report.setAttribute('role','status');report.hidden=true;
        box.append(line('语音自检','用同一句问候对比已安装的听写模型。不录音，不外放。',test),report);
        function updateVoice(){
          refreshVoiceReport();
          cpuRow.hidden=!installed('small')||hostedVoice('whisper');
          cpuSmall.checked=state.prefs.smallCpu===true;
          replay.checked=state.prefs.voiceReplay===true;
          replay.disabled=!replay.checked&&!!hostedVoice(state.prefs.speech);
          compare.checked=state.prefs.voiceCompare===true;
          compare.disabled=!compare.checked&&!canCompareVoice();
          peerRow.hidden=state.prefs.speech!=='whisper'||hostedVoice('whisper')||(!installed('small')&&!twoWhispers());
          peer.value=state.prefs.voicePeer||'qwen';
          peerRow.querySelector('small').textContent=twoWhispers()?
            '先看 Tiny 草稿，再由 Small 复核。无需 Qwen。':'用 Qwen 复核 Whisper 草稿。';
          compareRow.querySelector('small').textContent=twoWhispers()?
            !canCompareVoice()?'请先在本机安装 Whisper Tiny 和 Small。':
              cpuSmall.checked?'可随时采用 Tiny 草稿。Small 在 CPU 上较慢。':
              'Small 需要可用显卡，也可开启上方 CPU 选项。':
            canCompareVoice()?'同一段录音依次用 Whisper 和 Qwen 转写。多等几秒，可核对两份文字。':
              '需要在本机安装 Whisper 和 Qwen。使用个人电脑处理听写时暂停对照。';
          const loading=Object.values(state.models).some(v=>v.startsWith('正在'));
          for(const [key,{action,row}] of Object.entries(choices)){
            const name=voiceName(key),status=state.models[key];
            const selected=state.prefs.speech===key;
            const available=installed(key);
            const failed=status.startsWith('失败');
            const blocked=['暂不支持','服务未就绪','安装后下载'].includes(status);
            const label=available?(key==='tts'?(speaking?'停止':'试听'):selected?'使用中':'切换'):
              blocked?status:status.startsWith('正在')?'下载中':failed?'重试':'下载';
            if(action.textContent!==label)action.textContent=label;
            action.ariaLabel=label+' '+name;
            action.disabled=testingVoice||(available?selected:blocked||loading);
            row.classList.toggle('voice-current',selected&&available);
            row.querySelector('small').textContent=failed||status.startsWith('正在')?status:
              (selected&&!available?'当前选择 · ':'')+voiceDetail(key);
          }
        }
        updateVoice();
        poll=setInterval(tap(async()=>{await check();updateVoice()}),2000);
      }
      if(tab==='net'){
        devicePage(box,tab);
        const routeChanged=()=>box.querySelector('.device-page')?.dispatchEvent(new Event('routechange'));
        const endpoint=field('http://主机:端口 或 socks5://主机:端口',state.prefs.endpoint);
        const profile=node('textarea','netfield');
        profile.placeholder='粘贴可信的 Clash YAML（含 proxies）。留空沿用本人的已存配置。';
        profile.rows=4;profile.spellcheck=false;
        const update=v=>{endpoint.hidden=v!=='manual';profile.hidden=v!=='claw'};
        const picker=select({system:'跟随系统',direct:'直接连接',manual:'手动代理',claw:'ClawVPN'},state.prefs.mode,update);
        if(!state.hasClaw)picker.querySelector('option[value=claw]').remove();
        update(picker.value);
        const proxyText=(addr,claw)=>'浏览器 · '+(claw?'ClawVPN':addr||'直接连接');
        const proxyRow=line('个人代理',proxyText(state.active,state.claw),picker);
        proxyRow.classList.add('proxy-current');
        const syncProxy=(addr,mode)=>{
          proxyRow.querySelector('small').textContent=proxyText(addr,mode==='claw');
          routeChanged();
        };
        proxyRow.addEventListener('applied',e=>{
          const {mode,addr}=e.detail;
          picker.value=mode;
          update(mode);
          if(mode==='manual')endpoint.value=addr;
          syncProxy(addr,mode);
        });
        const msg=node('p','',state.error||'浏览器即时应用。已运行的 Agent 和终端需重新登录。');
        box.append(node('h2','',state.hasClaw?'网络与 ClawVPN':'网络与代理'),proxyRow,
          endpoint,profile,msg,button('应用个人设置',async()=>{
            const mode=picker.value;
            if(picker.disabled)return;
            picker.disabled=endpoint.disabled=profile.disabled=true;
            try{
              const addr=await request('network',{mode,endpoint:endpoint.value,profile:profile.value});
              profile.value='';
              syncProxy(addr,mode);
              msg.textContent='浏览器已更新。已运行的 Agent 和终端需重新登录。';
            }catch(e){msg.textContent=e.message}
            finally{picker.disabled=endpoint.disabled=profile.disabled=false}
          },'os-button os-blue'));
        if(state.owner){
          const shared=field('http://主机:端口，留空关闭',state.shared);
          box.append(line('全机默认代理','影响跟随系统的用户与共享模型下载。请勿输入凭据。'),shared,button('保存系统默认值',async()=>{
            try{await request('systemProxy',{value:shared.value});routeChanged();msg.textContent='已保存。重新登录后使用新默认值。'}catch(e){msg.textContent=e.message}
          }));
        }
      }
    }
    window.tokenSettings=settings;
    const mic=button('',()=>dictate(),'os-voice'), read=button('',()=>readAloud(),'os-voice');
    pics.mic='M9 5a3 3 0 1 1 6 0v7a3 3 0 0 1-6 0ZM5 10v2a7 7 0 0 0 14 0v-2M12 19v3';
    pics.read='M4 9h4l5-4v14l-5-4H4ZM16 8q4 4 0 8M19 5q7 7 0 14';
    pics.endVoice='M6 6h12v12H6z';
    mic.append(glyph('mic'));read.append(glyph('read'));
    mic.ariaLabel='语音输入';read.title=read.ariaLabel='朗读选区、草稿或最近回答';
    connection.after(read);
    $('send').before(mic);
    const voiceRow=node('div','voice-row'), voiceLabel=node('strong'), voiceTime=node('span','voice-time');
    const voiceCancel=button('',cancelVoice,'voice-cancel'),voiceDone=button('完成',()=>dictate(),'voice-done');
    const voiceMeter=node('span','voice-meter'), voiceStatus=node('div','voice-status');
    const voiceUndo=button('撤销听写',undoVoice,'voice-undo');
    const voiceActions=node('div','voice-actions');
    const retryVoice=button('',()=>voiceChange&&dictate(false,null,voiceChange),'voice-retry');
    const reviewVoice=button('核对听写',compareSpeech,'voice-compare');
    reviewVoice.setAttribute('aria-haspopup','dialog');reviewVoice.hidden=true;
    const replayVoice=button('回听',replaySpeech,'voice-replay');
    replayVoice.ariaLabel='回听与复核';replayVoice.hidden=true;
    replayVoice.setAttribute('aria-haspopup','dialog');
    voiceActions.append(replayVoice,reviewVoice,voiceUndo,retryVoice);
    voiceActions.hidden=retryVoice.hidden=voiceUndo.hidden=voiceRow.hidden=true;
    voiceCancel.title=voiceCancel.ariaLabel='取消听写';
    voiceDone.ariaLabel='结束录音并转写';
    voiceCancel.append(glyph('close'));
    voiceLabel.setAttribute('role','status');voiceLabel.setAttribute('aria-live','polite');
    voiceMeter.setAttribute('aria-hidden','true');
    for(let i=0;i<12;i++)voiceMeter.append(node('i'));
    // An early transcript is scoped to one recording. Keep it out of the
    // conversation and the original selection until the user accepts it.
    const firstText=node('textarea','first-transcript');
    firstText.rows=2;
    firstText.maxLength=16000;
    firstText.setAttribute('aria-label','听写初稿，可直接修改');
    firstText.setAttribute('autocomplete','off');
    firstText.spellcheck=false;
    firstText.hidden=true;
    const peerText=node('div','voice-peer-text');
    peerText.hidden=true;
    voiceStatus.append(voiceLabel,firstText,peerText,voiceMeter,voiceTime);
    function editFirst(){
      const take=voiceTake;
      if(!take?.preview||take.accepted||take.cancelled||firstText.hidden)return;
      take.editing=true;
      voiceDone.disabled=take.composing||take.preedit||!firstText.value.trim();
      voiceDone.textContent=take.preedit?'请先选字':firstText.value===take.preview?'用这份':'用修改稿';
      voiceDone.ariaLabel=take.preedit?'请先选字':voiceDone.textContent+(take.settle?'，放入草稿':'，停止复核并放入草稿');
    }
    for(const event of ['pointerdown','mousedown']){
      voiceRow.addEventListener(event,e=>{
        if(e.target===voiceDone&&voiceDone.disabled&&voiceTake?.editing)e.preventDefault();
      },true);
    }
    firstText.addEventListener('focus',editFirst);
    firstText.addEventListener('pointerdown',editFirst);
    firstText.addEventListener('compositionstart',()=>{
      if(!voiceTake)return;
      voiceTake.composing=true;editFirst();
    });
    firstText.addEventListener('compositionend',()=>{
      if(!voiceTake)return;
      voiceTake.composing=false;editFirst();
    });
    firstText.addEventListener('input',()=>{
      if(!voiceTake||firstText.hidden)return;
      voiceTake.touched=true;
      discardFirstReplay(voiceTake.reply);
      editFirst();
    });
    firstText.addEventListener('keydown',e=>{
      if(e.key!=='Enter'||e.isComposing)return;
      e.stopPropagation();
      if(e.ctrlKey||e.metaKey){e.preventDefault();voiceDone.click()}
    });
    function discardFirstReplay(reply){
      if(!reply?.replay)return;
      retainVoice(reply,null);
      delete reply.replay;
    }
    async function acceptFirst(){
      const take=voiceTake;
      if(!take?.preview||take.accepted||take.composing||take.preedit||take.cancelled||
          take.key!==draftKey()||!firstText.value.trim())return;
      take.accepted=firstText.value;
      voiceDone.disabled=true;
      firstText.readOnly=true;
      if(take.settle){take.settle();return}
      try{await request('useFirst',{previewKey:take.previewKey})}
      catch{
        if(take===voiceTake&&!take.cancelled)voiceLabel.textContent='正在等复核结束…';
      }
    }
    async function editedSpeech(take,reply){
      if(!take.preview||!take.editing||take.cancelled||take!==voiceTake||take.key!==draftKey())return reply;
      if(take.touched)discardFirstReplay(reply);
      if(!take.accepted){
        take.reply=reply;
        const other=reply?.comparison;
        voiceRow.classList.add('reviewed');
        voiceLabel.textContent=other?'复核完成 · 请确认初稿':'复核已结束 · 请确认初稿';
        if(other){
          peerText.textContent=(other.engine==='small'?'Small':other.engine==='qwen'?'Qwen':'Whisper')+' 复核 · '+other.text;
          peerText.hidden=false;
        }
        await new Promise(resolve=>{take.settle=resolve;editFirst()});
        take.settle=null;take.reply=null;
      }
      if(take.cancelled||take!==voiceTake||!take.accepted||take.accepted===take.preview)return reply;
      // The alignment produced by the recognizer belongs to the unedited text.
      // Never use those offsets for the user's corrections.
      const text=take.accepted;
      discardFirstReplay(reply);
      const edited={text,engine:'manual',notice:reply?.notice};
      const peer=reply?.comparison;
      if(peer&&text!==peer.text){
        edited.comparison={engine:peer.engine,text:peer.text};
        try{
          edited.comparison.review=await request('voiceAlign',{primary:text,alternative:peer.text});
        }catch{} // Whole transcripts are still available when segment alignment fails.
      }
      return edited;
    }
    voiceRow.append(voiceCancel,voiceStatus,voiceDone);
    const composerBar=mic.closest('.bar');
    composerBar.before(voiceRow,voiceActions);
    let speechPhase='',voiceTimer,voiceTake,voiceChange,speechPending=false;
    // A quick tap uses the normal click path, including keyboard activation.
    let micPress=null,discardMicClick=false;
    mic.setAttribute('aria-description','点击听写，或按住说话、松开转写');
    mic.classList.add('dictate-button');
    mic.addEventListener('contextmenu',e=>e.preventDefault());
    mic.addEventListener('click',e=>{
      if(discardMicClick&&(e.detail||e.pointerType)){e.preventDefault();e.stopImmediatePropagation()}
    },true);
    mic.addEventListener('pointerdown',e=>{
      if(!e.isPrimary||e.button!==0||micPress)return;
      discardMicClick=false;
      if(recording||working||speaking||speechPending)return;
      // With no recognizer a press is a settings shortcut. Let the native click
      // finish before replacing the hit target, including on slow first boots.
      if(!state?.prefs||!installed(state.prefs.speech))return;
      mic.setPointerCapture(e.pointerId);
      const press=micPress={id:e.pointerId,y:e.clientY,key:draftKey(),cancel:false};
      press.timer=setTimeout(()=>{
        const moved=discardMicClick;
        discardMicClick=true;
        if(press!==micPress||moved||press.key!==draftKey()||working||speaking||recording||speechPending)return;
        press.active=true;
        $('composer').classList.add('holding');
        tap(()=>dictate(false,press))();
      },300);
    });
    function holdHint(press){
      voiceLabel.textContent=press.cancel?'松开取消':'松开转写 · 上滑取消';
      voiceRow.classList.toggle('discard',press.cancel);
    }
    mic.addEventListener('pointermove',e=>{
      const press=micPress;
      if(!press||press.id!==e.pointerId)return;
      press.cancel=press.y-e.clientY>=64;
      if(press.cancel)discardMicClick=true;
      if(recording&&voiceTake?.press===press)holdHint(press);
    });
    function endPress(e,abort){
      const press=micPress;
      if(!press||(e?.pointerId!=null&&e.pointerId!==press.id))return;
      clearTimeout(press.timer);
      micPress=null;
      if(mic.hasPointerCapture(press.id))mic.releasePointerCapture(press.id);
      if(abort)discardMicClick=true;
      if(!press.active){
        if(e&&document.elementFromPoint(e.clientX,e.clientY)?.closest('button')!==mic)discardMicClick=true;
        return;
      }
      $('composer').classList.remove('holding');
      voiceRow.classList.remove('discard');
      if(voiceTake?.press!==press||!recording)return;
      if(abort||press.cancel)tap(cancelVoice)();
      else tap(dictate)();
    }
    mic.addEventListener('pointerup',e=>endPress(e,false));
    for(const type of ['pointercancel','lostpointercapture'])mic.addEventListener(type,e=>endPress(e,true));
    window.addEventListener('blur',()=>endPress(null,true));
    document.addEventListener('visibilitychange',()=>{if(document.hidden)endPress(null,true)});
    function undoVoice(){
      const change=voiceChange;
      clearUndo();
      if(!change||input.value!==change.after||draftKey()!==change.key)return;
      setInput(change.before);grow();input.focus();input.setSelectionRange(change.start,change.end);
    }
    function forgetVoice(change=voiceChange){
      if(!change?.clip)return;
      const key=change.clip.key;
      clearTimeout(change.timer);
      change.clip=null;
      if(change===voiceChange)replayVoice.hidden=true;
      change.replayDialog?.close();
      request('voiceReplay',{key,action:'drop'}).catch(()=>{});
    }
    function retainVoice(reply,change){
      if(reply?.replayError)toast(reply.replayError);
      const clip=reply?.replay;
      if(!clip)return;
      if(!change||document.hidden||!state.prefs.voiceReplay){
        request('voiceReplay',{key:clip.key,action:'drop'}).catch(()=>{});
        return;
      }
      change.clip=clip;
      change.original={text:reply.text,engine:reply.engine,variant:reply.variant};
      change.until=performance.now()+clip.seconds*1000;
      change.timer=setTimeout(()=>forgetVoice(change),clip.seconds*1000);
      replayVoice.hidden=false;
    }
    function replaySpeech(){
      const change=voiceChange;
      if(!change?.clip||change.replayDialog?.open||working||speaking||recording)return;
      const key=change.clip.key;
      const valid=()=>change===voiceChange&&change.clip?.key===key&&change.after===input.value&&change.key===draftKey();
      if(!valid())return;
      const {dialog,body}=choiceDialog('回听与复核');
      change.replayDialog=dialog;
      dialog.classList.add('voice-replay-sheet');
      const original=change.original;
      const current=node('p','replay-text',original.text);
      const label=node('span','replay-time');
      const info=node('div','replay-meta');
      const model=original.engine==='qwen'?'Qwen3 ASR':'Whisper '+(original.variant||'');
      info.append(node('strong','',model+' · 初稿'),label);
      const status=node('p','pi-note','仅在本机处理，复核后由你选字。');
      status.setAttribute('role','status');
      const options=node('div','replay-options');
      let running=null,stopped=false;
      const call=action=>request('voiceReplay',{key,action});
      const cancel=async()=>{
        if(!running)return;
        stopped=true;
        status.textContent='正在停止…';
        await call('stop');
      };
      const play=button('播放原声',()=>running?cancel():run('play'),'os-button os-blue replay-play');
      const clear=button('清除原声',()=>forgetVoice(change),'os-link replay-clear');
      const buttons=node('div','replay-actions');
      buttons.append(play,clear);
      function update(){
        const left=Math.max(0,Math.ceil((change.until-performance.now())/1000));
        label.textContent=left+' 秒后清除';
        if(!left)forgetVoice(change);
      }
      async function run(action){
        if(!valid()||running)return;
        running=action;stopped=false;
        play.textContent=action==='play'?'停止播放':'停止复核';
        status.textContent=action==='play'?'正在播放本次录音':'正在用同一段录音复核…';
        for(const b of options.children)b.disabled=true;
        try{
          const result=await call(action);
          if(!valid()||!dialog.open)return;
          if(stopped){status.textContent='已停止，草稿保持不变。';return}
          if(action==='play'){status.textContent='播放完毕，可再次回听。';return}
          if(!result){status.textContent='复核已结束，草稿保持不变。';return}
          if(result.identical){status.textContent='两份听写一致。';return}
          change.pair=[original,result];change.selected=original.engine;change.use=null;
          reviewVoice.hidden=false;
          voiceUndo.textContent='撤销';
          retryVoice.textContent='重说';
          running=null;dialog.close();compareSpeech();
        }catch(e){
          if(valid()&&dialog.open)status.textContent=stopped?'已停止，草稿保持不变。':e.message;
        }finally{
          running=null;
          play.textContent='播放原声';
          for(const b of options.children)b.disabled=false;
        }
      }
      if(!change.pair){
        for(const [engine,title] of [['qwen','Qwen3 ASR'],['small','Whisper Small'],['whisper','Whisper Tiny']]){
          if(!installed(engine)||hostedVoice(engine==='small'?'whisper':engine))continue;
          if(engine==='qwen'&&original.engine==='qwen')continue;
          if(original.engine==='whisper'&&engine===(original.variant==='Small'?'small':'whisper'))continue;
          const choice=button('用 '+title+' 复核',()=>run(engine),'os-button replay-model');
          choice.dataset.model=engine;
          options.append(choice);
        }
        if(!options.children.length)status.textContent='可直接修改草稿。在模型设置中准备另一种本机听写模型后，还能对照两份文字。';
      }else status.textContent='返回草稿点「核对听写」，选择需要替换的字。';
      body.append(info,current,buttons,options,status);
      const tick=setInterval(update,1000);
      dialog.addEventListener('close',()=>{
        clearInterval(tick);
        if(running)cancel().catch(()=>{});
        if(change.replayDialog===dialog)change.replayDialog=null;
      },{once:true});
      update();
      play.focus({preventScroll:true});
    }
    document.addEventListener('visibilitychange',()=>{if(document.hidden)forgetVoice()});
    window.addEventListener('pagehide',()=>forgetVoice());
    function clearUndo(){
      forgetVoice();
      voiceChange?.dialog?.close();
      voiceChange=null;reviewVoice.hidden=voiceActions.hidden=retryVoice.hidden=voiceUndo.hidden=true;
    }
    input.addEventListener('input',clearUndo);
    window.addEventListener('freehand-state',()=>{
      if(voiceChange&&(input.value!==voiceChange.after||draftKey()!==voiceChange.key))clearUndo();
      if(voiceTake&&draftKey()!==voiceTake.key)tap(cancelVoice)();
    });
    function paintVoice(phase){
      speechPhase=phase;
      voiceActions.hidden=!!phase||!voiceChange;
      const listening=phase==='recording',busy=phase==='transcribing',play=phase==='playing'||phase==='preparing';
      voiceRow.classList.remove('has-first','reviewed');
      firstText.hidden=true;firstText.readOnly=false;
      firstText.defaultValue=firstText.value='';
      peerText.hidden=true;peerText.textContent='';
      voiceDone.disabled=false;
      voiceRow.dataset.phase=phase;
      voiceRow.hidden=!phase;
      $('composer').classList.toggle('dictating',listening||busy);
      voiceCancel.hidden=play;voiceDone.hidden=busy;voiceTime.hidden=!listening;
      voiceMeter.hidden=!listening;
      voiceLabel.textContent=({recording:'正在听',transcribing:'正在转写…',preparing:'正在合成语音…',playing:'正在朗读'})[phase]||'';
      if(listening){
        voiceTime.textContent='0:00 / 0:25';
        for(const bar of voiceMeter.children)bar.style.height='3px';
      }
      voiceDone.textContent=play?'停止':'完成';
      voiceDone.ariaLabel=play?'停止朗读':'结束录音并转写';
      voiceDone.onclick=tap(play?()=>request('silence'):()=>dictate());
      mic.classList.toggle('active',listening);
      mic.disabled=working||play;
      read.classList.toggle('active',play);
      read.title=read.ariaLabel=play?'停止朗读':'朗读选区、草稿或最近回答';
      read.replaceChildren(glyph(play?'endVoice':'read'));
      const preview=modal.querySelector('.voice-preview');
      if(preview&&installed('tts')){preview.textContent=play?'停止':'试听';preview.ariaLabel=preview.textContent+' '+modelNames.tts[0]}
      clearTimeout(voiceTimer);
      if(listening||play||(busy&&voiceTake?.previewKey))voiceTimer=setTimeout(sampleVoice,160);
    }
    async function sampleVoice(){
      const at=speechPhase, take=voiceTake;
      let sample;
      const key=at==='transcribing'&&take?.previewKey;
      try{sample=await request('voiceState',key?{previewKey:key}:{})}catch{return}
      if(at!==speechPhase||take!==voiceTake)return;
      if(key&&!take.cancelled&&take.key===draftKey()){
        if(!sample.preview){
          take.checks=(take.checks||0)+1;
          voiceTimer=setTimeout(sampleVoice,take.checks<=10?120:320);
          return;
        }
        take.preview=sample.preview;
        firstText.defaultValue=firstText.value=take.preview;
        firstText.hidden=false;
        const peer=take.twoSizes?'Small':take.model==='whisper'?'Qwen':'Whisper';
        voiceLabel.textContent='初稿可改 · '+peer+' 复核中';
        voiceRow.classList.add('has-first');
        voiceDone.hidden=false;
        voiceDone.textContent='用这份';
        voiceDone.ariaLabel='使用第一份听写并停止核对';
        voiceDone.onclick=tap(acceptFirst);
        return;
      }
      if(recording&&sample.stage==='recording'){
        if(sample.ended||sample.seconds>=25){await tap(dictate)();return}
        voiceTime.textContent='0:'+String(Math.floor(sample.seconds)).padStart(2,'0')+' / 0:25';
        const bars=voiceMeter.children;
        for(let i=1;i<bars.length;i++)bars[i-1].style.height=bars[i].style.height;
        bars[bars.length-1].style.height=(3+.21*sample.level)+'px';
      }
      if(speaking&&['playing','preparing'].includes(sample.stage)&&at!==sample.stage){paintVoice(sample.stage);return}
      if(recording||speaking)voiceTimer=setTimeout(sampleVoice,recording?160:350);
    }
    async function cancelVoice(){
      const take=voiceTake;
      if(!take||take.cancelled)return;
      take.cancelled=true;
      take.settle?.();
      clearTimeout(hold);
      working=true;recording=false;voiceCancel.disabled=voiceDone.disabled=true;
      try{await request('cancel')}
      finally{
        if(voiceTake===take){
          voiceTake=null;working=false;paintVoice('');
          if(shade.hidden&&pane.hidden&&draftKey()===take.key)input.focus();
        }
        voiceCancel.disabled=voiceDone.disabled=false;
      }
    }
    // Bound the edit matrix for long transcripts. Never rewrite the text offered to the user.
    function markSpeechDifferences(target,text,other){
      if(!Intl.Segmenter||text.length>800||other.length>800){target.textContent=text;return}
      const segmenter=new Intl.Segmenter(undefined,{granularity:'grapheme'});
      const split=s=>Array.from(segmenter.segment(s),g=>g.segment);
      const a=split(text),b=split(other);
      const score=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
      for(let i=a.length-1;i>=0;i--){
        for(let j=b.length-1;j>=0;j--){
          score[i][j]=a[i]===b[j]?1+score[i+1][j+1]:Math.max(score[i+1][j],score[i][j+1]);
        }
      }
      let i=0,j=0;
      const changed=new Set();
      while(i<a.length){
        if(a[i]===b[j]){i++;j++}
        else if(j<b.length&&score[i][j+1]>score[i+1][j])j++;
        else changed.add(i++);
      }
      // Keep a single matching character inside a changed phrase. Ignore isolated whitespace.
      const different=a.map((c,k)=>changed.has(k)||(changed.has(k-1)&&changed.has(k+1)&&c.trim()!==''));
      for(let start=0;start<a.length;){
        let end=start+1;
        while(end<a.length&&different[end]===different[start])end++;
        const run=a.slice(start,end).join('');
        target.append(different[start]&&run.trim()?node('mark','',run):document.createTextNode(run));
        start=end;
      }
    }
    function compareSpeech(){
      const change=voiceChange;
      const valid=()=>change&&voiceChange===change&&input.value===change.after&&draftKey()===change.key;
      if(!valid()||!change.pair||working||recording||change.dialog?.open)return;
      const {dialog,body}=choiceDialog('核对听写');
      change.dialog=dialog;
      dialog.classList.add('voice-review');
      dialog.addEventListener('close',()=>{if(change.dialog===dialog)change.dialog=null},{once:true});
      const [first,second]=change.pair;
      const report=second.review;
      const name=row=>row.engine==='manual'?'我的修改':row.engine==='small'?'Whisper Small':row.engine==='qwen'?'Qwen':'Whisper'+(row.variant?' '+row.variant:'');
      const merge=use=>report.parts.map(p=>typeof p==='string'?p:use.has(p.id)?p.alternative:p.primary).join('');
      const canMix=report?.count>=1&&!report.whole&&report.count<=60&&merge(new Set())===first.text&&
        merge(new Set(report.parts.map(p=>p.id)))===second.text;
      const retryHidden=retryVoice.hidden;
      function apply(value,use){
        if(!dialog.open||!valid())return;
        dialog.close();
        forgetVoice(change);
        const text=change.prefix+value;
        const next=change.after.slice(0,change.start)+text+change.after.slice(change.insertEnd);
        if(next!==change.after){
          setInput(next);grow();
          change.after=input.value;change.insertEnd=change.start+text.length;
        }
        change.selected=change.pair.find(row=>row.text===value)?.engine;
        change.use=use;
        voiceChange=change;
        voiceActions.hidden=voiceUndo.hidden=reviewVoice.hidden=false;
        retryVoice.hidden=retryHidden;
        input.focus();input.setSelectionRange(change.insertEnd,change.insertEnd);
      }
      function whole(){
        body.replaceChildren();
        dialog.scrollTop=0;
        const mixed=!change.selected;
        body.append(node('p','pi-note',mixed?'草稿已合并。选一份整句可替换刚才的听写。':'选择一份放入草稿。请核对名称、数字和否定词。'));
        for(const row of change.pair){
          const chosen=change.selected===row.engine;
          const pick=button('',()=>apply(row.text,null),'pi-choice voice-variant');
          pick.dataset.model=row.engine;
          pick.setAttribute('aria-pressed',String(chosen));
          const transcript=node('span','');
          if(canMix){
            for(const p of report.parts){
              const value=typeof p==='string'?p:row===first?p.primary:p.alternative;
              transcript.append(typeof p==='string'||!value.trim()?document.createTextNode(value):node('mark','',value));
            }
          }else markSpeechDifferences(transcript,row.text,row===first?second.text:first.text);
          pick.append(node('strong','',name(row)+(chosen?' · 当前草稿':'')),transcript);
          body.append(pick);
        }
        if(canMix){
          const edit=button('逐处核对 · '+report.count+' 处',parts,'os-button voice-parts-open');
          body.append(edit);
        }
      }
      function parts(){
        if(!valid())return;
        const use=new Set(change.use||[]);
        const preview=node('div','voice-preview-text');
        preview.setAttribute('aria-live','polite');
        preview.setAttribute('aria-label','合并预览');
        const back=button('返回',()=>{whole();body.querySelector('.voice-parts-open').focus()});
        const accept=button('放入草稿',()=>apply(merge(use),[...use]),'os-button os-blue voice-apply');
        const footer=node('div','voice-merge-actions');
        footer.append(back,accept);
        const list=node('div','voice-segments');
        const changes=report.parts.filter(p=>typeof p!=='string');
        if(!change.use&&change.selected===second.engine)for(const p of changes)use.add(p.id);
        function render(active){
          preview.replaceChildren();
          for(const p of report.parts){
            if(typeof p==='string'){preview.append(document.createTextNode(p));continue}
            const value=use.has(p.id)?p.alternative:p.primary;
            const run=node('mark',use.has(p.id)?'alternative':'',value);
            if(p.id===active)run.classList.add('inspected');
            preview.append(run);
          }
          accept.disabled=!merge(use).trim();
          const target=preview.querySelector('.inspected');
          if(target)preview.scrollTop=target.offsetTop-preview.clientHeight/2;
        }
        for(const p of changes){
          const group=node('div','voice-part');
          group.dataset.index=p.id;
          group.setAttribute('role','group');
          const warnings=(p.check||[]).map(c=>c==='number'?'数字':'否定词');
          const label='第 '+p.id+' 处'+(warnings.length?' · 注意'+warnings.join('和'):'');
          group.setAttribute('aria-label',label);
          group.append(node('strong','',label));
          for(const [alt,row] of [[false,first],[true,second]]){
            const value=alt?p.alternative:p.primary;
            const option=button('',()=>{
              if(!valid())return;
              if(alt)use.add(p.id);else use.delete(p.id);
              for(const item of group.querySelectorAll('button'))item.setAttribute('aria-pressed',String(item===option));
              render(p.id);
            },'pi-choice voice-token');
            option.dataset.model=row.engine;
            option.setAttribute('aria-pressed',String(alt===use.has(p.id)));
            const text=value===''?'不加字':value.trim()?value:value.includes('\n')?'换行':'空格';
            option.append(node('small','',name(row)),node('span',value.trim()?'':'voice-gap',text));
            group.append(option);
          }
          list.append(group);
        }
        body.replaceChildren(preview,list,footer);
        dialog.scrollTop=0;
        render();
        preview.tabIndex=-1;
        preview.focus({preventScroll:true});
      }
      whole();
    }
    function insertSpeech(take,reply){
      const result=typeof reply==='string'?reply:reply?.text;
      if(!result){toast('没有识别到文字');return}
      const before=input.value;
      const same=take.before===before;
      if(take.retry&&(!same||voiceChange!==take.retry)){retainVoice(reply,null);return}
      const start=same?take.start:before.length,end=same?take.end:before.length;
      const text=(!same&&before?'\n':'')+result;
      setInput(before.slice(0,start)+text+before.slice(end));grow();
      const other=take.model==='whisper'?'qwen':'whisper';
      voiceChange={before,start,end,key:take.key,after:input.value,insertEnd:start+text.length,other};
      voiceChange.prefix=text.slice(0,-result.length);
      replayVoice.hidden=true;
      retainVoice(reply,voiceChange);
      reviewVoice.hidden=true;
      if(reply.comparison){
        if(reply.comparison.identical)toast('两份听写一致，已放入草稿');
        else{
          Object.assign(voiceChange,{pair:[reply,reply.comparison],selected:reply.engine,prefix:text.slice(0,-result.length)});
          reviewVoice.hidden=false;
        }
      }else if(reply.notice)toast(reply.notice);
      voiceUndo.hidden=false;
      retryVoice.hidden=!installed(other)||hostedVoice(other);
      retryVoice.textContent='用 '+(other==='qwen'?'Qwen':'Whisper')+' 重说';
      voiceUndo.setAttribute('aria-label','撤销听写');
      voiceUndo.textContent=reviewVoice.hidden?'撤销听写':'撤销';
      retryVoice.setAttribute('aria-label',retryVoice.textContent);
      if(!reviewVoice.hidden)retryVoice.textContent='重说';
      retryVoice.title='重新录音，仅替换刚才听写的文字，不改变默认模型';
      if(shade.hidden&&pane.hidden){
        input.focus();input.setSelectionRange(start+text.length,start+text.length);
      }
    }
    async function dictate(byAgent=false,press=null,retry=null){
      if(working||speaking||speechPending)return;
      working=true;mic.disabled=!press;
      let take=voiceTake;
      try{
        if(!recording){
          await check();
          if(press&&(press!==micPress||press.key!==draftKey()))return;
          if(retry&&(retry!==voiceChange||retry.key!==draftKey()||retry.after!==input.value))return;
          let model=retry?retry.other:state.prefs.speech;
          if(!installed(model)||retry&&hostedVoice(model)){await settings('voice');return}
          if(model==='qwen'&&state.qwenAsrLow){
            if(!installed('whisper')||hostedVoice('whisper')){
              toast('内存不足，请用键盘输入或在语音设置中准备本机 Whisper。');return;
            }
            const key=draftKey(),draft=input.value;
            if(!await confirmDialog('可用内存不足','Qwen 听写需要更多内存。Whisper 更省内存，在嘈杂环境下可能听错。这次录音结束后仍保留原设置。','用 Whisper 开始录音'))return;
            if(key!==draftKey()||input.value!==draft||retry&&retry!==voiceChange)return;
            // The confirmation is a new tap. Do not reuse an expired pointer capture.
            press=null;model='whisper';
          }
          if(!retry)clearUndo();else forgetVoice();
          const compare=!byAgent&&!retry&&model===state.prefs.speech&&state.prefs.voiceCompare===true&&canCompareVoice();
          take=voiceTake={byAgent,press,key:draftKey(),before:input.value,model,retry,compare,twoSizes:compare&&twoWhispers(),
            start:retry?retry.start:input.selectionStart,end:retry?retry.insertEnd:input.selectionEnd};
          const capture=retry||model!==state.prefs.speech?{once:model}:{};
          if(!byAgent&&state.prefs.voiceReplay===true&&!hostedVoice(model))capture.keep=true;
          if(!await request('mic',capture))return;
          if((press&&press!==micPress)||take.cancelled||take!==voiceTake||draftKey()!==take.key){await request('cancel');return}
          recording=true;working=false;
          paintVoice('recording');
          if(press)holdHint(press);
          hold=setTimeout(tap(dictate),25000);
        }else{
          if(take.compare){
            take.previewKey=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
          }
          clearTimeout(hold);recording=false;paintVoice('transcribing');
          if(take.compare)voiceLabel.textContent='正在对照听写…';
          const reply=await request('listen',take.compare?{compare:true,previewKey:take.previewKey}:{});
          const result=take.compare?await editedSpeech(take,reply):reply;
          if(voiceTake===take&&!take.cancelled&&draftKey()===take.key)insertSpeech(take,result);
          else retainVoice(result,null);
        }
      }finally{
        if(voiceTake===take&&!take?.cancelled){
          working=false;mic.disabled=false;
          if(!recording){voiceTake=null;paintVoice('')}
        }
      }
    }
    window.addEventListener('keydown',e=>{
      if(voiceTake?.composing&&e.target===firstText)return;
      if(e.key==='Escape'&&micPress&&!e.isComposing){
        e.stopImmediatePropagation();e.preventDefault();endPress(null,true);return;
      }
      if(!voiceTake||e.isComposing||document.querySelector('dialog[open]')||!shade.hidden)return;
      if(e.key==='Escape'||(e.key==='Enter'&&e.target===input&&!e.shiftKey)){
        e.stopImmediatePropagation();e.preventDefault();
        if(e.key==='Escape')tap(cancelVoice)();
        else if(recording)tap(dictate)();
      }
    },true);
    const latest=()=>[...document.querySelectorAll('#log .say:not(.think)')].at(-1);
    // TokenCode keeps the original reply separately from the time and action row.
    const replyText=answer=>answer?.dataset.raw?.trim()||'';
    let testingVoice=false,voiceReport=null;
    function refreshVoiceReport(){
      const b=modal.querySelector('.voice-check'),report=modal.querySelector('.voice-report');
      if(!b||!report)return;
      b.disabled=!testingVoice&&(!installed('tts')||(!installed('whisper')&&!installed('qwen')));
      b.textContent=testingVoice?'停止自检':'静音自检';
      const key=JSON.stringify([testingVoice,voiceReport]);
      if(report.dataset.state===key)return;
      report.dataset.state=key;report.replaceChildren();
      report.hidden=!testingVoice&&!voiceReport;
      if(testingVoice)report.textContent='正在合成问候语并逐个听写…';
      else if(voiceReport==='stopped')report.textContent='已停止自检';
      else if(voiceReport?.results){
        const entry=(name,text,time)=>{
          const row=node('div','check-line'),label=node('strong','',name);
          if(time)label.append(node('span','',time));
          row.append(label,node('div','',text));report.append(row);
        };
        const synth=voiceReport.synthesis;
        const api=synth?.backend;
        const device=api==='cuda'||api==='vulkan' ? synth.device+' · '+computeNames[api] : 'CPU';
        entry(synth?'Qwen3 TTS · '+device:'合成原文',voiceReport.source,synth?(synth.ms/1000).toFixed(2)+' 秒':'');
        for(const r of voiceReport.results){
          const gpu=r.backend==='cuda'||r.backend==='vulkan';
          const mode=r.error?'':gpu?' · '+r.device+' · '+computeNames[r.backend]:r.host?' · 个人电脑 CPU':' · CPU';
          const label=r.model==='qwen'?'Qwen3 ASR':'Whisper'+(r.variant?' '+r.variant:'');
          entry(label+mode,r.error||r.text,
                r.error?'':(r.ms/1000).toFixed(2)+' 秒');
        }
      }
    }
    async function runVoiceCheck(){
      if(testingVoice||speaking||speechPending||working||voiceTake)return 'busy';
      testingVoice=true;refreshVoiceReport();
      try{
        voiceReport=await request('voiceCheck');
        return voiceReport;
      }catch(e){voiceReport=null;throw e}
      finally{
        testingVoice=false;refreshVoiceReport();
        if(!shade.hidden)modal.querySelector('.voice-report')?.scrollIntoView({block:'nearest'});
      }
    }
    async function readAloud(text){
      if(testingVoice)return 'busy';
      if(speaking){await request('silence');return 'stopped'}
      if(speechPending||working||voiceTake)return 'busy';
      text=text||input.value.slice(input.selectionStart,input.selectionEnd).trim()||String(getSelection()).trim()||input.value.trim()||replyText(latest());
      if(!text){toast('请选中文字，或在输入框中写下要朗读的内容');return}
      speechPending=true;
      try{
        await check();
        if(!installed('tts')){await settings('voice');return 'needs model'}
        speaking=true;paintVoice('preparing');
        return await request('speak',{text});
      }finally{speechPending=false;speaking=false;paintVoice('')}
    }
    let previous;
    const submitted=()=>{
      clearUndo();
      automatic=state?.prefs.auto&&installed('tts');
      if(automatic)previous=latest();
    };
    $('composer').addEventListener('submit',submitted);
    input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing)submitted()});
    window.addEventListener('agentos-turn-end',event=>{
      if(!automatic||event.detail.session!==view.session)return;
      automatic=false;
      if(!event.detail.ok||!state?.prefs.auto)return;
      const session=view.session;
      requestAnimationFrame(tap(async()=>{
        const answer=latest();
        if(session===view.session&&answer&&answer!==previous&&replyText(answer)&&!speaking&&!working&&!recording)await readAloud(replyText(answer));
      }));
    });
    document.addEventListener('keydown',e=>{
      // GTK otherwise moves focus into the status bar at a WebKit tab boundary.
      // A nested confirmation takes precedence over the settings behind it.
      // WebKitGTK can report ISO_Left_Tab with key "Unidentified" but code "Tab".
      const tabKey=e.key==='Tab'||e.code==='Tab';
      const dialog=document.activeElement?.closest('dialog[open]')||document.querySelector('dialog.stacked[open]')||document.querySelector('dialog[open]');
      if(dialog){
        if(tabKey&&!e.altKey&&!e.ctrlKey&&!e.metaKey){
          const controls=[...dialog.querySelectorAll('button,input,textarea,select,a[href],[tabindex],[contenteditable=true]')]
            .filter(el=>el.tabIndex>=0&&!el.matches(':disabled')&&!el.closest('[inert]')&&el.getClientRects().length&&getComputedStyle(el).visibility==='visible');
          const i=controls.indexOf(document.activeElement);
          if(i<0||(e.shiftKey?i===0:i===controls.length-1)){
            e.preventDefault();e.stopImmediatePropagation();
            ((e.shiftKey?controls.at(-1):controls[0])||dialog).focus();
          }
        }
        return;
      }
      if(tabKey&&!shade.hidden){
        const items=[...modal.querySelectorAll('button,input,textarea,select')].filter(el=>el.offsetWidth&&!el.disabled);
        const at=items.indexOf(document.activeElement);
        if(at===-1||(at===0&&e.shiftKey)||(at===items.length-1&&!e.shiftKey)){
          e.preventDefault();e.stopImmediatePropagation();(e.shiftKey?items.at(-1):items[0])?.focus();
        }
      }
      if(e.key==='Escape'&&!shade.hidden){e.stopImmediatePropagation();tap(closePrefs)()}
      if(e.key==='F2'){e.preventDefault();tap(toggleMode)()}
    },true);
    // Keep first use optional. The composer and local document tools remain immediately available.
    let setupStep=null;
    const resumeSetup=button('初始设置',()=>setup(state?.prefs.setupStep||0),'os-clock setup-entry');
    resumeSetup.hidden=true;
    resumeSetup.setAttribute('aria-label','继续初始设置');
    mode.before(resumeSetup);
    function refreshSetup(){
      resumeSetup.hidden=state?.trial||!!state?.prefs.setupDone;
    }
    async function saveSetup(done){
      await preference({setupDone:done,setupStep:done?0:setupStep});
      setupStep=null;
      refreshSetup();
      await closePrefs();
    }
    async function setup(step=0){
      if(document.querySelector('dialog[open]'))return 'busy';
      clearInterval(poll);
      await check();
      const device=await request('device',{name:'layouts'});
      const titles=['输入与外观','网络连接','模型与语音','开始使用'];
      setupStep=Math.min(titles.length-1,Math.max(0,step));
      await preference({setupStep});
      const index=setupStep;
      shade.hidden=false;modal.replaceChildren();
      const top=node('div','prefbar');
      const leave=button('稍后设置',()=>saveSetup(false),'os-button');
      top.append(mark(32),node('strong','','初始设置'),node('span','grow'),leave);
      const dots=node('div','setup-progress');
      titles.forEach((title,i)=>{
        const jump=button(title,()=>setup(i),'setup-step');
        if(i===index)jump.setAttribute('aria-current','step');
        if(i<index)jump.classList.add('past');
        dots.append(jump);
      });
      const body=node('div','prefbody setup-copy');
      const heading=(title,detail)=>body.append(node('h2','',title),node('p','',detail));
      const tools=node('div','setup-actions');
      const last=index===titles.length-1;
      const next=button(last?'完成设置':'下一步',()=>last?saveSetup(true):setup(index+1),'os-button os-blue');
      if(index>0)tools.append(button('上一步',()=>setup(index-1),'os-button'));
      else tools.append(button('跳过引导',()=>saveSetup(true),'os-button'));
      tools.append(next);
      modal.append(top,dots,body,tools);
      if(index===0){
        heading('让桌面用起来更顺手','每个账户独立保存偏好，之后随时可以从系统设置调整。');
        const language=select(device.layouts,device.language,async value=>{
          await control('language',value);
        });
        language.setAttribute('aria-label','输入语言');
        const theme=select({system:'跟随系统',light:'浅色',dark:'深色'},document.documentElement.dataset.theme||'system',value=>control('theme',value));
        theme.setAttribute('aria-label','外观');
        const inputHelp=device.profile.input.touch||device.profile.display?.workspace==='single'
          ?'轻触顶部的键盘图标，打开屏幕键盘'
          :'Ctrl + Space 切换语言，F8 打开键盘';
        body.append(line('点墨键盘',inputHelp,language),
          line('外观','同步切换对话、控制中心和键盘',theme),timeLine(state.time,()=>setup(0)));
      }else if(index===1){
        const linked=device.link!=='offline';
        heading(linked?'网卡已连接，互联网未检测':'当前未检测到网络','本地文件、笔记和媒体不需要联网。连接云端服务或下载模型需要可用的网络。');
        const modes={direct:'直接连接',system:'跟随系统',manual:'手动代理',claw:'ClawVPN'};
        body.append(line('网络与代理',modes[state.prefs.mode]||'跟随系统',button('设置网络',()=>settings('net'))),
          node('p','','网卡已连接时，仍可能无法访问某些在线服务。保存代理后可重新登录，让所有新进程使用新设置。'));
      }else if(index===2){
        heading('选择需要的 AI 能力',Object.values(state.models).every(m=>m==='暂不支持')?'本机未配备离线模型运行组件，可跳过此步。':'模型不会自动下载。你可以连接已有的模型服务，或按需下载到本机。');
        const speech=state.prefs.speech;
        for(const [key,label] of [[primaryChat(),'对话'],[speech,'听写'],['tts','朗读']]){
          const name=voiceName(key),info=modelNames[key][1];
          const active=label==='对话'&&view.overview?.ready;
          if(!active&&state.models[key]==='暂不支持'&&label!=='对话')continue;
          const desc=state.models[key]==='暂不支持'&&!active?'可连接外部对话服务':active?'已连接对话模型':name+'  ·  '+(installed(key)?'已安装':info.split(' · ').at(-1));
          body.append(line(label,desc,button(label==='对话'?(state.models[key]==='暂不支持'?'连接服务':'连接与下载'):'语音设置',()=>settings(label==='对话'?'models':'voice'))));
        }
        body.append(node('p','','系统用户共享已下载的模型。对话记录、连接密钥和文档留在你的个人账户中。'));
      }else{
        heading('准备好了','在对话框输入一句话，或打开下面的工具试试。');
        for(const [title,desc,fn] of [['写笔记','新建一份可编辑的笔记',()=>quickNote('')],['工作文件','浏览个人工作区与示例文件',()=>list()],['使用指南','查看语音、应用与离线命令',()=>open('使用指南.md')]]){
          body.append(line(title,desc,button('打开',async()=>{await saveSetup(true);await fn()})));
        }
      }
      modal.scrollTop=0;
      next.focus({preventScroll:true});
      return 'opened';
    }

    tap(async()=>{await check();refreshSetup();setMode(state.prefs.desktop);body.classList.toggle('trial',!!state.trial);identity.textContent=state.trial?'临时访客':state.user;avatar.textContent=state.user[0].toUpperCase();
      if(state.error)toast(state.error);
      if(document.activeElement===body)input.focus();
    })();

    document.addEventListener('focusin',e=>request('keyboardFocus',{voiceDraft:e.target===firstText}),true);
    window.addEventListener('agentos-preedit',e=>{
      const take=voiceTake;
      if(!take?.editing||take.accepted||take.cancelled||firstText.hidden)return;
      take.preedit=e.detail===true;
      editFirst();
    });
    document.addEventListener('touchend',e=>{
      if(e.target.closest('textarea,input:not([type=checkbox]):not([type=range]),[contenteditable=true]'))
        request('keyboard');
    },{passive:true});
