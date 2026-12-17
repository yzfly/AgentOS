package io.agentos.stream;

import android.graphics.Bitmap;
import android.hardware.HardwareBuffer;
import android.graphics.ColorSpace;
import android.os.IBinder;
import android.os.Looper;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.InputEvent;
import android.view.MotionEvent;
import java.util.List;
import android.system.Os;
import android.system.OsConstants;
import java.io.*;
import java.lang.reflect.Method;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.security.MessageDigest;
import android.net.LocalSocket;
import android.net.LocalSocketAddress;
import android.os.ParcelFileDescriptor;
import java.nio.charset.StandardCharsets;
import java.util.regex.*;
import java.util.zip.Deflater;

/** On-demand, lossless frames for a single authorized app UID on the dedicated Android 12 guest. */
public final class Frames {
    private final FileDescriptor scratch=Os.memfd_create("focus",0);
    private final IBinder wm=(IBinder)Class.forName("android.os.ServiceManager")
        .getMethod("getService",String.class).invoke(null,"window");
    private final byte[] text=new byte[128*1024];
    private final Pattern focus=Pattern.compile("(?m)^\\s*mCurrentFocus=(.*)$");
    private final IBinder userService=(IBinder)Class.forName("android.os.ServiceManager")
        .getMethod("getService",String.class).invoke(null,"user");
    private final Pattern allowed;
    private final Object args;
    private final Method capture,asBitmap,secure;
    private Bitmap last;
    private volatile int width,height;
    private volatile boolean disconnected;
    private LocalSocket controls;
    private Thread events;
    private static native int copyBuffer(HardwareBuffer source,ByteBuffer dest,boolean compare);

    private static void loadReader() throws Exception {
        String arch=android.os.Build.SUPPORTED_ABIS[0];
        String hash=arch.equals("x86_64")?NativeBuild.X86:arch.equals("arm64-v8a")?NativeBuild.ARM:"";
        if(!hash.matches("[0-9a-f]{64}"))throw new SecurityException();
        File file=new File("/data/local/tmp/agentos-"+hash+".so");
        try(ParcelFileDescriptor handle=ParcelFileDescriptor.open(file,ParcelFileDescriptor.MODE_READ_ONLY)){
            String path="/proc/self/fd/"+handle.getFd();
            MessageDigest digest=MessageDigest.getInstance("SHA-256");
            try(FileInputStream src=new FileInputStream(path)){
                byte[] buf=new byte[16384];
                for(int n;(n=src.read(buf))>0;)digest.update(buf,0,n);
            }
            StringBuilder actual=new StringBuilder();
            for(byte b:digest.digest())actual.append(String.format("%02x",b&255));
            if(!hash.equals(actual.toString()))throw new SecurityException();
            System.load(path);
        }
    }
    private final Deflater codec=new Deflater(Deflater.BEST_SPEED);
    private byte[] pixels,compressed;

    private final boolean bound;
    private Frames(String name,int user,String window,String component) throws Exception {
        if(!name.matches("[a-zA-Z0-9_.]+") || user<0 || user>21473)throw new IllegalArgumentException();
        bound=window!=null;
        if(bound) {
            if(!window.matches("[a-f0-9]{1,64}") || !component.startsWith(name+"/"))
                throw new SecurityException();
            allowed=Pattern.compile(Pattern.quote("Window{"+window+" u"+user+" "+component+"}"));
        } else {
            allowed=Pattern.compile("Window\\{[0-9a-f]+ u"+user+" "+Pattern.quote(name)+"/.*");
        }
        Object pm=Class.forName("android.app.AppGlobals").getMethod("getPackageManager").invoke(null);
        int uid=(int)Class.forName("android.content.pm.IPackageManager")
            .getMethod("getPackageUid",String.class,int.class,int.class).invoke(pm,name,0,user);
        if(uid<0 || uid/100000!=user || uid%100000<10000)throw new SecurityException();
        Class<?> sc=Class.forName("android.view.SurfaceControl");
        Object display=sc.getMethod("getInternalDisplayToken").invoke(null);
        Class<?> builder=Class.forName("android.view.SurfaceControl$DisplayCaptureArgs$Builder");
        Object b=builder.getConstructor(IBinder.class).newInstance(display);
        builder.getMethod("setUid",long.class).invoke(b,(long)uid);
        args=builder.getMethod("build").invoke(b);
        capture=sc.getMethod("captureDisplay",args.getClass());
        asBitmap=capture.getReturnType().getMethod("asBitmap");
        secure=capture.getReturnType().getMethod("containsSecureLayers");
    }

    private synchronized String dump(IBinder service,String... opts) throws Exception {
        Os.ftruncate(scratch,0);
        Os.lseek(scratch,0,OsConstants.SEEK_SET);
        service.dump(scratch,opts);
        long size=Os.lseek(scratch,0,OsConstants.SEEK_END);
        if(size<=0 || size>text.length)throw new SecurityException();
        Os.lseek(scratch,0,OsConstants.SEEK_SET);
        if(Os.read(scratch,text,0,(int)size)!=size)throw new SecurityException();
        return new String(text,0,(int)size,StandardCharsets.UTF_8);
    }

    private static final class NotReady extends Exception {}
    private static final class PrivateSurface extends SecurityException {}
    private String check() throws Exception { return check(false); }

    private String check(boolean opening) throws Exception {
        long deadline=opening?SystemClock.uptimeMillis()+12500:0;
        while(true) {
            Matcher m=focus.matcher(dump(wm,"displays"));
            if(!m.find())throw new SecurityException();
            String window=m.group(1);
            if(m.find())throw new SecurityException();
            if(allowed.matcher(window).matches())return window;
            // During cold start Android can briefly own focus. Never capture this
            // overlay or route input to it. Only the original exact token can pass.
            if(!opening || SystemClock.uptimeMillis()>=deadline ||
               !window.matches("Window\\{[0-9a-f]+ u0 ImmersiveModeConfirmation\\}"))
                throw new SecurityException();
            SystemClock.sleep(120);
        }
    }

    private void users(DataOutputStream out) throws Exception {
        Object manager=Class.forName("android.os.IUserManager$Stub")
            .getMethod("asInterface",IBinder.class).invoke(null,userService);
        List<?> users=(List<?>)Class.forName("android.os.IUserManager")
            .getMethod("getUsers",boolean.class,boolean.class,boolean.class).invoke(manager,false,false,false);
        StringBuilder names=new StringBuilder();
        for(Object user:users)names.append(user).append((char)10);
        Object current=Class.forName("android.app.ActivityManager").getMethod("getCurrentUser").invoke(null);
        // Only the fields checked by Runtime.validate_users may leave this process.
        StringBuilder profiles=new StringBuilder();
        for(String line:dump(userService).split("\\n")){
            String field=line.trim();
            if(field.startsWith("UserInfo{") || field.startsWith("State:") || field.startsWith("Type:"))
                profiles.append(field).append((char)10);
        }
        for(String value:new String[]{names.toString(),current.toString(),profiles.toString()}){
            byte[] bytes=value.getBytes(StandardCharsets.UTF_8);
            out.writeInt(bytes.length);out.write(bytes);
        }
    }

    private long downTime;
    private String gestureWindow;
    private int px,py;
    private final Class<?> inputClass=Class.forName("android.hardware.input.InputManager");
    private final Object manager=inputClass.getMethod("getInstance").invoke(null);
    private final Method inject=inputClass.getMethod("injectInputEvent",InputEvent.class,int.class);

    private void post(MotionEvent event) throws Exception {
        try {
            // Motion results confirm delivery eligibility; do not block until the app finishes drawing.
            int mode=event.getActionMasked()==MotionEvent.ACTION_MOVE ? 1 : 2;
            if(!(boolean)inject.invoke(manager,event,mode))throw new SecurityException();
        } finally { event.recycle(); }
    }

    private void pointer(int action,int x,int y) throws Exception {
        long now=SystemClock.uptimeMillis();
        if(action==MotionEvent.ACTION_DOWN) {
            if(gestureWindow!=null)throw new SecurityException();
            gestureWindow=check();
            downTime=now;
        } else if(gestureWindow==null || !gestureWindow.equals(check())) {
            throw new SecurityException();
        }
        px=x;py=y;
        MotionEvent event=MotionEvent.obtain(downTime,now,action,x,y,0);
        event.setSource(InputDevice.SOURCE_TOUCHSCREEN);
        post(event);
        if(action==MotionEvent.ACTION_UP || action==MotionEvent.ACTION_CANCEL)gestureWindow=null;
    }

    private void cancel() {
        if(gestureWindow!=null){
            try { pointer(MotionEvent.ACTION_CANCEL,px,py); }
            catch(Exception ignored) {} // Do not target a different window on disconnect.
            gestureWindow=null;
        }
    }

    private void wheel(int x,int y,int dx,int dy) throws Exception {
        if(gestureWindow!=null || (dx==0 && dy==0) || Math.abs((long)dx)>8000 || Math.abs((long)dy)>8000)
            throw new SecurityException();
        MotionEvent.PointerProperties props=new MotionEvent.PointerProperties();
        props.id=0;props.toolType=MotionEvent.TOOL_TYPE_MOUSE;
        MotionEvent.PointerCoords point=new MotionEvent.PointerCoords();
        point.x=x;point.y=y;
        point.setAxisValue(MotionEvent.AXIS_HSCROLL,dx/1000f);
        point.setAxisValue(MotionEvent.AXIS_VSCROLL,-dy/1000f);
        check();
        long now=SystemClock.uptimeMillis();
        post(MotionEvent.obtain(now,now,MotionEvent.ACTION_SCROLL,1,
            new MotionEvent.PointerProperties[]{props},new MotionEvent.PointerCoords[]{point},
            0,0,1f,1f,0,0,InputDevice.SOURCE_MOUSE,0));
    }

    private void input(int cmd,DataInputStream in,DataOutputStream out) throws Exception {
        int x=in.readInt(),y=in.readInt();
        if(x<0 || y<0 || x>=width || y>=height)throw new SecurityException();
        switch(cmd) {
            case 'T':
                pointer(MotionEvent.ACTION_DOWN,x,y);
                pointer(MotionEvent.ACTION_UP,x,y);
                break;
            case 'D': pointer(MotionEvent.ACTION_DOWN,x,y);break;
            case 'M': pointer(MotionEvent.ACTION_MOVE,x,y);break;
            case 'E': pointer(MotionEvent.ACTION_UP,x,y);break;
            case 'C': pointer(MotionEvent.ACTION_CANCEL,px,py);break;
            case 'W': wheel(x,y,in.readInt(),in.readInt());break;
            default: throw new SecurityException();
        }
        out.writeInt(1);
    }


    // Dedicated same-kernel runtime only. The VM path continues to use deflate.
    private static final int MAX_BYTES=4194304*4;
    // Linux UAPI constants not exported by the Android 12 SDK.
    private static final int MFD_ALLOW_SEALING=2, F_ADD_SEALS=1033;
    private static final int FIXED_READERS=1|2|4|16; // SEAL, SHRINK, GROW, FUTURE_WRITE
    private ByteBuffer shared;

    private void share(DataInputStream in, DataOutputStream out) throws Exception {
        if(shared!=null || width!=0)throw new SecurityException();
        if(bound)check(true);
        loadReader();
        byte[] name=new byte[32],client=new byte[32],server=new byte[32];
        in.readFully(name);in.readFully(client);in.readFully(server);
        String endpoint=new String(name,StandardCharsets.US_ASCII);
        if(!endpoint.matches("[a-f0-9]{32}"))throw new SecurityException();
        LocalSocket sock=new LocalSocket();
        try {
            sock.connect(new LocalSocketAddress((bound?"/dev":"")+"/agentos-frames/"+endpoint,LocalSocketAddress.Namespace.FILESYSTEM));
            sock.setSoTimeout(4000);
            sock.getOutputStream().write(client);
            byte[] proof=new byte[32];
            new DataInputStream(sock.getInputStream()).readFully(proof);
            if(!MessageDigest.isEqual(proof,server))throw new SecurityException();
            FileDescriptor fd=Os.memfd_create("agentos-frame",OsConstants.MFD_CLOEXEC|MFD_ALLOW_SEALING);
            try {
                Os.ftruncate(fd,MAX_BYTES);
                try(ParcelFileDescriptor dup=ParcelFileDescriptor.dup(fd);
                    RandomAccessFile file=new RandomAccessFile("/proc/self/fd/"+dup.getFd(),"rw")){
                    shared=file.getChannel().map(FileChannel.MapMode.READ_WRITE,0,MAX_BYTES);
                }
                Os.fcntlInt(fd,F_ADD_SEALS,FIXED_READERS);
                sock.setFileDescriptorsForSend(new FileDescriptor[]{fd});
                sock.getOutputStream().write(1);
            } finally { Os.close(fd); }
            sock.setFileDescriptorsForSend(null);
            sock.setSoTimeout(0);
            controls=sock;
            events=new Thread(this::controlsLoop,"agentos-input");
            events.setDaemon(true);
            events.start();
        } catch(Exception err) {
            sock.close();
            throw err;
        }
        out.writeInt(1);
    }

    // This socket was mutually authenticated while passing the read-only frame mapping.
    // Only this thread owns the pointer sequence. Window/user dumps share synchronized scratch.
    private void controlsLoop() {
        try {
            DataInputStream in=new DataInputStream(controls.getInputStream());
            DataOutputStream out=new DataOutputStream(new BufferedOutputStream(controls.getOutputStream()));
            for (;;) {
                int cmd=in.read();
                if(cmd<0 || disconnected)break;
                if(cmd=='U' && !bound)users(out);
                else input(cmd,in,out);
                out.flush();
            }
        } catch(Exception ignored) {
            // EOF makes the desktop discard this session. Never reroute a failed input.
        } finally {
            disconnected=true;
            cancel();
            try {controls.close();} catch(IOException ignored) {}
        }
    }

    // Optional same-kernel hint. This never supplies image data or replaces the
    // UID-scoped capture. The compositor can also move a layer without a new
    // buffer, so periodically sample real pixels even if the history is stable.
    private static final class DisplayUpdates {
        private final IBinder sf=(IBinder)Class.forName("android.os.ServiceManager")
            .getMethod("getService",String.class).invoke(null,"SurfaceFlinger");
        private final FileDescriptor fd=Os.memfd_create("updates",OsConstants.MFD_CLOEXEC);
        private final byte[] data=new byte[16384];
        private String window,layer;
        private final FrameHistory history=new FrameHistory();
        private long verifyAt;
        private DisplayUpdates() throws Exception {}
        private String read(String... command) throws Exception {
            Os.ftruncate(fd,0);
            Os.lseek(fd,0,OsConstants.SEEK_SET);
            sf.dump(fd,command);
            long size=Os.lseek(fd,0,OsConstants.SEEK_END);
            if(size<=0 || size>data.length)throw new IOException();
            Os.lseek(fd,0,OsConstants.SEEK_SET);
            if(Os.read(fd,data,0,(int)size)!=size)throw new IOException();
            return new String(data,0,(int)size,StandardCharsets.UTF_8);
        }
        private boolean unchanged(String current) throws Exception {
            long now=System.nanoTime();
            boolean force=now>=verifyAt || !current.equals(window);
            if(force){
                layer=FrameHistory.resolve(current,read("--list"));
                window=current;
                verifyAt=now+145000000L;
                history.reset();
            }
            if(layer==null)return false;
            return history.repeat(read("--latency",layer));
        }
    }
    private DisplayUpdates updates;
    private boolean noHints;
    private boolean unchanged(String window) {
        if(noHints)return false;
        try {
            if(updates==null)updates=new DisplayUpdates();
            return updates.unchanged(window);
        } catch(Exception unsupported) {
            noHints=true;
            return false;
        }
    }

    // An explicit profiling request appends elapsed durations only, never frame content or labels.
    private final long[] ticks=new long[6];
    private void frame(DataOutputStream out,boolean hint) throws Exception {
        ticks[0]=System.nanoTime();
        String window=check(bound);
        if(hint && shared!=null && width>0 && unchanged(window)){
            if(!check().equals(window))throw new SecurityException();
            out.writeInt(-4);
            return;
        }
        if(!hint && updates!=null)updates.history.reset();
        ticks[1]=System.nanoTime();
        Object screen=capture.invoke(null,args);
        // Android may return no buffer while the compositor is catching up.
        // Never resend an intent or pointer event. Never retry protected content.
        if(bound && screen==null) {
            long until=SystemClock.uptimeMillis()+12000;
            while(screen==null && SystemClock.uptimeMillis()<until) {
                SystemClock.sleep(240);
                if(!window.equals(check(true)))throw new SecurityException();
                screen=capture.invoke(null,args);
            }
        }
        if(screen==null)throw new NotReady();
        if((boolean)secure.invoke(screen))throw new PrivateSurface();
        ticks[2]=System.nanoTime();
        HardwareBuffer buffer=(HardwareBuffer)screen.getClass().getMethod("getHardwareBuffer").invoke(screen);
        Bitmap frame;
        try {
            if(shared!=null) {
                int w=buffer.getWidth(),h=buffer.getHeight();
                ColorSpace color=(ColorSpace)screen.getClass().getMethod("getColorSpace").invoke(screen);
                check(bound);
                int changed=color!=null && color.isSrgb()?copyBuffer(buffer,shared,width==w && height==h):-1;
                if(changed==-2)throw new IOException();
                if(changed>=0) {
                    ticks[3]=System.nanoTime();
                    check(bound);
                    ticks[4]=ticks[5]=System.nanoTime();
                    if(last!=null){last.recycle();last=null;}
                    width=w;height=h;
                    if(changed==0)out.writeInt(0);
                    else {out.writeInt(-3);out.writeInt(w);out.writeInt(h);}
                    return;
                }
            }
            Bitmap gpu=(Bitmap)asBitmap.invoke(screen);
            try { frame=gpu.copy(Bitmap.Config.ARGB_8888,false); }
            finally { gpu.recycle(); }
        } finally { buffer.close(); }
        ticks[3]=System.nanoTime();
        check(bound);
        int w=frame.getWidth(),h=frame.getHeight();
        if(w>4096 || h>4096 || (long)w*h>4194304 || frame.getRowBytes()!=4*w)throw new IOException();
        boolean same=last!=null && frame.sameAs(last);
        ticks[4]=System.nanoTime();
        if(same) {
            ticks[5]=ticks[4];
            frame.recycle();out.writeInt(0);return;
        }
        if(last!=null)last.recycle();
        last=frame;
        width=w;height=h;
        int bytes=w*h*4;
        if(shared!=null) {
            // F is also the consumer's acknowledgement that the previous frame was copied.
            shared.clear();
            frame.copyPixelsToBuffer(shared);
            ticks[5]=System.nanoTime();
            out.writeInt(-2);out.writeInt(w);out.writeInt(h);
            return;
        }
        if(pixels==null || pixels.length!=bytes) {
            pixels=new byte[bytes];compressed=new byte[bytes+bytes/100+1024];
        }
        frame.copyPixelsToBuffer(ByteBuffer.wrap(pixels));
        codec.reset();codec.setInput(pixels);codec.finish();
        int n=codec.deflate(compressed);
        if(!codec.finished() || n<=0)throw new IOException();
        ticks[5]=System.nanoTime();
        out.writeInt(n);out.writeInt(w);out.writeInt(h);out.write(compressed,0,n);
    }

    public static void main(String[] argv) throws Exception {
        Looper.prepareMainLooper();
        DataOutputStream out=new DataOutputStream(new BufferedOutputStream(new FileOutputStream(FileDescriptor.out),8192));
        DataInputStream in=new DataInputStream(new FileInputStream(FileDescriptor.in));
        Frames server=null;
        try {
            if(argv.length!=2 && argv.length!=4)throw new SecurityException();
            server=new Frames(argv[0],Integer.parseInt(argv[1]),
                argv.length==4?argv[2]:null,argv.length==4?argv[3]:null);
            while(true) {
                int cmd=in.read();
                if(server.disconnected)break;
                if(server.bound && server.controls==null && cmd!='I')throw new SecurityException();
                if(cmd=='F' || cmd=='H')server.frame(out,cmd=='H');
                else if(cmd=='P') {
                    server.frame(out,false);
                    for(int i=1;i<server.ticks.length;i++)out.writeLong(server.ticks[i]-server.ticks[i-1]);
                }
                else if(cmd=='I')server.share(in,out);
                else if(server.controls!=null)break;
                else if(cmd=='U')server.users(out);
                else if(cmd<0)break;
                else server.input(cmd,in,out);
                out.flush();
            }
        } catch(PrivateSurface e) {
            out.writeInt(-6);out.flush();
        } catch(NotReady e) {
            out.writeInt(-5);out.flush();
        } catch(SecurityException e) {
            out.writeInt(-1);out.flush();
        } finally {
            if(server!=null) {
                server.disconnected=true;
                if(server.controls==null)server.cancel();
                else {
                    try {server.controls.shutdownInput();} catch(IOException ignored) {}
                    // Let the owner send CANCEL to the same window before app_process exits.
                    if(server.events!=null)server.events.join(700);
                }
            }
        }
    }
}
