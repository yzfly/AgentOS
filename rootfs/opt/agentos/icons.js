  // Original AgentOS pictograms. One grid for sidebar glyphs, launcher and store.
  const tileArt=(()=>{
    const p=(d,c='currentColor')=>'<path fill="'+c+'" d="'+d+'"/>';
    const l=(d,c='currentColor',w=3.5)=>'<path d="'+d+'" fill="none" stroke="'+c+'" stroke-width="'+w+'" stroke-linejoin="round" stroke-linecap="round"/>';
    const dot=(x,y,r,c='currentColor')=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+c+'"/>';
    const rect=(x,y,w,h,r,c='currentColor')=>'<rect x="'+x+'" y="'+y+'" width="'+w+'" height="'+h+'" rx="'+r+'" fill="'+c+'"/>';
    const W='#fff',ice='#9ce5ff',mint='#7de9cf',sun='#ffbd48',coral='#ff6d69';
    const blue='#3063ed',sea='#078f82',rose='#ed4870',violet='#7952df',ink='#293d61',orange='#f37935',red='#e74047',sky='#178be8';
    const page=p('M12 10Q12 6 16 6H29L39 16V38Q39 42 35 42H12Q8 42 8 38V10Q8 6 12 6Z');
    const fold=p('M28 6V14Q28 17 31 17H40Z','#ffffff88');
    const note=page+fold+l('M16 24H31M16 31H26',W,3.2);
    const table=page+fold+l('M15 21H32V34H15ZM15 27H32M22 21V34',W,2.6);
    const mail=rect(4,10,40,29,7)+l('M9 16L21 25Q24 27 27 25L39 16',W);
    const plane=p('M5 21 40 6Q44 4 43 9L36 39Q35 44 31 41L20 32 14 38 13 29 5 26Q0 24 5 21Z')+p('M13 29 36 13 20 32 14 38Z','#ffffffab');
    const lens=l('M31 31L41 41','currentColor',6)+dot(20,20,16)+dot(20,20,10,W);
    const branch=l('M13 11V37M35 11Q35 25 13 25','currentColor',4)+dot(13,11,6)+dot(13,37,6)+dot(35,11,6);
    const brush=p('M10 21 24 10 38 24 27 38 5 43Z')+l('M7 41 20 28',W,3)+dot(21,27,4,W)+p('M26 8 32 2 46 16 40 22Z',sun);
    const play=p('M20 15Q18 14 18 17V31Q18 34 21 32L33 25Q35 24 33 22Z',W);
    const code=l('M14 14 4 24 14 34M34 14 44 24 34 34M28 8 20 40','currentColor',4.8);
    const tick=l('M16 24 22 30 33 18',W,4);
    const art={
      files:[blue,p('M3 14Q3 8 9 8H18L24 14H39Q45 14 45 20V32H3Z','#70c6fd')+rect(7,16,34,16,3,W)+p('M3 22Q3 19 7 19H41Q45 19 45 22V34Q45 40 39 40H9Q3 40 3 34Z')+l('M30 26H37',W,2.8)],
      web:[sky,dot(24,24,20)+p('M36 11 27 27 20 20Z',W)+p('M12 37 20 20 27 27Z',ice)+dot(24,24,2.5,blue)],
      doc:[blue,note+ l('M28 36 42 22',sun,6)],
      media:[rose,dot(24,24,20)+play],
      code:[ink,rect(3,6,42,36,9)+l('M13 17 20 24 13 31',mint,4)+l('M25 31H35',W,3.5)],
      store:[violet,l('M15 20V15A9 9 0 0 1 33 15V20','currentColor',4)+p('M6 18Q6 15 10 15H38Q42 15 42 18L44 36Q44 42 38 42H10Q4 42 4 36Z')+p('M24 18Q25 27 35 28Q25 29 24 39Q23 29 13 28Q23 27 24 18Z',W)],
      vpn:[sea,p('M6 11 24 4 42 11V22Q42 36 24 44Q6 36 6 22Z')+tick],
      screen:[ink,l('M6 15H42M6 33H42','currentColor',4)+dot(17,15,8,blue)+dot(31,33,8,sky)+dot(17,15,3,W)+dot(31,33,3,W)],
      galculator:[ink,rect(7,3,34,42,8)+rect(13,9,22,8,2,ice)+l('M13 26H21M17 22V30M13 36H21M28 25H35',W,2.5)+dot(32,36,5,sun)],
      geany:[violet,code],
      'android-work':[blue,rect(6,4,34,40,8)+l('M14 16H31M14 24H24',W,3.2)+l('M26 36 41 21',sun,6)+p('M23 34 28 39 21 41Z',ink)],
      'android-personal':[sea,rect(6,4,34,40,8)+l('M14 16H31M14 24H22',W,3.2)+p('M21 36Q23 22 44 23Q44 43 25 41Z',mint)+l('M22 41 35 31',sea,2.5)],
      'android-reader':[violet,p('M3 9Q13 5 22 12V42Q12 35 3 38Z')+p('M45 9Q35 5 26 12V42Q36 35 45 38Z','#a492fb')+p('M31 5H39V23L35 20L31 23Z',sun)],
      'libreoffice-writer':[sky,note],
      'libreoffice-calc':[sea,table],
      'libreoffice-impress':[orange,rect(5,7,38,28,5)+l('M24 34V41M16 41H32')+l('M14 26V21M24 26V14M34 26V18',W,4)],
      firefox:[orange,dot(24,24,19,violet)+p('M9 8Q8 29 29 17Q28 23 24 26Q40 23 37 7C54 35 29 50 12 39Q-1 29 9 8Z')+p('M6 20Q12 37 32 30Q18 46 6 29Z',sun)],
      gimp:[ink,p('M23 4C-1 4-4 42 20 44Q30 44 27 36Q23 29 34 30C52 31 43 4 23 4Z')+dot(13,23,4,sun)+dot(23,14,4,coral)+dot(33,20,4,mint)],
      inkscape:[ink,brush],krita:[rose,dot(23,25,19,ice)+brush],
      vlc:[orange,p('M4 42 21 6Q24 1 27 6L44 42Z')+l('M17 17H31M11 29H37',W,4)+l('M5 42H43','currentColor',4)],
      audacity:[blue,l('M6 31V22A18 18 0 0 1 42 22V31','currentColor',4.5)+rect(4,23,8,13,3)+rect(36,23,8,13,3)+l('M18 28V35M24 18V40M30 24V33',orange,3.5)],
      evince:[red,page+fold+l('M14 34Q26 12 23 23T32 34L15 27',W,3)],
      thunderbird:[blue,mail+p('M4 10 20 14 11 19Z',ice)],'telegram-desktop':[sky,plane],
      'tencent-docs':[blue,note+dot(36,35,9,sea)+l('M32 35 35 38 40 32',W,2.5)],
      kdocs:[red,page+fold+l('M14 23 19 34 24 26 29 34 34 23',W,3)],
      feishu:[blue,plane+p('M7 30 15 43 23 36Z',mint)],
      yuque:[sea,p('M3 9 34 14 44 7 41 27 24 42 21 31Z')+p('M3 9 31 22 25 28Z',mint)],
      bilibili:[rose,rect(4,13,40,28,7)+l('M14 6 21 14M34 6 27 14')+l('M16 23V30M32 23V30',W,4)],
      netease:[red,dot(24,24,20)+dot(20,29,6,W)+l('M24 29V14L32 17',W,4)],
      qqmail:[orange,mail+dot(38,12,7,blue)],baidu:[blue,lens+dot(20,20,4,sky)],
      amap:[blue,p('M5 20 44 4 29 43 21 28Z')+p('M21 28 44 4 29 43Z',mint)],
      zhihu:[sky,rect(4,6,40,31,7)+p('M12 35V44L25 35Z')+l('M18 17C21 10 34 15 28 21L24 24M24 30V30.1',W,4)],
      gitee:[red,branch],github:[ink,branch],vscode:[sky,code],
      notion:[ink,page+fold+l('M16 34V22L30 34V22',W)],'google-docs':[blue,note],
      'google-sheets':['#15965f',table],gmail:[red,mail+p('M4 15 12 21V39Q4 39 4 32Z',blue)],
      google:[blue,lens+dot(20,20,6,sun)],youtube:[red,rect(3,9,42,30,9)+play],
      photopea:[sea,dot(24,24,19)+dot(24,24,13,mint)+dot(24,24,7)],
      excalidraw:[violet,brush],deepl:[ink,dot(12,24,6)+dot(35,12,6)+dot(35,36,6)+l('M35 12 12 24 35 36')]
    };
    const sources=new Map();
    return (key,compact=false)=>{
      const id=key+(compact?'-glyph':'');
      if(!sources.has(id)){
        const [tone,shape]=art[key];
        const body=compact?shape:rect(0,0,64,64,16,W)+'<g transform="translate(8 8)">'+shape+'</g>';
        const svg='<svg xmlns="http://www.w3.org/2000/svg" color="'+tone+'" viewBox="0 0 '+(compact?'48 48':'64 64')+'">'+body+'</svg>';
        sources.set(id,'data:image/svg+xml;base64,'+btoa(svg));
      }
      const image=node('img','os-tile');image.src=sources.get(id);image.alt='';image.draggable=false;return image;
    };
  })();
