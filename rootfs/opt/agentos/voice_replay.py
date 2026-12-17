"""Opt-in, one-draft audio. No filenames or audio leave the session process."""
from pathlib import Path
import os
import secrets
import subprocess as sp
import threading
import time
import wave

import accelerator
import speech_review
import voice_link

TTL=60

class Run:
    def __init__(self):
        self.process=None
        self.discard=False
        self.use_first=False

    def stop(self):
        self.discard=True
        if self.process and self.process.poll() is None:
            self.process.kill()

class Replay:
    def __init__(self,session):
        self.session=session
        self.key=None
        self.stream=None
        self.timer=None
        self.run=None

    def drop(self,key=None):
        with self.session.guard:
            if not self.key or (key is not None and key!=self.key):return False
            if self.run:self.run.stop()
            self.timer.cancel()
            self.stream.close()
            self.key=self.timer=self.stream=self.text=None
            return True

    def keep(self,take,reply):
        s=self.session
        import services
        with s.guard:
            if not (reply and take.keep and s.take is take and not take.discard and not s.abort.is_set()
                    and take.key not in voice_link.enabled() and services.prefs().get('voiceReplay') is True):
                return reply
            result=reply if isinstance(reply,dict) else dict(engine=take.key,text=reply)
            self.drop()
            try:
                with take.path.open('rb') as source:
                    data=voice_link.validate(source.read(800257),16000,25)
                file=os.fdopen(os.memfd_create('agentos-voice',os.MFD_CLOEXEC),'w+b')
                try:
                    file.write(data)
                    file.flush()
                    key=secrets.token_hex(16)
                    timer=threading.Timer(TTL,self.drop,args=(key,))
                    timer.daemon=True
                    timer.start()
                except BaseException:
                    file.close()
                    raise
            except (AttributeError,ValueError,RuntimeError,OSError,wave.Error,EOFError):
                result['replayError']='无法暂存原声，已保留文字'
                return result
            self.key,self.stream,self.timer=key,file,timer
            self.deadline=time.monotonic()+TTL
            self.text=result['text']
            if take.key=='whisper':
                result.setdefault('variant',s.recognition.get('whisper',{}).get('variant','Tiny'))
            result['replay']=dict(key=key,seconds=TTL)
            return result

    def handle(self,d):
        import services
        s=self.session
        action,key=d.get('action'),d.get('key')
        with s.guard:
            if not key or self.key!=key:
                if action in ('drop','stop'):return False
                raise ValueError('原声已清除，文字仍可编辑')
            if action=='drop':return self.drop(key)
            if action=='stop':
                if self.run:self.run.stop()
                return True
            if s.abort.is_set() or time.monotonic()>=self.deadline or services.prefs().get('voiceReplay') is not True:
                self.drop(key)
                raise ValueError('原声已清除，文字仍可编辑')
            if action not in ('play','qwen','whisper','small'):raise ValueError('不支持的回听操作')
            if s.take or s.reading or self.run:raise ValueError('请先结束当前语音操作')
            engine='whisper' if action=='small' else action
            if action!='play':
                if engine in voice_link.enabled():raise ValueError('复核只使用本机模型')
                services.require(action)
                if action=='small' and services.prefs().get('smallCpu') is not True:
                    plan,_=accelerator.choose(s.compute_mode,'asr')
                    if not any(choice.path for choice in plan.attempts()):
                        raise ValueError('Whisper Small 复核需要可用显卡，也可在语音设置中允许 CPU 运行')
            fd=os.dup(self.stream.fileno())
            original=self.text
            run=self.run=Run()
        try:
            path=Path('/proc/self/fd')/str(fd)
            if action=='play':
                with s.guard:
                    if run.discard:return None
                    run.process=sp.Popen(['aplay','-q','-t','wav',str(path)],pass_fds=(fd,),
                        stdin=sp.DEVNULL,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
                code=run.process.wait(timeout=32)
                if code and not run.discard:raise ValueError('无法播放原声，请检查音频输出')
                return None
            variant={'small':'small','whisper':'tiny'}.get(action)
            text=s._recognize(engine,path,run,local_only=True,variant=variant,pass_fds=(fd,))
            with s.guard:
                if self.key!=key or run.discard or s.abort.is_set() or time.monotonic()>=self.deadline:return None
                if not text:raise ValueError('未取得第二份听写，草稿保持不变')
                return dict(engine=action,text=text,identical=text==original,
                            review=speech_review.align(original,text))
        except (OSError,sp.SubprocessError):
            if not run.discard:raise ValueError('无法回听或复核，已保留文字') from None
        finally:
            accelerator.stop(run.process)
            os.close(fd)
            with s.guard:
                if self.run is run:self.run=None
