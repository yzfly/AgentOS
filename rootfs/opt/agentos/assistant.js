  // The small mark uses a wider eye cut and a flat shell. No model content enters the SVG.
  const assistantLabels={idle:'智能助手',listening:'正在聆听',speaking:'正在朗读',working:'正在处理',done:'已完成',error:'未完成',stopping:'正在停止'};
  const assistantSources=new Map();
  let assistantState='idle',assistantTimer,assistantResult='',assistantSession;
  function setFace(face,small){
    const key=assistantState+(small?'-small':'');
    if(!assistantSources.has(key)){
      const source=small?'__COMPANION_SMALL__':'__COMPANION__';
      const colors={listening:'#ee4860',working:'#426bff',speaking:'#7844ea',done:'#00857f',error:'#db552b',stopping:'#64748b'};
      let svg=atob(source);
      if(colors[assistantState]){
        svg=svg.replace(small?'#00978e':'url(#dot)',colors[assistantState]);
      }
      assistantSources.set(key,'data:image/svg+xml;base64,'+btoa(svg));
    }
    face.src=assistantSources.get(key);
    face.alt='';
    face.title=assistantLabels[assistantState];
    face.dataset.state=assistantState;
  }
  function assistantFace(small=false){
    const face=node('img','os-face');
    if(small)face.width=face.height=28;
    setFace(face,small);
    return face;
  }
  function paintAssistant(next){
    if(next===assistantState)return;
    assistantState=next;
    for(const face of document.querySelectorAll('.os-face'))setFace(face,!!face.closest('#side'));
    const label=document.querySelector('#side .logo strong');
    if(label)label.textContent=assistantLabels[next];
  }
