package io.yzfly.agentos;

import android.content.*;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;
import java.io.*;
import java.util.UUID;

/** A single capture destination, accessible to another UID only through its URI grant. */
public final class ShotProvider extends ContentProvider {
    static Uri allocate(Context c) throws IOException {
        String token=UUID.randomUUID().toString()+".jpg";
        File file=new File(c.getCacheDir(),token);
        if(!file.createNewFile())throw new IOException();
        return new Uri.Builder().scheme("content").authority(c.getPackageName()+".shot").appendPath(token).build();
    }
    static File target(Context c,Uri uri) throws FileNotFoundException {
        if(!"content".equals(uri.getScheme()) || !(c.getPackageName()+".shot").equals(uri.getAuthority())
                || uri.getPathSegments().size()!=1 || !uri.getLastPathSegment().matches("[0-9a-f-]{36}\\.jpg"))
            throw new FileNotFoundException();
        File f=new File(c.getCacheDir(),uri.getLastPathSegment());
        if(!f.isFile())throw new FileNotFoundException();
        return f;
    }
    public boolean onCreate(){return true;}
    public String getType(Uri uri){return "image/jpeg";}
    public ParcelFileDescriptor openFile(Uri uri,String mode) throws FileNotFoundException {
        File f=target(getContext(),uri);
        if(!mode.matches("r|w|wt|rw|rwt"))throw new FileNotFoundException();
        return ParcelFileDescriptor.open(f,ParcelFileDescriptor.parseMode(mode)&~ParcelFileDescriptor.MODE_CREATE);
    }
    public Cursor query(Uri uri,String[] projection,String filter,String[] args,String order){
        File f;
        try{f=target(getContext(),uri);}catch(IOException e){return null;}
        String[] cols=projection==null?new String[]{OpenableColumns.DISPLAY_NAME,OpenableColumns.SIZE}:projection;
        MatrixCursor result=new MatrixCursor(cols,1);
        MatrixCursor.RowBuilder row=result.newRow();
        for(String col:cols)row.add(OpenableColumns.DISPLAY_NAME.equals(col)?"receipt.jpg":OpenableColumns.SIZE.equals(col)?(Object)f.length():null);
        return result;
    }
    public Uri insert(Uri u,ContentValues v){throw new UnsupportedOperationException();}
    public int delete(Uri u,String s,String[] a){throw new UnsupportedOperationException();}
    public int update(Uri u,ContentValues v,String s,String[] a){throw new UnsupportedOperationException();}
}
