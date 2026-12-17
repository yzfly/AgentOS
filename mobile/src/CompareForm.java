package io.yzfly.agentos;

import android.app.*;
import android.content.*;
import android.net.Uri;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.regex.*;
import org.json.*;

final class CompareForm {
    static final int REQUEST=94;
    static final String DEMO="sample://north\nsample://notice";
    static final Pattern INTENT=Pattern.compile("^(?:请|帮我|我要)?(?:网页比较|比网页|比较网页|对比网页|compare)\\s*[:：]?\\s*",Pattern.CASE_INSENSITIVE);
    static final Pattern LINK=Pattern.compile("https?://[^\\s，。、；]+",Pattern.CASE_INSENSITIVE);
    static final Pattern TERMS=Pattern.compile("(?:关注|比较项|关心|重点看)[：: ]*(.+)$");
    static boolean matches(String q){
        return INTENT.matcher(q).find()||q.matches("(?s)^(?:请|帮我|我要)?(?:比较|对比).*https?://.*");
    }
    final Desk d;
    String pending;
    boolean writing;
    final PocketReview reader;
    CompareForm(Desk desk){d=desk;reader=new PocketReview(this);}
    String value(String key){return d.prefs.getString("comparison."+key,"");}
    boolean blank(){for(String k:new String[]{"goal","fields","urls","notes"})if(!value(k).isEmpty())return false;return true;}
    void fill(String goal,String fields,String urls,String notes){
        reader.reset();
        d.prefs.edit().putString("comparison.goal",goal).putString("comparison.fields",fields)
            .putString("comparison.urls",urls).putString("comparison.notes",notes).apply();
        reader.notice="";d.go("compare");
    }
    void replace(Runnable yes){
        if(blank()){yes.run();return;}
        new AlertDialog.Builder(d).setTitle("替换手机里的草稿？").setMessage("原有的比较项、来源和判断会被替换。已导出的文件会保留。")
            .setNegativeButton("保留原稿",null).setPositiveButton("替换", (dialog,i)->yes.run()).show();
    }
    void open(String q){
        if(d.working){d.toast("请先完成当前任务");return;}
        String rest=INTENT.matcher(q).replaceFirst("").trim();
        if(rest.isEmpty()||rest.matches("[。！!]")){d.go("compare");return;}
        Matcher links=LINK.matcher(rest);
        List<String> all=new ArrayList<>();
        while(links.find())all.add(links.group());
        String title=links.replaceAll("").trim();
        Matcher terms=TERMS.matcher(title);
        String fields=terms.find()?terms.group(1):"";
        String goal=terms.replaceFirst("").trim();
        if(goal.length()>300||fields.length()>300){d.toast("请缩短目标和比较项，每栏最多 300 字");return;}
        replace(()->fill(goal,fields,String.join("\n",all),""));
    }
    void input(String key,String label,String hint,int min,int max){
        d.gap(d.body,14);
        TextView name=d.put(d.body,d.text(label,14,d.ink,550));d.gap(d.body,6);
        EditText e=d.put(d.body,new EditText(d));
        e.setId(View.generateViewId());name.setLabelFor(e.getId());e.setSaveEnabled(false);
        e.setTextColor(d.ink);e.setHintTextColor(d.muted);e.setTextSize(16);e.setTypeface(d.cn);
        e.setBackground(d.rounded(d.mist,15));d.pad(e,14,12);
        e.setInputType(InputType.TYPE_CLASS_TEXT|(min>1?InputType.TYPE_TEXT_FLAG_MULTI_LINE:0)|
                (key.equals("urls")?InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS:0));
        e.setMinLines(min);e.setMinHeight(d.px(48));e.setGravity(Gravity.START|Gravity.TOP);
        e.setHint(hint);e.setText(value(key));
        e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(max)});
        e.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int b,int c){}
            public void onTextChanged(CharSequence s,int a,int b,int c){}
            public void afterTextChanged(Editable s){
                d.prefs.edit().putString("comparison."+key,s.toString()).apply();
            }
        });
    }
    void example(){fill("北岸公园的日票多少钱？","日票、开放时间",DEMO,"两处票价不同，出发前向售票处确认。");}
    void render(){
        if(!reader.view.equals("form")){reader.show();return;}
        LinearLayout top=d.put(d.body,d.box(true));
        d.add(top,d.text("想比较什么？",23,d.ink,650),0,Desk.W,1);
        TextView demo=d.add(top,d.mid("试用示例",14,d.blue,550),Desk.W,48,0);
        d.pad(demo,12,0);
        d.clickable(demo,"试用示例",d.light,16,()->replace(this::example));
        d.gap(d.body,7);
        d.put(d.body,d.text("草稿自动留在本机。可以在这里核对原文，也能交给电脑继续。",14,d.muted,400));
        input("goal","目标","例如，选一家适合周末去的展馆",1,300);
        input("fields","比较项 · 最多 6 项","门票、开放时间、停车费",1,300);
        input("urls","公开网址 · 每行一个","粘贴 2–8 个 HTTPS 网址\n请去掉查询参数和页内位置",2,8100);
        input("notes","我的判断 · 可选","写下倾向或要继续核实的问题",2,8000);
        d.row(d.body,Glyph.CLOSE,"清空草稿",()->replace(()->fill("","","","")));
        reader.formActions();
    }
    static void check(String s){
        if(s.matches("(?s).*[\\p{Cc}&&[^\\n]].*")||s.matches("(?s).*[\\p{Cf}\\p{Cs}\\p{Zl}\\p{Zp}].*"))
            throw new IllegalArgumentException("请移除不可见控制字符");
    }
    static void link(String s){PublicPage.link(s);}
    JSONObject plan() throws JSONException{
        String goal=value("goal").trim(),notes=value("notes");
        if(goal.isEmpty())throw new IllegalArgumentException("请先填写比较目标");
        for(String v:new String[]{goal,notes,value("fields"),value("urls")})check(v);
        Set<String> fields=new LinkedHashSet<>(),urls=new LinkedHashSet<>();
        for(String field:value("fields").split("[，、,；;\\n]")){
            if(field.trim().length()>40)throw new IllegalArgumentException("每个比较项最多 40 字");
            if(!field.trim().isEmpty())fields.add(field.trim());
        }
        if(fields.isEmpty()||fields.size()>6)throw new IllegalArgumentException("请填写 1–6 个比较项，用顿号分开");
        boolean sample=value("urls").trim().equals(DEMO)||reader.localOnly();
        for(String url:value("urls").split("\n")){
            String s=url.trim();if(s.isEmpty())continue;
            if(!sample)link(s);
            if(!urls.add(s))throw new IllegalArgumentException("网址重复，请保留不同的来源");
        }
        if(urls.size()<2||urls.size()>8)throw new IllegalArgumentException("请填写 2–8 个不同的网址");
        return new JSONObject().put("format","agentos.compare/1").put("goal",goal)
            .put("fields",new JSONArray(fields)).put("urls",new JSONArray(urls)).put("notes",notes);
    }
    void review(){
        if(writing||pending!=null||reader.localOnly())return;
        d.hide();
        try{
            JSONObject plan=plan();
            String data=plan.toString();
            if(data.getBytes(StandardCharsets.UTF_8).length>65536)throw new IllegalArgumentException("草稿太长，请缩短网址或判断");
            JSONArray items=plan.getJSONArray("fields");
            List<String> names=new ArrayList<>();
            for(int i=0;i<items.length();i++)names.add(items.getString(i));
            String msg="可以扫码直传到电脑。选择保存位置会导出明文文件。\n\n"+
                plan.getString("goal")+"\n"+String.join("、",names)+"\n\n"+
                value("urls").trim()+"\n\n我的判断\n"+(value("notes").isEmpty()?"未填写":value("notes"));
            new AlertDialog.Builder(d).setTitle("在电脑上继续").setMessage(msg)
                .setNeutralButton("扫码直传",(dialog,i)->d.transfer.start(data.getBytes(StandardCharsets.UTF_8),null,
                    "网页比较草稿\n"+plan.optString("goal")+"\n"+String.join("、",names)+"\n"+value("urls").trim()+"\n我的判断\n"+(value("notes").isEmpty()?"未填写":value("notes"))))
                .setNegativeButton("返回修改",null).setPositiveButton("选择保存位置",(dialog,i)->{
                    Intent intent=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("application/json").putExtra(Intent.EXTRA_TITLE,"compare-"+System.currentTimeMillis()+".agentos-compare.json");
                    pending=data;
                    try{d.startActivityForResult(intent,REQUEST);}
                    catch(RuntimeException e){pending=null;d.toast("未找到可用的文件管理器，草稿已保留");}
                }).show();
        }catch(IllegalArgumentException e){d.toast(e.getMessage());}
        catch(JSONException e){d.toast("请核对草稿内容");}
    }
    void finishExport(int result,Intent data){
        String snapshot=pending;pending=null;
        Uri uri=data==null?null:data.getData();
        if(result!=Activity.RESULT_OK||snapshot==null||uri==null||!"content".equals(uri.getScheme())){
            d.toast("未导出，草稿已保留");return;
        }
        writing=true;
        d.queue.submit(()->{
            boolean ok=false;
            try(OutputStream stream=d.getContentResolver().openOutputStream(uri,"wt")){
                stream.write(snapshot.getBytes(StandardCharsets.UTF_8));ok=true;
            }catch(Exception e){ok=false;}
            String message=ok?"已导出。放入电脑 ~/agent 后，在网页比较中接续。":"导出失败，请换个位置。手机草稿仍在。";
            d.main.post(()->{writing=false;if(!d.isDestroyed()){reader.notice=message;if(d.screen.equals("compare"))d.render();else d.toast(message);}});
        });
    }
}
