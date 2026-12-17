package io.yzfly.agentos;

import android.app.*;
import android.content.*;
import android.content.pm.*;
import android.content.res.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.os.*;
import android.provider.Settings;
import android.text.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

public final class Desk extends Activity {
    static final int F=-1,W=-2;
    int ink,muted,blue,paper,light,line,mist;
    boolean dark,wide,working;
    Typeface cn,latin;
    final DirectTransfer transfer=new DirectTransfer(this);
    final CompareForm comparison=new CompareForm(this);
    protected void onSaveInstanceState(Bundle state){
        super.onSaveInstanceState(state);
        if(screen.equals("compare"))state.putBoolean("compare",true);
        state.putString("export",comparison.pending);
        state.putLong("docExport",comparison.reader.requested);
        if(comparison.reader.view.equals("document"))state.putLong("document",comparison.reader.doc);
    }
    protected void onActivityResult(int code,int result,Intent data){
        if(transfer.result(code,result,data))return;
        if(code==CompareForm.REQUEST)comparison.finishExport(result,data);
        else if(code==PocketReview.COPY)comparison.reader.finishCopy(result,data);
        else if(code==PocketReview.EXPORT)comparison.reader.finish(result,data);
        else super.onActivityResult(code,result,data);
    }
    Shelf shelf;
    SharedPreferences prefs;
    Brain brain;
    final Handler main=new Handler(Looper.getMainLooper());
    final ExecutorService queue=Executors.newSingleThreadExecutor();
    final ScheduledExecutorService clock=Executors.newSingleThreadScheduledExecutor();
    FrameLayout root;
    LinearLayout page,body,bar,composer;
    ScrollView scroll;
    EditText edit;
    TextView send,status,stream,microphone;
    Recorder recorder;
    VoiceDraft hearing,revision;
    LinearLayout voiceTools;
    boolean previewReady;
    int voiceCursor=-1;
    String checkResult="",checkText="你好，欢迎使用智能桌面。";
    String asr(){
        String choice=prefs.getString("dictation","whisper");
        if(brain.ready(choice))return choice;
        return brain.ready("whisper")?"whisper":brain.ready("qwen")?"qwen":"whisper";
    }
    boolean recording(){return recorder!=null&&!recorder.done;}
    void finishRecording(){
        if(!recording())return;
        recorder.done=true;
        message="正在本机听写";
        status.setText(message+"   ·   停止");
        updateSend();
    }
    public void onRequestPermissionsResult(int code,String[] permissions,int[] results){
        super.onRequestPermissionsResult(code,permissions,results);
        if(code==4&&screen.equals("chat")&&!working){
            if(results.length>0&&results[0]==PackageManager.PERMISSION_GRANTED)dictate();
            else toast("未获得麦克风权限，可以继续打字");
        }
    }
    void dictate(){
        if(recording()){finishRecording();return;}
        if(working)return;
        String kind=asr();
        if(!brain.ready(kind)){go("voice");toast("请先准备听写模型");return;}
        if(checkSelfPermission(android.Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{android.Manifest.permission.RECORD_AUDIO},4);return;
        }
        hide();
        Recorder mic=new Recorder();recorder=mic;
        revision=null;previewReady=false;
        boolean pair=prefs.getBoolean("voicePair",false)&&brain.ready("whisper")&&brain.ready("qwen");
        VoiceDraft take=new VoiceDraft(thread,edit.getText().toString(),edit.getSelectionStart(),edit.getSelectionEnd(),kind,pair);
        hearing=take;
        run("正在启动麦克风",()->brain.dictate(mic,take,this::progress,()->main.post(()->{
            if(isDestroyed()||hearing!=take||stopping||take.edited)return;
            previewReady=true;showVoiceTools();
        })));
    }
    String screen="chat",thread,draft="",message="",partial="";
    long inflight=-1;
    int serial;
    final Runnable idleSave=()->{if(edit!=null)saveDraft();};
    int px(float v){return Math.round(v*getResources().getDisplayMetrics().density);}
    int u(int n){return n<0?n:px(n);}
    void pad(View v,int x,int y){v.setPadding(px(x),px(y),px(x),px(y));}
    LinearLayout box(boolean row){
        LinearLayout b=new LinearLayout(this);b.setOrientation(row?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        if(row)b.setGravity(Gravity.CENTER_VERTICAL);return b;
    }
    <V extends View> V add(LinearLayout p,V v,int w,int h,float weight){
        p.addView(v,new LinearLayout.LayoutParams(u(w),u(h),weight));return v;
    }
    <V extends View> V put(LinearLayout p,V v){return add(p,v,F,W,0);}
    void gap(LinearLayout p,int n){add(p,new Space(this),1,n,0);}
    GradientDrawable rounded(int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(px(radius));return d;
    }
    void clickable(View v,String name,int fill,int radius,Runnable r){
        v.setContentDescription(name);v.setFocusable(true);
        v.setBackground(new RippleDrawable(ColorStateList.valueOf(dark?0x35b5caff:0x255783ed),rounded(fill,radius),rounded(Color.WHITE,radius)));
        v.setOnClickListener(x->r.run());
    }
    TextView text(String label,int sp,int color,int weight){
        TextView t=new TextView(this);t.setText(label);t.setTextSize(sp);t.setTextColor(color);
        t.setTypeface(Typeface.create(label.equals("AgentOS")?latin:cn,weight,false));t.setIncludeFontPadding(false);
        t.setGravity(Gravity.CENTER_VERTICAL);t.setLineSpacing(px(2),1);return t;
    }
    TextView mid(String s,int size,int c,int weight){TextView v=text(s,size,c,weight);v.setGravity(Gravity.CENTER);return v;}
    void icon(TextView v,String path,int color,int size){v.setCompoundDrawablesWithIntrinsicBounds(new Glyph(path,color,px(size)),null,null,null);}
    TextView button(LinearLayout p,String d,String name,int c,Runnable a){
        TextView v=add(p,mid("",16,c,500),48,48,0);
        icon(v,d,c,22);pad(v,13,0);clickable(v,name,0,24,a);v.setTooltipText(name);return v;
    }
    TextView row(LinearLayout p,String d,String name,Runnable action){
        TextView v=put(p,text(name,16,ink,500));v.setMinHeight(px(56));pad(v,14,12);v.setMaxLines(2);
        v.setEllipsize(TextUtils.TruncateAt.END);v.setCompoundDrawablePadding(px(14));icon(v,d,blue,21);
        clickable(v,name,0,14,action);return v;
    }
    void caption(LinearLayout p,String name){TextView v=put(p,text(name,13,muted,500));pad(v,14,9);}
    void rule(LinearLayout p){add(p,new View(this),F,1,0).setBackgroundColor(line);}
    void logo(LinearLayout p,int size){ImageView im=put(p,new ImageView(this));im.setImageResource(R.drawable.assistant);
        im.setScaleType(ImageView.ScaleType.FIT_CENTER);im.getLayoutParams().height=px(size);}
    void colors(){
        Configuration c=getResources().getConfiguration();
        dark=(c.uiMode&Configuration.UI_MODE_NIGHT_MASK)==Configuration.UI_MODE_NIGHT_YES;
        wide=c.screenWidthDp>=720;
        paper=dark?0xff15171c:0xffffffff;ink=dark?0xfff1f4fb:0xff191f2d;
        muted=dark?0xffaeb9ce:0xff58647a;blue=dark?0xff96b7ff:0xff2754d9;
        light=dark?0xff273452:0xffedf3ff;line=dark?0xff303540:0xffe9edf5;
        mist=dark?0xff1c2028:0xfff6f8fc;
        getWindow().setStatusBarColor(paper);getWindow().setNavigationBarColor(paper);
        getWindow().getDecorView().setSystemUiVisibility(dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
    }
    public void onCreate(Bundle state){
        super.onCreate(state);cn=Typeface.createFromAsset(getAssets(),"MiSansVF.ttf");
        latin=Typeface.createFromAsset(getAssets(),"InterVariable.ttf");
        shelf=new Shelf(this);brain=new Brain(this);prefs=getSharedPreferences("desk",MODE_PRIVATE);
        shelf.getWritableDatabase().execSQL("UPDATE turns SET kind='stopped', a='上次回答已中断' WHERE kind='pending'");
        thread=prefs.getString("current","new");
        draft=prefs.getString("draft."+thread,"");
        if(state!=null){
            if(state.getBoolean("compare"))screen="compare";
            comparison.pending=state.getString("export");
            comparison.reader.requested=state.getLong("docExport");
            comparison.reader.doc=state.getLong("document");
            if(comparison.reader.doc>0){comparison.reader.view="document";comparison.reader.returnTo="history";}
        }
        root=new FrameLayout(this);setContentView(root);render();
    }
    public void onConfigurationChanged(Configuration c){super.onConfigurationChanged(c);saveDraft();render();}
    public void onBackPressed(){
        if(screen.equals("compare")){comparison.reader.back();return;}
        if(screen.equals("voice")){go("settings");return;}
        if(!screen.equals("chat")){go("chat");return;}
        if(working){cancel();return;}
        if(!shelf.thread(thread).isEmpty()){newChat();return;}
        moveTaskToBack(true);
    }
    public void onPause(){if(hearing!=null)cancel();saveDraft();super.onPause();}
    public void onDestroy(){
        transfer.close();comparison.reader.close();
        if(recorder!=null)recorder.done=true;main.removeCallbacksAndMessages(null);brain.cancel();queue.shutdownNow();clock.shutdownNow();shelf.close();super.onDestroy();
    }
    void saveDraft(){
        if(edit==null)return;
        draft=edit.getText().toString();prefs.edit().putString("draft."+thread,draft).apply();
    }
    void hide(){
        ((InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).hideSoftInputFromWindow(root.getWindowToken(),0);
    }
    void go(String target){if(screen.equals("compare")&&!target.equals("compare"))comparison.reader.leave();if(hearing!=null)cancel();revision=null;saveDraft();hide();screen=target;render();}
    void switchTo(String id){
        if(working){toast("请先停止当前任务");return;}
        saveDraft();thread=id;draft=prefs.getString("draft."+id,"");prefs.edit().putString("current",id).apply();
        edit=null;go("chat");
    }
    void newChat(){
        if(working){toast("请先停止当前任务");return;}
        if(shelf.thread(thread).isEmpty()){go("chat");return;}
        switchTo("new");
    }
    void toast(String s){Toast.makeText(this,s,Toast.LENGTH_SHORT).show();}
    void render(){
        colors();root.removeAllViews();voiceTools=null;edit=null;send=null;stream=null;
        LinearLayout host=box(true);root.addView(host,new FrameLayout.LayoutParams(F,F));host.setBackgroundColor(paper);
        if(wide){
            LinearLayout rail=add(host,box(false),248,F,0);rail.setBackgroundColor(mist);pad(rail,10,10);
            row(rail,Glyph.NEW,"新对话",this::newChat);
            ScrollView list=add(rail,new ScrollView(this),F,0,1);LinearLayout menu=box(false);list.addView(menu);history(menu);
        }
        FrameLayout frame=add(host,new FrameLayout(this),0,F,1);
        boolean chat=screen.equals("chat"),empty=chat&&shelf.thread(thread).isEmpty();
        if(empty&&!dark){
            ImageView waves=new ImageView(this);waves.setImageResource(R.drawable.tide);waves.setScaleType(ImageView.ScaleType.FIT_XY);
            frame.addView(waves,new FrameLayout.LayoutParams(F,px(wide?145:220),Gravity.BOTTOM));
        }
        page=box(false);frame.addView(page,new FrameLayout.LayoutParams(F,F));
        bar=add(page,box(true),F,58,0);pad(bar,8,0);
        if(chat){
            if(wide)button(bar,Glyph.SETTINGS,"模型与设置",ink,()->go("settings"));
            else if(empty)button(bar,Glyph.MENU,"历史与应用",ink,()->go("menu"));
            else button(bar,Glyph.BACK,"返回",ink,this::onBackPressed);
            TextView title=add(bar,mid("AgentOS",19,ink,650),0,F,1);
            clickable(title,"模型与设置",0,16,()->go("settings"));
            button(bar,Glyph.NEW,"新对话",ink,this::newChat);
        }else{
            if(screen.equals("voice"))button(bar,Glyph.BACK,"返回设置",ink,()->go("settings"));
            else if(screen.equals("compare")&&!comparison.reader.view.equals("form"))button(bar,Glyph.BACK,"返回比较",ink,comparison.reader::back);
            else button(bar,Glyph.BACK,"返回对话",ink,()->go("chat"));
            String t=screen.equals("compare")?comparison.reader.title():screen.equals("voice")?"语音与听写":screen.equals("menu")?"历史与应用":screen.equals("notes")?"我的便笺":screen.equals("apps")?"本机应用":"模型与设置";
            add(bar,mid(t,18,ink,600),0,F,1);
            if(screen.equals("compare")&&comparison.reader.view.equals("form"))button(bar,Glyph.FILE,"保存的比较文档",blue,()->comparison.reader.jump("history"));
            else if(screen.equals("notes"))button(bar,Glyph.NEW,"写便笺",blue,()->preset("记下 "));
            else button(bar,Glyph.CHAT,"回到对话",ink,()->go("chat"));
        }
        scroll=add(page,new ScrollView(this),F,0,1);scroll.setFillViewport(true);
        body=box(false);scroll.addView(body,new ScrollView.LayoutParams(F,W));
        int width=getResources().getConfiguration().screenWidthDp-(wide?248:0);
        int margin=Math.max(16,(width-680)/2);pad(body,margin,6);
        if(chat)dashboard(empty);
        else if(screen.equals("compare"))comparison.render();
        else if(screen.equals("menu"))history(body);
        else if(screen.equals("notes"))notes();
        else if(screen.equals("apps"))apps();
        else if(screen.equals("voice"))voice();
        else settings();
        status=put(page,mid(message,13,blue,500));pad(status,8,8);status.setMinHeight(px(44));
        status.setVisibility(working?View.VISIBLE:View.GONE);
        clickable(status,"停止当前任务",light,12,this::cancel);
        status.setText(message+"   ·   停止");
        if(chat){
            input(margin);
            if(!empty)bottom();
        }
    }
    void bottom(){scroll.post(()->scroll.scrollTo(0,body.getHeight()));}
    void history(LinearLayout p){
        row(p,Glyph.COMPARE,"网页比较",()->comparison.open(""));
        row(p,Glyph.CAMERA,"整理票据",this::receipts);
        row(p,Glyph.POWER,"看电量",()->{if(!working){go("chat");submit("查看电量");}});
        row(p,Glyph.GRID,"本机应用",()->go("apps"));row(p,Glyph.FILE,"我的便笺",()->go("notes"));
        row(p,Glyph.MIC,"语音与听写",()->go("voice"));
        row(p,Glyph.SETTINGS,"模型与设置",()->go("settings"));gap(p,8);rule(p);gap(p,12);
        caption(p,"最近对话");
        List<Shelf.Row> all=shelf.recent();
        if(all.isEmpty())caption(p,"开始对话后，可以从这里继续。");
        for(Shelf.Row r:all)row(p,Glyph.CHAT,r.q,()->switchTo(r.thread));
    }
    void notes(){
        List<Shelf.Row> items=shelf.notes();
        if(items.isEmpty()){gap(body,40);put(body,mid("还没有便笺",20,ink,600));caption(body,"在对话框里输入「记下」和内容，便笺会保存在本机。");row(body,Glyph.NEW,"写第一张便笺",()->preset("记下 "));}
        for(Shelf.Row r:items){
            TextView n=put(body,text(noteText(r.q),17,ink,500));pad(n,10,17);n.setTextIsSelectable(true);
            row(body,Glyph.CHAT,"回到这次对话",()->switchTo(r.thread));rule(body);
        }
    }
    List<ResolveInfo> installed(){
        List<ResolveInfo> list=new ArrayList<>(getPackageManager().queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER),0));
        list.removeIf(r->r.activityInfo.packageName.equals(getPackageName())||!r.activityInfo.exported);
        list.sort(new ResolveInfo.DisplayNameComparator(getPackageManager()));return list;
    }
    void open(ResolveInfo r){
        try{startActivity(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
            .setClassName(r.activityInfo.packageName,r.activityInfo.name).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK|Intent.FLAG_ACTIVITY_RESET_TASK_IF_NEEDED));}
        catch(Exception e){toast("应用暂时无法打开");}
    }
    void apps(){
        int cols=Math.max(2,Math.min(6,(getResources().getConfiguration().screenWidthDp-(wide?248:0)-32)/78));
        LinearLayout r=null;int i=0;
        for(ResolveInfo info:installed()){
            if(i++%cols==0)r=put(body,box(true));
            String name=info.loadLabel(getPackageManager()).toString();
            TextView t=add(r,mid(name,13,ink,500),0,92,1);
            t.setMaxLines(1);t.setEllipsize(TextUtils.TruncateAt.END);pad(t,4,10);
            Drawable icon=info.loadIcon(getPackageManager());icon.setBounds(0,0,px(44),px(44));
            t.setCompoundDrawables(null,icon,null,null);t.setCompoundDrawablePadding(px(7));clickable(t,name,0,16,()->open(info));
        }
        while(i++%cols!=0)add(r,new Space(this),0,1,1);
    }
    void input(int margin){
        LinearLayout edge=put(page,box(false));edge.setClipToPadding(false);edge.setClipChildren(false);pad(edge,margin,16);
        voiceTools=put(edge,box(false));
        composer=put(edge,box(true));composer.setBackground(rounded(dark?mist:Color.WHITE,29));composer.setElevation(px(3));pad(composer,4,5);
        button(composer,Glyph.PLUS,"工具与应用",muted,()->go("menu"));
        edit=add(composer,new EditText(this),0,W,1);edit.setTypeface(cn);edit.setTextSize(16);
        edit.setMinHeight(px(48));edit.setMaxLines(5);edit.setTextColor(ink);edit.setHintTextColor(muted);
        edit.setBackground(null);pad(edit,2,8);edit.setHint("想让我做什么？");
        edit.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE|InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        edit.setImeOptions(EditorInfo.IME_FLAG_NO_EXTRACT_UI|EditorInfo.IME_ACTION_SEND);
        edit.setText(draft);edit.setSelection(voiceCursor>=0?Math.min(voiceCursor,draft.length()):draft.length());voiceCursor=-1;
        edit.setOnEditorActionListener((v,id,e)->{
            if(id==EditorInfo.IME_ACTION_SEND||(e!=null&&e.getKeyCode()==KeyEvent.KEYCODE_ENTER&&!e.isShiftPressed()&&e.getAction()==KeyEvent.ACTION_DOWN)){
                if(!working)submit();return true;
            }return false;
        });
        microphone=button(composer,Glyph.MIC,"语音输入",muted,this::dictate);
        send=button(composer,Glyph.UP,"发送",Color.WHITE,()->{if(working)cancel();else submit();});
        edit.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int b,int c){}
            public void onTextChanged(CharSequence s,int a,int b,int c){}
            public void afterTextChanged(Editable e){
                if(revision!=null||hearing!=null){
                    revision=null;
                    if(hearing!=null){hearing.edited=true;cancel();}
                    showVoiceTools();
                }
                updateSend();main.removeCallbacks(idleSave);main.postDelayed(idleSave,280);
            }
        });
        updateSend();showVoiceTools();
        scroll.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob)->{
            if(screen.equals("chat")&&edit!=null&&edit.isFocused()&&b<ob)bottom();
        });
    }
    void chip(LinearLayout row,String title,boolean primary,Runnable action){
        TextView b=add(row,mid(title,14,primary?Color.WHITE:blue,600),W,48,0);
        pad(b,16,0);clickable(b,title,primary?0xff315bed:light,24,action);
    }
    void showVoiceTools(){
        if(voiceTools==null)return;
        voiceTools.removeAllViews();voiceTools.setVisibility(View.GONE);
        if(edit==null)return;
        VoiceDraft pending=hearing,change=revision;
        if(working&&pending!=null&&previewReady&&!stopping&&!pending.accepted&&!pending.edited){
            LinearLayout panel=put(voiceTools,box(true));panel.setBackground(rounded(mist,19));pad(panel,12,10);
            LinearLayout copy=add(panel,box(false),0,W,1);
            put(copy,text(Brain.speechName(pending.engine)+" 初稿",13,muted,500));
            TextView preview=put(copy,text(pending.first,16,ink,500));
            preview.setMaxLines(3);preview.setEllipsize(TextUtils.TruncateAt.END);
            preview.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            add(panel,new Space(this),8,1,0);
            chip(panel,"用这份",true,()->{
                if(hearing!=pending||stopping||pending.accepted||!pending.unchanged(thread,edit.getText().toString()))return;
                pending.accepted=true;previewReady=false;brain.cancel();showVoiceTools();
                status.setText("正在放入草稿");
            });
        }else if(!working&&change!=null&&change.matches(thread,edit.getText().toString())){
            LinearLayout actions=put(voiceTools,box(true));
            if(change.hasChoice()){
                chip(actions,"核对听写",true,()->review(change));
                add(actions,new Space(this),8,1,0);
            }
            chip(actions,"撤销听写",false,()->replaceVoice(change,true,false));
        }else return;
        gap(voiceTools,10);voiceTools.setVisibility(View.VISIBLE);
    }
    void replaceVoice(VoiceDraft take,boolean undo,boolean alternate){
        if(working||edit==null||revision!=take||!take.matches(thread,edit.getText().toString()))return;
        take.alternate=alternate;
        revision=null;
        edit.setText(undo?take.before:take.output());
        if(undo)edit.setSelection(take.start,take.end);
        else{edit.setSelection(take.start+take.words().length());revision=take;}
        saveDraft();showVoiceTools();
    }
    void review(VoiceDraft take){
        if(working||edit==null||revision!=take||!take.hasChoice()||!take.matches(thread,edit.getText().toString()))return;
        LinearLayout content=box(false);pad(content,20,16);content.setBackground(rounded(paper,22));
        put(content,text("核对听写",21,ink,650));gap(content,6);
        put(content,text("点选一份放进草稿。请核对名称、数字和否定词。",14,muted,400));
        ScrollView scroller=new ScrollView(this);scroller.addView(content);
        AlertDialog dialog=new AlertDialog.Builder(this).setView(scroller).create();
        for(int i=0;i<2;i++){
            boolean alt=i==1,selected=take.alternate==alt;
            String model=Brain.speechName(alt?take.other:take.engine),words=alt?take.second:take.first;
            gap(content,12);
            LinearLayout item=put(content,box(false));pad(item,14,13);
            String title=model+(selected?" · 当前草稿":"");
            put(item,text(title,14,selected?blue:muted,600));gap(item,5);
            put(item,text(words,17,ink,500));
            clickable(item,title+"，"+words,selected?light:mist,16,()->{
                dialog.dismiss();if(!selected)replaceVoice(take,false,alt);
            });
        }
        gap(content,10);LinearLayout end=put(content,box(true));end.setGravity(Gravity.END);
        chip(end,"关闭",false,dialog::dismiss);
        dialog.show();dialog.getWindow().setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
    }
    void updateSend(){
        if(send==null)return;
        microphone.setEnabled(!working||recording());
        microphone.setContentDescription(recording()?"完成听写":"语音输入");
        microphone.setTooltipText(recording()?"完成听写":"语音输入");
        icon(microphone,recording()?Glyph.CHECK:Glyph.MIC,recording()?blue:working?line:muted,22);
        boolean active=working||!edit.getText().toString().trim().isEmpty();
        send.setEnabled(active);send.setContentDescription(working?"停止":"发送");send.setTooltipText(working?"停止":"发送");
        icon(send,working?Glyph.STOP:Glyph.UP,active?Color.WHITE:muted,22);
        GradientDrawable d=rounded(active?0xff315bed:line,24);
        d.setSize(px(40),px(40));
        send.setBackground(new RippleDrawable(ColorStateList.valueOf(0x40597099),new InsetDrawable(d,px(4)),null));
    }
    void dashboard(boolean empty){
        if(empty){
            body.setGravity(Gravity.CENTER);
            LinearLayout center=put(body,box(false));
            logo(center,wide?68:90);gap(center,14);
            put(center,mid("你好，我是 AgentOS",24,ink,650));gap(center,7);
            TextView model=put(center,mid(brain.ready("chat")?"Qwen3 · 本机运行":"设置本机模型",14,blue,500));
            model.setMinHeight(px(46));clickable(model,"本机模型",0,16,()->go("settings"));
            gap(center,wide?6:24);
            LinearLayout quick=put(center,box(true));quick.setGravity(Gravity.CENTER);
            shortcut(quick,Glyph.CAMERA,"拍票据",this::receipts);
            shortcut(quick,Glyph.FILE,"写便笺",()->preset("记下 "));
            shortcut(quick,Glyph.COMPARE,"比网页",()->comparison.open(""));
            shortcut(quick,Glyph.GRID,"开应用",()->go("apps"));
        }else for(Shelf.Row row:shelf.thread(thread))turn(row);
    }
    void shortcut(LinearLayout p,String path,String label,Runnable action){
        TextView t=add(p,mid(label,14,ink,500),0,W,1);t.setMinHeight(px(74));pad(t,0,7);
        t.setCompoundDrawablesWithIntrinsicBounds(null,new Glyph(path,blue,px(23)),null,null);t.setCompoundDrawablePadding(px(7));
        clickable(t,label,0,14,action);
    }
    void turn(Shelf.Row item){
        gap(body,14);
        LinearLayout holder=put(body,box(true));holder.setGravity(Gravity.END);holder.setPadding(px(38),0,0,0);
        TextView q=add(holder,text(item.q,16,ink,450),W,W,0);
        q.setBackground(rounded(light,19));q.setTextIsSelectable(true);pad(q,15,12);
        gap(body,20);
        LinearLayout who=put(body,box(true));ImageView avatar=add(who,new ImageView(this),28,28,0);avatar.setImageResource(R.drawable.assistant);
        TextView name=add(who,text("AgentOS",15,ink,620),W,W,0);pad(name,8,0);
        gap(body,8);
        TextView a=put(body,text(item.a,17,ink,420));a.setLineSpacing(px(5),1);a.setTextIsSelectable(true);
        if(item.kind.equals("pending")){stream=a;a.setText(partial);return;}
        LinearLayout actions=put(body,box(true));
        button(actions,Glyph.COPY,"复制回答",muted,()->{
            ((android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("AgentOS",item.a));toast("已复制");});
        if(item.kind.equals("chat")||item.kind.equals("battery")||item.kind.equals("note"))
            button(actions,Glyph.SOUND,"朗读回答",muted,()->speak(item.a));
        if(!item.kind.equals("note")&&!item.kind.equals("app"))
            button(actions,Glyph.RELOAD,"重新回答",muted,()->{if(!working)submit(item.q);});
        if(item.kind.equals("note"))button(actions,Glyph.FILE,"查看便笺",muted,()->go("notes"));
        gap(body,14);
    }
    void preset(String s){
        go("chat");edit.setText(s);edit.setSelection(s.length());edit.requestFocus();
        edit.post(()->{if(edit!=null)((InputMethodManager)getSystemService(INPUT_METHOD_SERVICE)).showSoftInput(edit,InputMethodManager.SHOW_IMPLICIT);});
    }
    String battery(){
        BatteryManager mgr=(BatteryManager)getSystemService(BATTERY_SERVICE);
        Intent info=registerReceiver(null,new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        if(info==null||!info.getBooleanExtra(BatteryManager.EXTRA_PRESENT,false))return "";
        int level=info.getIntExtra(BatteryManager.EXTRA_LEVEL,-1),scale=info.getIntExtra(BatteryManager.EXTRA_SCALE,0);
        if(level<0||scale<1)return "";
        return "当前电量 "+Math.round(100f*level/scale)+"%"+(mgr.isCharging()?(level>=scale?"，已充满。":"，正在充电。"):"。");
    }
    String noteText(String text){return text.substring(2).replaceFirst("^[ ，：:]+","").trim();}
    void submit(){
        String q=edit.getText().toString().trim();
        if(q.isEmpty()||working)return;
        if(q.length()>1400){toast("请将这条消息缩短到 1400 字以内");return;}
        if(q.equals("记下")){toast("请在「记下」后面输入内容");return;}
        submit(q);
    }
    void receipts(){if(working){toast("请先完成当前任务");return;}hide();startActivity(new Intent(this,Receipts.class));}
    void submit(String q){
        if(working)return;
        if(q.matches("(?:打开|查看)?(?:我的)?比较文档[。！!]?")){comparison.reader.view="history";go("compare");return;}
        if(CompareForm.matches(q)){comparison.open(q);return;}
        String kind="pending",reply="";
        if(q.matches("(?i)(请|帮我|我要)?(拍票据|拍发票|整理票据|拍照报销|扫描票据|整理报销|receipts)[。！!]?")){edit.setText("");saveDraft();receipts();return;}
        if(q.matches("(查看|看看|查一下|还剩)?(当前|手机|现在的)?电量(是多少|还有多少|还剩多少|多少)?[？?。]?")){
            kind="battery";reply=battery();if(reply.isEmpty())reply="没有检测到可读取的电池。";
        }else if(q.startsWith("记下")&&!noteText(q).isEmpty()){
            kind="note";reply="已保存到「我的便笺」。";
        }else if(q.equals("我的便笺")){go("notes");return;}
        else if(q.startsWith("打开")){
            String target=noteText(q);
            if(target.isEmpty()||target.equals("应用")){go("apps");return;}
            ArrayList<ResolveInfo> candidates=new ArrayList<>();
            for(ResolveInfo r:installed())if(target.equalsIgnoreCase(r.loadLabel(getPackageManager()).toString()))candidates.add(r);
            if(candidates.size()!=1){go("apps");toast("请选择要打开的应用");return;}
            new AlertDialog.Builder(this).setTitle("打开"+target+"？").setMessage("切换应用后，你可以用返回键继续对话。")
                .setNegativeButton("取消",null).setPositiveButton("打开",(d,i)->open(candidates.get(0))).show();return;
        }else if(!brain.ready("chat")){go("settings");toast("消息已保留，请先准备本机对话模型");return;}
        hide();
        if(edit!=null&&edit.getText().toString().trim().equals(q))edit.setText("");
        saveDraft();
        if(thread.equals("new")){
            thread=UUID.randomUUID().toString();
            prefs.edit().putString("current",thread).remove("draft.new").putString("draft."+thread,draft).apply();
        }
        String user=thread;
        long row=shelf.add(user,q,reply,kind);
        if(!kind.equals("pending")){render();return;}
        String prompt=shelf.prompt(user,q);boolean gpu=prefs.getBoolean("gpu",false);
        inflight=row;
        run("正在准备本机模型",()->brain.ask(prompt,gpu,this::progress,this::updateStream));
    }
    void updateStream(String s){
        main.post(()->{
            partial=s;
            if(stream!=null){
                boolean follow=!scroll.canScrollVertically(1);
                stream.setText(s);if(follow)bottom();
            }
        });
    }
    void progress(String s){main.post(()->{
        if(!working||stopping)return;
        if(recorder!=null&&s.startsWith("正在本机听写")){recorder.done=true;updateSend();}
        message=recording()&&s.startsWith("正在听")?s+" · 点 ✓ 完成":s;
        status.setText(message+"   ·   停止");
    });}
    interface Job {String execute() throws Exception;}
    boolean stopping;
    void run(String label,Job job){
        if(working){toast("请先停止当前任务");return;}
        saveDraft();working=true;stopping=false;brain.reset();message=label;partial="";render();
        int ticket=++serial;
        ScheduledFuture<?> watchdog=clock.schedule(()->main.post(()->{if(working&&serial==ticket)cancel();}),label.equals("正在测速")?240:inflight<0?2400:180,TimeUnit.SECONDS);
        queue.submit(()->{
            String result="";boolean failed=false;
            try{result=job.execute();}
            catch(Exception e){
                failed=true;android.util.Log.w("AgentOSMobile","worker "+e.getClass().getSimpleName());
                result=e instanceof Brain.Problem?e.getMessage():e instanceof java.net.UnknownHostException?"无法联网，请检查连接或导入本地模型":"本机任务未完成，请检查可用空间和网络后重试";
            }finally{brain.end();watchdog.cancel(false);}
            String value=result;boolean error=failed;
            main.post(()->{
                if(isDestroyed()||ticket!=serial)return;
                saveDraft();working=false;
                if(recorder!=null){
                    VoiceDraft take=hearing;
                    recorder=null;hearing=null;previewReady=false;
                    if(!stopping&&take!=null&&take.unchanged(thread,draft)&&!take.first.isEmpty()){
                        draft=take.output();voiceCursor=take.start+take.words().length();
                        revision=take;
                        prefs.edit().putString("draft."+thread,draft).apply();
                        if(take.compare&&!take.accepted&&!take.hasChoice())
                            toast(take.second.isEmpty()?"第二份未完成，已保留第一份":"两份听写一致，已放入草稿");
                    }else if(!stopping&&error)toast(value);
                }else if(inflight>=0){
                    shelf.finish(inflight,stopping?(partial.isEmpty()?"已停止回答":partial+"\n\n已停止回答"):value,
                        stopping?"stopped":error?"error":"chat");inflight=-1;
                }else if(!stopping&&!value.isEmpty())toast(value);
                render();
            });
        });
    }
    void cancel(){if(working&&!stopping){stopping=true;previewReady=false;showVoiceTools();if(recorder!=null)recorder.done=true;brain.cancel();status.setText("正在停止…");}}
    void speak(String s){
        if(working)return;
        if(!brain.ready("tts")){go("voice");toast("请先准备 Qwen3 朗读模型");return;}
        run("正在准备朗读",()->{brain.speak(s,this::progress,false);return "";});
    }
    void model(String kind,String name,String size){
        boolean ready=brain.ready(kind),staged=brain.staged(kind);
        boolean speech=kind.equals("whisper")||kind.equals("qwen"),qwen=kind.equals("qwen");
        boolean selected=ready&&speech&&kind.equals(asr());
        String caption=ready?name+(selected?" · 使用中":speech?" · 点击启用":" · 已就绪"):(staged?"导入 ":"下载 ")+name+" · "+size;
        String source=qwen?"GitHub":"Hugging Face";
        String space=qwen?"安装时请预留 2 GB，安装后约占 942 MiB。":("约需 "+size+" 存储空间。");
        TextView option=row(body,ready?(selected||!speech?Glyph.CHECK:Glyph.MIC):Glyph.SAVE,caption,()->{
            if(working)return;
            if(ready&&speech){
                if(!selected){prefs.edit().putString("dictation",kind).apply();render();toast("听写已切换到 "+name);}
                return;
            }
            if(ready){go("chat");return;}
            new AlertDialog.Builder(this).setTitle((staged?"导入 ":"下载 ")+name+"？")
                .setMessage((staged?"从应用专属目录导入并核对文件。":"从 "+source+" 下载并核对文件，建议使用无线网络。")+space)
                .setNegativeButton("取消",null).setPositiveButton(staged?"导入":"下载",(d,i)->run("正在准备模型",()->{
                    brain.prepare(kind,true,this::progress);
                    if(speech&&!brain.ready(prefs.getString("dictation","whisper")))prefs.edit().putString("dictation",kind).apply();
                    return name+"已就绪";
                })).show();
        });
        if(selected){option.setTextColor(blue);option.setSelected(true);option.setBackground(rounded(light,14));}
    }
    void voice(){
        caption(body,"听写模型");
        model("whisper","Whisper","99 MiB");
        model("qwen","Qwen3 ASR","838 MiB");
        caption(body,"Whisper 更小。中文听写可试用 Qwen3 ASR。点选模型后，下次录音就会使用它。");
        boolean both=brain.ready("whisper")&&brain.ready("qwen");
        Switch pair=put(body,new Switch(this));
        pair.setText("双模型听写对照");pair.setTypeface(cn);pair.setTextSize(16);pair.setMinHeight(px(54));pad(pair,14,6);
        pair.setChecked(prefs.getBoolean("voicePair",false));pair.setEnabled(!working&&(both||pair.isChecked()));
        pair.setTextColor(pair.isEnabled()?ink:muted);
        pair.setOnCheckedChangeListener((b,on)->prefs.edit().putBoolean("voicePair",on).apply());
        caption(body,both?"同一段录音在本机听写两次。可提前用第一份，也可等两份完成后核对。":"准备好两种模型后可以核对听写。当前只用一种。");
        gap(body,8);rule(body);gap(body,10);caption(body,"语音合成");
        model("tts","Qwen3 朗读","728 MiB");
        if(brain.ready("tts"))row(body,Glyph.SOUND,"试听问候语",()->speak("你好，欢迎使用智能桌面。"));
        else caption(body,"准备好后，点回答下方的扬声器即可朗读。");
        if(brain.ready("tts")&&brain.ready(asr())){
            gap(body,8);rule(body);gap(body,10);
            caption(body,"本机测试");
            row(body,Glyph.RELOAD,"静音自检",()->checkVoice("你好，欢迎使用智能桌面。"));
            row(body,Glyph.CHAT,"换一句试试",this::customCheck);
            caption(body,"用同一段合成语音测试已安装的听写模型。不会外放或打开麦克风。");
        }
        gap(body,8);rule(body);gap(body,10);
        caption(body,"点对话框里的麦克风说话，点对勾结束，最长 30 秒。听写结果保留在草稿，确认后再发送。");
        if(!checkResult.isEmpty())row(body,Glyph.FILE,"上次自检结果",this::showCheck);
    }
    void showCheck(){
        new AlertDialog.Builder(this).setTitle("本机语音自检").setMessage("合成原文\n"+checkText+"\n\n"+checkResult)
            .setPositiveButton("完成",null).show();
    }
    void checkVoice(String phrase){
        if(working)return;
        run("正在准备语音",()->{
            String result=brain.speak(phrase,this::progress,true);
            main.post(()->{
                if(isDestroyed()||isFinishing()||stopping)return;
                checkText=phrase;checkResult=result;
                if(screen.equals("voice")&&hasWindowFocus())showCheck();
            });
            return "";
        });
    }
    void customCheck(){
        if(working)return;
        EditText field=new EditText(this);field.setSingleLine(true);field.setHint("输入一句话，最多 48 个字");
        field.setFilters(new InputFilter[]{new InputFilter.LengthFilter(48)});
        FrameLayout box=new FrameLayout(this);pad(box,20,8);box.addView(field);
        new AlertDialog.Builder(this).setTitle("测试一句话").setView(box)
            .setNegativeButton("取消",null).setPositiveButton("开始自检",(d,i)->{
                String phrase=field.getText().toString().trim();
                if(!phrase.isEmpty())checkVoice(phrase);else toast("请先输入要测试的文字");
            }).show();
    }
    void settings(){
        caption(body,"本机推理");
        model("chat","Qwen3 对话","610 MiB");
        boolean gpu=prefs.getBoolean("gpu",false);
        row(body,Glyph.SETTINGS,gpu?"计算设备 · OpenCL + CPU":"计算设备 · CPU",()->{
            if(working)return;
            new AlertDialog.Builder(this).setTitle("选择计算设备")
                .setSingleChoiceItems(new String[]{"CPU · 自动选择指令集","Adreno GPU + CPU · 实验性"},gpu?1:0,(d,i)->{
                    prefs.edit().putBoolean("gpu",i==1).apply();d.dismiss();render();}).setNegativeButton("取消",null).show();
        });
        caption(body,"对话在手机上处理。GPU 模式需要兼容的 OpenCL 驱动，在部分设备上会更慢。");
        if(brain.ready("chat")){
            row(body,Glyph.RELOAD,"对比本机速度",()->{
                if(working)return;
                new AlertDialog.Builder(this).setTitle("对比两种计算模式？")
                    .setMessage("用 19 + 23 先测 CPU，再测 GPU 协作。各跑一次，计入模型启动和完整回答时间。可能发热，随时可以停止。不会改变你的选择。")
                    .setNegativeButton("取消",null).setPositiveButton("开始测速",(d,i)->run("正在测速",()->{
                        String summary=brain.compare(this::progress);
                        prefs.edit().putString("timings_v2",summary).apply();return "测速结束，结果已保存在本机";
                    })).show();
            });
            if(prefs.contains("timings_v2"))caption(body,"上次测速 · "+prefs.getString("timings_v2",""));
        }
        gap(body,8);rule(body);gap(body,10);
        row(body,Glyph.MIC,"语音与听写",()->go("voice"));
        caption(body,(brain.ready(asr())?Brain.speechName(asr())+" 听写":"未设置听写")+
            (brain.ready("tts")?" · Qwen3 朗读":" · 未设置朗读"));
        gap(body,8);rule(body);gap(body,10);caption(body,"设备");
        String info=battery();if(!info.isEmpty())row(body,Glyph.POWER,info,this::render);
        ComponentName home=new ComponentName(this,getPackageName()+".Home");
        boolean enabled=getPackageManager().getComponentEnabledSetting(home)==PackageManager.COMPONENT_ENABLED_STATE_ENABLED;
        row(body,Glyph.HOME,enabled?"打开系统桌面设置":"将 AgentOS 用作桌面",()->{
            new AlertDialog.Builder(this).setTitle("打开桌面选择？").setMessage("允许 AgentOS 出现在系统桌面列表。你可以在系统设置中选择或切换回原桌面。")
                .setNegativeButton("取消",null).setPositiveButton("继续",(d,i)->{
                    getPackageManager().setComponentEnabledSetting(home,PackageManager.COMPONENT_ENABLED_STATE_ENABLED,PackageManager.DONT_KILL_APP);
                    try{startActivity(new Intent(Settings.ACTION_HOME_SETTINGS));}catch(Exception e){toast("请从系统设置选择默认桌面");}
                }).show();
        });
        caption(body,"AgentOS 0.13 · ARM64 手机预览版");
    }
}
