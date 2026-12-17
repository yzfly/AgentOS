package io.agentos.documents;

import android.content.*;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.*;
import android.provider.OpenableColumns;
import android.util.Base64;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.List;

/** Private per-profile staging. Only the provisioned reader can consume the selected copy. */
public final class Books extends ContentProvider {
    static final String READER="com.yzfly.lightread.debug";
    static final String SIGNER="56103db2e518cf800db66d148d45f886e93c12b1afc8944ec668713636c7bada";
    static final long TTL=120000;
    private final java.util.Set<String> receipts=java.util.concurrent.ConcurrentHashMap.newKeySet();
    private final Handler timer=new Handler(Looper.getMainLooper());
    public boolean onCreate(){
        for(File file:getContext().getCacheDir().listFiles()){
            if(file.getName().startsWith("book-"))expire(file);
        }
        return true;
    }
    private void expire(File file){
        long age=System.currentTimeMillis()-file.lastModified();
        if(age<0 || age>=TTL)file.delete();
        else timer.postDelayed(()->file.delete(),TTL-age);
    }
    private boolean systemWriter(){
        int uid=Binder.getCallingUid();
        return uid==0 || uid==2000;
    }
    private void authorize(){
        if(systemWriter())return;
        PackageManager pm=getContext().getPackageManager();
        try {
            byte[] sig=new byte[32];
            for(int i=0;i<32;i++)sig[i]=(byte)Integer.parseInt(SIGNER.substring(2*i,2*i+2),16);
            if(pm.getPackageUid(READER,0)==Binder.getCallingUid()
                    && pm.hasSigningCertificate(READER,sig,PackageManager.CERT_INPUT_SHA256))return;
        } catch(PackageManager.NameNotFoundException ignored){}
        throw new SecurityException();
    }
    private String name(Uri uri){
        List<String> parts=uri.getPathSegments();
        if(parts.size()!=2 || !parts.get(0).matches("[0-9a-f]{48}") ||
                !parts.get(1).matches("[a-zA-Z0-9_-]{1,240}"))throw new IllegalArgumentException();
        String title=new String(Base64.decode(parts.get(1),Base64.URL_SAFE|Base64.NO_PADDING|Base64.NO_WRAP),StandardCharsets.UTF_8);
        if(title.contains("/") || title.contains("\\") || !title.matches(".+\\.(txt|epub|pdf)"))throw new IllegalArgumentException();
        return title;
    }
    private File file(Uri uri){
        name(uri);
        return new File(getContext().getCacheDir(),"book-"+uri.getPathSegments().get(0));
    }
    private File readable(Uri uri) {
        authorize();
        File f=file(uri);
        long age=System.currentTimeMillis()-f.lastModified();
        if(!f.isFile() || age<0 || age>=TTL || f.length()<=0 || f.length()>16777216)throw new SecurityException();
        return f;
    }
    public String getType(Uri uri){
        String name=name(uri);
        return name.endsWith(".txt")?"text/plain":name.endsWith(".pdf")?"application/pdf":"application/epub+zip";
    }
    public Cursor query(Uri uri,String[] columns,String selection,String[] args,String order){
        if(systemWriter() && columns!=null && columns.length==1 && columns[0].equals("delivered")){
            MatrixCursor receipt=new MatrixCursor(columns);
            receipt.newRow().add(receipts.contains(file(uri).getName())?1:0);
            return receipt;
        }
        File f=readable(uri);
        if(columns==null)columns=new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE};
        MatrixCursor cursor=new MatrixCursor(columns);
        MatrixCursor.RowBuilder row=cursor.newRow();
        for(String key:columns){
            if(key.equals(OpenableColumns.DISPLAY_NAME))row.add(name(uri));
            else if(key.equals(OpenableColumns.SIZE))row.add(f.length());
            else if(key.equals("mime_type"))row.add(getType(uri));
            else row.add(null);
        }
        return cursor;
    }
    public synchronized ParcelFileDescriptor openFile(Uri uri,String mode)throws FileNotFoundException {
        if(mode.equals("r")){
            File f=readable(uri);
            ParcelFileDescriptor result=ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_READ_ONLY);
            if(!systemWriter()){
                // The receiver retains the descriptor, never a reusable link to this file.
                if(!f.delete()){
                    try{result.close();}catch(IOException ignored){}
                    throw new SecurityException();
                }
                receipts.add(f.getName());
                timer.postDelayed(()->receipts.remove(f.getName()),TTL);
            }
            return result;
        }
        if(!systemWriter() || !(mode.equals("w") || mode.equals("wt")))throw new SecurityException();
        File f=file(uri);
        try{if(!f.createNewFile())throw new SecurityException();}
        catch(IOException e){throw new FileNotFoundException();}
        expire(f);
        return ParcelFileDescriptor.open(f,ParcelFileDescriptor.MODE_WRITE_ONLY);
    }
    public int delete(Uri uri,String where,String[] args){
        if(!systemWriter())throw new SecurityException();
        return file(uri).delete()?1:0;
    }
    public Uri insert(Uri uri,ContentValues v){throw new UnsupportedOperationException();}
    public int update(Uri uri,ContentValues v,String w,String[] a){throw new UnsupportedOperationException();}
}
