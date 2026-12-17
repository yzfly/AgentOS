
    const hardware=(action,data={})=>request('hardware',{...data,action});
    const deviceTabs={display:'显示',sound:'声音',bluetooth:'蓝牙'};
    async function devicePage(box,section){
      const page=node('section','device-page'),content=node('div','device-body'),message=node('p','device-message');
      const nav=node('div','device-nav'),title=node('div','device-title');
      message.setAttribute('role','status');
      let busy=false;
      if(section!=='net'){
        for(const [id,label] of Object.entries(deviceTabs)){
          const btn=button(label,()=>settings(id),'os-button');
          btn.setAttribute('aria-pressed',String(section===id));
          nav.append(btn);
        }
        page.append(nav);
      }
      title.append(node('h2','',({display:'显示与亮度',bluetooth:'蓝牙',sound:'系统声音',net:'网络连接'})[section]),
        button('刷新',()=>!busy&&draw(),'os-button device-refresh'));
      page.append(title,message,content);box.append(page);
      const note=text=>node('p','device-note',text);
      async function perform(action,data={},progress='正在应用…'){
        if(busy)return;
        busy=true;page.setAttribute('aria-busy','true');message.textContent=progress;
        try{
          const result=await hardware(action,data);
          message.textContent=typeof result==='string'?result:'已更新';
          await draw();
        }catch(e){message.textContent=e.message}
        finally{busy=false;page.removeAttribute('aria-busy')}
      }
      function level(label,value,min,apply){
        const row=node('label','device-slider'),slider=node('input'),out=node('output','',value+'%');
        slider.type='range';slider.min=min;slider.max=100;slider.value=value;
        slider.setAttribute('aria-label',label);
        slider.oninput=()=>out.textContent=slider.value+'%';
        slider.onchange=tap(()=>apply(Number(slider.value)));
        row.append(slider,out);return row;
      }
      let trialTimer=0,serial=0;
      function countdown(s){
        clearInterval(trialTimer);
        const until=performance.now()+s.remaining;
        const body=node('div','display-trial'),count=note('');
        const finish=async action=>{
          if(busy)return;
          clearInterval(trialTimer);
          await perform(action,{key:s.pending});
          if(body.isConnected)await draw();
        };
        const tick=()=>{
          if(!body.isConnected){clearInterval(trialTimer);return}
          const left=Math.ceil((until-performance.now())/1000);
          count.textContent='还有 '+Math.max(0,left)+' 秒自动恢复';
          if(left<=0){
            clearInterval(trialTimer);
            count.textContent='正在确认显示状态…';
            tap(draw)();
          }
        };
        body.append(node('strong','','保留新的显示设置？'),count,button('恢复原状',()=>finish('restore')),
            button('保留',()=>finish('keep'),'os-button os-blue'));
        content.replaceChildren(body);message.textContent='';modal.scrollTop=0;
        trialTimer=setInterval(tick,250);tick();
      }
      async function preview(args){
        if(busy)return;
        busy=true;
        try{
          message.textContent='正在切换显示模式…';
          ++serial;await hardware('display',args);
          const info=await hardware('display-state');
          if(!page.isConnected)return;
          if(info.pending)countdown(info);
          else await draw();
        }catch(e){message.textContent=e.message}
        finally{busy=false}
      }
      function display(s){
        if(s.pending)return countdown(s);
        if(s.notice)message.textContent=s.notice;
        for(const lamp of s.lights){
          content.append(line('屏幕亮度',lamp.name),level('屏幕亮度',lamp.percent,1,v=>perform('brightness',{name:lamp.name,value:v})));
        }
        if(!s.lights.length)content.append(note(s.unavailable||'未检测到可调背光。外接显示器请使用机身按键。'));
        if(!s.outputs.length)content.append(note('显示驱动暂未提供屏幕信息。'));
        for(const x of s.outputs){
          const modes=Object.keys(x.modes);
          content.append(line(x.name+(x.primary?' · 主屏幕':''),x.active?x.mode+'  ·  '+(Number(x.rate)?x.rate+' Hz':'驱动默认'):'已连接 · 未启用'));
          if(!modes.length)continue;
          const make=arr=>Object.fromEntries(arr.map(k=>[k,k]));
          const mode=select(make(modes),x.mode||modes[0]);
          const rotation=select({normal:'横向',left:'向左旋转',right:'向右旋转',inverted:'倒置'},x.rotate);
          const rates=node('select','netfield');
          const update=()=>{
            rates.replaceChildren();
            for(const rate of x.modes[mode.value]){
              const opt=node('option','',Number(rate)?rate+' Hz':'驱动默认');opt.value=rate;rates.append(opt);
              if(rate===x.rate)rates.value=rate;
            }
          };
          update();mode.onchange=update;
          const layout=node('div','device-choices');
          for(const [label,field] of [['分辨率',mode],['刷新率',rates],['方向',rotation]]){
            const group=node('label','',label);group.append(field);layout.append(group);
          }
          content.append(layout);
          const actions=node('div','device-actions');
          if(x.active&&s.outputs.filter(y=>y.active).length>1)
            actions.append(button('停用此屏',()=>preview({name:x.name,off:true})));
          actions.append(button(x.active?'预览设置':'向右扩展',()=>preview({name:x.name,mode:mode.value,rate:rates.value,rotate:rotation.value}),'os-button os-blue'));
          content.append(actions);
        }
        content.append(note('新设置 15 秒内未确认会自动恢复。当前更改仅用于本次登录。'));
      }
      function sound(s){
        for(const kind of ['sink','source']){
          const label=kind==='sink'?'输出':'输入',items=s[kind],selected=items.find(x=>x.selected);
          if(!items.length){content.append(line(label,'未检测到可用的'+label+'设备'));continue}
          const picker=select(Object.fromEntries(items.map(x=>[x.name,x.label])),selected?.name||'',name=>perform('select',{kind,name}));
          picker.ariaLabel=label+'设备';
          content.append(line(label,selected?.muted?'已静音':'选择默认设备'),picker);
          if(selected){
            const name=selected.name;
            content.append(level(label+'音量',selected.percent,0,value=>perform('level',{name,kind,value})),
              button(selected.muted?'恢复'+label:label+'静音',()=>perform('mute',{name,kind,value:!selected.muted})));
          }
        }
        content.append(line('媒体音量','只调整内置播放器'),level('媒体音量',Math.round(audio.volume*100),0,v=>volume(v)),
            note('麦克风切换在下次录音时生效。蓝牙耳机连接后可在此选择。'));
      }
      async function scan(name){
        const found=node('div','device-results');
        if(busy)return;
        busy=true;message.textContent='正在搜索附近的 Wi-Fi…';
        try{
          const results=await hardware('scan',{name});
          message.textContent=results.length?'请选择网络':'未找到可用网络，请靠近路由器再试';
          content.querySelector('.device-results')?.remove();
          content.prepend(found);
          for(const ap of results){
            const join=button('连接',async()=>{
              const row=node('div','device-join');
              const password=field('Wi-Fi 密码');password.type='password';password.autocomplete='off';
              row.append(node('strong','',ap.ssid),note(ap.auth==='开放'?'此网络不加密，请确认信任。':'本次登录有效。密码不会保存在任务记录中。'));
              if(ap.auth!=='开放')row.append(password);
              row.append(button('取消',()=>row.remove()),button('加入网络',()=>{
                const data={name,mac:ap.mac,hex:ap.hex,password:password.value};
                password.value='';row.remove();return perform('join',data,'正在连接…');
              },'os-button os-blue'));
              found.querySelector('.device-join')?.remove();
              join.parentElement.after(row);password.focus();
            });
            join.disabled=ap.auth==='暂不支持';
            found.append(line(ap.ssid,ap.auth+' · '+ap.db+' dBm · '+ap.mac,join));
          }
        }catch(e){message.textContent=e.message}
        finally{busy=false}
      }
      let latestCheck=0,refreshing=false;
      const testRow=node('section','net-check');
      const outcome=node('strong','net-outcome'),description=node('small','net-detail');
      const pathLabel=node('small','net-path'),info=node('div','optiontext');
      info.setAttribute('role','status');info.setAttribute('aria-atomic','true');
      info.append(outcome,pathLabel,description);
      const testButton=button('检测连接',async()=>{
        if(busy||testButton.disabled)return;
        ++latestCheck;busy=true;message.textContent='';
        showCheck({status:'checking'});
        try{showCheck(await hardware('probe'))}
        catch(e){message.textContent=e.message}
        finally{busy=false;await readCheck()}
      });
      testRow.append(info,testButton);
      function showCheck(data){
        if(!data)return;
        const paths={direct:'直连',http:'HTTP 代理',socks5:'SOCKS5 代理',claw:'ClawVPN',invalid:'代理设置异常'};
        const results={
          unknown:['互联网未检测','点击后仅向 www.example.com 发送一次 HTTPS 请求。'],
          checking:['正在检测…','正在尝试访问 www.example.com。'],
          verified:['检测站点可达','仅代表这次 HTTPS 请求成功。'],
          expired:['检测结果已过期','网络可能有变化，请重新检测。'],
          certificate:['证书未通过验证','请核对系统时间或网络登录状态。'],
          redirect:['检测发生跳转','未跟随跳转。请在浏览器中检查是否需要登录。'],
          dns:['无法解析地址','请检查 DNS 和代理地址。'],
          invalid:['代理配置不可用','请核对下方代理设置，再应用。'],
          timeout:['连接超时','请核对网络或代理后重试。'],
          'http-error':['检测站点响应异常','其他站点可能仍然可用。']
        };
        const key=data.status;
        const [title,detail]=results[key]||['未能验证连接','请检查网络与代理，或在浏览器中登录网络。'];
        testRow.dataset.state=key;
        outcome.textContent=title;
        if(data.route){
          const time=data.checkedAt?new Date(data.checkedAt*1000).toTimeString().slice(0,8):'';
          const latency=data.latencyMs==null?'':data.latencyMs+' ms';
          pathLabel.textContent=[paths[data.route],time,latency].filter(Boolean).join(' · ');
        }
        description.textContent=detail;
        testButton.disabled=['checking','invalid'].includes(key);
        testButton.textContent=key==='checking'?'检测中':key==='unknown'?'检测连接':'重新检测';
        testButton.setAttribute('aria-label',testButton.textContent+'，访问 www.example.com');
      }
      async function readCheck(){
        if(busy||refreshing||!page.isConnected||shade.hidden)return;
        const seq=++latestCheck;
        refreshing=true;
        try{
          const data=await hardware('connectivity');
          if(seq===latestCheck&&page.isConnected)showCheck(data);
        }catch(e){if(seq===latestCheck)message.textContent=e.message}
        finally{refreshing=false}
      }
      function connections(s){
        ++latestCheck;showCheck(s.connectivity);content.append(testRow);
        if(!s.links.length)content.append(note(s.unavailable||'未检测到物理或虚拟网卡。请检查设备、固件或虚拟机网络。'));
        for(const x of s.links){
          const name=x.name,buttons=node('div','device-actions');
          const info=!x.up?'已关闭':!x.carrier?'未连接':x.addresses.join(' · ')||'已连接，尚未取得 IP';
          content.append(line((x.wifi?'Wi-Fi':'有线网络')+' · '+name,[x.ssid,info].filter(Boolean).join(' · ')));
          if(x.up&&x.wifi)buttons.append(button('搜索 Wi-Fi',()=>scan(name)));
          if(x.up&&x.carrier)buttons.append(button('重新获取 IP',()=>perform('dhcp',{name})));
          buttons.append(button(x.up?'关闭网卡':'开启网卡',async()=>{
            if(x.up&&!await confirmDialog('关闭 '+name+'？','此设备上的网络连接会中断，正在下载的内容可能需要重试。','关闭网卡'))return;
            await perform(x.up?'down':'up',{name});
          }));
          content.append(buttons);
        }
      }
      function bluetooth(s){
        const bt=s.bt;
        if(!bt||bt.error){content.append(note(s.unavailable||bt?.error||'未检测到蓝牙适配器。可接入 USB 蓝牙适配器后刷新。'));return}
        content.append(line(bt.name,bt.powered?'蓝牙已开启':'蓝牙已关闭',button(bt.powered?'关闭':'开启',async()=>{
          if(bt.powered&&!await confirmDialog('关闭蓝牙？','蓝牙键盘、鼠标和耳机将断开。','关闭蓝牙'))return;
          await perform('bt-power',{value:!bt.powered});
        })));
        if(!bt.powered)return;
        content.append(line('附近设备','支持无需输入配对码的设备。配对记录由整台设备共享。',button('搜索设备',()=>perform('bt-scan',{},'正在搜索 6 秒…'))));
        for(const x of bt.devices){
          const op=x.connected?'disconnect':x.paired?'connect':'pair',label=x.connected?'断开':x.paired?'连接':'配对';
          const apply=async(op,label)=>{
            if(!await confirmDialog(label+' '+x.name+'？',x.address+' · '+(op==='remove'?'所有账户将需要重新配对。':'请确认这是你的设备。'),label))return;
            await perform('bt-'+op,{path:x.path},'正在'+label+'…');
          };
          const buttons=[button(label,()=>apply(op,label))];
          if(x.paired)buttons.push(button('移除',()=>apply('remove','移除')));
          content.append(line(x.name,(x.connected?'已连接':x.paired?'已配对':'可配对')+' · '+x.address,...buttons));
        }
      }
      async function draw(){
        const sequence=++serial;
        const current=await hardware(section==='display'?'display-info':section==='sound'?'sound-state':'list');
        if(!page.isConnected||sequence!==serial)return;
        clearInterval(trialTimer);
        content.replaceChildren();
        ({net:connections,sound,display,bluetooth})[section](current);
      }
      if(section==='net'){
        page.addEventListener('routechange',readCheck);
        poll=setInterval(readCheck,3000);
      }
      message.textContent='正在读取设备…';
      try{await draw();if(message.textContent==='正在读取设备…')message.textContent=''}
      catch(e){message.textContent=e.message}
    }
