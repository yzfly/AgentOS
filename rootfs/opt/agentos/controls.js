    // Share the UI actions with the personal session socket. Never return secrets or document contents.
    async function control(name,value,fromAgent=false){
      const device=()=>request('device',{name,value});
      if(name==='state'){
        const {prefs,models,claw,chat,acceleration}=await check();
        return {...await device(),dialog:!!document.querySelector('dialog[open]'),mode:body.classList.contains('living')?'window':'chat',
          theme:document.documentElement.dataset.theme||'system',speech:prefs.speech,auto:prefs.auto,
          trial:!!state.trial,proxy:prefs.mode,claw,chat,acceleration,voiceGpu:!!prefs.voiceGpu,models:Object.fromEntries(Object.entries(models).map(([k,v])=>[k,v.startsWith('失败')?'失败':v.slice(0,40)])),
          recording,speaking,voicePhase:speechPhase||"idle",volume:Math.round(audio.volume*100),panel:!pane.hidden,connected:!!view.overview?.ready};
      }
      if(document.querySelector('dialog[open]'))return 'busy';
      if(name==='compare-page'){
        if(changed||!shade.hidden)return 'busy';
        try{return await offerComparison(true,true)?'waiting-for-user':false}
        catch{return 'unavailable'}
      }
      if(name==='web-search'){
        if(activeSearch||changed||!shade.hidden)return 'busy';
        return await webSearch(value)?'searching':false;
      }
      if(name==='comparison-guide')return compareRequest('guide');
      if(name==='comparisons')return (await compareRequest('list')).slice(0,5);
      if(name==='compare'){await compareHome(value);return 'waiting-for-user'}
      if(name==='hardware'){
        const s=await hardware('list');
        return {...s,bt:s.bt?.devices?{...s.bt,devices:s.bt.devices.slice(0,8)}:s.bt,
          outputs:s.outputs.map(x=>({...x,modes:Object.fromEntries(Object.entries(x.modes).slice(0,12)),more:Object.keys(x.modes).length>12}))};
      }
      if(name==='hardware-action'){
        const d=JSON.parse(value);
        const names={level:'调节音量',mute:'切换静音',select:'切换音频设备',brightness:'调节屏幕亮度',up:'开启网卡',down:'关闭网卡，网络将中断',dhcp:'重新获取 IP 地址',scan:'搜索 Wi-Fi','bt-power':'切换蓝牙电源，可能断开设备','bt-scan':'搜索附近蓝牙设备','bt-pair':'为本机配对蓝牙设备','bt-remove':'为本机移除蓝牙配对','bt-connect':'连接蓝牙设备','bt-disconnect':'断开蓝牙设备',probe:'访问 www.example.com 检测 HTTPS',display:'试用显示设置，15 秒后自动恢复'};
        if(!Object.hasOwn(names,d.action))throw Error('未知设备操作');
        const note=d.action==='probe'?'使用已保存的代理设置，向 www.example.com 发送一次 HTTPS 请求。不携带对话或文件，不跟随跳转。':JSON.stringify(d)+' · 仅本次操作，设备更改可能影响其他用户。';
        if(!await confirmDialog('允许助手'+names[d.action]+'？',note,'允许本次'))return false;
        const result=await hardware(d.action,d);
        if(d.action==='display'){await settings('display');return 'preview'}
        if(d.action==='scan')return result.slice(0,16);
        return result;
      }
      if(name==='timezone'){
        const t=await request('localTime',{zone:value});
        if(!await confirmDialog('更改当前账户的时区？',t.city+'  ·  '+t.zone+'  ·  '+t.offset+'。状态栏立即更新，其他应用重新登录后同步。','更改'))return false;
        return request('setZone',{zone:value});
      }
      if(name==='mode'){
        const desktop=value==='window';
        await preference({desktop});setMode(desktop);return value;
      }
      if(name==='theme'){
        await api('/api/settings',{key:'web_theme',value});applyTheme(value);return value;
      }
      if(name==='browser')return device();
      if(name==='panel'&&value==='back'){
        if(!shade.hidden||returningToParent||tools.querySelector('.report-more[aria-expanded=true]'))return 'busy';
        if(pane.hidden||!parentView)return 'unavailable';
        const stamp=generation;
        const state=await request('device',{name:'state'});
        if(stamp!==generation||state.window!=='agent'||state.center||
            !['closed','hidden'].includes(state.browser)||!shade.hidden||document.querySelector('dialog[open]'))return 'busy';
        return await goBack()===false?false:'returned';
      }
      if(name==='panel'){
        if(value!=='center')await request('hideWeb');
        if(value==='clock'){await pickTime();return 'opened'}
        if(value==='setup')return setup(state?.prefs.setupStep||0);
        if(value==='center')return device();
        restore();
        if(['home','voice','models','compute','net','sound','display','bluetooth'].includes(value)){await settings(value);return 'opened'}
        if(!shade.hidden)await closePrefs();
        if(value==='agent'){
          if(!await hide())return false;
          await request('device',{name:'native',value:'back'});input.focus();return 'opened';
        }
        if(value==='account'||value==='appearance'){await openSettings(value);return 'opened'}
        const show={system,compare:()=>compareHome(),files:()=>list(),media:()=>list('',true),store:()=>shop(),instances:()=>multi(),android:()=>androidStore(),tools:()=>toolbox(),terminal:()=>window.freehandPanels.terminal.show(),
          guide:()=>open('使用指南.md'),search:()=>$('quick').click(),activity:()=>$('inbox').click(),new:()=>$('new').click()};
        return await show[value]()===false?false:'requested';
      }
      if(name==='template')return sheet(value);
      if(name==='note')return quickNote(value);
      if(name==='keyboard'||name==='language')return device();
      if(name==='native'){
        if(value==='close'&&!await confirmDialog('关闭当前应用窗口？','请先保存未完成的工作。','关闭窗口',{danger:true}))return false;
        return device();
      }
      if(name==='speech'||name==='autoread'){
        if(recording||working)return 'busy';
        await preference(name==='speech'?{speech:value}:{auto:value==='on'});
        return value;
      }
      if(name==='volume'){volume(value);return Math.round(audio.volume*100)}
      if(name==='expenses'){
        if(!shade.hidden||changed)return 'busy';
        return await expenses(value)===false?false:'waiting-for-user';
      }
      if(name==='find-local'){
        if(!shade.hidden||changed)return 'busy';
        return await findLocal(fileIntent(value)||{query:value})===false?false:'waiting-for-user';
      }
      if(name==='playback'||name==='seek')return playback(name==='seek'?'seek':value,Number(value));
      if(name==='gpu-check')return request('gpuCheck');
      if(name==='voice-check')return runVoiceCheck();
      if(name==='silence'){await request('silence');return 'requested'}
      if(name==='speak'){
        if(speaking)return 'busy';
        return readAloud(value);
      }
      if(name==='dictation'){
        if(value==='cancel'){
          if(!voiceTake)return 'idle';
          if(fromAgent&&!voiceTake.byAgent)return 'user-controlled';
          await cancelVoice();return 'discarded';
        }
        if(speaking||speechPending||working||recording===(value==='start'))return 'busy';
        if(value==='start'){
          await check();
          if(!await requireModel(state.prefs.speech))return 'needs model';
          if(!await confirmDialog('允许这次听写？','使用麦克风录制最多 25 秒。文字只写入草稿。','开始听写'))return false;
        }
        await dictate(fromAgent);return recording?'recording':'stopped';
      }
      if(name==='model-idle'){
        const text=value==='0'?'不再自动休眠本机模型。':'空闲 '+value+' 分钟后释放本机对话的内存和显存。';
        if(!await confirmDialog('更改本机对话休眠时间？',text,'更改'))return false;
        await preference({modelIdle:Number(value)});return value;
      }
      if(name==='model-sleep'){
        if(!await confirmDialog('让本机模型休眠？','保留当前对话，下次发送消息时自动唤醒。','休眠'))return false;
        return request('sleepChat');
      }
      if(name==='voice-gpu'){
        await check();
        if(value==='on'&&!Object.values(state.acceleration.packages).includes('已安装'))return 'unsupported';
        if(!await confirmDialog('更改朗读加速方式？',value==='on'?'下次朗读时优先使用 GPU。首次加载可能需要几分钟。':'下次朗读时使用 CPU。','更改'))return false;
        await preference({voiceGpu:value==='on'});return value;
      }
      if(name==='accelerator')return installBackend(value);
      if(name==='compute'){
        await check();
        if(!['auto','cpu'].includes(value)&&!(state.acceleration.host?state.acceleration.engines.includes(value):value in state.acceleration.packages))return 'unsupported';
        if(!await confirmDialog('更改本机对话加速方式？','下次启动本机模型时使用「'+computeNames[value]+'」。运行中的对话不受影响。','更改'))return false;
        await preference({compute:value});return value;
      }
      if(name==='chat-model'){
        await check();
        const choice=state.acceleration?.profile?.options?.find(x=>x.id===value);
        if(!choice)return 'unsupported';
        if(!await requireModel(choice.key))return 'needs model';
        if(state.acceleration?.inUse||view.state?.busy)return 'busy';
        if(!await confirmDialog('启用 '+choice.title+'？','后续本地对话将使用此模型，原有记录保留。','启用'))return false;
        await useLocalChat(undefined,value);return 'activated';
      }
      if(name==='model'){
        if(value==='connect'){await connect('more');return 'requested'}
        await check();if(!await requireModel(primaryChat()))return 'needs model';
        if(!await confirmDialog('启用本机 Qwen？','更改新会话的默认模型，已有会话保持原连接。','启用'))return false;
        await useLocalChat();return 'activated';
      }
      if(name==='download'){
        await check();if(state.models[value]==='暂不支持')return 'unsupported';if(installed(value))return 'installed';
        if(!await confirmDialog('下载 '+modelNames[value][0]+'？',value.startsWith('chat')?chatDownloadInfo(value):modelNames[value][1]+'。下载后本机用户共享。','下载'))return false;
        state.models=await request('download',{key:value});return state.models[value];
      }
      if(name==='system-proxy'||name==='proxy'){
        await check();
        const shared=name==='system-proxy';
        if(shared&&!state.owner)throw Error('只有首位用户可以更改全机代理');
        if(!await confirmDialog(shared?'更改全机代理？':'更改个人网络？',
          '目标为 '+value+'。代理可能改变流量路径。重新登录后所有新进程生效。','应用'))return false;
        if(shared)await request('systemProxy',{value:value==='off'?'':value});
        else{
          const mode=value.includes('://')?'manual':value;
          const addr=await request('network',{mode,endpoint:mode==='manual'?value:'',profile:''});
          document.querySelector('.proxy-current')?.dispatchEvent(new CustomEvent('applied',{detail:{mode,addr}}));
        }
        return 'saved';
      }
      if(name==='session')return finishSession(value,fromAgent);
      throw Error('未知操作');
    }
    actions.control=async({ticket,name,value})=>{
      let status;
      try{
        if(name==='search-brief'||name==='search-tool'){
          if(activeSearch||!pane.hidden||changed||!shade.hidden||document.querySelector('dialog[open]')){
            await request('appReceipt',{ticket,status:JSON.stringify({result:'busy'})});return;
          }
          if(await webSearch(value,null,null,ticket,'',name==='search-tool'))return;
          await request('appReceipt',{ticket,status:'cancelled'});return;
        }
        const result=await control(name,value,true);
        status=result===false?'cancelled':JSON.stringify({result:result??'requested'});
      }catch(error){status='error '+error.message}
      await request('appReceipt',{ticket,status});
    };
    window.AgentOS.shortcut=(name,value)=>control(name,value).then(result=>{
      if(result===false)return false;
      if(['theme','mode','language','speech','autoread'].includes(name))toast('已更新设置');
    });

    actions.bar=async({name,value})=>{
      const result=await control(name,value);
      if(result==='busy')toast('请先完成当前操作');
    };
    let assistantBusy=false;
    function refreshAssistant(){
      const busy=Boolean(view.state?.busy);
      // TokenCode may deliver turn_end before clearing busy. Keep the result
      // until that transition and discard it only on a new turn or session.
      if(assistantSession!==view.session||(busy&&!assistantBusy)){
        assistantSession=view.session;
        assistantResult='';
        clearTimeout(assistantTimer);
        assistantTimer=undefined;
      }
      assistantBusy=busy;
      if(!busy&&assistantResult&&assistantTimer===undefined){
        assistantTimer=setTimeout(()=>{
          assistantTimer=undefined;
          assistantResult='';
          refreshAssistant();
        },2400);
      }
      paintAssistant(recording?'listening':speaking?'speaking':view.state?.stopping?'stopping':
        busy||working?'working':assistantResult||'idle');
    }
    window.addEventListener('freehand-state',refreshAssistant);
    window.addEventListener('agentos-turn-end',event=>{
      if(event.detail.session!==view.session)return;
      // On a slow display the completion receipt can outrun the last animated words.
      if(event.detail.ok){
        const selection=getSelection();
        for(const part of [...view.paced]){
          if(!part.closed||!part.node.isConnected||!part.node.matches('.say'))continue;
          if(selection&&!selection.isCollapsed&&selection.containsNode(part.node,true))continue;
          closePaced(part,true);
        }
      }
      clearTimeout(assistantTimer);
      assistantTimer=undefined;
      assistantSession=view.session;
      assistantBusy=Boolean(view.state?.busy);
      assistantResult=event.detail.ok?'done':event.detail.interrupted?'':'error';
      refreshAssistant();
    });
    new MutationObserver(refreshAssistant).observe(read,{attributes:true,attributeFilter:['class']});
    new MutationObserver(refreshAssistant).observe(mic,{attributes:true,attributeFilter:['class','disabled']});
    refreshAssistant();
    const darkMode=matchMedia('(prefers-color-scheme:dark)');
    let indicatorState='';
    function indicators(){
      const theme=document.documentElement.dataset.theme;
      const living=body.classList.contains('living');
      const context=!shade.hidden?'系统设置':!pane.hidden?(pane.dataset.task||'工作空间'):living?'窗口桌面':'对话桌面';
      const data={context,living,recording,dialog:!!document.querySelector('dialog[open]'),dark:theme?theme==='dark':darkMode.matches,volume:Math.round(audio.volume*100)};
      const snapshot=JSON.stringify(data);
      if(snapshot===indicatorState)return;
      indicatorState=snapshot;
      request('indicators',data).catch(()=>{indicatorState=''});
    }
    const changes=new MutationObserver(indicators);
    for(const [element,attr] of [[document.documentElement,'data-theme'],[body,'class'],[mic,'class'],[pane,'hidden'],[pane,'data-task'],[shade,'hidden']])
      changes.observe(element,{attributes:true,attributeFilter:[attr]});
    // A web modal must also exclude GTK controls outside the WebView.
    const dialogState=new MutationObserver(records=>{
      if(records.some(r=>r.target.localName==='dialog'))indicators();
    });
    dialogState.observe(body,{attributes:true,attributeFilter:['open'],subtree:true});
    new MutationObserver(records=>{
      if(records.some(r=>[...r.addedNodes,...r.removedNodes].some(n=>n.localName==='dialog')))indicators();
    }).observe(body,{childList:true});
    darkMode.addEventListener('change',indicators);
    audio.addEventListener('volumechange',indicators);
    indicators();
