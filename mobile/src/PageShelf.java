package io.yzfly.agentos;

import android.content.*;
import android.database.*;
import android.database.sqlite.*;
import java.util.*;
import org.json.*;

/** Row zero holds the latest private checkpoint. A separate row is created only on save. */
final class PageShelf extends SQLiteOpenHelper {
    PageShelf(Context c){super(c,"comparisons.db",null,1);}
    public void onCreate(SQLiteDatabase db){
        db.execSQL("CREATE TABLE documents(id INTEGER PRIMARY KEY, title TEXT, data TEXT NOT NULL, body TEXT, stamp INTEGER)");
    }
    public void onUpgrade(SQLiteDatabase d,int old,int now){throw new IllegalStateException();}
    static final class Item {
        final long id,stamp;
        final String title;
        Item(Cursor c){id=c.getLong(0);title=c.getString(1);stamp=c.getLong(2);}
    }
    List<Item> list(){
        List<Item> rows=new ArrayList<>();
        try(Cursor c=getReadableDatabase().rawQuery("SELECT id,title,stamp FROM documents WHERE id>0 ORDER BY stamp DESC,id DESC",null)){
            while(c.moveToNext())rows.add(new Item(c));
        }
        return rows;
    }
    String get(long id,boolean body){
        try(Cursor c=getReadableDatabase().rawQuery("SELECT "+(body?"body":"data")+" FROM documents WHERE id=?",new String[]{""+id})){
            return c.moveToFirst()?c.getString(0):null;
        }
    }
    PageReport load(long id)throws JSONException{
        String s=get(id,false);
        return s==null?null:new PageReport(new JSONObject(s));
    }
    void remove(long id){getWritableDatabase().delete("documents","id=?",new String[]{""+id});}
    long put(PageReport task,boolean save)throws JSONException{
        ContentValues v=new ContentValues();
        v.put("data",task.json().toString());v.put("title",task.goal);v.put("stamp",System.currentTimeMillis());
        if(save)v.put("body",task.markdown());
        else v.put("id",0L);
        return getWritableDatabase().replaceOrThrow("documents",null,v);
    }
    void edit(long id,String s){
        if(id<=0)throw new IllegalArgumentException();
        ContentValues v=new ContentValues();
        v.put("body",s);v.put("stamp",System.currentTimeMillis());
        if(getWritableDatabase().update("documents",v,"id=?",new String[]{""+id})!=1)throw new IllegalStateException();
    }
}
