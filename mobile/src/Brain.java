package io.yzfly.agentos;

import android.content.Context;
import android.media.*;
import android.os.SystemClock;
import android.util.Log;
import org.json.JSONObject;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Consumer;
import java.util.regex.*;

final class Brain {
    final File root,lib,cache,inbox;
    final List<String[]> models = new ArrayList<>();
    private final Map<String,Long> qwenParts=new LinkedHashMap<>();
    private final Set<String> checked = new HashSet<>();
    private final List<Process> children = new CopyOnWriteArrayList<>();
    private volatile boolean cancelled;
    private volatile HttpURLConnection net;
    static final class Problem extends IOException { Problem(String message){super(message);} }
    Brain(Context c){
        root=c.getFilesDir(); lib=new File(c.getApplicationInfo().nativeLibraryDir);
        new File(root,"whisper").mkdirs();
        cache=c.getCacheDir(); inbox=c.getExternalFilesDir(null);
        try(BufferedReader r=reader(c.getAssets().open("models.txt"))){
            String line; while((line=r.readLine())!=null) models.add(line.split(" "));
        }catch(Exception e){throw new IllegalStateException(e);}
        try(BufferedReader r=reader(c.getAssets().open("qwen-files.txt"))){
            for(String line;(line=r.readLine())!=null;){
                String[] items=line.split(" ");qwenParts.put(items[0],Long.valueOf(items[1]));
            }
        }catch(Exception e){throw new IllegalStateException(e);}
        File[] stale=cache.listFiles(f->f.getName().startsWith("turn-"));
        if(stale!=null)for(File f:stale)erase(f);
        erase(new File(root,".qwen-install"));
        new File(root,"qwen.bz2.part").delete();
    }
    static BufferedReader reader(InputStream stream){
        return new BufferedReader(new InputStreamReader(stream,StandardCharsets.UTF_8));
    }
    private static void erase(File f){
        File[] items=f.listFiles();
        if(items!=null)for(File x:items)erase(x);
        f.delete();
    }
    void reset(){cancelled=false;}
    void cancel(){
        cancelled=true;
        for(Process p:children)p.destroyForcibly();
        HttpURLConnection link=net;
        if(link!=null)new Thread(link::disconnect).start();
    }
    void end(){
        for(Process p:children){
            if(p.isAlive())p.destroyForcibly();
            try{p.waitFor(2,TimeUnit.SECONDS);}catch(InterruptedException ignored){}
        }
        children.clear();
    }
    private void alive() throws Problem {if(cancelled)throw new Problem("已停止");}
    private static String hex(byte[] v){
        StringBuilder b=new StringBuilder();
        for(byte x:v)b.append(Character.forDigit((x>>4)&15,16)).append(Character.forDigit(x&15,16));
        return b.toString();
    }
    boolean ready(String kind){
        if(kind.equals("qwen")){
            File dir=new File(root,"qwen");
            if(!dir.isDirectory()||qwenParts.size()!=6)return false;
            for(Map.Entry<String,Long> e:qwenParts.entrySet())
                if(new File(dir,e.getKey()).length()!=e.getValue())return false;
            return true;
        }
        for(String[] row:models)if(row[0].equals(kind)&&!new File(root,row[1]).isFile())return false;
        return true;
    }
    boolean staged(String kind){
        for(String[] row:models)if(row[0].equals(kind)&&!new File(root,row[1]).isFile()
            &&(inbox==null||!new File(inbox,new File(row[1]).getName()).isFile()))return false;
        return true;
    }
    private InputStream download(String address) throws Exception{
        URL u=new URL(address);
        for(int n=0;n<6;n++){
            alive();
            if(!"https".equals(u.getProtocol()))throw new Problem("下载地址无效");
            HttpURLConnection h=(HttpURLConnection)u.openConnection();
            net=h;h.setInstanceFollowRedirects(false);h.setConnectTimeout(18000);h.setReadTimeout(25000);
            h.setRequestProperty("Accept-Encoding","identity");
            h.setRequestProperty("Accept","application/octet-stream");
            int code=h.getResponseCode();
            if(code==200)return h.getInputStream();
            if(code>=300&&code<400&&h.getHeaderField("Location")!=null){
                u=new URL(u,h.getHeaderField("Location"));h.disconnect();continue;
            }
            throw new Problem("下载失败（"+code+"），请检查网络或导入本地文件");
        }
        throw new Problem("下载跳转过多，请稍后重试");
    }
    private void qwenFiles(File dir,File pack,Consumer<String> status)throws Exception{
        boolean unpack=pack!=null;
        String label=unpack?"正在解压 Qwen3 ASR":"正在校验 Qwen3 ASR";
        status.accept(label);
        List<String> args=unpack?Arrays.asList("unpack",pack.getPath()):Collections.singletonList("verify");
        Process worker=spawn(dir,"libinstall.so",args,false,null,false);
        try(BufferedReader log=reader(worker.getInputStream())){
            for(String n;(n=log.readLine())!=null;){
                alive();
                if(n.matches("[0-9]{1,3}"))status.accept(label+" · "+n+"/942 MiB");
            }
        }
        alive();
        if(worker.waitFor()!=0)throw new Problem("Qwen3 ASR 校验未通过，请重新准备");
    }
    void prepare(String kind,boolean acquire,Consumer<String> status)throws Exception{
        if(!kind.equals("qwen")){prepareFiles(kind,acquire,status);return;}
        File dir=new File(root,"qwen"),pack=new File(root,"qwen.bz2");
        if(ready(kind)){
            if(!checked.contains("qwen")){
                try{qwenFiles(dir,null,status);}
                catch(Problem e){alive();erase(dir);throw e;}
                checked.add("qwen");
            }
            return;
        }
        if(!acquire)throw new Problem("请先准备 Qwen3 ASR");
        if(root.getUsableSpace()<(pack.isFile()?1100000000L:2000000000L))
            throw new Problem("请腾出至少 2 GB 空间再准备 Qwen3 ASR");
        File pending=new File(root,".qwen-install");
        erase(pending);
        if(!pending.mkdir())throw new Problem("无法创建安装目录");
        try{
            prepareFiles("qwen",true,status);
            qwenFiles(pending,pack,status);
            alive();
            if(dir.exists())erase(dir);
            if(!pending.renameTo(dir))throw new Problem("无法保存 Qwen3 ASR");
            checked.add("qwen");
        }finally{
            erase(pending);pack.delete();checked.remove("qwen.bz2");
        }
    }
    private void prepareFiles(String kind,boolean acquire,Consumer<String> status)throws Exception{
        for(String[] row:models){
            if(!kind.equals(row[0]))continue;
            String name=row[1];
            File target=new File(root,name),stage=inbox==null?null:new File(inbox,target.getName());
            boolean existing=target.isFile(),local=stage!=null&&stage.isFile();
            if(existing&&checked.contains(name))continue;
            if(!existing&&!acquire)throw new Problem("请先准备本机模型");
            long cap=kind.equals("qwen")?880000000L:kind.equals("chat")?660000000L:kind.equals("whisper")?105000000L:420000000L;
            if(!existing&&root.getUsableSpace()<cap+64000000L)throw new Problem("存储空间不足，请腾出空间再试");
            File tmp=new File(root,name+".part");
            MessageDigest sha=MessageDigest.getInstance("SHA-256");
            String phase=existing?"正在校验":local?"正在导入":"正在下载";
            status.accept(phase+" "+name);
            try{
                long sum=0,stamp=0;
                try(InputStream in=existing?new FileInputStream(target):local?new FileInputStream(stage):download(row[3]);
                    FileOutputStream out=existing?null:new FileOutputStream(tmp)){
                    byte[] data=new byte[262144];
                    for(int n;(n=in.read(data))>=0;){
                        alive();sum+=n;
                        if(sum>cap)throw new Problem("模型文件过大，请核对版本");
                        if(out!=null)out.write(data,0,n);
                        sha.update(data,0,n);
                        if(SystemClock.elapsedRealtime()-stamp>350){
                            stamp=SystemClock.elapsedRealtime();
                            status.accept(phase+" "+name+" · "+(sum/1048576)+" MB");
                        }
                    }
                    if(out!=null)out.getFD().sync();
                }
                alive();
                if(!row[2].equals(hex(sha.digest()))){
                    if(existing)target.delete();
                    throw new Problem("模型校验失败，请核对文件后重新准备");
                }
                if(!existing&&!tmp.renameTo(target))throw new Problem("无法保存模型");
                checked.add(name);
            }finally{
                if(net!=null)net.disconnect();
                net=null;tmp.delete();
            }
        }
    }
    private Process spawn(File dir,String binary,List<String> args,boolean opencl,String key,boolean merge)throws Exception{
        alive();
        ArrayList<String> cmd=new ArrayList<>();cmd.add(new File(lib,binary).getPath());cmd.addAll(args);
        ProcessBuilder pb=new ProcessBuilder(cmd).directory(dir).redirectErrorStream(merge);
        Map<String,String> env=pb.environment();env.clear();
        env.put("PATH","/system/bin");env.put("LANG","C.UTF-8");
        env.put("HOME",dir.getPath());env.put("TMPDIR",dir.getPath());
        env.put("LD_LIBRARY_PATH",lib.getPath()+(opencl?":/vendor/lib64":""));
        if(opencl){
            env.put("GGML_BACKEND_PATH",new File(lib,"libagent_opencl.so").getPath());
            env.put("GGML_OPENCL_KERNEL_CACHE_DIR",new File(cache,"opencl").getPath());
        }
        if(key!=null)env.put("AGENTOS_KEY",key);
        Process p=pb.start();children.add(p);
        if(cancelled){p.destroyForcibly();alive();}
        if(!merge){
            Thread t=new Thread(()->{try(InputStream e=p.getErrorStream()){byte[] buf=new byte[2048];while(e.read(buf)>=0){}}
                catch(IOException ignored){}});
            t.setDaemon(true);t.start();
        }
        return p;
    }
    private static int request(String url)throws Exception{
        HttpURLConnection conn=(HttpURLConnection)new URL(url).openConnection(Proxy.NO_PROXY);
        conn.setInstanceFollowRedirects(false);
        conn.setConnectTimeout(1000);conn.setReadTimeout(2000);
        try{return conn.getResponseCode();}finally{conn.disconnect();}
    }
    private String server(File dir,boolean gpu,String key,Consumer<String> status)throws Exception{
        if(gpu){
            new File(cache,"opencl").mkdirs();
            Process probe=spawn(dir,"libprobe.so",Collections.emptyList(),true,null,true);
            if(!probe.waitFor(24,TimeUnit.SECONDS))throw new Problem("OpenCL 响应超时，请使用 CPU");
            if(probe.exitValue()!=0)throw new Problem("OpenCL 检查未通过，请使用 CPU");
            Log.i("AgentOSMobile","OpenCL preflight passed");
        }
        File pass=new File(dir,"auth");
        try(FileWriter w=new FileWriter(pass)){w.write(key);}
        List<String> args=new ArrayList<>(Arrays.asList("--verbosity","4","-m",new File(root,"chat.gguf").getPath(),
            "--reasoning","off","-c","4096","-fa",gpu?"off":"on","-b","128","-ub","128","-t","3",
            "--temp","0","--seed","42","-np","1","-ngl",gpu?"29":"0","--host","127.0.0.1",
            "--port","0","--api-key-file",pass.getPath(),"--alias","qwen","--no-ui","--timeout","60","--fit","off"));
        if(gpu)args.add("-nkvo");
        Process p=spawn(dir,"libserver.so",args,gpu,null,true);
        Pattern addr=Pattern.compile("listening on (http://127[.]0[.]0[.]1:[0-9]+)$");
        CompletableFuture<String> endpoint=new CompletableFuture<>();
        Thread logs=new Thread(()->{
            boolean layers=false,buffer=false;
            try(BufferedReader r=reader(p.getInputStream())){
                for(String s;(s=r.readLine())!=null;){
                    if(s.contains("offloaded 29/29 layers"))layers=true;
                    if(s.contains("OpenCL model buffer size"))buffer=true;
                    Matcher m=addr.matcher(s);
                    if(m.find())endpoint.complete((!gpu||(layers&&buffer))?m.group(1):"");
                }
            }catch(Exception ignored){}finally{endpoint.complete("");}
        });
        logs.setDaemon(true);logs.start();
        String url=endpoint.get(90,TimeUnit.SECONDS);
        alive();
        if(url.isEmpty()||!p.isAlive())throw new Problem(gpu?"GPU 未能加载全部模型层，请切换到 CPU":"模型未能启动，请释放内存后重试");
        if(request(url+"/health")!=200||request(url+"/v1/models")!=401||!p.isAlive())throw new Problem("本机模型连接检查失败");
        pass.delete();
        Log.i("AgentOSMobile",gpu?"OpenCL 29/29 authenticated":"CPU authenticated");
        status.accept(gpu?"正在思考 · GPU":"正在思考 · CPU");
        return url;
    }
    String ask(String text,boolean gpu,Consumer<String> status,Consumer<String> delta)throws Exception{
        prepare("chat",false,status);
        File dir=new File(cache,"turn-"+UUID.randomUUID());if(!dir.mkdir())throw new IOException();
        try{
            byte[] random=new byte[32];new SecureRandom().nextBytes(random);
            String key=hex(random);
            status.accept(gpu?"正在启动 GPU":"正在启动本机模型");
            String url=server(dir,gpu,key,status);
            Process p=spawn(dir,"libtokencode.so",Arrays.asList("--provider","openai-chat","--api-base",url+"/v1",
                "--api-key-env","AGENTOS_KEY","--model","qwen","--json","-p","-"),false,key,false);
            try(OutputStream out=p.getOutputStream()){out.write(text.getBytes(StandardCharsets.UTF_8));}
            StringBuilder answer=new StringBuilder();String result=null;
            try(BufferedReader r=reader(p.getInputStream())){
                for(String line;(line=r.readLine())!=null;){
                    alive();JSONObject o=new JSONObject(line);
                    if(o.optString("type").equals("text")){
                        answer.append(o.optString("delta"));
                        if(answer.length()>12000)throw new Problem("回答太长，请缩短问题");
                        delta.accept(answer.toString());
                    }
                    if(o.optString("type").equals("result")&&o.optString("status").equals("done"))
                        result=o.optString("summary","");
                }
            }
            alive();
            if(p.waitFor()!=0||result==null)throw new Problem("回答中断，请缩短问题后重试");
            if(result.trim().isEmpty())result=answer.toString();
            if(result.trim().isEmpty())throw new Problem("本机模型未返回内容");
            return result.trim();
        }finally{end();erase(dir);}
    }
    String compare(Consumer<String> status)throws Exception{
        prepare("chat",false,status);
        String question="Reply with just the number. What is 19 plus 23?";
        long[] times=new long[2];
        boolean valid=true;
        StringBuilder report=new StringBuilder();
        for(int i=0;i<2;i++){
            String label=i==0?"CPU":"OpenCL + CPU";
            long start=SystemClock.elapsedRealtime();
            String response;
            try{
                response=ask(question,i==1,x->status.accept("测速 · "+x),x->{});
            }catch(Problem err){
                alive();
                report.append(label+" · "+err.getMessage()+"\n");
                valid=false;continue;
            }
            times[i]=SystemClock.elapsedRealtime()-start;
            boolean ok=Benchmark.correct(response);
            valid&=ok;
            report.append(String.format(Locale.ROOT,"%s %.2f 秒 · %s\n",label,times[i]/1000.,
                response.length()>45?response.substring(0,45)+"…":response));
            Log.i("AgentOSMobile","benchmark "+label+" "+times[i]+" ms valid="+ok);
        }
        if(!valid)return report.append("测速未完成或答案不符，暂不推荐模式。").toString();
        return report.append(times[1]*10<times[0]*9?"这次 GPU 模式更快。":times[0]*10<times[1]*9?"这次 CPU 更快。":"这次速度接近。").toString();
    }
    static String speechName(String kind){return kind.equals("qwen")?"Qwen3 ASR":"Whisper";}
    String listen(File wav,String kind,Consumer<String> status)throws Exception{
        alive();prepare(kind,false,status);status.accept("正在本机听写 · "+speechName(kind));
        Process p=spawn(root,"liblisten.so",Arrays.asList(kind,wav.getPath()),false,null,false);
        if(!p.waitFor(100,TimeUnit.SECONDS)||p.exitValue()!=0)throw new Problem(speechName(kind)+" 听写未完成，请重试");
        StringBuilder words=new StringBuilder();
        try(BufferedReader in=reader(p.getInputStream())){
            for(String line;(line=in.readLine())!=null;){
                if(words.length()>0)words.append(' ');
                words.append(line.trim());
            }
        }
        alive();
        if(words.toString().trim().isEmpty())throw new Problem("没有听清，请再说一次");
        return words.toString().trim();
    }
    String compareSpeech(File wav,Consumer<String> status)throws Exception{
        StringBuilder results=new StringBuilder();
        for(String kind:new String[]{"whisper","qwen"}){
            if(!ready(kind))continue;
            if(results.length()>0)results.append("\n\n");
            results.append(speechName(kind));
            try{
                prepare(kind,false,status);
                long start=SystemClock.elapsedRealtime();
                String words=listen(wav,kind,status);
                long ms=SystemClock.elapsedRealtime()-start;
                Log.i("AgentOSMobile","selfcheck "+kind+" "+ms+" ms");
                results.append(String.format(Locale.ROOT," · %.2f 秒\n",ms/1000.)).append(words);
            }catch(Problem e){alive();results.append("\n").append(e.getMessage());}
        }
        return results.toString();
    }
    String dictate(Recorder mic,VoiceDraft take,Consumer<String> status,Runnable preview)throws Exception{
        File wav=File.createTempFile("turn-",".wav",cache);
        try{
            mic.capture(wav,status);alive();
            take.first=listen(wav,take.engine,status);
            if(take.compare){
                preview.run();
                try{
                    alive();
                    take.second=listen(wav,take.other,status);
                }catch(Exception ex){
                    // The first transcript remains usable if the optional pass fails.
                    alive();
                }
            }
            return take.first;
        }finally{wav.delete();}
    }
    String speak(String text,Consumer<String> status,boolean check)throws Exception{
        prepare("tts",false,status);
        File dir=new File(cache,"turn-"+UUID.randomUUID());if(!dir.mkdir())throw new IOException();
        try{
            String[] sentences=check?new String[]{text}:text.split("(?<=[。！？!?\\n])");
            ArrayList<String> chunks=new ArrayList<>();StringBuilder part=new StringBuilder();
            for(String line:sentences){
                if(part.length()+line.length()>58&&part.length()>0){chunks.add(part.toString());part.setLength(0);}
                for(int i=0;i<line.length();){
                    int cp=line.codePointAt(i);i+=Character.charCount(cp);
                    if(part.length()>=57){chunks.add(part.toString());part.setLength(0);}
                    part.appendCodePoint(cp);
                }
            }
            if(part.length()>0)chunks.add(part.toString());
            int index=0;
            for(String piece:chunks){
                index++;alive();if(piece.trim().isEmpty())continue;
                status.accept("正在合成语音 "+index+"/"+chunks.size());
                File prompt=new File(dir,"input"),audio=new File(dir,"voice.wav");
                try(FileWriter w=new FileWriter(prompt)){w.write(piece);}
                Process p=spawn(dir,"libspeak.so",Arrays.asList("-m",new File(root,"tts.gguf").getPath(),
                    "-mm",new File(root,"mmproj.gguf").getPath(),"-s",piece.trim().length()<=4?"43":"42",
                    "-fit","off","--no-repack","-c","512","-b","64","-ub","64","--tts-lang",
                    piece.matches("(?s).*[一-鿿].*")?"zh":"en","-t","2","-ngl","0","-f",prompt.getPath(),"-o",audio.getPath()),false,null,false);
                if(!p.waitFor(120,TimeUnit.SECONDS)||p.exitValue()!=0||audio.length()<1000)throw new Problem("合成失败，请重试");
                alive();if(check)return compareSpeech(audio,status);
                MediaPlayer player=new MediaPlayer();
                try{
                    player.setAudioAttributes(new AudioAttributes.Builder().setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
                        .setUsage(AudioAttributes.USAGE_MEDIA).build());
                    player.setDataSource(audio.getPath());player.prepare();alive();player.start();
                    status.accept("正在朗读 "+index+"/"+chunks.size());
                    while(player.isPlaying()){alive();Thread.sleep(70);}
                }finally{player.release();audio.delete();}
            }
            return "";
        }finally{end();erase(dir);}
    }
}
