package io.yzfly.agentos;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.ByteBuffer;
import java.util.*;
import java.util.concurrent.*;
import com.google.zxing.*;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

/** The only network action is the explicit send button after local QR and destination review. */
final class DirectTransfer {
    static final int PHOTO=121,IMAGE=122;
    private static final int GRANTS=Intent.FLAG_GRANT_READ_URI_PERMISSION|Intent.FLAG_GRANT_WRITE_URI_PERMISSION;
    final Activity owner;
    final Handler ui=new Handler(Looper.getMainLooper());
    final ExecutorService worker=Executors.newSingleThreadExecutor();
    AlertDialog popup;
    Uri camera;
    int generation;
    DirectWire active;
    byte[] draft;
    ReceiptBatch batch;
    String summary;
    DirectTransfer(Activity owner){this.owner=owner;}
    boolean current(int id){return generation==id&&!owner.isFinishing()&&!owner.isDestroyed();}
    void dismiss(){if(popup!=null){popup.dismiss();popup=null;}}
    void stop(){
        generation++;
        ui.removeCallbacksAndMessages(null);
        if(active!=null)active.stop();
        active=null;dismiss();draft=null;batch=null;
    }
    void close(){
        stop();worker.shutdownNow();
        if(camera!=null){remove(camera);camera=null;}
    }
    void remove(Uri uri){
        try{owner.revokeUriPermission(uri,GRANTS);ShotProvider.target(owner,uri).delete();}catch(Exception ignored){}
    }
    void show(AlertDialog dialog){
        dismiss();
        popup=dialog;
        popup.setOnCancelListener(d->stop());
        popup.show();
        popup.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
    }
    void error(String message){
        stop();
        if(!owner.isFinishing()&&!owner.isDestroyed())show(new AlertDialog.Builder(owner).setTitle("未完成直传")
            .setMessage(message+"\n\n手机上的内容已保留，也可以选择导出文件。")
            .setPositiveButton("知道了",null).create());
    }
    void start(byte[] plan,ReceiptBatch photos,String title){
        stop();draft=plan;batch=photos;summary=title;
        show(new AlertDialog.Builder(owner).setTitle("扫码直传到电脑")
            .setMessage("让两台设备连接同一可信局域网。电脑在虚拟机关机时运行新版启动器，把用户名换成自己的账户。\n\n./agentos --receive 用户名\n\n只拍摄自己电脑的二维码。核对账户后才能发送。请使用可信的相机和本地图片。")
            .setNegativeButton("取消",(a,i)->stop()).setNeutralButton("选取二维码",(a,i)->pick(false))
            .setPositiveButton("拍摄二维码",(a,i)->pick(true)).create());
    }
    void pick(boolean capture){
        try{
            if(capture){
                camera=ShotProvider.allocate(owner);
                Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
                i.putExtra(MediaStore.EXTRA_OUTPUT,camera);
                i.setClipData(ClipData.newRawUri("qr",camera));
                owner.startActivityForResult(i.addFlags(GRANTS),PHOTO);
            }else{
                Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("image/*").putExtra(Intent.EXTRA_LOCAL_ONLY,true);
                owner.startActivityForResult(i,IMAGE);
            }
        }catch(Exception e){
            if(camera!=null){remove(camera);camera=null;}
            error("无法打开相机或图片选择器。");
        }
    }
    static String decode(InputStream in)throws Exception{
        byte[] image=ReceiptBatch.read(in,16*1024*1024);
        Bitmap bmp=ImageDecoder.decodeBitmap(ImageDecoder.createSource(ByteBuffer.wrap(image)),(decoder,info,src)->{
            int w=info.getSize().getWidth(),h=info.getSize().getHeight();
            if(info.isAnimated()||w<64||h<64||Math.max(w,h)>18000||(long)w*h>100000000L)throw new IllegalArgumentException();
            decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            decoder.setTargetSampleSize(Math.max(1,(Math.max(w,h)+1799)/1800));
        });
        try{
            int w=bmp.getWidth(),h=bmp.getHeight();
            int[] pixels=new int[w*h];
            bmp.getPixels(pixels,0,w,0,0,w,h);
            LuminanceSource src=new RGBLuminanceSource(w,h,pixels);
            for(int i=0;i<2;i++){
                BinaryBitmap b=new BinaryBitmap(new HybridBinarizer(i==0?src:src.invert()));
                try{return new QRCodeReader().decode(b,Collections.singletonMap(DecodeHintType.TRY_HARDER,true)).getText();}
                catch(ReaderException ignored){}
            }
            throw new IOException();
        }finally{bmp.recycle();}
    }
    boolean result(int request,int result,Intent data){
        if(request!=PHOTO&&request!=IMAGE)return false;
        boolean shot=request==PHOTO;
        Uri uri=shot?camera:data==null?null:data.getData();
        camera=null;
        if(result!=Activity.RESULT_OK||uri==null||!"content".equals(uri.getScheme())||
            (!shot&&(owner.getPackageName()+".shot").equals(uri.getAuthority()))||draft==null&&batch==null){
            if(shot&&uri!=null)remove(uri);
            stop();return true;
        }
        if(shot)owner.revokeUriPermission(uri,GRANTS);
        int id=generation;
        show(new AlertDialog.Builder(owner).setTitle("正在识别二维码").setMessage("仅在手机上识别")
            .setNegativeButton("取消",(a,i)->stop()).create());
        worker.submit(()->{
            try{
                DirectWire target=new DirectWire(decode(shot?new FileInputStream(ShotProvider.target(owner,uri)):
                    owner.getContentResolver().openInputStream(uri)));
                ui.post(()->{if(current(id))confirm(target);});
            }catch(Exception e){
                ui.post(()->{if(current(id))error("没有识别到 AgentOS 接收码。请让二维码完整入镜，重新拍摄。");});
            }finally{if(shot)remove(uri);}
        });
        return true;
    }
    void confirm(DirectWire target){
        String message="接收账户    "+target.user+"\n电脑地址    "+target.host+"\n\n"+summary+
            "\n\n本次只发送上述内容。确认是自己的电脑后再发送。";
        show(new AlertDialog.Builder(owner).setTitle("核对接收账户").setMessage(message)
            .setNegativeButton("取消",(a,i)->stop()).setPositiveButton("确认发送",(a,i)->upload(target)).create());
    }
    static String photos(ReceiptBatch batch,DirectWire target)throws Exception{
        File tmp=File.createTempFile("send-",".tmp",batch.dir);
        try(FileInputStream in=new FileInputStream(tmp);FileOutputStream out=new FileOutputStream(tmp)){
            if(!tmp.delete())throw new IOException();
            batch.pack(out);
            return target.send(false,in,in.getChannel().size());
        }finally{tmp.delete();}
    }
    void upload(DirectWire target){
        int id=generation;
        active=target;
        byte[] plan=draft;
        ReceiptBatch photos=batch;
        show(new AlertDialog.Builder(owner).setTitle("正在加密传输").setMessage("发往 "+target.user+" · "+target.host)
            .setNegativeButton("停止",(a,i)->stop()).create());
        ui.postDelayed(()->{if(current(id)&&active==target)error("传输超时，请重新开启接收。");},90000);
        worker.submit(()->{
            try{
                String code=plan==null?photos(photos,target):target.send(true,new ByteArrayInputStream(plan),plan.length);
                ui.post(()->{if(current(id))done(code);});
            }catch(Exception e){
                ui.post(()->{if(current(id))error("请检查接收码是否过期，两台设备是否在同一局域网，以及电脑是否允许接收。");});
            }
        });
    }
    void done(String code){
        stop();
        TextView pin=new TextView(owner);
        pin.setText(code);pin.setTextSize(32);pin.setLetterSpacing(.15f);pin.setGravity(Gravity.CENTER);
        pin.setTypeface(Typeface.MONOSPACE,Typeface.BOLD);pin.setPadding(0,20,0,16);
        show(new AlertDialog.Builder(owner).setTitle("在电脑上确认")
            .setMessage("电脑已收到。请在 90 秒内把下方六位数填入电脑终端，确认后再登录。不要把确认码发给别人。")
            .setView(pin).setPositiveButton("完成",(a,i)->stop()).create());
        int id=generation;
        ui.postDelayed(()->{if(current(id))stop();},90000);
    }
}
