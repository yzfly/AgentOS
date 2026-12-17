"""Provision a second instance space in an explicitly dedicated Android runtime."""
import re,secrets,time
from android_control import Runtime

def provision(config,apps,*,create=False,read_config=None):
    """Administrator operation. Caller owns persistence and supplies the trusted runtime configuration."""
    rt=Runtime(config,read_config=read_config)
    if not apps or not set(apps)<=set(rt.apps):raise ValueError('请指定允许多开的已知应用')
    if create:
        if rt.profile:raise ValueError('该设备已有分身资料')
        rt.check()
        if 'feature:android.software.managed_users' not in rt.shell('pm','list','features').splitlines():
            raise ValueError('当前 Android 运行环境不支持工作资料')
        name='AgentOS-'+secrets.token_hex(6)
        result=rt.shell('pm','create-user','--profileOf','0','--managed',name)
        match=re.fullmatch('Success: created user id ([0-9]+)',result)
        if not match:raise ValueError('无法创建分身资料')
        uid=int(match[1])
        details=rt.shell('dumpsys','user')
        match=re.search(r'(?m)^\s*UserInfo\{'+str(uid)+':'+name+r':[0-9a-f]+\} serialNo=(\d+) isPrimary=false parentId=0\s*$',details)
        if not match:raise ValueError('无法确认新资料归属，请核查运行环境')
        profile=dict(id=uid,serial=int(match[1]),name=name,apps=list(apps))
        result=dict(config,profile=profile)
    else:
        if not rt.profile or set(apps)!=set(rt.profile['apps']):raise ValueError('分身预配置不匹配')
        result=config
    target=Runtime(result,read_config=read_config)
    # Until the administrator stores the new configuration, the guard still checks the original.
    target.identity=rt.identity
    target.check(unlocked=False)
    target.shell('am','start-user','-w',str(target.profile['id']))
    for n in range(20):
        try:target.check();return result
        except ValueError:
            if n==19:raise
            time.sleep(.25)
