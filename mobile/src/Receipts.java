package io.yzfly.agentos;

import android.app.*;
import android.content.*;
import android.content.res.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.text.SimpleDateFormat;

public final class Receipts extends Activity {
    static final int F=-1,W=-2,SHOT=71,PICK=72,EXPORT=73,GRANTS=Intent.FLAG_GRANT_WRITE_URI_PERMISSION|Intent.FLAG_GRANT_READ_URI_PERMISSION;
    final ExecutorService jobs=Executors.newSingleThreadExecutor();
    ReceiptBatch batch;
    Typeface font;
    Uri capture;
    File inspecting;
    int paper,ink,soft,light,blue,fill,edge,serial;
    boolean busy;
    final DirectTransfer transfer=new DirectTransfer(this);
    String notice="";
    int dp(int n){return n<0?n:Math.round(n*getResources().getDisplayMetrics().density);}
    LinearLayout box(boolean horiz){
        LinearLayout v=new LinearLayout(this);
        v.setOrientation(horiz?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        if(horiz)v.setGravity(Gravity.CENTER_VERTICAL);
        return v;
    }
    <T extends View> T add(LinearLayout parent,T v,int w,int h,float weight){
        parent.addView(v,new LinearLayout.LayoutParams(dp(w),dp(h),weight));return v;
    }
    void pad(View v,int x,int y){v.setPadding(dp(x),dp(y),dp(x),dp(y));}
    void gap(LinearLayout p,int n){add(p,new Space(this),1,n,0);}
    TextView text(String label,int size,int color,int weight){
        TextView t=new TextView(this);
        t.setText(label);t.setTypeface(Typeface.create(font,weight,false));t.setTextSize(size);t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL);t.setLineSpacing(dp(2),1);t.setIncludeFontPadding(false);
        return t;
    }
    TextView label(LinearLayout p,String s,int size,int color,int weight){return add(p,text(s,size,color,weight),F,W,0);}
    GradientDrawable round(int color,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(color);d.setCornerRadius(dp(radius));return d;
    }
    TextView action(LinearLayout p,String s,String path,boolean primary,Runnable handler){
        int color=primary?Color.WHITE:blue;
        TextView t=add(p,text(s,15,color,600),0,W,1);
        t.setMinHeight(dp(50));t.setGravity(Gravity.CENTER);pad(t,10,10);t.setFocusable(true);
        if(path!=null){t.setCompoundDrawablesWithIntrinsicBounds(new Glyph(path,color,dp(20)),null,null,null);t.setCompoundDrawablePadding(dp(6));}
        t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x356391f6),round(primary?0xff2461ec:light,15),null));
        t.setOnClickListener(v->{if(!busy)handler.run();});return t;
    }
    TextView icon(LinearLayout p,String title,String path,Runnable fn){
        TextView t=add(p,text("",14,blue,500),48,48,0);
        t.setContentDescription(title);t.setTooltipText(title);pad(t,13,0);t.setFocusable(true);
        t.setCompoundDrawablesWithIntrinsicBounds(new Glyph(path,ink,dp(22)),null,null,null);
        t.setBackground(new RippleDrawable(ColorStateList.valueOf(0x356391f6),null,round(paper,24)));
        t.setOnClickListener(v->{if(!busy)fn.run();});return t;
    }
    LinearLayout row(LinearLayout p){return add(p,box(true),F,W,0);}
    void space(LinearLayout r){add(r,new Space(this),10,1,0);}
    public void onCreate(Bundle saved){
        super.onCreate(saved);
        font=Typeface.createFromAsset(getAssets(),"MiSansVF.ttf");
        batch=new ReceiptBatch(getFilesDir());
        if(saved!=null&&saved.getString("capture")!=null)capture=Uri.parse(saved.getString("capture"));
        File[] temp=getCacheDir().listFiles();
        if(temp!=null)for(File f:temp)if(f.getName().matches("[0-9a-f-]{36}\\.jpg")&&(capture==null||!f.getName().equals(capture.getLastPathSegment())))f.delete();
        render();
    }
    public void onConfigurationChanged(Configuration c){super.onConfigurationChanged(c);render();}
    protected void onSaveInstanceState(Bundle out){
        if(capture!=null)out.putString("capture",capture.toString());
        super.onSaveInstanceState(out);
    }
    public void onDestroy(){transfer.close();serial++;jobs.shutdown();super.onDestroy();}
    public void onBackPressed(){
        if(busy)return;
        if(inspecting!=null){inspecting=null;render();}
        else if(batch.pending.isFile())discard(false);
        else finish();
    }
    void confirm(String title,String info,String button,Runnable yes){
        new AlertDialog.Builder(this).setTitle(title).setMessage(info).setNegativeButton("取消",null)
            .setPositiveButton(button,(d,i)->yes.run()).show();
    }
    void discard(boolean retry){
        confirm(retry?"重新拍摄？":"放弃这张照片？","只移除当前预览，已加入的票据会保留。",retry?"重拍":"放弃",()->{
            if(!batch.pending.delete()){notice="移除失败，请重试";render();return;}
            notice="";render();if(retry)shoot();
        });
    }
    void render(){
        serial++;
        boolean dark=(getResources().getConfiguration().uiMode&Configuration.UI_MODE_NIGHT_MASK)==Configuration.UI_MODE_NIGHT_YES;
        paper=dark?0xff15171c:0xffffffff;ink=dark?0xfff3f6ff:0xff192035;soft=dark?0xffb3bfd6:0xff58647a;
        blue=dark?0xffa4c4ff:0xff2155cb;light=dark?0xff25345b:0xffeef3ff;
        fill=dark?0xff202531:0xfff6f8fc;edge=dark?0xff343a48:0xffe8ecf5;
        getWindow().setStatusBarColor(paper);getWindow().setNavigationBarColor(paper);
        getWindow().getDecorView().setSystemUiVisibility(dark?0:View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        LinearLayout root=box(false);root.setBackgroundColor(paper);setContentView(root);
        boolean reviewing=batch.pending.isFile()||inspecting!=null;
        LinearLayout bar=row(root);pad(bar,6,4);
        icon(bar,"返回",Glyph.BACK,this::onBackPressed);
        TextView title=add(bar,text(reviewing?"检查票据":"整理票据",18,ink,650),0,W,1);
        title.setGravity(Gravity.CENTER);add(bar,new Space(this),48,1,0);
        add(root,new View(this),F,1,0).setBackgroundColor(edge);
        if(busy){
            add(root,new Space(this),1,0,1);
            LinearLayout spinner=row(root);spinner.setGravity(Gravity.CENTER);add(spinner,new ProgressBar(this),36,36,0);
            gap(root,18);label(root,notice,16,soft,500).setGravity(Gravity.CENTER);add(root,new Space(this),1,0,1);
            return;
        }
        int margin=Math.max(16,(getResources().getConfiguration().screenWidthDp-640)/2);
        if(reviewing){
            LinearLayout area=add(root,box(false),F,0,1);pad(area,margin,10);
            File item=inspecting==null?batch.pending:inspecting;
            Zoom photo=add(area,new Zoom(this),F,0,1);
            photo.setContentDescription("票据预览，点按放大");photo.setBackground(round(fill,14));
            show(item,1680,photo);
            TextView hint=label(area,notice.isEmpty()?"点按放大，确认日期、金额和票号清晰可见":notice,13,soft,450);
            hint.setGravity(Gravity.CENTER);pad(hint,0,10);
            LinearLayout buttons=row(area);
            if(inspecting==null){
                icon(buttons,"向右旋转",Glyph.ROTATE,()->work("正在旋转",batch::rotate,""));
                action(buttons,"重拍",null,false,()->discard(true));space(buttons);
                action(buttons,"加入票据",null,true,()->work("正在保存",batch::add,"已加入本机票据"));
            }else{
                action(buttons,"移除这张",null,false,()->confirm("移除这张票据？","已导出的文件不受影响。","移除",()->{
                    if(item.delete()){inspecting=null;notice="已移除";}else notice="移除失败";render();
                }));
                space(buttons);action(buttons,"返回清单",null,true,this::onBackPressed);
            }
            return;
        }
        File[] items=batch.list();
        ScrollView scroll=add(root,new ScrollView(this),F,0,1);
        LinearLayout body=box(false);pad(body,margin,16);
        scroll.addView(body,new ScrollView.LayoutParams(F,W));
        LinearLayout hero=add(body,box(false),F,W,0);hero.setBackground(round(light,22));pad(hero,20,20);
        label(hero,items.length==0?"拍下第一张票据":"已收好 "+items.length+" 张票据",23,ink,650);
        gap(hero,8);
        label(hero,items.length==0?"每次拍一张，让四角完整入镜。确认后才会保存到本机。":
              String.format(Locale.ROOT,"%d / 12 张   ·   %.1f / 32 MiB   ·   仅本机",items.length,batch.size()/1048576.0),14,soft,450);
        if(!notice.isEmpty()){gap(body,12);label(body,notice,14,blue,500);}
        if(items.length<ReceiptBatch.COUNT){
            gap(body,16);LinearLayout options=row(body);
            action(options,items.length==0?"拍照":"继续拍",Glyph.CAMERA,true,this::shoot);
            space(options);action(options,"选择图片",Glyph.PHOTO,false,this::pick);
        }
        if(items.length==0){
            gap(body,32);label(body,"在电脑上继续",17,ink,600);gap(body,10);
            label(body,"确认照片后可扫码直传，也可将导出的票据包放进电脑的 agent 文件夹。对 AgentOS 说「整理票据」，再选择这个包。",15,soft,400);
            gap(body,16);label(body,"电脑会在本地识别。你可以对照原件改金额、查重复、生成报销表。",14,soft,400);
        }else{
            gap(body,20);label(body,"本次票据",16,ink,600);gap(body,8);
            int n=0;
            for(File f:items){
                LinearLayout r=row(body);pad(r,6,8);
                ImageView thumb=add(r,new ImageView(this),52,64,0);
                thumb.setScaleType(ImageView.ScaleType.CENTER_INSIDE);thumb.setBackground(round(fill,8));show(f,200,thumb);
                space(r);LinearLayout info=add(r,box(false),0,W,1);
                label(info,"票据 "+(++n),16,ink,500);gap(info,3);
                label(info,String.format(Locale.ROOT,"%d KiB   ·   点按核对",Math.max(1,f.length()/1024)),13,soft,400);
                r.setContentDescription("检查票据 "+n);r.setFocusable(true);
                r.setOnClickListener(v->{inspecting=f;notice="";render();});
                icon(r,"查看票据 "+n,Glyph.NEXT,()->{inspecting=f;notice="";render();});
                add(body,new View(this),F,1,0).setBackgroundColor(edge);
            }
            gap(body,14);label(body,"导出后仍会保留本机副本。",13,soft,400);
            LinearLayout bottom=box(false);pad(bottom,margin,12);add(root,bottom,F,W,0);
            LinearLayout send=row(bottom);
            action(send,"导出票据包",Glyph.SAVE,false,this::export);
            space(send);
            action(send,"扫码直传",Glyph.NEXT,true,()->transfer.start(null,batch,"票据包 · "+batch.list().length+" 张已确认的照片及校验值"));
        }
    }
    void show(File file,int max,ImageView preview){
        int expected=serial;
        jobs.execute(()->{
            BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;
            BitmapFactory.decodeFile(file.getPath(),o);o.inJustDecodeBounds=false;o.inSampleSize=1;
            while(Math.max(o.outHeight,o.outWidth)/o.inSampleSize>max*1.45)o.inSampleSize*=2;
            Bitmap bitmap=BitmapFactory.decodeFile(file.getPath(),o);
            runOnUiThread(()->{
                if(expected==serial&&!isDestroyed())preview.setImageBitmap(bitmap);
                else if(bitmap!=null)bitmap.recycle();
            });
        });
    }
    interface Work {void run() throws Exception;}
    void work(String progress,Work task,String done){
        busy=true;notice=progress;render();
        jobs.execute(()->{
            String message=done;
            try{task.run();}
            catch(Exception e){
                String reason=e.getMessage();
                message=reason!=null&&(reason.startsWith("图片过大")||reason.startsWith("本批已满")||reason.startsWith("原图过大"))?
                    reason:progress.contains("导出")?"导出失败，本机照片仍保留。请检查空间后重试。":"无法处理图片，请检查清晰度和可用空间后重试。";
            }
            final String result=message;
            runOnUiThread(()->{if(!isDestroyed()){busy=false;notice=result;render();}});
        });
    }
    void cleanup(Uri uri){
        revokeUriPermission(uri,GRANTS);
        try{ShotProvider.target(this,uri).delete();}catch(IOException ignored){}
    }
    void shoot(){
        try{
            capture=ShotProvider.allocate(this);
            Intent i=new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            i.putExtra(MediaStore.EXTRA_OUTPUT,capture);
            i.setClipData(ClipData.newRawUri("receipt",capture));
            i.addFlags(GRANTS);
            startActivityForResult(i,SHOT);
        }catch(Exception e){
            if(capture!=null){cleanup(capture);capture=null;}
            notice="相机不可用，可以选择已有的图片。";render();
        }
    }
    void pick(){
        Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
        i.putExtra(Intent.EXTRA_MIME_TYPES,new String[]{"image/jpeg","image/png","image/webp","image/heic","image/heif"});
        try{startActivityForResult(i,PICK);}
        catch(ActivityNotFoundException e){notice="没有可用的文件选择器，请使用拍照。";render();}
    }
    void export(){
        confirm("导出 "+batch.list().length+" 张票据？","仅包含确认过的照片和校验值。文件未加密，请选择可信位置。选择云盘会上传文件。","选择位置",()->{
            String name=new SimpleDateFormat("yyyyMMdd-HHmmss",Locale.ROOT).format(new Date())+".agentos.zip";
            Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).setType("application/zip").addCategory(Intent.CATEGORY_OPENABLE);
            i.putExtra(Intent.EXTRA_TITLE,name);i.putExtra(Intent.EXTRA_LOCAL_ONLY,true);
            try{startActivityForResult(i,EXPORT);}
            catch(ActivityNotFoundException e){notice="无法打开保存位置，票据仍在本机。";render();}
        });
    }
    protected void onActivityResult(int code,int result,Intent data){
        if(transfer.result(code,result,data))return;
        super.onActivityResult(code,result,data);
        if(code==SHOT){
            Uri uri=capture;capture=null;
            if(uri==null)return;
            revokeUriPermission(uri,GRANTS);
            if(result!=RESULT_OK){cleanup(uri);notice="已取消拍摄";render();return;}
            work("正在处理照片",()->{
                try{batch.prepare(new FileInputStream(ShotProvider.target(this,uri)));}
                finally{cleanup(uri);}
            },"");
            return;
        }
        if(result!=RESULT_OK||data==null||data.getData()==null)return;
        Uri uri=data.getData();
        if(!"content".equals(uri.getScheme())||(getPackageName()+".shot").equals(uri.getAuthority())){
            notice="不支持这个文件位置。";render();return;
        }
        if(code==PICK)work("正在读取图片",()->batch.prepare(getContentResolver().openInputStream(uri)),"");
        if(code==EXPORT)work("正在导出票据包",()->batch.pack(getContentResolver().openOutputStream(uri,"wt")),
                    "已导出。复制到电脑的 agent 文件夹，选择「整理票据」继续。");
    }
    static final class Zoom extends ImageView {
        final GestureDetector gestures;
        final Matrix transform=new Matrix();
        float ratio=1,dx,dy;
        Zoom(Context c){
            super(c);setScaleType(ScaleType.MATRIX);setClickable(true);setFocusable(true);
            gestures=new GestureDetector(c,new GestureDetector.SimpleOnGestureListener(){
                public boolean onDown(android.view.MotionEvent e){return true;}
                public boolean onSingleTapUp(android.view.MotionEvent e){
                    if(ratio==1){dx=(getWidth()/2f-e.getX())*2;dy=(getHeight()/2f-e.getY())*2;}
                    return performClick();
                }
                public boolean onScroll(android.view.MotionEvent a,android.view.MotionEvent b,float x,float y){
                    if(ratio>1){dx-=x;dy-=y;fit();}return true;
                }
            });
        }
        public boolean onTouchEvent(android.view.MotionEvent e){return gestures.onTouchEvent(e);}
        public boolean performClick(){
            super.performClick();ratio=ratio==1?2.5f:1;fit();return true;
        }
        public void setImageBitmap(Bitmap b){super.setImageBitmap(b);fit();}
        protected void onSizeChanged(int w,int h,int ow,int oh){super.onSizeChanged(w,h,ow,oh);fit();}
        void fit(){
            if(getDrawable()==null||getWidth()==0||getHeight()==0)return;
            float w=getDrawable().getIntrinsicWidth(),h=getDrawable().getIntrinsicHeight();
            float scale=ratio*Math.min(getWidth()/w,getHeight()/h);
            float x=(getWidth()-w*scale)/2,y=(getHeight()-h*scale)/2;
            dx=x>=0?0:Math.min(-x,Math.max(x,dx));dy=y>=0?0:Math.min(-y,Math.max(y,dy));
            transform.setScale(scale,scale);transform.postTranslate(x+dx,y+dy);setImageMatrix(transform);
        }
    }
}
