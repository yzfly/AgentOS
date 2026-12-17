package io.yzfly.agentos;

import android.media.*;
import java.io.*;
import java.nio.*;

final class Recorder {
    volatile boolean done;
    void capture(File wav, java.util.function.Consumer<String> status) throws Exception{
        final int rate=16000, mono=AudioFormat.CHANNEL_IN_MONO, pcm=AudioFormat.ENCODING_PCM_16BIT;
        int minimum=AudioRecord.getMinBufferSize(rate,mono,pcm);
        if(minimum<=0)throw new Brain.Problem("当前设备未提供可用的麦克风");
        AudioRecord mic=new AudioRecord(MediaRecorder.AudioSource.VOICE_RECOGNITION,rate,mono,pcm,Math.max(8192,minimum*2));
        try(RandomAccessFile file=new RandomAccessFile(wav,"rw")){
            file.setLength(0);file.seek(44);
            if(done)return;
            mic.startRecording();
            if(mic.getRecordingState()!=AudioRecord.RECORDSTATE_RECORDING)throw new Brain.Problem("无法启动麦克风");
            byte[] buf=new byte[1600];
            int bytes=0,last=-1;
            while(!done&&bytes<rate*60){
                int n=mic.read(buf,0,Math.min(buf.length,rate*60-bytes));
                if(n<=0)throw new Brain.Problem("录音中断，请重试");
                file.write(buf,0,n);bytes+=n;
                int seconds=bytes/(2*rate);
                if(seconds!=last){status.accept("正在听 · "+seconds+" 秒");last=seconds;}
            }
            if(bytes<rate)throw new Brain.Problem("录音太短，请再说一次");
            ByteBuffer b=ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN);
            b.putInt(0x46464952).putInt(36+bytes).putInt(0x45564157).putInt(0x20746d66);
            b.putInt(16).putShort((short)1).putShort((short)1).putInt(rate).putInt(2*rate);
            b.putShort((short)2).putShort((short)16).putInt(0x61746164).putInt(bytes);
            file.seek(0);file.write(b.array());
        }finally{mic.release();}
    }
}
