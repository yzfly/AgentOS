package io.yzfly.agentos;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.text.*;
import android.text.style.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.text.DateFormat;
import java.time.Instant;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.json.*;

final class PocketReview {
    static final int EXPORT=148,COPY=149;
    String copyUrl;
    CancellationSignal loading;
    static final String MISSING="sample://gallery\nsample://museum", LOGIN="sample://public\nsample://member";
    final Desk d;
    final CompareForm form;
    PageShelf shelf;
    PageReport task;
    String view="form",returnTo="form",notice="";
    int field;
    long doc,requested;
    PublicPage active;
    boolean writing;
    PocketReview(CompareForm form){this.form=form;d=form.d;}
    PageShelf store(){if(shelf==null)shelf=new PageShelf(d);return shelf;}
    void close(){cancel();if(shelf!=null)shelf.close();}
    void cancel(){copyUrl=null;if(loading!=null){loading.cancel();loading=null;}if(active!=null){active.cancel();active=null;}}
    void leave(){cancel();task=null;view="form";field=0;notice="";}
    void reset(){
        leave();
        store().remove(0);
    }
    void jump(String name){
        d.hide();view=name;d.render();
    }
    void back(){
        if(view.equals("form")){d.go("chat");return;}
        if(view.equals("document")){jump(returnTo);return;}
        cancel();jump("form");
    }
    String title(){
        switch(view){
            case "review":return "核对来源";
            case "document":return "比较文档";
            case "history":return "保存的文档";
            default:return "网页比较";
        }
    }
    LinearLayout footer(){
        LinearLayout foot=d.put(d.page,d.box(false));d.pad(foot,16,8);
        if(!notice.isEmpty()){d.put(foot,d.text(notice,14,d.blue,500));d.gap(foot,6);}
        return d.put(foot,d.box(true));
    }
    void action(LinearLayout parent,String label,boolean primary,Runnable run){
        TextView v=d.add(parent,d.mid(label,15,primary?Color.WHITE:d.blue,600),0,Desk.W,1);
        v.setMinHeight(d.px(50));d.pad(v,5,10);
        d.clickable(v,label,primary?0xff225ee5:d.light,16,run);
    }
    void space(LinearLayout parent){d.add(parent,new Space(d),9,1,0);}
    void choose(){
        new AlertDialog.Builder(d).setTitle("离线比较示例").setItems(new String[]{"北岸公园 · 票价不同","两座展馆 · 有缺项","海湾渡轮 · 需要登录"},(a,i)->form.replace(()->{
            if(i==0)form.example();
            else if(i==1)form.fill("两座展馆的参观成本","门票、停车费",MISSING,"");
            else form.fill("渡轮首班和票价","首班、票价",LOGIN,"");
        })).show();
    }
    boolean localOnly(){return MISSING.equals(form.value("urls"))||LOGIN.equals(form.value("urls"));}
    void formActions(){
        d.row(d.body,Glyph.GRID,"更多离线示例",this::choose);
        LinearLayout bar=footer();
        if(!localOnly()){
            action(bar,"在电脑上继续",false,form::review);space(bar);
        }
        action(bar,"在手机上比较",true,this::begin);
    }
    void begin(){
        if(active!=null)return;
        try{
            PageReport current=new PageReport(form.plan());
            PageReport prior=store().load(0);
            field=0;notice="";
            if(prior!=null&&prior.urls.equals(current.urls)){
                current.pages.putAll(prior.pages);current.excluded.addAll(prior.excluded);
                task=current;jump("review");
            }else grant(current,new ArrayList<>(current.urls));
        }catch(IllegalArgumentException e){d.toast(e.getMessage());}
        catch(Exception e){d.toast("无法打开上次进度，请检查本机存储");}
    }
    void grant(PageReport target,List<String> urls){
        if(active!=null||urls.isEmpty())return;
        String intro=target.demo()?"只使用内置虚构资料，不联网。":"将直接访问下列公开页面，每页最多 1 MiB。网站能看到你的网络地址。不会登录、提交表单、跟随跳转或传给模型。";
        d.hide();
        new AlertDialog.Builder(d).setTitle(target.demo()?"读取离线示例？":"允许本次读取？")
            .setMessage(intro+"\n\n"+String.join("\n",urls)+"\n\n正文摘录保存在本机。返回即可停止。")
            .setNegativeButton("取消",null).setPositiveButton("允许本次",(a,i)->{
                if(!d.screen.equals("compare")||active!=null)return;
                task=target;notice="";
                if(!checkpoint())return;
                active=new PublicPage();
                jump("review");fetch(active,urls,0);
            }).show();
    }
    void fetch(PublicPage reader,List<String> urls,int i){
        if(reader!=active)return;
        if(i==urls.size()){active=null;d.render();return;}
        String url=urls.get(i);
        d.queue.submit(()->{
            try{
                JSONObject row=reader.read(url);
                d.main.post(()->{
                    if(reader!=active||d.isDestroyed())return;
                    task.pages.put(url,row);task.matches.clear();
                    if(!checkpoint()){cancel();d.render();return;}
                    d.render();fetch(reader,urls,i+1);
                });
            }catch(Exception e){
                d.main.post(()->{if(active==reader){cancel();notice="已停止，已取得的来源会保留";d.render();}});
            }
        });
    }
    boolean checkpoint(){
        try{store().put(task,false);return true;}
        catch(Exception e){d.toast("无法保存进度，请检查剩余空间");return false;}
    }
    void show(){
        switch(view){
            case "review":review();return;
            case "history":history();return;
            case "document":document();return;
            default:throw new IllegalStateException();
        }
    }
    void flip(int delta){
        int next=field+delta;
        if(next<0||next>=task.fields.size())return;
        field=next;d.render();
    }
    LinearLayout swipeBox(){
        LinearLayout card=new LinearLayout(d){
            float x,y;
            public boolean onInterceptTouchEvent(MotionEvent e){
                if(e.getActionMasked()==MotionEvent.ACTION_DOWN){x=e.getX();y=e.getY();}
                if(e.getActionMasked()==MotionEvent.ACTION_MOVE&&Math.abs(e.getX()-x)>d.px(18)&&Math.abs(e.getX()-x)>Math.abs(e.getY()-y)*1.5)return true;
                return false;
            }
            public boolean onTouchEvent(MotionEvent e){
                if(e.getActionMasked()==MotionEvent.ACTION_UP&&Math.abs(e.getX()-x)>d.px(48)&&Math.abs(e.getX()-x)>Math.abs(e.getY()-y)*1.5)
                    flip(e.getX()<x?1:-1);
                return true;
            }
        };
        card.setOrientation(LinearLayout.VERTICAL);return d.put(d.body,card);
    }
    void chooseCopy(String url){
        if(active!=null||copyUrl!=null||loading!=null)return;
        new AlertDialog.Builder(d).setTitle("关联公开网页副本？")
            .setMessage(url+"\n\n请只选择本人确认公开的 UTF-8 静态 HTML，最大 1 MiB。不执行脚本。只摘录本地文本，网址与内容的对应关系未经核验。云端文件提供方可能联网。")
            .setNegativeButton("取消",null).setPositiveButton("选择网页副本",(a,i)->{
                copyUrl=url;
                Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("text/html").putExtra(Intent.EXTRA_LOCAL_ONLY,true);
                try{d.startActivityForResult(intent,COPY);}
                catch(RuntimeException e){copyUrl=null;d.toast("未找到文件管理器");}
            }).show();
    }
    void finishCopy(int code,Intent result){
        String url=copyUrl;copyUrl=null;
        Uri uri=result==null?null:result.getData();
        if(code!=Activity.RESULT_OK||url==null||uri==null||!"content".equals(uri.getScheme())){
            d.toast("未关联文件，原进度已保留");return;
        }
        if(task==null||!view.equals("review")||!task.urls.contains(url)||task.usable(url)){
            d.toast("比较任务已变化，请重新选择");return;
        }
        CancellationSignal token=new CancellationSignal();loading=token;
        notice="正在核对网页副本…";d.render();
        d.queue.submit(()->{
            try{
                JSONObject page;
                try(android.content.res.AssetFileDescriptor fd=d.getContentResolver().openAssetFileDescriptor(uri,"r",token)){
                    if(fd==null||fd.getLength()>PublicPage.LIMIT)throw new IOException();
                    try(InputStream in=fd.createInputStream()){
                        page=PublicPage.localCopy(url,in,token::isCanceled);
                    }
                }
                d.main.post(()->{
                    if(loading!=token||d.isDestroyed())return;
                    loading=null;
                    task.pages.put(url,page);task.matches.clear();
                    notice=checkpoint()?"已关联本地副本，网址未经核验":"仅本次可用，未保存快照";
                    d.render();
                });
            }catch(Exception e){
                String why=e instanceof PublicPage.Refused?e.getMessage():"请选用 1 MiB 内的 UTF-8 静态 HTML";
                d.main.post(()->{
                    if(loading==token&&!d.isDestroyed()){loading=null;notice=why;d.render();}
                });
            }
        });
    }
    void review(){
        if(task==null){view="form";form.render();return;}
        d.put(d.body,d.text(task.goal,22,d.ink,650));d.gap(d.body,12);
        LinearLayout summary=d.put(d.body,d.box(false));summary.setBackground(d.rounded(d.light,18));d.pad(summary,16,14);
        String status=active==null?task.summary():"正在读取  ·  "+task.pages.size()+" / "+task.urls.size();
        d.put(summary,d.text(status,16,d.blue,600));
        if(task.demo()){d.gap(summary,5);d.put(summary,d.text("离线示例，资料为虚构",13,d.muted,450));}
        if(loading!=null){
            action(footer(),"取消导入",false,()->{cancel();notice="未导入副本";d.render();});return;
        }
        if(active!=null){
            action(footer(),"停止读取",false,()->{cancel();notice="已暂停，继续前会再次确认";d.render();});return;
        }
        String key=task.fields.get(field);
        LinearLayout panel=swipeBox();
        LinearLayout pager=d.put(panel,d.box(true));d.gap(panel,4);
        TextView left=d.button(pager,Glyph.BACK,"上一项",d.blue,()->flip(-1));
        d.add(pager,d.mid(key+"   "+(field+1)+" / "+task.fields.size(),16,d.ink,600),0,Desk.W,1);
        TextView right=d.button(pager,Glyph.BACK,"下一项",d.blue,()->flip(1));right.setRotation(180);
        left.setEnabled(field>0);right.setEnabled(field+1<task.fields.size());
        if(!left.isEnabled())left.setAlpha(.25f);
        if(!right.isEnabled())right.setAlpha(.25f);
        List<String> remaining=new ArrayList<>();
        for(String url:task.urls){
            JSONObject row=task.pages.get(url);
            if(row==null){remaining.add(url);continue;}
            boolean off=task.excluded.contains(url);
            String quote=task.match(url,key),name=row.optString("title",url);
            LinearLayout box=d.put(panel,d.box(false));box.setBackground(d.rounded(d.mist,17));d.pad(box,15,12);
            d.put(box,d.text(name,14,d.muted,500));d.gap(box,5);
            String label=off?"已排除":row.has("error")?row.optString("error"):quote==null?"未找到":quote;
            d.put(box,d.text(label,18,off?d.muted:d.ink,600));
            if(row.has("copy"))d.put(box,d.text("本地副本 · 网址未经核验",13,d.muted,450));
            if(row.optBoolean("limited"))d.put(box,d.text("仅检查了部分正文",13,d.muted,450));
            LinearLayout tools=d.put(box,d.box(true));
            if(!off&&row.has("text"))small(tools,"看原文",name,()->source(row,quote));
            else if(!off)small(tools,"重试",name,()->grant(task,Collections.singletonList(url)));
            if(!off&&row.has("error")&&!task.demo())small(tools,"选副本",name,()->chooseCopy(url));
            small(tools,off?"恢复":"排除",name,()->{
                if(off)task.excluded.remove(url);else task.excluded.add(url);
                checkpoint();d.render();
            });
            d.gap(panel,10);
        }
        if(!remaining.isEmpty())d.row(d.body,Glyph.RELOAD,"继续读取剩余来源",()->grant(task,remaining));
        d.row(d.body,Glyph.FILE,"我的判断",()->editText("我的判断",task.notes,8000,s->{
            task.notes=s;d.prefs.edit().putString("comparison.notes",s).apply();checkpoint();d.render();
        }));
        if(!task.notes.isEmpty())d.put(d.body,d.text(task.notes,15,d.ink,450));
        d.gap(d.body,16);
        LinearLayout bar=footer();
        action(bar,"调整比较项",false,this::back);
        if(task.count()>0){space(bar);action(bar,"保存文档",true,this::save);}
    }
    void small(LinearLayout parent,String action,String name,Runnable click){
        TextView t=d.add(parent,d.mid(action,14,d.blue,500),0,Desk.W,1);t.setMinHeight(d.px(46));
        d.clickable(t,action+" · "+name,0,14,click);
    }
    void source(JSONObject row,String quote){
        Dialog dialog=new Dialog(d);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout pane=d.box(false);pane.setBackground(d.rounded(d.paper,22));d.pad(pane,20,15);
        d.put(pane,d.text(row.optString("title"),19,d.ink,650));
        String stamp=DateFormat.getDateTimeInstance().format(Date.from(Instant.parse(row.optString("time"))));
        if(row.has("copy"))stamp="网址未经核验 · 导入时间 "+stamp;
        TextView url=d.put(pane,d.text(row.optString("url")+"\n"+stamp,13,d.muted,450));url.setTextIsSelectable(true);
        d.gap(pane,12);
        ScrollView scroll=d.add(pane,new ScrollView(d),Desk.F,0,1);
        TextView body=d.text("",16,d.ink,450);body.setTextIsSelectable(true);
        SpannableString text=new SpannableString(row.optString("text"));
        int index=quote==null?-1:text.toString().indexOf(quote);
        if(index>=0)text.setSpan(new BackgroundColorSpan(d.dark?0xff38537e:0xffffdf92),index,index+quote.length(),Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        body.setText(text);scroll.addView(body);
        LinearLayout buttons=d.put(pane,d.box(true));action(buttons,"收起原文",false,dialog::dismiss);
        dialog.setContentView(pane);
        Window w=dialog.getWindow();w.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));w.setGravity(Gravity.BOTTOM);
        dialog.show();w.setLayout(Math.min(d.px(680),d.root.getWidth()),(int)(d.root.getHeight()*.70));
        if(index>0)body.post(()->{Layout layout=body.getLayout();if(layout!=null)scroll.scrollTo(0,Math.max(0,layout.getLineTop(layout.getLineForOffset(index))-d.px(40)));});
    }
    void editText(String title,String current,int max,java.util.function.Consumer<String> save){
        EditText box=new EditText(d);
        box.setGravity(Gravity.START|Gravity.TOP);box.setMinLines(3);box.setMaxLines(12);
        box.setText(current);box.setSelection(current.length());box.setFilters(new InputFilter[]{new InputFilter.LengthFilter(max)});
        AlertDialog dialog=new AlertDialog.Builder(d).setTitle(title).setView(box).setNegativeButton("取消",null).setPositiveButton("保存修改",null).show();
        dialog.getButton(DialogInterface.BUTTON_POSITIVE).setOnClickListener(v->{
            try{
                String s=box.getText().toString();
                CompareForm.check(s);
                if(s.trim().isEmpty()&&max>8000)throw new IllegalArgumentException("请保留文档内容");
                save.accept(s);dialog.dismiss();
            }catch(IllegalArgumentException e){d.toast(e.getMessage());}
            catch(RuntimeException e){d.toast("没有保存修改，请检查存储空间");}
        });
    }
    void save(){
        new AlertDialog.Builder(d).setTitle("保存到本机？").setMessage("新建一份可编辑的比较文档，保留本次的来源快照和判断。不会覆盖已有文档。")
            .setNegativeButton("再核对",null).setPositiveButton("确认保存",(a,i)->{
                try{
                    doc=store().put(task,true);
                    if(!task.markdown().equals(store().get(doc,true)))throw new IOException();
                    notice="文档已保存到本机";returnTo="review";jump("document");
                }catch(Exception e){d.toast("未能确认保存，请检查本机存储");}
            }).show();
    }
    void history(){
        List<PageShelf.Item> rows=store().list();
        if(rows.isEmpty())d.caption(d.body,"还没有文档。完成比较后，点「保存文档」。");
        for(PageShelf.Item item:rows){
            d.row(d.body,Glyph.FILE,item.title,()->{doc=item.id;notice="";returnTo="history";jump("document");});
            d.caption(d.body,DateFormat.getDateTimeInstance().format(new Date(item.stamp)));
            d.rule(d.body);
        }
    }
    void document(){
        String body=store().get(doc,true);
        if(body==null){view="history";history();return;}
        d.put(d.body,d.text("本机文档  ·  Markdown",13,d.blue,600));d.gap(d.body,8);
        TextView preview=d.put(d.body,d.text(body,15,d.ink,450));preview.setTextIsSelectable(true);
        try{
            PageReport saved=store().load(doc);
            d.gap(d.body,12);d.put(d.body,d.text("保存时的来源",16,d.ink,600));
            for(String url:saved.urls)if(saved.usable(url)){
                JSONObject row=saved.pages.get(url);
                d.row(d.body,Glyph.FILE,row.optString("title"),()->source(row,null));
            }
        }catch(JSONException e){d.caption(d.body,"原文快照无法读取，文档仍然保留");}
        d.row(d.body,Glyph.CLOSE,"删除此文档",()->new AlertDialog.Builder(d).setTitle("删除这份本机文档？")
            .setMessage("同时删除这份文档保存的来源快照。已导出的文件会保留。").setNegativeButton("取消",null)
            .setPositiveButton("删除",(a,i)->{store().remove(doc);notice="";jump("history");}).show());
        LinearLayout bar=footer();
        action(bar,"编辑",false,()->editText("编辑文档",body,96000,s->{store().edit(doc,s);notice="修改已保存";d.render();}));
        space(bar);
        action(bar,writing?"正在导出…":"导出文档",true,()->{
            if(writing||requested!=0)return;
            new AlertDialog.Builder(d).setTitle("导出 Markdown 文档？").setMessage("将保存当前文档中的文字和链接，不含网页快照。请选择可信的本地位置。")
                .setNegativeButton("取消",null).setPositiveButton("选择保存位置",(a,i)->{
                    requested=doc;
                    Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("text/markdown").putExtra(Intent.EXTRA_TITLE,"comparison-"+System.currentTimeMillis()+".md");
                    try{d.startActivityForResult(intent,EXPORT);}
                    catch(RuntimeException e){requested=0;d.toast("请安装可用的文件管理器");}
                }).show();
        });
    }
    void finish(int code,Intent result){
        long id=requested;requested=0;
        Uri uri=result==null?null:result.getData();
        if(code!=Activity.RESULT_OK||id<=0||uri==null||!"content".equals(uri.getScheme())){d.toast("未导出，本机文档仍在");return;}
        String body=store().get(id,true);
        if(body==null){d.toast("未找到文档");return;}
        writing=true;
        d.queue.submit(()->{
            boolean ok=false;
            try(OutputStream stream=d.getContentResolver().openOutputStream(uri,"wt")){
                stream.write(body.getBytes(StandardCharsets.UTF_8));ok=true;
            }catch(Exception e){ok=false;}
            String msg=ok?"已导出 Markdown 文档":"导出失败，本机文档仍在";
            d.main.post(()->{
                writing=false;if(d.isDestroyed())return;
                if(view.equals("document")&&doc==id){notice=msg;d.render();}else d.toast(msg);
            });
        });
    }
}
