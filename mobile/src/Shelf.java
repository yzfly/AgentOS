package io.yzfly.agentos;

import android.content.*;
import android.database.*;
import android.database.sqlite.*;
import java.util.*;

final class Shelf extends SQLiteOpenHelper {
    Shelf(Context c){super(c,"desk.db",null,1);}
    public void onCreate(SQLiteDatabase d){
        d.execSQL("CREATE TABLE turns(id INTEGER PRIMARY KEY,thread TEXT NOT NULL,q TEXT NOT NULL,a TEXT NOT NULL,kind TEXT NOT NULL,stamp INTEGER NOT NULL)");
        d.execSQL("CREATE INDEX history ON turns(thread,id)");
    }
    public void onUpgrade(SQLiteDatabase d,int old,int latest){throw new IllegalStateException();}
    long add(String thread,String q,String a,String kind){
        ContentValues v=new ContentValues();
        v.put("thread",thread);v.put("q",q);v.put("a",a);v.put("kind",kind);v.put("stamp",System.currentTimeMillis());
        return getWritableDatabase().insertOrThrow("turns",null,v);
    }
    void finish(long id,String answer,String kind){
        ContentValues v=new ContentValues();v.put("a",answer);v.put("kind",kind);
        getWritableDatabase().update("turns",v,"id=?",new String[]{""+id});
    }
    static class Row {
        final long id; final String thread,q,a,kind;
        Row(Cursor r){id=r.getLong(0);thread=r.getString(1);q=r.getString(2);a=r.getString(3);kind=r.getString(4);}
    }
    List<Row> rows(String where,String... args){
        ArrayList<Row> out=new ArrayList<>();
        try(Cursor r=getReadableDatabase().rawQuery("SELECT id,thread,q,a,kind FROM turns "+where,args)){
            while(r.moveToNext())out.add(new Row(r));
        }
        return out;
    }
    List<Row> thread(String thread){return rows("WHERE thread=? ORDER BY id",thread);}
    List<Row> recent(){return rows("WHERE id IN (SELECT min(id) FROM turns GROUP BY thread) ORDER BY (SELECT max(t.id) FROM turns t WHERE t.thread=turns.thread) DESC");}
    List<Row> notes(){return rows("WHERE kind='note' ORDER BY id DESC");}
    String prompt(String thread,String text){
        String prefix="";
        for(Row r:rows("WHERE thread=? AND kind='chat' ORDER BY id DESC LIMIT 4",thread)){
            String item="问："+r.q+"\n答："+r.a+"\n";
            if(prefix.length()+item.length()>1200)break;
            prefix=item+prefix;
        }
        return prefix.isEmpty()?text:"参考本次对话的上文。\n"+prefix+"\n请回答新问题。\n"+text;
    }
}
