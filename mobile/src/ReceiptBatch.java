package io.yzfly.agentos;

import android.graphics.*;
import android.util.AtomicFile;
import java.io.*;
import java.security.*;
import java.util.*;
import java.util.zip.*;
import org.json.*;

final class ReceiptBatch {
    static final int M=1024*1024, FILE=8*M, TOTAL=32*M, COUNT=12;
    final File dir,pending;
    ReceiptBatch(File parent) {
        dir=new File(parent,"receipts");
        dir.mkdirs();
        pending=new File(dir,"review.jpg");
    }
    File[] list(){
        File[] items=dir.listFiles(f->f.isFile()&&f.getName().matches("[0-9]{13}-[0-9a-f-]{36}\\.jpg"));
        if(items==null)return new File[0];
        Arrays.sort(items);return items;
    }
    long size(){
        long n=0;
        for(File f:list())n+=f.length();
        return n;
    }
    void add() throws IOException {
        if(list().length>=COUNT||size()+pending.length()>TOTAL)throw new IOException("本批已满，请先导出或移除部分照片");
        File next=new File(dir,System.currentTimeMillis()+"-"+UUID.randomUUID()+".jpg");
        if(!pending.isFile()||!pending.renameTo(next))throw new IOException("图片未保存，请检查剩余空间");
    }
    static byte[] read(InputStream is,int limit) throws IOException {
        if(is==null)throw new IOException();
        try(InputStream in=is; ByteArrayOutputStream data=new ByteArrayOutputStream()){
            byte[] buf=new byte[65536];int n;
            while((n=in.read(buf))!=-1){
                if(n+data.size()>limit)throw new IOException("原图过大，请选择较小图片");
                data.write(buf,0,n);
            }
            if(data.size()==0)throw new IOException();
            return data.toByteArray();
        }
    }
    // Decode once in software. ImageDecoder applies EXIF orientation. JPEG encoding drops source metadata.
    void prepare(InputStream input) throws IOException {
        byte[] data=read(input,24*M);
        Bitmap photo=ImageDecoder.decodeBitmap(ImageDecoder.createSource(java.nio.ByteBuffer.wrap(data)),(d,info,s)->{
            int w=info.getSize().getWidth(),h=info.getSize().getHeight();
            if(info.isAnimated()||w<120||h<120||Math.max(w,h)>20000||(long)w*h>128000000)
                throw new IllegalArgumentException();
            d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
            d.setTargetSampleSize(Math.max(1,(Math.max(w,h)+2943)/2944));
        });
        try{
            if(photo.hasAlpha()){
                Bitmap flat=Bitmap.createBitmap(photo.getWidth(),photo.getHeight(),Bitmap.Config.ARGB_8888);
                Canvas canvas=new Canvas(flat);canvas.drawColor(Color.WHITE);canvas.drawBitmap(photo,0,0,null);
                photo.recycle();photo=flat;
            }
            save(photo);
        }finally{photo.recycle();}
    }
    void rotate() throws IOException {
        Bitmap src=BitmapFactory.decodeFile(pending.getPath());
        if(src==null)throw new IOException();
        Matrix matrix=new Matrix();matrix.setRotate(90);
        Bitmap dst=Bitmap.createBitmap(src,0,0,src.getWidth(),src.getHeight(),matrix,true);
        try{save(dst);}finally{src.recycle();dst.recycle();}
    }
    void save(Bitmap bitmap) throws IOException {
        AtomicFile target=new AtomicFile(pending);
        FileOutputStream out=target.startWrite();
        try{
            if(!bitmap.compress(Bitmap.CompressFormat.JPEG,94,out)||out.getChannel().size()>FILE)
                throw new IOException("图片过大，请降低拍摄分辨率");
            target.finishWrite(out);
        }catch(IOException|RuntimeException e){target.failWrite(out);throw e;}
    }
    static void entry(ZipOutputStream zip,String name,byte[] data) throws IOException {
        ZipEntry item=new ZipEntry(name);
        CRC32 crc=new CRC32();crc.update(data);
        item.setMethod(ZipEntry.STORED);item.setSize(data.length);item.setCompressedSize(data.length);
        item.setCrc(crc.getValue());zip.putNextEntry(item);zip.write(data);zip.closeEntry();
    }
    void pack(OutputStream dest) throws Exception {
        if(dest==null)throw new IOException();
        try(ZipOutputStream zip=new ZipOutputStream(new BufferedOutputStream(dest))){
            File[] items=list();
            if(items.length<1||items.length>COUNT||size()>TOTAL)throw new IOException();
            JSONArray entries=new JSONArray();
            MessageDigest digest=MessageDigest.getInstance("SHA-256");
            for(File f:items){
                String name=String.format(Locale.ROOT,"%02d.jpg",entries.length()+1);
                byte[] data=read(new FileInputStream(f),FILE);
                StringBuilder hex=new StringBuilder();
                for(byte b:digest.digest(data))hex.append(String.format(Locale.ROOT,"%02x",b&255));
                entries.put(new JSONObject().put("file",name).put("sha256",hex.toString()));
                entry(zip,name,data);
            }
            JSONObject manifest=new JSONObject().put("type","agentos.receipts").put("version",1).put("photos",entries);
            entry(zip,"receipts.json",manifest.toString().getBytes("UTF-8"));
        }
    }
}
