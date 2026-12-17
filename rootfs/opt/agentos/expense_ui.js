  // One live review per desktop. Disk checkpoints require a separate user decision. Never forward source rows to chat.
  let expenseDraft=null;
  const isReceiptPack=name=>name==='@phone'||/\.agentos\.zip$/i.test(name);
  const isReceipt=name=>/\.(?:pdf|png|jpe?g|webp)$/i.test(name);
  function expenseIntent(text){
    if(/^(?:请|帮我)?(?:继续|打开|查看|恢复)(?:核对)?报销草稿[。！!]?$/i.test(text))return expenses('','',false,false,true);
    if(/^(?:帮我|请)?(?:识别票据|整理票据|票据报销|发票报销|发票识别|扫描票据|手机票据|接着整理手机票据|收据报销|receipts)[。！!]?$/i.test(text))return expenses('','',false,true);
    const named=text.match(/^(?:请|帮我|请帮我)?(?:把|将)?\s*(.+?\.(?:xlsx|csv|pdf|png|jpe?g|webp|agentos\.zip))\s*(?:做成|生成|整理成|转成)\s*(?:一份)?报销表[。！!]?$/i);
    if(named)return expenses(named[1]);
    if(/^(?:请|帮我)?(?:照|按)上次(?:的)?(?:方式|模板|表头)?整理(?:报销表?|票据|明细)?[。！!]?$/i.test(text))return expenses('','',true);
    if(/^(?:(?:帮我|请帮我|请)?(?:打开|生成|整理|新建|继续)?(?:报销表|报销整理|报销明细|整理报销|报销)|expenses)[。！!]?$/i.test(text))return expenses();
    if(/^(?:报销示例|expenses demo)$/i.test(text))return expenses('示例/报销明细.csv');
    if(/^.{0,50}(?:票据|发票|差旅|明细).{0,30}报销表.{0,36}$/.test(text))return expenses('',text.includes('上周')?'lastWeek':/(这周|本周)/.test(text)?'thisWeek':'',false,/(?:票据|发票|照片|图片|PDF)/i.test(text)&&!/(?:明细|表格|CSV|XLSX)/i.test(text));
    return false;
  }
  async function expenses(initial='',period='',reuse=false,pictures=false,history=false){
    if(!await panel('报销整理'))return false;
    const stamp=generation;
    const fresh=()=>stamp===generation;
    pane.dataset.task='报销整理';
    piMount(content,'expenses');
    const wrap=node('div','expense');
    content.append(wrap);
    const picked=new Set();
    let incoming='',powerKey='';
    if(isReceiptPack(initial)){incoming=initial;pictures=true;initial=''}
    if(initial.startsWith('[')){
      const paths=JSON.parse(initial);
      if(!Array.isArray(paths)||!paths.length||paths.length>12||!paths.every(name=>typeof name==='string'&&isReceipt(name)))throw new Error('请选择 1 到 12 份图片或 PDF');
      for(const path of paths)picked.add(path);
      pictures=true;initial='';
    }
    if(isReceipt(initial)){picked.add(initial);pictures=true;initial=''}
    let chosen=initial,template='',busy=false,formatPin=null;
    const hint=node('div','ex-error');
    hint.setAttribute('role','alert');
    const action=(label,fn,kind='')=>button(label,async()=>{
      if(busy||!fresh())return;
      busy=true;
      hint.textContent='';
      wrap.setAttribute('aria-busy','true');
      try{await fn()}
      catch(error){
        if(!fresh())return;
        hint.textContent=error.message;
        hint.scrollIntoView({block:'nearest'});
      }finally{busy=false;wrap.removeAttribute('aria-busy')}
    },'os-button '+kind);
    const field=(label,value,cls,placeholder='')=>{
      const l=node('label','ex-field',label),input=node('input','os-filter '+cls);
      input.placeholder=placeholder;input.value=value;input.autocomplete='off';input.spellcheck=false;
      l.append(input);
      return [l,input];
    };
    function stage(title,back){
      caption.textContent=title;caption.title=title;
      tools.replaceChildren();parentView=null;
      if(back)backButton('返回',()=>busy?false:back());
      wrap.replaceChildren();hint.textContent='';content.scrollTop=0;
    }
    function filePicker(){
      const card=node('section','ex-receipts');
      const selected=node('div','receipt-chips'),list=node('div','receipt-files'),status=node('div','receipt-install');
      let browsing=false;
      function sync(){
        selected.replaceChildren();
        const count=packArea.querySelector('.ex-pack-ok');
        if(count)count.textContent=picked.size?'已选择 '+picked.size+' 份 · 点击文件名可移除':'已取消选择，导入的照片仍保存在工作目录';
        for(const name of picked){
          const label=name.replace(/^手机票据-([a-f0-9]{4})[a-f0-9]{12}\/(\d{2})\.jpg$/, '手机票据 $1 · 第 $2 张');
          const chip=action(label+'  ×',()=>{picked.delete(name);sync()},'receipt-chip');
          chip.title=name;
          chip.ariaLabel='移除 '+name;
          selected.append(chip);
        }
        for(const b of list.querySelectorAll('[data-file]'))b.setAttribute('aria-pressed',String(picked.has(b.dataset.file)));
      }
      const packArea=node('section','ex-pack');
      const suggestPack=()=>{
        packArea.replaceChildren();
        if(incoming)packArea.append(action(incoming==='@phone'?'检查本次从主机传入的票据包':'检查手机票据包 · '+base(incoming),()=>takePack(incoming),'ex-pack-check'));
      };
      async function takePack(path){
        const plan=await request('receiptPack',{path});
        if(!fresh()||!card.isConnected)return;
        const paths=new Set(picked);
        for(let i=1;i<=plan.count;i++)paths.add(plan.folder+'/'+String(i).padStart(2,'0')+'.jpg');
        if(paths.size>12)throw new Error('选择后将超过 12 份。请先移除部分票据。');
        const where=(plan.reused?'复用 ':'新建 ')+'~/agent/'+plan.folder;
        const details=(path==='@phone'?'本次启动 · 从主机传入':base(path))+' · '+plan.count+' 张 · '+(plan.size/1048576).toFixed(2)+' MiB\n'+where+'\n已核对包内校验值。请确认来源可信，导入后再选择是否识别。';
        if(!await confirmDialog('从手机继续整理？',details,plan.reused?'使用已有照片':'导入照片')||!fresh())return;
        const result=await request('receiptImport',{path,revision:plan.revision});
        if(!fresh()||!card.isConnected)return;
        for(const file of result.paths)picked.add(file);
        incoming='';list.replaceChildren();browsing=false;
        packArea.replaceChildren(node('p','ex-pack-ok',''));
        sync();
      }
      async function browse(dir=''){
        const entries=await request('ls',{path:dir});
        if(!card.isConnected)return;
        browsing=true;
        list.replaceChildren();
        if(dir)list.append(action('‹  上一级',()=>browse(parent(dir))));
        for(const item of entries){
          if(item.dir){list.append(action('›  '+item.name,()=>browse(item.path),'receipt-dir'));continue}
          if(isReceiptPack(item.name)){
            list.append(action('手机票据包 · '+item.name,()=>takePack(item.path),'receipt-pack'));
            continue;
          }
          if(!isReceipt(item.name))continue;
          const b=action(item.name,()=>{
            if(picked.has(item.path))picked.delete(item.path);
            else if(picked.size<12)picked.add(item.path);
            else throw new Error('每次最多选 12 个文件');
            sync();
          },'receipt-file');
          b.dataset.file=item.path;
          list.append(b);
        }
        if(!list.querySelector('.receipt-file,.receipt-pack'))list.append(node('p','ex-sub','这里没有图片、PDF 或手机票据包。'));
        sync();
      }
      async function toolsInfo(){
        const info=await request('receiptTools');
        if(!card.isConnected)return;
        if(info.ready){status.textContent='本机识别 · 简体中文和英文';return}
        status.textContent='可读取文字 PDF。图片和扫描件需要安装识别组件，也可手动填写。';
        if(!info.owner){status.append(node('p','','请由首位用户安装。'));return}
        status.append(action('安装识别组件',async()=>{
          if(!await confirmDialog('安装本地票据识别？','将从 Alpine 下载 Tesseract 及中英文语言包，约占 72 MiB，所有账户共享。不会上传所选材料。','安装'))return;
          let result=await request('receiptInstall');
          while(result.state==='busy'&&status.isConnected){
            status.textContent=result.message;
            await new Promise(done=>setTimeout(done,1000));
            result=await request('receiptProgress');
          }
          if(!status.isConnected)return;
          if(result.state!=='done'){await toolsInfo();throw new Error(result.message||'安装未完成')}
          await toolsInfo();
        },'ex-install'));
      }
      const toggle=action('选择图片、PDF 或手机票据包',async()=>{
        if(browsing){list.replaceChildren();browsing=false}
        else await browse();
      },'ex-pick-receipts');
      suggestPack();card.append(status,packArea,toggle,list,selected);
      if(!incoming&&!picked.size)tap(async()=>{
        const info=await request('receiptInbox');
        if(info.ready&&fresh()&&card.isConnected&&!picked.size&&!incoming){incoming='@phone';suggestPack()}
      })();
      sync();
      tap(toolsInfo)();
      return card;
    }
    async function scan(opts,read,operation='expenseReview'){
      const job=crypto.randomUUID();
      const banner=node('div','receipt-progress'),label=node('span','','正在检查文件…');
      label.setAttribute('role','status');
      let cancelled=false;
      const stop=async()=>{
        cancelled=true;
        label.textContent='正在停止…';
        await request('receiptStop',{job});
      };
      const cancel=button('停止',stop,'os-button ex-stop');
      banner.append(label,cancel);
      read.before(banner);read.hidden=true;
      beforeClose=stop;
      banner.scrollIntoView({block:'nearest'});
      const timer=setInterval(async()=>{
        try{
          const state=await request('receiptState',{job});
          if(!state.active)return;
          if(cancelled){await request('receiptStop',{job});return}
          label.textContent='本地识别 '+state.file+' / '+opts.paths.length+' 份 · 第 '+state.page+' 页';
        }catch{}
      },400);
      try{
        const result=await request(operation,{...opts,job});
        if(cancelled)throw new Error('已停止识别，未生成表格');
        return result;
      }finally{
        if(beforeClose===stop)beforeClose=null;
        clearInterval(timer);banner.remove();read.hidden=false;
      }
    }
    // A non-secret reference only. All mutations still require the complete id and version.
    function draftLabel(ref,records=[]){
      let n=ref.width||6;
      while(n<ref.id.length&&records.some(other=>other.id!==ref.id&&other.id.slice(0,n)===ref.id.slice(0,n)))n+=2;
      return '#'+ref.id.slice(0,n);
    }
    function draftTools(data){
      const bar=node('div','ex-draft-bar');
      const status=node('span','ex-draft-status',data.ref?'草稿 '+draftLabel(data.ref):'仅本次桌面');
      status.setAttribute('role','status');
      const save=action(data.ref?'更新草稿':'存为草稿',async()=>{
        const msg='仅本账户保存来源路径、核对决定和改过的字段，直到手动删除。未确认的修改不会计入合计。不会保存原图、识别全文或读取许可。';
        if(!await confirmDialog(data.ref?'更新草稿 '+draftLabel(data.ref)+'？':'下次继续核对？',msg,data.ref?'更新草稿':'存为草稿')||!fresh())return;
        const pending=data.edit;
        const mark=JSON.stringify(pending);
        const args={input:data.input,edit:pending||null,ref:data.ref||null};
        let result;
        try{result=await request('expenseDraftSave',args)}
        catch(error){
          if(!data.ref||!fresh()||!/(其他窗口已更新|找不到这份核对草稿)/.test(error.message))throw error;
          if(!await confirmDialog('另存一份草稿？','原草稿已更新或移除。可以把当前核对内容保存为一份独立草稿，不会覆盖其他版本。','另存草稿')||!fresh())return;
          result=await request('expenseDraftSave',{...args,ref:null});
        }
        if(data.ref?.id===result.id)result.width=data.ref.width;
        data.ref=result;
        if(!fresh()||!bar.isConnected)return;
        save.textContent='更新草稿';
        status.textContent=JSON.stringify(data.edit)===mark?'已保存到本机':'有新修改未保存';
        remove.hidden=false;
        toast('草稿已保存，下次可在「报销整理」中继续');
      },'ex-draft-save');
      const remove=action('删除草稿',async()=>{
        if(!await deleteDraft(data.ref,data.r.path,draftLabel(data.ref)))return;
        data.ref=null;
        remove.hidden=true;
        save.textContent='存为草稿';
        status.textContent='仅本次桌面';
      },'ex-draft-remove');
      remove.hidden=!data.ref;
      if(!data.saved)bar.append(save);
      bar.append(remove,status);
      return bar;
    }
    async function deleteDraft(ref,path,label){
      if(!await confirmDialog('删除草稿 '+label+'？',base(path)+'\n仅移除保存的核对进度。原件、当前桌面的明细和已生成的表格都会保留。','删除草稿')||!fresh())return false;
      await request('expenseDraftDelete',ref);
      if(expenseDraft?.ref?.id===ref.id)expenseDraft.ref=null;
      toast('已删除核对草稿');
      return true;
    }
    function reconcile(ref,diff){
      stage('对照核对草稿',choose);
      const head=node('section','ex-rebase-head');
      head.append(node('strong','','原件一致，'+diff.reasons.join('、')+'已变化'),
        node('p','','默认使用当前值。可选回手填内容，原来的计入和排除决定需要重新确认。'),
        node('small','','当前表头 · '+diff.columns.join(' / ')));
      wrap.append(head);
      const selected=new Map();
      const apply=action('仅用当前值',async()=>{
        const next=await request('expenseDraftTransfer',{...ref,revision:diff.revision,selected:[...selected.values()]});
        if(!fresh())return;
        const r=next.review;
        const data={input:next.input,r,target:join(parent(r.path),'报销表.xlsx'),filter:'all',scroll:0};
        expenseDraft=data;
        render(data);
      },'os-blue ex-compare-apply');
      apply.setAttribute('aria-live','polite');
      for(const group of diff.groups){
        const card=node('section','ex-rebase');
        card.append(node('strong','',group.label),node('small','',(group.prior?group.prior+' · ':'')+'待重新核对'));
        for(const f of group.fields){
          const field=node('fieldset');
          field.append(node('legend','',f.label));
          for(const c of [{n:0,origin:'当前值',value:f.current},...f.choices]){
            const line=node('label'),radio=node('input');
            radio.type='radio';radio.name='compare-'+group.line+'-'+f.key;
            radio.value=String(c.n);radio.checked=!c.n;
            radio.onchange=()=>{
              if(c.n)selected.set(f,c.n);else selected.delete(f);
              apply.textContent=selected.size?'带入核对 · '+selected.size+' 项':'仅用当前值';
            };
            line.append(radio,node('span','',c.origin),node('b','',c.value||(c.n?'清空':'空')));
            field.append(line);
          }
          card.append(field);
        }
        wrap.append(card);
      }
      wrap.append(node('small','ex-disclaimer','旧草稿会保留。核对后可另存一份。'));
      const actions=node('div','ex-bottom');
      actions.append(action('取消',choose,'ex-compare-cancel'),apply);
      wrap.append(actions);
    }
    async function showDrafts(slot){
      let records;
      try{records=await request('expenseDraftList',{})}
      catch(error){if(fresh())slot.textContent=error.message;return}
      if(!fresh()||!slot.isConnected||!records.length)return;
      const heading=node('div','ex-title');
      heading.append(node('strong','','核对草稿'),node('small','','仅本账户 · '+records.length+' 份'));
      slot.append(heading);
      for(const item of records){
        const ref={id:item.id,version:item.version},label=draftLabel(item,records);
        ref.width=label.length-1;
        const file=base(item.file)+(item.files>1?' 等 '+item.files+' 份':'');
        const line=node('div','ex-draft-item');
        const openDraft=action('',async()=>{
          if(expenseDraft&&!expenseDraft.saved&&
             !await confirmDialog('打开已保存的进度？','将替换当前桌面的核对内容，未保存的修改会丢失。','打开草稿'))return;
          if(!fresh())return;
          const {input}=await request('expenseDraftRead',ref);
          if(!fresh())return;
          let saved;
          if(input.paths){
            const req={...ref,paths:input.paths};
            saved=await scan(req,openDraft,'expenseDraftOpen');
            if(saved.powerPause){
              if(!fresh()||!await powerChoice(saved.powerPause,'仍要识别')||!fresh())return;
              const key=saved.key;
              saved=await scan({...req,powerKey:key,low:true},openDraft,'expenseDraftOpen');
              try{await request('powerForget',{kind:'receipts',key})}catch{toast('请手动清理省电暂存清单')}
            }
          }else saved=await request('expenseDraftOpen',ref);
          if(!fresh())return;
          if(saved.compare)return reconcile(ref,saved.compare);
          const r=saved.review;
          const data={input:saved.input,r,ref,target:join(parent(r.path),'报销表.xlsx'),filter:'all',scroll:0};
          const row=saved.edit&&r.rows.find(x=>x.line===saved.edit.line);
          if(saved.edit&&!row)throw new Error('找不到原先核对的行，请检查原件');
          expenseDraft=data;
          if(row){
            data.edit={line:row.line,fields:{...editValues(data,row),...saved.edit.fields}};
            edit(data,row);
            const changed=Object.keys(saved.edit.fields);
            for(const k of changed)wrap.querySelector('.ex-'+k)?.closest('label')?.classList.add('ex-restored');
            const message=changed.length?'已恢复 '+changed.length+' 处未确认的修改，请对照原件核对。':'已回到上次核对的位置。';
            wrap.querySelector('.ex-columns').before(node('p','ex-restored-note',message));
          }else render(data);
        },'ex-draft-open');
        openDraft.title=item.file+' · '+item.id;
        const stamp=new Date(item.when*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'});
        const title=node('span','ex-draft-name');
        title.append(node('strong','',file),node('span','ex-draft-id',label));
        openDraft.append(title,node('small','',stamp+' · '+(item.editing?'核对到第 '+item.editing+' 项':'已计 '+item.count+' · 待核 '+item.pending)));
        const del=action('删除',async()=>{
          if(await deleteDraft(ref,item.file,label)){slot.replaceChildren();await showDrafts(slot)}
        },'ex-draft-del');
        del.setAttribute('aria-label','删除 '+file+' 的核对草稿 '+label);
        line.append(openDraft,del);
        slot.append(line);
      }
    }
    function choose(){
      stage('报销整理');
      const [source,path]=field('费用明细',chosen,'ex-path','如 出差/明细.xlsx');
      const [format,model]=field('公司表头或格式样例 · 可选',template,'ex-template','留空使用标准报销表');
      let pin;
      const remembered=node('div','ex-recall');
      const forget=action('忘记表头',async()=>{
        if(!await confirmDialog('忘记上次的表头？','只移除本账户保存的路径和校验值。原件不变。','忘记'))return;
        await request('expenseForget');
        if(pin)model.value='';
        pin=null;formatPin=null;remembered.replaceChildren(usePrevious,inspect);
      },'ex-forget');
      async function recall(){
        const record=await request('expenseRecall');
        if(!fresh()||!remembered.isConnected)return;
        if(!record){
          remembered.replaceChildren(node('small','','尚未保存表头，请选择公司模板。'),inspect);
          return;
        }
        pin=record;formatPin={file:record.template,hash:record.hash};
        model.value=pin.template;
        remembered.replaceChildren(node('small','','已填入上次的表头，导入时将核对版本。'),forget,inspect);
      }
      const usePrevious=action('用上次的表头',recall,'ex-reuse');
      remembered.append(usePrevious);
      model.oninput=()=>{pin=null;remembered.replaceChildren(usePrevious)};
      const inspect=action('验证公司格式',()=>inspectFormat(false),'ex-inspect');
      const note=node('details','ex-help');
      note.append(node('summary','','如何适配公司格式？'),
        node('p','','常用格式只需一行空白表头，保留日期、类别、金额和币种。'),
        node('p','','需要重排日期或拼接文字时，选一份脱敏的 CSV 或单页 XLSX。首行写「标准列 → 公司列」，箭头单占一列。下方写 4 到 20 对输入和输出，箭头下方留空。末行只用于验证。'),
        action('查看内置样例',async()=>{
          model.value='示例/公司格式样例.csv';model.dispatchEvent(new Event('input'));
          await inspectFormat(false);
        },'ex-example'));
      remembered.append(inspect);
      const showTools=()=>{if(!inspect.isConnected)remembered.append(inspect)};
      model.addEventListener('input',()=>{formatPin=null;wrap.querySelector('.ex-format-used')?.remove();showTools()});
      async function inspectFormat(importing){
        const file=model.value.trim();
        if(!file)throw new Error('请选择公司表头或脱敏样例，也可以展开下方说明试用内置样例。');
        const plan=await request('expenseFormat',{template:file});
        if(!fresh()||!model.isConnected||file!==model.value.trim())return;
        if(pin&&plan.sample!==pin.hash)throw new Error('保存过的表头已变化，请重新选择并核对新版列名');
        if(importing&&formatPin&&file===formatPin.file&&plan.sample!==formatPin.hash)
          throw new Error('样例已变化，请重新验证公司格式');
        if(importing&&['builtin','reuse'].includes(plan.mode))return plan;
        const state=await request('expenseFormatStatus',{template:file});
        if(!fresh()||!model.isConnected||file!==model.value.trim())return;
        chosen=path.value.trim();template=file;
        stage('公司格式',choose);
        const simple=plan.mode==='builtin';
        const used=plan.mode==='reuse';
        const mode={builtin:'系统表头',reuse:'已启用',new:'新工具',update:'样例有更新',disabled:'已停用',recheck:'环境有更新'}[plan.mode];
        const banner=node('section','ex-proof');
        const title=node('div','ex-title');
        title.append(node('strong','',simple?'可直接使用':'样例验证通过'),node('span','',mode+(simple?'':' · v'+plan.version)));
        banner.append(title,node('div','',base(file)));
        wrap.append(banner);
        if(simple){
          wrap.append(node('p','ex-sub','按表头顺序输出 · '+plan.columns.join(' / ')));
        }else{
          banner.append(node('small','',(plan.checks-1)+' 组样例'+(used?'复验':'校验')+'通过 · 最后 1 组独立核对一致'));
          wrap.append(node('h3','','验证样例 · 输入'),node('p','ex-input-sample',plan.before.map(([k,v])=>k+' '+v).join('　')));
          const table=node('div','ex-compare');
          const line=(values,head=false)=>{
            const tr=node('div',head?'ex-compare-head':'');
            for(const v of values)tr.append(node('span','',v));
            table.append(tr);
          };
          line(['公司列 / 规则','期望','实际'],true);
          plan.columns.forEach((key,i)=>{
            line([key,plan.expected[i],plan.result[i]]);
            table.lastChild.firstChild.append(node('small','',plan.rules[i]));
          });
          wrap.append(table,node('p','ex-sub',used?'已在隔离环境复验。导入时还会检查样例版本。':'只在本账户保存列规则、版本和摘要。未读取报销明细，不保存样例行。'));
        }
        const actions=node('div','ex-format-actions');
        if(simple||used){
          formatPin={file,hash:plan.sample};
          actions.append(action('返回导入',choose,'os-blue ex-accept'));
        }else actions.append(action(plan.mode==='disabled'?'重新启用':'启用此格式',async()=>{
          if(!await confirmDialog('启用公司格式 v'+plan.version+'？',file+'\n只保存列规则、版本和摘要。每次导入仍需你选择文件。','确认启用')||!fresh())return;
          await request('expenseFormatManage',{template:file,action:'approve',proof:plan.proof});
          if(!fresh())return;
          formatPin={file,hash:plan.sample};
          choose();
        },'os-blue ex-approve'));
        const manage=(label,actionName,explanation,version)=>action(label,async()=>{
          if(!await confirmDialog(label+'？',explanation,'确认')||!fresh())return;
          await request('expenseFormatManage',{template:file,action:actionName,tag:state.tag,version});
          if(!fresh())return;
          formatPin=null;
          choose();
          toast(actionName==='rollback'?'已回退。请恢复相应样例，再验证并启用。':label+'成功');
        },'ex-'+actionName);
        if(used){
          const share=node('details','ex-help');
          share.append(node('summary','','导出格式样例'));
          const [label,dest]=field('另存到 ~/agent','公司格式副本.csv','ex-copy-path');
          const saveCopy=action('另存为 CSV',async()=>{
            const target=dest.value.trim();
            if(!target.toLowerCase().endsWith('.csv'))throw new Error('请填写新的 .csv 文件名');
            if(!await confirmDialog('导出格式样例？','~/agent/'+target+'\n包含公司列名和 4 行虚构数据。请在分享前检查列名。不会导出文件路径、票据或原样例行。','新建文件')||!fresh())return;
            await request('expenseFormatManage',{action:'export',template:file,proof:plan.proof,target});
            if(!fresh())return;
            dest.readOnly=true;saveCopy.disabled=true;saveCopy.textContent='已导出';
          },'ex-copy');
          share.append(label,saveCopy);
          wrap.append(share);
        }
        if(state.count){
          if(state.enabled)actions.append(manage('停用 v'+state.version,'disable','此工具将无法用于导出。已生成的工作簿不受影响。'));
          const history=node('details','ex-help');
          history.append(node('summary','','管理已保存版本 · '+state.count));
          for(let n=state.count;n>0;n--){
            const row=node('div','ex-title');
            row.append(node('span','','v'+n+' · 样例摘要 '+state.versions[n-1]));
            if(n===state.version)row.append(node('small','',state.enabled?'已启用':'已停用'));
            else row.append(manage('回退到 v'+n,'rollback','将停用当前版本。需要对应的旧样例重新验证，原件不会被修改。',n));
            history.append(row);
          }
          history.append(manage('删除全部版本','delete','只删除此公司格式的本地转换规则，保留原件和所有导出文件。'));
          wrap.append(history);
        }
        wrap.append(hint,actions);
      }
      const browse=(label,input,kind)=>{
        const slot=node('div','ex-pick');
        const result=node('div','ex-files');
        let ticket=0;
        async function files(dir){
          const current=++ticket;
          const items=await request('ls',{path:dir});
          if(!fresh()||current!==ticket||!slot.isConnected)return;
          result.replaceChildren();
          if(dir)result.append(action('‹  上一级',()=>files(parent(dir))));
          for(const item of items){
            if(!item.dir&&!/\.(csv|xlsx)$/i.test(item.name))continue;
            result.append(action((item.dir?'›  ':'')+item.name,()=>{
              if(item.dir)return files(item.path);
              input.value=item.path;input.dispatchEvent(new Event('input'));result.replaceChildren();input.focus();
            }));
          }
          if(!result.childElementCount)result.append(node('p','','这里没有 CSV 或 XLSX 明细'));
        }
        slot.append(label,action('选择',()=>result.childElementCount?result.replaceChildren():files(''),kind),result);
        return slot;
      };
      if(expenseDraft){
        const old=expenseDraft;
        wrap.append(action('继续核对 · '+base(old.r.path)+(old.ref?' '+draftLabel(old.ref):''),()=>old.edit?edit(old,old.r.rows.find(row=>row.line===old.edit.line)):render(old),'ex-resume'));
      }
      const savedDrafts=node('div','ex-draft-list');
      wrap.append(savedDrafts);
      showDrafts(savedDrafts);
      const modes=node('div','ex-tabs');
      for(const [photo,label] of [[false,'表格明细'],[true,'图片与 PDF']]){
        const tab=action(label,()=>{
          chosen=path.value;template=model.value;
          if(pictures!==photo){pictures=photo;choose()}
        },photo?'ex-images':'ex-sheets');
        tab.setAttribute('aria-pressed',String(photo===pictures));modes.append(tab);
      }
      const saved=node('div');
      powerList(saved,'receipts',item=>{
        if(busy||!fresh())return;
        picked.clear();
        for(const path of item.paths)picked.add(path);
        pictures=true;template=item.template;period=item.period;
        incoming='';powerKey=item.key;choose();
      });
      wrap.append(modes,saved,node('h2','',pictures?'从票据生成报销表':'从明细生成报销表'),
        node('p','ex-sub',pictures?'一次最多 12 份、共 16 页。每页按一笔处理。仅在本机核对，不改原件，不上传或提交。':'选择 ~/agent 下的一份 CSV 或单页 XLSX。仅在本机核对，不改原件，不上传或提交。'),
        pictures?filePicker():browse(source,path,'ex-browse'),browse(format,model,'ex-browse-template'),remembered,
        note,hint);
      if(powerKey&&pictures){
        saved.replaceChildren(node('p','power-note','已恢复清单。请核对文件和表头，再开始识别。'),action('改为重新选择',()=>{powerKey='';choose()}));
      }
      const read=action(pictures?'读取并核对':'只读导入',async()=>{
        const opts={path:path.value.trim(),template:model.value.trim(),period};
        if(pin)opts.expectedHeader=pin.hash;
        if(pictures){
          if(!picked.size)throw new Error('请先选择图片或 PDF');
          delete opts.path;opts.paths=[...picked];
        }else if(!opts.path)throw new Error('请先选择费用明细');
        if(opts.template){
          const formatPlan=await inspectFormat(true);
          if(!formatPlan||!fresh()||!read.isConnected)return;
          opts.expectedHeader=formatPlan.sample;
          if(formatPlan.proof)opts.formatProof=formatPlan.proof;
        }
        const changing=expenseDraft&&!expenseDraft.saved&&opts.path===expenseDraft.input.path&&JSON.stringify(opts.paths)===JSON.stringify(expenseDraft.input.paths)&&opts.template!==expenseDraft.input.template;
        if(changing){
          opts.sourceHash=expenseDraft.r.sourceHash;
          opts.period=expenseDraft.r.period;
        }
        if(!changing&&expenseDraft&&!expenseDraft.saved&&!await confirmDialog('替换正在核对的明细？','将放弃这次核对的改动，原件保持不变。','重新导入'))return;
        if(!fresh())return;
        let r;
        if(pictures){
          const scanOpts=powerKey?{...opts,powerKey}:opts;
          r=await scan(scanOpts,read);
          if(!fresh())return;
          if(r.powerPause){
            powerKey=r.key;
            if(!await powerChoice(r.powerPause,'仍要识别')){
              if(!fresh())return;
              powerKey='';
              hint.textContent='清单已暂存。接电后可从「报销整理」继续。';
              saved.replaceChildren();
              const reopen=action('核对暂存清单',()=>{powerKey=r.key;choose()});
              saved.append(reopen);
              hint.scrollIntoView({block:'nearest'});return;
            }
            if(!fresh())return;
            r=await scan({...scanOpts,powerKey,low:true},read);
          }
          if(powerKey){
            try{await request('powerForget',{kind:'receipts',key:powerKey})}catch{toast('暂存记录需手动移除')}
            powerKey='';
          }
        }else r=await request('expenseReview',opts);
        if(!fresh())return;
        if(changing){
          await update(expenseDraft,{expectedHeader:'',formatProof:'',...opts,revision:r.revision});
          return;
        }
        const data={input:{...opts,period:r.period,revision:r.revision,changes:{}},r,target:join(parent(r.path),'报销表.xlsx'),filter:'all',scroll:0};
        expenseDraft=data;
        render(data);
      },'os-blue ex-import');
      if(formatPin&&formatPin.file===template)remembered.prepend(node('small','ex-format-used','已验证 · 导入前将复核版本'));
      if(period)wrap.append(node('p','ex-sub',(period==='thisWeek'?'本周':period==='lastWeek'?'上周':period)+' · 以账户时区的周一到周日为准，可在核对时更换。'));
      wrap.append(read);
      if(reuse){reuse=false;tap(recall)()}

    }
    function totals(r){
      return Object.entries(r.totals).map(([code,sum])=>code+' '+sum).join('  ·  ')||'暂无可计入的金额';
    }
    async function update(data,change,next){
      const opts={...data.input,...change};
      const r=await request('expenseReview',opts);
      if(!fresh())return;
      data.r=r;data.input=opts;data.saved=null;data.edit=null;
      if(next&&r.pending){
        const todo=r.rows.filter(row=>row.status==='check');
        return edit(data,todo.find(row=>row.line>=next)||todo[0]);
      }
      render(data);
    }
    function evidence(proof){
      const section=node('div','receipt-source');
      const name=proof.path+' · 第 '+proof.page+' 页';
      const status=node('small','','正在读取原件…');
      const zoom=button('',()=>{
        const dialog=node('dialog','receipt-zoom');
        const done=button('关闭原件',()=>dialog.close());
        const large=photo.cloneNode();
        large.onclick=()=>large.classList.toggle('actual');
        const scroll=node('div','receipt-scroll');
        scroll.append(large);dialog.append(done,scroll);
        document.body.append(dialog);
        dialog.onclose=()=>dialog.remove();
        dialog.showModal();
      },'receipt-photo');
      const photo=node('img');
      photo.alt=name;
      zoom.ariaLabel='放大原件 '+name;
      zoom.hidden=true;zoom.append(photo);
      const mode=({ocr:'图片识别',pdf:'PDF 文字',manual:'手动录入'})[proof.method];
      section.append(node('strong','',name),status,zoom);
      if(proof.text){
        const detail=node('details','receipt-text');
        detail.append(node('summary','','查看识别文字'),node('pre','',proof.text));
        section.append(detail);
      }
      const {path,sha,page}=proof;
      request('receiptPreview',{path,sha,page}).then(result=>{
        if(!section.isConnected)return;
        photo.src=result.image;
        zoom.hidden=false;
        status.textContent=mode+' · 点击原件放大';
      }).catch(e=>{status.textContent=e.message;section.classList.add('error')});
      return section;
    }
    function editValues(data,row){
      const values={...row.value};
      if(row.choice==='check'){
        const patch=data.input.changes[row.line]||{};
        for(const key of Object.keys(values))if(Object.hasOwn(patch,key))values[key]=patch[key];
      }
      return values;
    }
    function edit(data,row){
      const r=data.r,id=row.line;
      const details=data.edit?.line===id?data.edit.fields:editValues(data,row);
      data.edit={line:id,fields:details};
      stage(row.receipt?'核对票据 '+id+' / '+r.rows.length:'核对第 '+id+' 行',()=>{data.edit=null;render(data)});
      wrap.append(node('strong','ex-reason',row.reason||'已计入，可按原件修正'));
      const original=node('div','ex-origin');
      if(!row.receipt)original.append(node('strong','',base(r.path)+' · 第 '+id+' 行'));
      const source=(entry)=>{
        if(entry.receipt)return evidence(entry.receipt);
        const block=node('dl');
        r.labels.forEach((label,i)=>block.append(node('dt','',label),node('dd','',entry.source[i]||'空')));
        return block;
      };
      original.append(source(row));
      if(row.similar){
        const compare=node('details');
        compare.append(node('summary','','对照第 '+row.similar+(row.receipt?' 项原件':' 行')),source(r.rows.find(other=>other.line===row.similar)));
        original.append(compare);
      }
      const grid=node('div','ex-fields');
      for(const [key,label] of Object.entries({date:'日期',item:'类别',amount:'金额',currency:'币种',vendor:'商户',number:'发票号码',note:'备注'})){
        const [l,c]=field(label,details[key],'ex-'+key,({amount:'待核对',currency:'如 CNY',date:'YYYY-MM-DD'})[key]||'');
        c.maxLength=256;
        if(key==='amount')c.inputMode='decimal';
        c.oninput=()=>{
          details[key]=c.value;
          const status=wrap.querySelector('.ex-draft-status');
          if(status&&data.ref)status.textContent='有新修改未保存';
        };
        grid.append(l);
      }
      const columns=node('div','ex-columns');
      columns.append(original,grid);
      const commit=choice=>{
        const patch={choice};
        for(const key of Object.keys(details)){
          if(details[key]!==row.value[key]||Object.hasOwn(data.input.changes[id]||{},key))patch[key]=details[key];
        }
        const changes={...data.input.changes,[id]:patch};
        return update(data,{changes},choice==='omit'&&!row.receipt?0:id);
      };
      const actions=node('div','ex-bottom');
      const drop=row.status==='out';
      actions.append(action(drop?'撤销排除':'不计入',()=>commit(drop?'auto':'omit'),'ex-omit'),
        action(row.similar?'分别计入':'确认并继续',()=>commit(row.similar||row.receipt?'keep':'auto'),'os-blue ex-apply'));
      if(row.reason==='不在所选周期')actions.replaceChildren(action('更改归属周期',()=>{data.edit=null;render(data)}));
      if(drop&&row.choice!=='omit'&&row.similar)actions.firstChild.remove();
      if(row.reason.includes('明细有差异'))actions.lastChild.textContent='核对后重查';
      if(row.receipt&&row.status==='out'&&row.choice==='omit')actions.lastChild.remove();
      if(row.receipt&&row.similar&&!drop){
        actions.querySelector('.ex-apply').classList.remove('os-blue');
        const omit=actions.querySelector('.ex-omit');
        omit.textContent='排除这一项';omit.classList.add('os-blue');
        actions.append(omit);
      }
      if(!row.value.amount)grid.querySelector('.ex-amount').parentElement.classList.add('ex-lead');
      wrap.append(columns,draftTools(data),hint,actions);
    }
    function render(data){
      const r=data.r;
      chosen=data.input.path||'';template=data.input.template;
      pictures=!!data.input.paths;
      if(pictures){picked.clear();for(const path of data.input.paths)picked.add(path)}
      stage('报销整理',choose);
      const heading=node('div','ex-title');
      heading.append(node('strong','',pictures?data.input.paths.length+' 份文件 · '+r.rows.length+' 页':base(r.path)),action('更换明细或模板',choose,'ex-change'));
      const months=node('select','ex-month');
      months.ariaLabel='归属周期';
      months.append(new Option('全部日期',''));
      for(const [i,week] of r.weeks.entries())months.append(new Option((i?'上周':'本周')+' · '+week,week));
      const periods=new Set(r.rows.map(row=>row.value.date.slice(0,7)).filter(Boolean));
      for(const row of r.rows)if(row.week&&!r.weeks.includes(row.week))periods.add(row.week);
      if(r.period&&!r.weeks.includes(r.period))periods.add(r.period);
      for(const month of [...periods].sort().reverse())months.append(new Option(month,month));
      months.value=r.period;
      months.onchange=tap(async()=>{
        if(busy){months.value=r.period;return}
        busy=true;
        try{data.scroll=0;data.filter='all';await update(data,{period:months.value})}
        catch(e){months.value=r.period;hint.textContent=e.message;hint.scrollIntoView({block:'nearest'})}
        finally{busy=false}
      });
      const summary=node('div','ex-total');
      const captionLine=node('div','ex-title');
      captionLine.append(node('span','','已计入 '+r.count+' / '+r.rows.length+' 笔'),months);
      summary.append(captionLine,node('strong','ex-money',totals(r)));
      if(pictures)summary.append(node('small','ex-disclaimer','识别结果可能有误。确认后才计入合计。'));
      if(r.pending)summary.append(action('核对剩余 '+r.pending+' 笔',()=>{
        data.scroll=content.scrollTop;edit(data,r.rows.find(row=>row.status==='check'));
      },'os-blue ex-next'));
      const tabs=node('div','ex-tabs'),rows=node('div','ex-rows');
      const choices={all:'全部 '+r.rows.length,check:'待核对 '+r.pending,out:'已排除 '+r.excluded};
      if(!r.rows.some(row=>row.status===data.filter))data.filter='all';
      for(const [key,label] of Object.entries(choices)){
        const tab=action(label,()=>{data.filter=key;data.scroll=0;render(data)},'ex-tab-'+key);
        tab.setAttribute('aria-pressed',String(data.filter===key));
        tabs.append(tab);
      }
      for(const row of r.rows){
        if(data.filter!=='all'&&data.filter!==row.status)continue;
        const v=row.value;
        const item=action('',()=>{data.scroll=content.scrollTop;edit(data,row)},'ex-row');
        item.dataset.line=row.line;item.dataset.status=row.status;
        const title=node('div','ex-title'),sub=node('div','ex-title');
        title.append(node('strong','',v.item||'缺少类别'),node('strong','',(v.currency+' '+(v.amount||'待填金额')).trim()));
        sub.append(node('span','',v.date||'缺少日期'),node('span','ex-state',({ok:'已计入',check:'待核对',out:'已排除'})[row.status]));
        item.append(title,sub);
        if(row.receipt)item.append(node('small','ex-filename',base(row.receipt.path)+' · 第 '+row.receipt.page+' 页'));
        if(row.reason&&row.reason!=='已对照原件确认')item.append(node('small','',row.reason));
        rows.append(item);
      }
      const [dest,target]=field('另存到 ~/agent',data.target,'ex-target');
      target.oninput=()=>{data.target=target.value;data.saved=null};
      const saveFile=action('生成报销表',async()=>{
        const targetPath=target.value.trim();
        if(!targetPath.toLowerCase().endsWith('.xlsx'))throw new Error('请填写以 .xlsx 结尾的文件名');
        if(!await confirmDialog('确认新建报销表？','~/agent/'+targetPath+'\n'+r.count+' 笔 · '+totals(r)+'\n包含原始字段和排除依据。仅在本机保存。','新建文件'))return;
        if(!fresh())return;
        const args={...data.input,target:targetPath};
        const result=await piEffect('expenses',args,()=>request('expenseExport',args));
        data.saved=result;
        if(fresh()){render(data);wrap.querySelector('.ex-open').scrollIntoView({block:'nearest'})}
      },'os-blue ex-create');
      saveFile.disabled=!!r.pending||!r.count;
      wrap.append(heading);
      if(r.program)wrap.append(node('p','ex-format-used','公司格式 v'+r.program.version+' · 样例复验通过'));
      wrap.append(summary);
      if(!data.saved||data.ref)wrap.append(draftTools(data));
      wrap.append(tabs,rows,node('p','ex-sub','输出列 · '+r.columns.join(' / ')),dest,hint);
      if(data.saved){
        const done=data.saved;
        wrap.append(action('打开 '+base(done.target),()=>open(done.target,1,()=>expenses(),'返回核对'),'os-blue ex-open'));
        target.readOnly=true;
        wrap.append(action('另存一份',()=>{data.saved=null;data.target='';render(data)},'ex-again'));
        if(r.template){
          const remember=action(r.program?'下次用这个格式':'记住公司表头',async()=>{
            if(!await confirmDialog(r.program?'下次复用这份格式？':'下次复用这份表头？',r.template+' · 仅本账户保存路径和校验值。不会保存明细、金额或读取许可。','记住表头'))return;
            await request('expenseRemember',{template:r.template,hash:r.templateHash});
            remember.textContent=r.program?'已记住格式':'已记住表头';remember.disabled=true;
          },'ex-remember');
          wrap.append(remember);
        }
      }else wrap.append(saveFile);
      wrap.append(node('p','ex-sub','只生成新文件，不改原件，不上传或提交。退出桌面后只保留手动保存的草稿，导出后可单独删除。'));
      content.scrollTop=data.scroll;
    }
    if(!history&&expenseDraft&&!initial&&!period&&!reuse&&!pictures){
      const draft=expenseDraft;
      if(draft.edit)edit(draft,draft.r.rows.find(row=>row.line===draft.edit.line));
      else render(draft);
    }else choose();
    return true;
  }
