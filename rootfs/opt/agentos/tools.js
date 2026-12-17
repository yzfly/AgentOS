  // The CLI can request a review. Only this desktop can approve a plan.
  let reviewing=false;
  const adaptNames={new:'新建工具',reuse:'复用工具',update:'更新工具',fallback:'恢复旧版'};
  async function adaptTask(d,agent=false){
    if(d.action==='list'){
      const {tools:items,sensors,model}=await request('adaptList');
      const result={tools:[],sensors:[],model,toolCount:items.length,sensorCount:sensors.length};
      for(const {id,title,active,version} of items)result.tools.push({id,title,active,version});
      for(const {device,family,available} of sensors)result.sensors.push({device,family,available});
      while(new TextEncoder().encode(JSON.stringify(result)).length>7800){
        if(result.sensors.length>1)result.sensors.pop();else result.tools.pop();
        result.truncated=true;
      }
      return result;
    }
    if(reviewing||document.querySelector('dialog[open]'))throw Error('请先完成当前操作');
    reviewing=true;
    let plan;
    const table=d.action==='table';
    try{
      if(agent&&table&&!await confirmDialog('允许助手分析表格？',d.file+' · '+d.column+'。在本机核对样例，生成文件前会再次确认。','分析样例'))return false;
      const tag=generation;
      const progress=node('div','adapt-progress','正在查找可复用的工具并验证样例…');
      progress.setAttribute('role','status');
      const timer=setTimeout(()=>document.body.append(progress),350);
      try{plan=await request('adaptPlan',d)}
      finally{clearTimeout(timer);progress.remove()}
      if(generation!==tag||document.querySelector('dialog[open]'))return false;
      const extra=node('section','adapt-check');
      extra.append(node('small','',adaptNames[plan.mode]+'  v'+plan.version+'  ·  '+plan.origin),
                   node('strong','',plan.formula));
      if(plan.rejected)extra.append(node('p','','模型给出的公式未通过验证，已根据样例重新推导。'));
      extra.append(node('p','',table?
        (plan.checks?'已核对 '+plan.checks+' 行样例':'这份表没有样例，请仔细核对上方公式')+'，将补齐 '+plan.fill+' 行，保留 '+plan.schema.places+' 位小数。原文件不变。':
        '已通过 '+plan.checks+' 组换算测试。仅本次读取，不在后台监控。'));
      extra.append(node('small','','只保存计算规则和版本，供你的账户下次使用。'));
      if(!await confirmDialog(table?'补全「'+plan.title+'」？':'读取设备温度？',table?plan.file:plan.title+' · '+plan.device,
                              table?'生成表格':'读取一次',{extra}))return false;
      const r=await request('adaptApply',{token:plan.token});
      plan=null;
      if(tag===generation){
        try{
          if(table){
            await open(r.path);
            if(caption.title===base(r.path)){
              const grid=content.querySelector('.os-table');
              for(const n of r.filledRows)grid?.rows[n]?.cells[r.target]?.classList.add('adapt-new');
              if(grid&&r.rows>499)grid.after(node('p','multi-notice','只预览前 499 行数据，完整结果已保存到工作文件。'));
              content.prepend(node('div','adapt-summary','已补齐 '+r.filled+' 行  ·  '+d.column+'合计 '+r.total));
              tools.append(button('我的工具',()=>toolbox()));
            }
          }else if(await panel('设备温度')){
            const card=node('section','multi-intro adapt-reading');
            card.append(node('p','',r.title+' · '+r.device),node('strong','',r.temperature+' '+r.unit),
                        node('p','',(await request('localTime')).clock+' 读取  ·  '+r.origin+' v'+r.version));
            content.append(card,button('重新读取',()=>adaptTask({action:'sensor',device:r.device})),button('我的工具',()=>toolbox()));
          }
        }catch(e){toast((table?'已生成 '+r.path+'，预览失败。':'')+e.message)}
      }else toast(table?'已生成 '+r.path:r.title+'  '+r.temperature+' ℃');
      return r;
    }finally{
      if(plan)await request('adaptCancel',{token:plan.token}).catch(()=>{});
      reviewing=false;
    }
  }
  async function toolReceipt(d){
    let status;
    try{
      const r=await adaptTask(d,true);
      status=r===false?'cancelled':JSON.stringify(r,(key,value)=>key==='filledRows'?undefined:value);
    }catch(e){status='error '+e.message;toast(e.message)}
    await request('appReceipt',{ticket:d.ticket,status});
  }
  async function selectTable(file,template){
    if(!file)file=(await askText('选择 CSV 表格','输入工作文件中的相对路径，例如「示例/差旅.csv」。','',{action:'下一步'}))?.trim();
    if(!file)return;
    const column=template?.column||await askText('要补齐哪一列？','输入列名。表中需有三组不同的已知结果，另有一至三列数字。','',{action:'分析样例'});
    if(column)await adaptTask({action:'table',file,column,...(template?{fields:template.fields,places:template.places}:{})});
  }
  async function manageTool(item){
    const options=[];
    if(item.previous)options.push({label:'回退到上一版',value:'rollback'});
    options.push(item.active?{label:'停用',value:'disable'}:{label:'启用',value:'enable'},{label:'删除工具',value:'delete'});
    const action=await choose(item.title+'  v'+item.version,node('p','',item.formula),options);
    if(!action)return;
    const name=options.find(o=>o.value===action).label;
    if(!await confirmDialog(name+'？',action==='delete'?'将删除所有版本，已生成的文件会保留。':'只影响当前账户的「'+item.title+'」。',name,{danger:action==='delete'}))return;
    await request('adaptManage',{action,id:item.id});
    await toolbox();
  }
  async function toolbox(){
    if(!await panel('我的工具'))return false;
    const tag=generation;
    tools.append(button('工作文件',()=>list()),button('刷新',()=>toolbox()));
    const {tools:items,sensors,model}=await request('adaptList');
    if(tag!==generation)return;
    const intro=node('section','multi-intro adapt-intro'),add=node('div','multi-add');
    add.append(button('试算差旅表',()=>adaptTask({action:'table',file:'示例/差旅.csv',column:'金额'}),'shop-get multi-create'),
               button('用自己的表格',()=>selectTable(),'shop-get'));
    intro.append(node('h2','','让助手学会你的算法'),node('p','','给出三行已知结果，核对公式后就能补齐整列。下次遇到同样的表格，可以直接复用。'),add,
                 node('p','multi-copy',model?'本机 Qwen 可用 · 仅传入列名，数据在本机计算':'离线推导可用 · 无需下载模型'));
    content.append(intro);
    function section(title){content.append(node('h3','adapt-title',title))}
    function row(kind,title,detail){
      const el=node('div','shop-row multi-row adapt-row'),copy=node('div','shop-copy'),icon=node('span','adapt-icon');
      icon.append(glyph(kind));copy.append(node('strong','',title),node('span','',detail));
      el.append(icon,copy);content.append(el);return el;
    }
    if(items.length){
      section('已保存');
      for(const t of items){
        const line=row(t.schema.kind==='table'?'table':'screen',t.title+'  ·  v'+t.version+(!t.active?'  已停用':''),t.formula);
        line.querySelector('.shop-copy').append(node('small','',t.origin+' · '+(t.validated?'已验证 '+t.checks+' 组样例':'使用前将重新验证')));
        if(t.active&&t.schema.kind==='table')line.append(button('使用',()=>selectTable('',t.schema),'shop-get'));
        const menu=button('•••',()=>manageTool(t),'os-more');
        menu.setAttribute('aria-label','管理 '+t.title);line.append(menu);
      }
    }
    section('当前设备');
    if(!sensors.length)content.append(node('p','multi-notice','这台设备没有提供可见的温度接口。'));
    for(const s of sensors){
      const line=row('screen',s.family+' · '+s.label,s.device+'  ·  '+(s.available?'温度':'无读取权限'));
      const read=button('读取一次',()=>adaptTask({action:'sensor',device:s.device}),'shop-get');
      read.disabled=!s.available;line.append(read);
    }
    return true;
  }
  async function temperature(){
    const found=(await request('adaptList')).sensors.filter(s=>s.available);
    if(found.length!==1)return toolbox();
    return adaptTask({action:'sensor',device:found[0].device});
  }
