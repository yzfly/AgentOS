"""Small privileged login broker. The greeter and desktop always run unprivileged."""
import ctypes, grp, hmac, json, os, pwd, re, secrets, shutil, subprocess as sp, sys, time
from pathlib import Path
BASE=Path('/opt/agentos')
STATE=Path('/run/agentos')
ENV=dict(PATH='/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin',DISPLAY=':0',LANG='C.UTF-8')
def accounts():
    return [u.pw_name for u in pwd.getpwall() if 1000<=u.pw_uid<60000 and u.pw_dir=='/home/'+u.pw_name and u.pw_shell in ('/bin/bash','/bin/zsh')]

def authenticate(action, name, password):
    import crypt, spwd
    if not re.fullmatch(r'[a-z][a-z0-9_-]{0,23}',name):
        raise ValueError('账号以小写字母开头，可含数字、短横线和下划线')
    if not 8<=len(password)<=128 or any(x in password for x in '\0\r\n'):
        raise ValueError('密码长度为 8 至 128 个字符')
    if action=='login':
        if name in accounts():
            hashed=spwd.getspnam(name).sp_pwdp
            if hashed.startswith('$6$') and hmac.compare_digest(crypt.crypt(password,hashed) or '',hashed):
                return name
        time.sleep(2)
        raise ValueError('账号或密码不正确')
    if action!='create' or name in {i.pw_name for i in pwd.getpwall()} or name in {g.gr_name for g in grp.getgrall()}:
        raise ValueError('账号不可用，请换一个名字')
    if len(accounts())>=64: raise ValueError('本机账号已满')
    return create_account(name,password)

def create_account(name,password):
    import crypt
    home=Path('/home')/name
    if os.path.lexists(home): raise ValueError('同名目录已存在')
    sp.run(['adduser','-D','-H','-s','/bin/zsh' if os.access('/bin/zsh',os.X_OK) else '/bin/bash',name],check=True)
    try:
        shutil.copytree('/etc/agentos/skel',home)
        (home/'Desk').rename(home/'agent')
        home.chmod(0o700)
        u=pwd.getpwnam(name)
        for f in [home,*home.rglob('*')]: os.chown(f,u.pw_uid,u.pw_gid)
        if password is None:return name  # adduser -D keeps the trial account locked
        encrypted=crypt.crypt(password,crypt.mksalt(crypt.METHOD_SHA512,rounds=60000))
        if not encrypted or not encrypted.startswith('$6$'): raise ValueError('无法保存密码')
        sp.run(['chpasswd','-e'],input=(name+':'+encrypted+'\n').encode(),check=True)
    except Exception:
        if home.exists(): shutil.rmtree(home)
        sp.run(['deluser',name])
        raise
    os.sync()
    return name

def access_options():
    if not (STATE/'chat-shared').is_file():return None
    import chat_access
    if not chat_access.available():return None
    users=[pwd.getpwnam(name) for name in accounts()]
    owner=next((u.pw_name for u in users if u.pw_uid==1000),None)
    return dict(owner=owner,allowed=[u.pw_name for u in users if chat_access.permitted(u)])

def authorize(req):
    import chat_access
    details=access_options()
    if not details or not details['owner']:raise ValueError('机主账户暂不可用')
    if type(req.get('allow'))!=bool or not isinstance(req.get('ownerKey'),str):
        raise ValueError('请选择授权操作并输入机主密码')
    try:authenticate('login',details['owner'],req['ownerKey'])
    except ValueError:raise ValueError('机主密码不正确，请重试')

def request(req):
    if not (STATE/'chat-shared').is_file():
        if req.get('allow') or req.get('action')=='access':raise ValueError('当前未开启共享')
        return authenticate(req['action'],req['name'],req['password'])
    import chat_access
    action=req['action']
    if action=='access':
        if req['name'] not in accounts():raise ValueError('本机账户不存在')
        authorize(req)
        user=pwd.getpwnam(req['name'])
        chat_access.change(user,req['allow'])
        print('AgentOS | personal model permission',user.pw_uid,req['allow'],flush=True)
        return None
    grant=action=='create' and req.get('allow') is True
    if grant:authorize(req)
    name=authenticate(action,req['name'],req['password'])
    if grant:
        try:chat_access.change(pwd.getpwnam(name),True)
        except (OSError,ValueError):raise ValueError('用户已创建，授权未完成，请回到登录页管理权限')
    return name

def session_groups(gate):
    if gate:return []
    groups=[grp.getgrnam('audio').gr_gid]
    # Never give the greeter, user-created groups, or the whole video group device access.
    try:render=grp.getgrnam('render').gr_gid
    except KeyError:return groups
    if 0<render<1000 and render not in groups:groups.append(render)
    return groups

def child(name,console=False):
    # This process is PID 1 of a fresh namespace. Exiting terminates all descendants.
    u=pwd.getpwnam(name)
    gate=name=='nobody'
    run=Path('/run/user')/str(u.pw_uid)
    def mount(*args): sp.run(['mount',*args],check=True)
    if not console:mount('--bind','/tmp/.X11-unix','/run/agentos-x')
    mount('-t','tmpfs','-o','mode=1777,nosuid,nodev','tmpfs','/tmp')
    if not console:
        Path('/tmp/.X11-unix').mkdir()
        mount('--bind','/run/agentos-x','/tmp/.X11-unix')
    else:
        import fcntl,termios
        ENV.pop('DISPLAY',None)
        os.setsid()
        fcntl.ioctl(0,termios.TIOCSCTTY,1)
        os.tcsetpgrp(0,os.getpgrp())
    mount('-t','tmpfs','-o','mode=1777,nosuid,nodev','tmpfs','/dev/shm')
    if not gate and (BASE/'hardwared.py').is_file():
        sp.Popen(['/usr/bin/python3','-I','-u',str(BASE/'hardwared.py'),str(u.pw_uid)],env=ENV,stdin=sp.DEVNULL,stdout=sp.DEVNULL if console else None)
    os.setgroups(session_groups(gate))
    os.setgid(u.pw_gid)
    os.setuid(u.pw_uid)
    if ctypes.CDLL(None).prctl(38,1,0,0,0)!=0: raise RuntimeError('no_new_privs failed')
    home=run if gate else Path(u.pw_dir)
    os.chdir(home)
    env=dict(ENV,HOME=str(home),USER=name,LOGNAME=name,XDG_RUNTIME_DIR=str(run),
             XAUTHORITY=str(run/'Xauthority'),NO_AT_BRIDGE='1')
    if gate:
        os.execve('/usr/bin/python3',['python3','-u',str(BASE/'welcome.py')],env)
    sys.path.insert(0,str(BASE))
    import network
    os.environ.update(env)
    import agent_home
    os.chdir(agent_home.prepare(home))
    env.update(PWD=os.getcwd(),AGENTOS_WORKSPACE=os.getcwd(),SHELL=u.pw_shell if os.access(u.pw_shell,os.X_OK) else '/bin/bash',
               PATH=env['PATH']+':'+str(home/'.local/bin'))
    print('AgentOS | workspace',Path.cwd().name,env['SHELL'],flush=True)
    import localtime_config
    env['TZ']=localtime_config.current()
    network.apply(env)
    if console:
        env.pop('XAUTHORITY',None)
        env.update(TERM='xterm-256color',AGENTOS_HEADLESS='1')
        if any(Path('/dev/snd').glob('controlC*')) and shutil.which('pulseaudio',path=env['PATH']):
            try:
                sp.run(['pulseaudio','--start','--exit-idle-time=-1','--log-target=stderr'],env=env,
                       stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=6,check=True)
            except (OSError,sp.SubprocessError):print('AgentOS | audio service unavailable',flush=True)
        print('AgentOS | Console ready.  agentos --help   agentos chat   agentos call   exit',flush=True)
        os.execve(env['SHELL'],[env['SHELL'],'-i'],env)
    os.execve('/usr/bin/dbus-run-session',['dbus-run-session','--',str(BASE/'start')],env)

def screen(name):
    u=pwd.getpwnam(name)
    run=Path('/run/user')/str(u.pw_uid)
    if run.exists(): shutil.rmtree(run)
    run.mkdir(mode=0o700,parents=True)
    run.parent.chmod(0o755)
    Path('/run/agentos-x').mkdir(exist_ok=True)
    auth=STATE/'auth'
    auth.unlink(missing_ok=True)
    auth.touch(mode=0o600)
    env=dict(ENV,XAUTHORITY=str(auth))
    sp.run(['xauth','-f',str(auth),'add',':0','.',secrets.token_hex(16)],check=True,env=env)
    shutil.copyfile(auth,run/'Xauthority')
    for path in [run,run/'Xauthority']:os.chown(path,u.pw_uid,u.pw_gid)
    with open('/run/x.log','wb') as log:
        sys.path.insert(0,str(BASE))
        import graphics
        soft=graphics.safe_mode() or not graphics.has_device()
        flag=STATE/'software'
        def display(fallback):
            flags=['-config',str(BASE/'software-xorg.conf')] if fallback else []
            if fallback:flag.touch(mode=0o644)
            else:flag.unlink(missing_ok=True)
            return sp.Popen(['/usr/libexec/Xorg',':0','vt1','-nolisten','tcp','-noreset','-auth',str(auth),
                             '-logfile','/run/Xorg.log',*flags],stdout=log,stderr=log,env=env)
        x=display(soft)
    try:
        for _ in range(180):
            if sp.call(['xset','q'],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL)==0:break
            if x.poll()!=None:
                if soft:raise RuntimeError('X failed')
                soft=True
                print('AgentOS | retrying display in software mode',flush=True)
                with open('/run/x.log','ab') as log:x=display(True)
            time.sleep(.25)
        else:raise RuntimeError('X timeout')
        sp.call(['xset','s','off','-dpms'],env=env)
        # Real panels keep the preferred mode selected by the display driver.
        # Use the default guest geometry only on a single landscape virtual display.
        query=sp.run(['xrandr','--query'],env=env,text=True,capture_output=True)
        connected=re.findall(r'^(\S+) connected (?:primary )?(\d+)x(\d+)\+',query.stdout,re.M)
        if len(connected)==1:
            output,w,h=connected[0]
            if output.startswith('Virtual-') and int(w)>int(h):
                if sp.call(['xrandr','-s','1280x800'],env=env):
                    for args in [['--newmode','AgentOS','83.50','1280','1352','1480','1680','800','803','809','831','-hsync','+vsync'],
                                 ['--addmode',output,'AgentOS'],['--output',output,'--mode','AgentOS']]:
                        sp.call(['xrandr',*args],env=env)
        print('AgentOS | display ready',flush=True)
        if name=='nobody' and 'agentos.install' in Path('/proc/cmdline').read_text().split():
            return sp.call(['python3','-u',str(BASE/'install.py')],env=dict(env,HOME='/root',NO_AT_BRIDGE='1'))
        gate=name=='nobody'
        pipe=sp.PIPE if gate else sp.DEVNULL
        with sp.Popen(['unshare','-i','-p','-f','--mount-proc','/usr/bin/python3','-I','-u',__file__,name],
                      stdin=pipe,stdout=sp.PIPE if gate else None,text=True,env=ENV) as p:
            if not gate: return p.wait()
            def send(data):print(json.dumps(data),file=p.stdin,flush=True)
            options=access_options()
            send(dict(users=accounts(),sharing=options) if options else accounts())
            while True:
                line=p.stdout.readline(4096)
                if not line: return 1
                req=json.loads(line)
                if req.get('action')=='power':
                    p.terminate()
                    return 42
                try:
                    account=request(req)
                    if account is None:
                        send({'ok':True,'sharing':access_options()})
                        continue
                except ValueError as e:send({'error':str(e)})
                except Exception as e:
                    print('Account error:',type(e).__name__)
                    send({'error':'创建失败，请检查磁盘空间'})
                else:
                    send({'ok':True})
                    p.wait(timeout=10)
                    return account
    finally:
        x.terminate()
        try:x.wait(6)
        except sp.TimeoutExpired:x.kill();x.wait()
        shutil.rmtree(run,ignore_errors=True)


def terminal_login(tty):
    """The login broker owns the tty only at the prompt. Never pass secrets via argv."""
    import termios
    fd=os.open('/dev/'+tty,os.O_RDWR|os.O_NOCTTY)
    for i in (0,1,2):os.dup2(fd,i)
    if fd>2:os.close(fd)
    def reset():
        attr=termios.tcgetattr(0)
        attr[0]=termios.ICRNL|termios.IXON
        attr[1]=termios.OPOST|termios.ONLCR
        attr[3]=termios.ECHO|termios.ECHOE|termios.ECHOK|termios.ICANON|termios.ISIG
        termios.tcsetattr(0,termios.TCSAFLUSH,attr)
    def secret(prompt):
        attr=termios.tcgetattr(0)
        attr[3]&=~termios.ECHO
        termios.tcsetattr(0,termios.TCSAFLUSH,attr)
        try:return input(prompt)
        finally:
            reset()
            print()
    while True:
        reset()
        print('\nAgentOS | Console   /new = create account   /poweroff = shut down')
        try:
            name=input('Login: ').strip()
            if name=='/poweroff':
                if input('Power off AgentOS? [yes/no] ')== 'yes':return 42
                continue
            create=name=='/new'
            if create:name=input('New username: ').strip()
            password=secret('Password: ')
            if create and password!=secret('Repeat password: '):raise ValueError('Passwords do not match')
            selected=request(dict(name=name,password=password,action='create' if create else 'login'))
            del password
        except (KeyboardInterrupt,EOFError):
            print()
            time.sleep(1)
            continue
        except ValueError as exc:
            print('AgentOS |',exc)
            time.sleep(1)
            continue
        except Exception:
            print('AgentOS | Account unavailable')
            time.sleep(2)
            continue
        u=pwd.getpwnam(selected)
        run=Path('/run/user')/str(u.pw_uid)
        if run.exists():shutil.rmtree(run)
        run.mkdir(mode=0o700,parents=True)
        run.parent.chmod(0o755)
        os.chown(run,u.pw_uid,u.pw_gid)
        print('AgentOS | console authenticated uid',u.pw_uid,flush=True)
        try:
            os.fchown(0,u.pw_uid,u.pw_gid)
            os.fchmod(0,0o600)
            sp.call(['unshare','-i','-p','-f','--mount-proc','/usr/bin/python3','-I','-u',__file__,selected,'console'],env=ENV)
        finally:
            os.fchown(0,0,0)
            os.fchmod(0,0o600)
            shutil.rmtree(run,ignore_errors=True)
            os.sync()
        print('AgentOS | signed out',flush=True)

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--console' and sys.argv[2] in ('ttyS0','tty1'):
        sys.exit(terminal_login(sys.argv[2]))
    if len(sys.argv)>1:child(sys.argv[1],sys.argv[2:]==['console'])
    os.umask(0o077)
    selected=screen('nobody')
    if selected==44 and 'agentos.install' in Path('/proc/cmdline').read_text().split():
        if not (Path('/installer/system.raw').is_file() and Path('/installer-device').is_file()) or accounts():sys.exit(42)
        (STATE/'trial').touch(mode=0o644)
        name=create_account('visitor',None)
        print('AgentOS | trial started uid',pwd.getpwnam(name).pw_uid,flush=True)
        screen(name)
        sys.exit(42)
    if isinstance(selected,str):
        print('AgentOS | authenticated uid',pwd.getpwnam(selected).pw_uid,flush=True)
        from android_port import Session
        link=Session(pwd.getpwnam(selected))
        channel=None
        if (STATE/'chat-shared').is_file():
            from chat_access import Channel
            channel=Channel(pwd.getpwnam(selected))
        try:
            try:
                if channel:channel.start()
            except Exception as e:
                print('AgentOS | model channel unavailable',type(e).__name__,flush=True)
                channel.close()
            try:link.start()
            except Exception as e:print('AgentOS | Android host unavailable',type(e).__name__,flush=True)
            selected=screen(selected)
        finally:
            if channel:channel.close()
            try:link.close()
            except Exception as e:print('AgentOS | Android shutdown unconfirmed',type(e).__name__,flush=True)
    sys.exit(selected)
