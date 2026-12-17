"""Calibrate the verified 0.16-H4.43p2 model using installed backends and synthetic inputs."""
import argparse
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

HOST = Path(__file__).resolve().parent/'compute'/'agentos'
ROUNDS = 3

def invoke(action, mode, model=None, context=False, chat_model="0.6b"):
    command = [sys.executable, str(HOST), action, '--json', '--backend', mode,'--chat-model',chat_model]
    if context:command.append('--context')
    if model is not None:
        command += ['--model', str(model)]
    proc = subprocess.run(command, capture_output=True, text=True)
    try:
        data = json.loads(proc.stdout)
        if not isinstance(data, dict):
            raise ValueError
    except ValueError:
        raise ValueError('无法读取模型自检结果，请检查启动组件') from None
    if proc.returncode or not data.get('ok', True):
        raise ValueError(data.get('reason') or '模型自检未通过')
    return data

def valid(sample, api):
    if sample.get('backend') != api or not sample.get('ok'):
        return False
    if not isinstance(sample.get('device'), str) or not sample['device']:
        return False
    expected={'0.6b':29,'0.8b':25,'2b':25,'4b':33,'qwen3-4b':37}.get(sample.get('chatModel'))
    if not expected or (api != 'cpu' and sample.get('layers') != [expected,expected]):
        return False
    if sample.get('sampleTokens') != 64:
        return False
    return all(type(sample.get(field)) in (int, float) and math.isfinite(sample[field]) and
               0 < sample[field] < 1e6 for field in ('tokensPerSecond','readySeconds','replySeconds'))

def summarize(api, rows):
    if len(rows) != ROUNDS or any(not valid(row, api) for row in rows):
        raise ValueError('未完成三轮相同后端的问答与生成测试')
    if len({(r['device'],r.get('native')) for r in rows}) != 1:
        raise ValueError('测试中途计算设备或加速组件发生变化')
    stats = {k:statistics.median(r[k] for r in rows) for k in ('readySeconds','replySeconds','tokensPerSecond')}
    return dict(device=rows[0]['device'],native=bool(rows[0].get('native')),
                layers=rows[0].get('layers'),samples=rows,**stats)

def measure(model, progress, context=False, chat_model="0.6b"):
    accepted = {}
    skipped = {}
    candidates = ['cpu']
    blocked = False
    for api in ('cuda','vulkan'):
        try:
            if api == 'vulkan' and blocked:
                raise ValueError('CUDA 报告显存不足，本轮不重复尝试 Vulkan')
            probe = invoke('gpu-check',api,chat_model=chat_model)
            if api == 'cuda':
                blocked = probe.get('checks',{}).get(api) == 'memory'
            if probe.get('backend') != api:
                raise ValueError(probe.get('reason') or '设备当前不可用')
            candidates.append(api)
        except ValueError as exc:
            skipped[api] = str(exc)
    for api in candidates:
        samples = []
        try:
            for i in range(ROUNDS):
                progress(f'{api.upper()}  ·  第 {i+1}/{ROUNDS} 轮')
                sample = invoke('test',api,model,context,chat_model)
                if sample.get('chatModel')!=chat_model or not valid(sample,api):
                    raise ValueError('实际加载情况与请求不符')
                samples.append(sample)
            stats = summarize(api,samples)
            if context:
                first=[s.get('firstTextSeconds') for s in samples]
                lengths=[s.get('contextTokens') for s in samples]
                if not all(type(t) in (int,float) and 0<t<120 for t in first):
                    raise ValueError('长提示计时无效')
                if not all(type(n)==int and 1100<=n<=1400 for n in lengths) or len(set(lengths))!=1:
                    raise ValueError('长提示长度未通过校验')
                stats.update(firstTextSeconds=statistics.median(first),contextTokens=lengths[0],
                             firstReadySeconds=samples[0]['readySeconds'],worstFirstTextSeconds=max(first))
            accepted[api] = stats
        except ValueError as exc:
            skipped[api] = str(exc)
    if not accepted:
        raise ValueError('没有通过自检的后端。'+skipped.get('cpu','请检查可用内存和驱动。'))
    if context:
        if len({s['contextTokens'] for s in accepted.values()})!=1:
            raise ValueError('各后端输入长度不同，无法比较')
        best = min(accepted,key=lambda k:(accepted[k]['firstTextSeconds'],-accepted[k]['tokensPerSecond']))
        criterion='firstTextSeconds'
    else:
        best = max(accepted,key=lambda k:accepted[k]['tokensPerSecond'])
        criterion='tokensPerSecond'
    return dict(ok=True,chatModel=chat_model,backend=best,criterion=criterion,rounds=ROUNDS,results=accepted,skipped=skipped)

def main():
    parser=argparse.ArgumentParser(description='对比当前电脑已安装的计算后端，无需联网。')
    parser.add_argument('--model',type=Path)
    parser.add_argument('--chat-model',choices=('auto','0.6b','0.8b','2b','4b','qwen3-4b'),default='auto')
    output=parser.add_mutually_exclusive_group()
    output.add_argument('--json',action='store_true')
    output.add_argument('--select',action='store_true',help=argparse.SUPPRESS)
    parser.add_argument('--context',action='store_true',help='按长提示的首段文本耗时选择')
    args=parser.parse_args()
    def say(text):
        if not args.json:print(text,file=sys.stderr,flush=True)
    try:
        if not HOST.is_file():raise ValueError('请从 AgentOS 0.16-H4.43p2 目录运行。')
        say('正在实测本机对话模型。只用内置测试题，不读取你的对话。')
        mode=args.chat_model
        if mode=='auto':
            cmd=[sys.executable,str(HOST),'resolve']
            if args.model:cmd+=['--model',str(args.model)]
            mode=subprocess.run(cmd,capture_output=True,text=True).stdout.strip()
            if mode not in ('0.6b','0.8b','2b','4b','qwen3-4b'):raise ValueError('无法确认本轮测速模型')
        say('测速模型 · Qwen3 '+mode.upper())
        report=measure(args.model,say,args.context,mode)
        if args.json:
            print(json.dumps(report,ensure_ascii=False,allow_nan=False))
            return 0
        for name,stats in report['results'].items():
            say(f"{stats['device']} · {name.upper()}    {stats['tokensPerSecond']:.2f} token/s    简短问答 {stats['replySeconds']:.3f} 秒")
            if args.context:
                say(f"    首次就绪 {stats['firstReadySeconds']:.3f} 秒 · 包括设备预热")
                say(f"    输入 {stats['contextTokens']} token · 首段文字中位数 {stats['firstTextSeconds']:.3f} 秒 · 最慢 {stats['worstFirstTextSeconds']:.3f} 秒")
        for name,reason in report['skipped'].items():
            say(f'{name.upper()} 未参与排名 · {reason}')
        best=report['backend']
        if args.context:say(f'三轮长提示测试中，首段文字耗时中位数最短的是 {best.upper()}。')
        else:say(f'三轮短文本生成速度中位数最高的是 {best.upper()}。')
        if args.select:print(best)
        else:say(f'本次未更改设置。个人模式可运行 ./agentos --personal --backend {best}')
        return 0
    except (OSError,ValueError) as exc:
        if args.json:print(json.dumps(dict(ok=False,reason=str(exc)),ensure_ascii=False))
        else:say('AgentOS · '+str(exc))
        return 1

if __name__=='__main__':
    try:sys.exit(main())
    except KeyboardInterrupt:sys.exit(130)
