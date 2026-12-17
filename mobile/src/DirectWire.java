package io.yzfly.agentos;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;
import java.util.*;
import javax.net.ssl.*;

/** Only the leaf certificate printed by the receiving terminal can authorize this socket. */
final class DirectWire {
    static final int MAX=32*1024*1024+16384;
    final String host,user;
    private final String pin,token;
    private final int port;
    private volatile boolean stopped;
    private volatile Socket active;
    DirectWire(String text){
        String[] parts=text.split(":",-1);
        if(parts.length!=6||!parts[0].equals("AOS1")||!parts[1].matches("[0-9]{1,3}(\\.[0-9]{1,3}){3}")
           ||!parts[2].matches("[1-9][0-9]{3,4}")||!parts[3].matches("[A-Z][A-Z0-9_-]{0,23}")
           ||!parts[4].matches("[A-Z2-7]{52}")||!parts[5].matches("[A-Z2-7]{26}"))throw new IllegalArgumentException();
        String[] octets=parts[1].split("\\.");
        for(String v:octets)if(Integer.parseInt(v)>255||(v.length()>1&&v.startsWith("0")))throw new IllegalArgumentException();
        int a=Integer.parseInt(octets[0]),b=Integer.parseInt(octets[1]);
        if(!(a==10||a==192&&b==168||a==172&&b>=16&&b<=31))throw new IllegalArgumentException();
        port=Integer.parseInt(parts[2]);
        if(port<1024||port>65535)throw new IllegalArgumentException();
        host=parts[1];user=parts[3].toLowerCase(Locale.ROOT);pin=parts[4];token=parts[5];
    }
    static String base32(byte[] data){
        String alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
        StringBuilder s=new StringBuilder();
        int buf=0,bits=0;
        for(byte v:data){
            buf=(buf<<8)|(v&255);bits+=8;
            while(bits>=5){bits-=5;s.append(alphabet.charAt((buf>>>bits)&31));}
        }
        if(bits>0)s.append(alphabet.charAt((buf<<(5-bits))&31));
        return s.toString();
    }
    void verify(X509Certificate[] chain)throws CertificateException{
        try{
            if(chain!=null&&chain.length==1&&pin.equals(base32(MessageDigest.getInstance("SHA-256").digest(chain[0].getEncoded()))))return;
        }catch(NoSuchAlgorithmException e){throw new CertificateException(e);}
        throw new CertificateException("Pairing mismatch");
    }
    void stop(){
        stopped=true;
        Socket s=active;
        if(s!=null)try{s.close();}catch(IOException ignored){}
    }
    private void check()throws InterruptedIOException{
        if(stopped||Thread.currentThread().isInterrupted())throw new InterruptedIOException();
    }
    String send(boolean plan,InputStream bytes,long size)throws Exception{
        if(size<2||size>(plan?65536:MAX))throw new IOException();
        SSLContext tls=SSLContext.getInstance("TLS");
        tls.init(null,new TrustManager[]{new X509TrustManager(){
            public X509Certificate[] getAcceptedIssuers(){return new X509Certificate[0];}
            public void checkClientTrusted(X509Certificate[] chain,String auth)throws CertificateException{throw new CertificateException();}
            public void checkServerTrusted(X509Certificate[] chain,String auth)throws CertificateException{verify(chain);}
        }},null);
        try(Socket raw=new Socket(Proxy.NO_PROXY)){
            active=raw;check();
            raw.connect(new InetSocketAddress(host,port),7000);
            raw.setSoTimeout(10000);
            try(SSLSocket socket=(SSLSocket)tls.getSocketFactory().createSocket(raw,host,port,true)){
                List<String> allowed=new ArrayList<>(Arrays.asList(socket.getSupportedProtocols()));
                allowed.retainAll(Arrays.asList("TLSv1.3","TLSv1.2"));
                socket.setEnabledProtocols(allowed.toArray(new String[0]));
                socket.setSoTimeout(12000);
                socket.startHandshake();
                check();
                DataOutputStream out=new DataOutputStream(new BufferedOutputStream(socket.getOutputStream()));
                out.writeBytes("AOS1"+token+String.format(Locale.ROOT,"%-24s",user));
                out.writeByte(plan?'C':'R');out.writeInt((int)size);
                MessageDigest sha=MessageDigest.getInstance("SHA-256");
                byte[] buf=new byte[32768];
                long left=size;
                while(left>0){
                    check();
                    int n=bytes.read(buf,0,(int)Math.min(left,buf.length));
                    if(n<1)throw new EOFException();
                    sha.update(buf,0,n);out.write(buf,0,n);left-=n;
                }
                if(bytes.read()!=-1)throw new IOException();
                byte[] digest=sha.digest();
                out.write(digest);out.flush();
                byte[] ack=new byte[40];
                new DataInputStream(socket.getInputStream()).readFully(ack);
                check();
                String code=new String(ack,34,6,StandardCharsets.US_ASCII);
                if(ack[0]!='O'||ack[1]!='K'||!MessageDigest.isEqual(digest,Arrays.copyOfRange(ack,2,34))
                    ||!code.matches("[0-9]{6}"))throw new IOException();
                return code;
            }
        }finally{active=null;}
    }
}
