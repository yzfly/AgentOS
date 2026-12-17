package io.yzfly.agentos;

import java.io.*;
import java.net.*;
import java.nio.charset.*;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.*;
import javax.net.ssl.SSLException;
import okhttp3.*;
import org.jsoup.Jsoup;
import org.jsoup.nodes.*;
import org.jsoup.select.*;
import org.json.*;

/** Only direct GETs of approved public pages. Never opens a WebView or loads subresources. */
final class PublicPage {
    static final int LIMIT=1024*1024, TEXT_LIMIT=48000;
    static final Map<String,String> SAMPLES=new LinkedHashMap<>();
    static {
        SAMPLES.put("sample://north","<title>北岸公园 · 游客指南</title><p>日票 68 元</p><p>开放时间 09:00–17:00</p>");
        SAMPLES.put("sample://notice","<title>北岸公园 · 售票公告</title><p>日票 78 元</p><p>开放时间 09:00–17:00</p>");
        SAMPLES.put("sample://gallery","<title>松林美术馆</title><p>门票 免费</p><p>预约入场</p>");
        SAMPLES.put("sample://museum","<title>城市博物馆</title><p>门票 20 元</p><p>停车费 5 元</p>");
        SAMPLES.put("sample://public","<title>海湾渡轮 · 码头公告</title><p>首班 07:30</p><p>票价 12 元</p>");
        SAMPLES.put("sample://member","<title>海湾渡轮 · 会员区</title><p>请登录后查看</p><input type=password>");
    }
    static final class Refused extends IOException {Refused(String why){super(why);}}
    static void link(String s){
        try{
            URI u=URI.create(s);
            String h=u.getHost();
            if(s.length()<=1000&&s.startsWith("https://")&&u.getRawUserInfo()==null&&u.getRawFragment()==null&&
               u.getRawQuery()==null&&h!=null&&h.length()<=253&&u.getRawAuthority().equals(h)&&h.matches(".*\\.[a-zA-Z]{2,63}")&&
               !h.matches("(?i).*\\.(local|localhost|internal|home|lan|onion)")&&!s.matches(".*\\s.*")){
                HttpUrl dest=HttpUrl.get(s);
                String path=u.toASCIIString().substring(8+h.length());
                if(dest.host().equalsIgnoreCase(h)&&dest.encodedPath().equals(path.isEmpty()?"/":path))return;
            }
        }catch(IllegalArgumentException ignored){}
        throw new IllegalArgumentException("请使用公开 HTTPS 网址，去掉账号、端口、? 参数、# 片段和相对路径");
    }
    static boolean allowed(InetAddress addr){
        byte[] a=addr.getAddress();
        if(addr.isAnyLocalAddress()||addr.isMulticastAddress()||addr.isLoopbackAddress()||
           addr.isLinkLocalAddress()||addr.isSiteLocalAddress())return false;
        int x=a[0]&255,y=a[1]&255,z=a[2]&255;
        if(a.length==4){
            return !(x==0||x>=224||x==100&&y>=64&&y<128||
                x==192&&((y==0&&(z==0||z==2))||(y==88&&z==99))||
                x==198&&(y==18||y==19||y==51&&z==100)||x==203&&y==0&&z==113);
        }
        return a.length==16&&((x&0xe0)==0x20)&&
            !(x==0x20&&(y==2||y==1&&(z<2||z==13&&(a[3]&255)==184)))&&
            !(x==0x3f&&(y&0xf0)==0xf0)&&((Inet6Address)addr).getScopeId()==0;
    }
    static final class Restricted extends UnknownHostException {}
    static List<InetAddress> addresses(List<InetAddress> records)throws UnknownHostException{
        if(records.isEmpty())throw new UnknownHostException();
        for(InetAddress ip:records)if(!allowed(ip))throw new Restricted();
        return Collections.singletonList(records.get(0));
    }
    static OkHttpClient.Builder settings(){
        return new OkHttpClient.Builder().dns(host->addresses(Dns.SYSTEM.lookup(host)))
            .proxy(Proxy.NO_PROXY).cookieJar(CookieJar.NO_COOKIES)
            .followRedirects(false).followSslRedirects(false).retryOnConnectionFailure(false)
            .protocols(Collections.singletonList(Protocol.HTTP_1_1))
            .connectTimeout(7,TimeUnit.SECONDS).readTimeout(8,TimeUnit.SECONDS).callTimeout(15,TimeUnit.SECONDS);
    }
    private volatile Call call;
    private volatile boolean stopped;
    void cancel(){stopped=true;Call c=call;if(c!=null)c.cancel();}
    private void active()throws InterruptedIOException{
        if(stopped||Thread.currentThread().isInterrupted())throw new InterruptedIOException();
    }
    JSONObject read(String url)throws JSONException,InterruptedIOException{
        active();
        String sample=SAMPLES.get(url);
        JSONObject out=new JSONObject().put("url",url).put("time",Instant.now().toString());
        try{
            if(sample!=null)return parse(out,sample,true);
            link(url);
            return fetch(out,settings().build());
        }catch(Refused e){return out.put("error",e.getMessage());}
        catch(Restricted e){return out.put("error","地址受限，已阻止连接");}
        catch(UnknownHostException e){return out.put("error","无法解析网址，请检查网络");}
        catch(SSLException e){return out.put("error","安全连接失败，未读取正文");}
        catch(IOException|RuntimeException e){
            active();
            return out.put("error",e instanceof InterruptedIOException?"读取超时":"没有取得正文，请检查网络或网址");
        }finally{call=null;}
    }
    JSONObject fetch(JSONObject out,OkHttpClient client)throws IOException,JSONException{
        Request request=new Request.Builder().url(out.getString("url"))
            .header("User-Agent","AgentOS-Mobile/0.16").header("Accept","text/html,text/plain")
            .header("Accept-Encoding","identity").header("Connection","close").get().build();
        call=client.newCall(request);active();
        try(Response r=call.execute()){
            active();
            if(r.code()==401||r.code()==403)throw new Refused("需要登录或访问受限");
            if(r.code()>=300&&r.code()<400)throw new Refused("网页跳转，请核对最终网址");
            if(r.code()!=200)throw new Refused("未返回正文 · HTTP "+r.code());
            if(r.header("Content-Disposition")!=null||!"identity".equalsIgnoreCase(r.header("Content-Encoding","identity")))
                throw new Refused("不读取附件或压缩文件");
            ResponseBody body=r.body();
            MediaType type=body==null?null:body.contentType();
            if(type==null||!type.type().equals("text")||!(type.subtype().equals("html")||type.subtype().equals("plain")))
                throw new Refused("仅支持静态网页和纯文本");
            if(body.contentLength()>LIMIT)throw new Refused("页面超过 1 MiB");
            ByteArrayOutputStream data=new ByteArrayOutputStream();
            byte[] buf=new byte[8192];
            try(InputStream stream=body.byteStream()){
                for(int n;(n=stream.read(buf))!=-1;){
                    active();
                    if(data.size()+n>LIMIT)throw new Refused("页面超过 1 MiB");
                    data.write(buf,0,n);
                }
            }
            active();
            Charset charset=type.charset(StandardCharsets.UTF_8);
            String text=charset.newDecoder().decode(java.nio.ByteBuffer.wrap(data.toByteArray())).toString();
            return parse(out,text,type.subtype().equals("html"));
        }
    }
    static JSONObject localCopy(String url,InputStream stream,java.util.function.BooleanSupplier stopped)throws Exception{
        link(url);
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        byte[] buf=new byte[8192];
        for(int n;(n=stream.read(buf))!=-1;){
            if(stopped.getAsBoolean())throw new InterruptedIOException();
            if(out.size()+n>LIMIT)throw new Refused("副本超过 1 MiB");
            out.write(buf,0,n);
        }
        byte[] raw=out.toByteArray();
        String html=StandardCharsets.UTF_8.newDecoder().decode(java.nio.ByteBuffer.wrap(raw)).toString();
        if(html.indexOf(0)>=0||!java.util.regex.Pattern.compile("(?i)<(?:!doctype html|html|body|head|title|h[1-6]|p|article|section|div|table)\\b").matcher(html).find())
            throw new Refused("没有识别到静态 HTML 正文");
        StringBuilder sha=new StringBuilder();
        for(byte b:java.security.MessageDigest.getInstance("SHA-256").digest(raw))sha.append(String.format(Locale.ROOT,"%02x",b&255));
        return parse(new JSONObject().put("url",url).put("time",Instant.now().toString()).put("copy",sha.toString()),html,true);
    }
    static String plain(String s){
        return s.replaceAll("[\\p{Cc}\\p{Cf}\\s\\p{Z}]+"," ").trim();
    }
    static String clip(String s,int size){
        if(s.length()<=size)return s;
        return s.substring(0,Character.isHighSurrogate(s.charAt(size-1))?size-1:size);
    }
    static JSONObject parse(JSONObject out,String text,boolean html)throws IOException,JSONException{
        String title=out.getString("url");
        StringBuilder body=new StringBuilder();
        if(html){
            int tags=0;
            for(int i=0;i<text.length();i++)if(text.charAt(i)=='<'&&++tags>12000)throw new Refused("页面结构过于复杂");
            Document page=Jsoup.parse(text);
            if(!page.select("input[type=password],input[autocomplete=current-password]").isEmpty())throw new Refused("需要登录或访问受限");
            String t=plain(page.title());
            if(!t.isEmpty())title=clip(t,120);
            page.select("script,style,link,meta,template,svg,iframe,noscript,object,form,nav,footer,button,[hidden],[aria-hidden=true]").remove();
            NodeTraversor.traverse(new NodeVisitor(){
                void delim(Node n){
                    if(n instanceof Element){
                        String tag=n.nodeName();
                        if(tag.equals("td")||tag.equals("th"))body.append(' ');
                        else if(tag.equals("br")||((Element)n).isBlock())body.append('\n');
                    }
                }
                public void head(Node n,int depth){
                    delim(n);
                    if(n instanceof TextNode)body.append(((TextNode)n).getWholeText().replace('\n',' '));
                }
                public void tail(Node n,int depth){delim(n);}
            },page.body());
        }else body.append(text);
        String excerpt=clip(body.toString(),TEXT_LIMIT);
        StringBuilder clean=new StringBuilder();
        for(String line:excerpt.split("\n")){
            String normalized=plain(line);
            if(!normalized.isEmpty())clean.append(normalized).append('\n');
        }
        if(clean.length()==0)throw new Refused("未找到可读取的静态正文");
        if(plain(excerpt).matches("(?is).{0,150}(请登录后查看|登录后可见|sign in to continue|log in to continue).{0,100}"))
            throw new Refused("需要登录或访问受限");
        return out.put("title",title).put("text",clean.toString().trim()).put("limited",body.length()>excerpt.length());
    }
}
