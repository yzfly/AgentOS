"""Personal workspace and agent discovery. Run only after dropping login privileges."""
import hashlib,json,os,tempfile
from pathlib import Path
SKILL=Path('/etc/agentos/skel/.freehand/skills/agentos/SKILL.md')
OLD='5416d0eb33a9fff6e1d22c890662e9e08fffb49ff19a650756eb2b96fae688b3'
# Only refresh unedited copies from known releases on first login after an upgrade.
PREVIOUS_SKILLS={'55667f2c1ffaadbd23b6edbba4d8e470d8483a3c00fa2c1653c5686f6c620a2b',
                 'bdf7e822135fd0197307eb690fc2d1008968b5b0e3ecbf66ec110b65696cdd73',
                 'e8f20a7f428da959639052e2555f0ea83e583d2cf702c28cdea685fc63b79c57',
'6c3741cd3e0851c8de79b2fcf41ab74964eaaf8941a36bc9da71bdf2e2da19ef',
'f86b31a9e78fbfd9456d56c869d8c70dff40cb4d1eb1cbd6588ad453bd9970d0',
'db79b4d2ec29d8d95b84b6c0bbe8fb6e04e9900ec98afb1eed39aba575fae120',
                 '394edf59280dd5d0030ee6302eaa4fd3a6fea310f32f371dfc1bd2b11852f5c4',
                 '54db921f60c92bf6c1aaf0eba4815a63d651d80ec050794d55309d99c44b0e76',
'b4183ef22f900ce59022c6b6f5d88f1bc7e7fba38b483dbb6a75555be675e34f',
'daf781ad311ff5b46f2a2dfa2bf281288986fc8e2a41c77d47c366d0b5c686fb',
'c3a02feb3814f6914917a49edd3b7f99418f29a6b2880ae3a20a7fb9cffd03fc',
                 'cd8c710b7f0045ab2d45091b684aeba1809b67f8a11a74249cec2fe7a0bffbcc',
                 'f6cddc3f655ab30979397fe6ebe58a471447f9fd247140992b86228e5dfc6663',
                 '74899ec47662a60f04ba53710fc3d5c4ef02c22affa11534ad8f7a3793e3bd98',
                 '6ec2d97c6dce13bcc7ba78ac8912d63c5e2fdb505589fccf3f9204fd893dc0f8',
                 '6226f8410754390655e980e3a21647b1be3cea1697c12634b395b8dc0344d364',
                 'a37d8e63554231363c47b0bd497ad1f5f3e569a30d3304946288c04aa7ad5f03',
                 '128457f27d90154d2af458ec78af6b445ce45bfdd27cc4b9804dcfb20dbdae89',
                 '6665255ed6c724d84dd9e8c11a8e0ea80b9052656caa3d309173aa62d74f5d29',
                 '146890af38c8d8b3a0b91c818ab6a603d652730f687418ac53b42680767c8037',
                 '77be9d1539a274ca0d23900ad1f52d6cb90ad0f1de8f52bf40b3a099aa91c859',
                 'd24571fd592f7a1f416bd243b0052e14b7e025785837fb9e4a41f32501ac42fc',
                 '771c0506865d1e03f92e58505b218f78895847c5d5a6f334ae09cbed78e947a4',
                 '41ad6c797b70025c24f7af6fbc8df4d7ef9f633d5cf7ac18570cb3c36880fae9',
                 'f3094b0bd345df2240a29dbc98414e1bb003e92a451aef3ed99b513fa97baf37',
                 '98a55d2718a94597b2809bb1f158eb9b9c95731165f601f693f7a1fe2edd23e9'}
PREVIOUS_GUIDES={'120f67e6a6f2d82c64b4f0e7d6bd09ee9425978ed89bbd91e4f91b495aa8730a',
                 '0de57d2220eff87a02585f2ec086983192098065f30068dc51221a9e202e6fd0',
                 '4ae97f6ca4f4a60b656080fceb58af04ff11f9fc87dceabf8e7749b94854fa88',
'85d054fe40a33dc4bc878b7ed371476274c9d52e3625eb743aecc952ba383401',
'4b99e52980332513b7408b8253dca21c37b281d039aba3d5d97e1a365a099446',
'314ff0f3df3b60b939de27597a45979229b3822542e6a5048596f5b4bc73b860',
                 'bbf458dbaaa3a402fcc875cf2ce238fbb10e3cedeee2b198428fdb6d27e7289b',
                 'c7968c351a3336883725905dfe23743f9f83802d0fd839b1d3f6ec1fdb6c58ae',
'c4cab2378eafe62d272c978357ba08f629b365f93203d5a351bf78b715d4be63',
'55be451c813833c911fb409e21cd182c2a68ff8529281d9ae7b0b53774aa8e5e',
'fd385aba97b79b0e59ff1aa9aee8a3f772f788abcf2b11ff4fdb058d87b4c34b',
                 '3478bbe69e108a4e3dc8ea50b3c9b507c99d40710fec361b2478dbed7be40dae',
                 '2f2de38e4ae982120128bdb397b0aab7af7f56a6cac27be81ff449cb7302cc30',
                 '405012aec51cdcf988e0dfc73b59932cc1ff72e308ac4385dd387d41e9120418',
                 'fdafa1bead5f630b4e209c052d3576e7ccdca6e47bec2332fab90a649ae63e47',
                 'afce61411d685daffebcef70a868cd2bd7dd92d0356c530f21fbe56c42a070cc',
                 '4f18a086eda0bf54b062f40a4794fcb51f127dd9e3712ff98a87bfe08e540e97',
                 '5d1eb7eb30f0d81d661c71a7195c7b5c5017a8c5f036a33c7143101e177b7df6',
                 '733159bb9df601cdf8dcf735cd4ac0a9fc4fbd6dede0e0b4975237e4598521bf',
                 'eebea5cafe8b18a725c9665291ec3910d838f2d59beeb4920884de3e8cb498c4',
                 'fcf569ce43b4737097d3c512ba72e286653c8356de229d901bfcbb14f82ebb72',
                 '208bc4fbcaaf44068ab051dbc2c811893cb968032e3d466616e0bdd4c55e8bc9',
                 '40078a4c1659985ca7121dd708c13e6af6930731a2e2f810b482101d2ca74848',
                 'bb19bd7dbb0642d3b9939f93ef8ca49e86eb0defc0a7f96cc428bc539e087719',
                 '5172310fef23fd3f5ff75ca84b3415333c014a5ed839db69bad60ce95df2fac5',
                 '33d9095a71f01946be9b454980ed7ce3e1aba0cbcd1f1d90dd0b9ddec417cc77'}
HELP=Path('/etc/agentos/skel/Desk/使用指南.md')
GUIDE="""# AgentOS
Use the agentos skill for operating this desktop. Read it with `agentos skill` when needed.
Keep work under ~/agent. Discover actions with agentos capabilities and hardware with agentos device.
Read live state using agentos control state followed by agentos result TICKET. Check results before claiming success.
Respect user consent, private files, and account boundaries. Interactive shell is Zsh. Use explicit bash for Bash scripts.
"""

def directory(home,rel):
    base=home
    for folder in Path(rel).parts:
        base=base/folder
        if base.is_symlink():raise ValueError(folder)
        base.mkdir(mode=0o700,exist_ok=True)
    return base

def update(path,data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        f.write(data)
    os.replace(f.name,path)

def migrate(home):
    old=str(home/'Desk')
    new=str(home/'agent')
    def replace(path):
        if not path.is_symlink() and path.is_file() and path.stat().st_size<4*1024**2:
            raw=path.read_bytes()
            obj=json.loads(raw)
            if path.name=='workbench-state.json':
                ui=obj['ui']
                if ui.get('freehand.cwd')==old:ui['freehand.cwd']=new
                if 'freehand.drafts' in ui:
                    drafts=json.loads(ui['freehand.drafts'])
                    if 'new:'+old in drafts and 'new:'+new not in drafts:
                        drafts['new:'+new]=drafts.pop('new:'+old)
                        ui['freehand.drafts']=json.dumps(drafts,ensure_ascii=False)
                obj['revisions']={k.replace('new:'+old+'\x1f','new:'+new+'\x1f'):v for k,v in obj.get('revisions',{}).items()}
            else:
                for key in ('cwd','project','workdir'):
                    if obj.get(key)==old:obj[key]=new
            if obj!=json.loads(raw):update(path,json.dumps(obj,ensure_ascii=False).encode())
    root=directory(home,'.freehand')
    sessions=directory(home,'.freehand/sessions')
    files=[root/'workbench-state.json']
    for d in sessions.iterdir():
        if not d.is_symlink() and d.is_dir():files.extend([d/'config.json',d/'session.json'])
    for path in files:
        try:replace(path)
        except (ValueError,KeyError,OSError,TypeError,AttributeError):continue

def prepare(home):
    old=home/'Desk'
    work=home/'agent'
    if not os.path.lexists(work) and not old.is_symlink() and old.is_dir():
        old.rename(work)
        old.symlink_to('agent')
        try:migrate(home)
        except (OSError,ValueError):pass
    directory(home,'agent')
    guide=work/HELP.name
    try:
        if (not guide.is_symlink() and guide.is_file() and guide.stat().st_size<65536
                and hashlib.sha256(guide.read_bytes()).hexdigest() in PREVIOUS_GUIDES):
            update(guide,HELP.read_bytes())
    except OSError:pass
    for rel in ('.freehand/AGENTS.md','.codex/AGENTS.md','.claude/CLAUDE.md','.pi/agent/AGENTS.md',
                '.freehand/skills/agentos/SKILL.md','.agents/skills/agentos','.claude/skills/agentos','.zshrc'):
        try:
            target=home/rel
            directory(home,Path(rel).parent)
            if os.path.lexists(target):
                if (target.name=='SKILL.md' and not target.is_symlink() and target.is_file()
                        and target.stat().st_size<65536 and hashlib.sha256(target.read_bytes()).hexdigest() in (*PREVIOUS_SKILLS,OLD,"f10f35740fb9272db23b47555ea4371d4928c46c8140473e7a6f68de16a08185","85215529577c20944b5aea83ad4afe53dc7b2503f51a84ab021149f39f3558ca","0b5748e13acf362f9855b10c536f87c90e938171825affcc50d6c959091cbd9f","a035b92024fee894a2b370501488bb2f9c28333d2519126c28046cb250817f26","b95da8dc90fcad0bdaddcea359a1d111a4114a665bc691893c92dfcf6475b39e")):
                    update(target,SKILL.read_bytes())
                continue
            if target.name=='agentos':target.symlink_to(SKILL.parent)
            else:
                data=(Path(__file__).with_name('zshrc').read_bytes() if rel=='.zshrc' else
                      SKILL.read_bytes() if target.name=='SKILL.md' else GUIDE.encode())
                with target.open('xb') as f:f.write(data)
        except (OSError,ValueError):continue
    return work
