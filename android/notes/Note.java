package io.agentos.preview;

import android.app.Activity;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.widget.*;
import java.nio.charset.StandardCharsets;
import android.content.Intent;

/** Single offline page. Each distribution flavor uses private Android app storage. */
public final class Note extends Activity {
    private EditText draft;
    private TextView status;
    private boolean personal;
    private int accent;
    private String saved="";
    private int px(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private GradientDrawable shape(int color,int radius){
        GradientDrawable d=new GradientDrawable();
        d.setCornerRadius(px(radius)); d.setColor(color);return d;
    }
    private TextView label(String text,int size,int color,boolean bold) {
        TextView v=new TextView(this);
        v.setText(text);v.setTextSize(size);v.setTextColor(color);
        if(bold)v.setTypeface(Typeface.DEFAULT,Typeface.BOLD);
        return v;
    }
    private void info(){
        status.setText((draft.getText().toString().equals(saved)?"已保存":"草稿")+"  ·  "+draft.length()+" 字");
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        personal=getPackageName().endsWith(".personal");
        accent=personal?0xff087a72:0xff335dea;
        int bg=personal?0xffeff8f5:0xfff1f5ff;
        getWindow().setStatusBarColor(bg);getWindow().setNavigationBarColor(bg);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        LinearLayout layout=new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        layout.setBackgroundColor(bg);
        layout.setPadding(px(20),px(26),px(20),px(18));
        TextView badge=label(personal?"个人空间":"工作空间",13,accent,true);
        badge.setPadding(px(12),px(6),px(12),px(6));badge.setBackground(shape(0xffffffff,18));
        layout.addView(badge,-2,-2);
        TextView title=label("随手记",30,0xff152745,true);
        title.setPadding(0,px(12),0,px(18));
        layout.addView(title);
        draft=new EditText(this);
        draft.setBackground(shape(0xffffffff,17));
        draft.setGravity(Gravity.TOP|Gravity.START);
        draft.setHint(personal?"写下今天的想法…":"记录灵感和待办…");
        draft.setTextSize(18);draft.setTextColor(0xff243350);
        draft.setHintTextColor(0xff74829b);
        draft.setPadding(px(18),px(18),px(18),px(18));draft.setLineSpacing(0,1.35f);
        draft.setSingleLine(false);
        draft.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(20000)});
        saved=getPreferences(0).getString("page","");
        draft.setText(state==null?saved:state.getString("draft",saved));
        layout.addView(draft,new LinearLayout.LayoutParams(-1,0,1));
        LinearLayout bar=new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(0,px(16),0,0);
        status=label("",14,0xff465d77,false);info();
        bar.addView(status,new LinearLayout.LayoutParams(0,-2,1));
        Button action=new Button(this);
        action.setText("保存");action.setTextSize(16);action.setTextColor(0xffffffff);action.setBackground(shape(accent,15));
        action.setOnClickListener(new View.OnClickListener(){public void onClick(View v){
            String value=draft.getText().toString();
            if(getPreferences(0).edit().putString("page",value).commit()){saved=value;info();}
            else status.setText("未保存，请重试");
        }});
        bar.addView(action,px(105),px(48));layout.addView(bar);
        draft.addTextChangedListener(new TextWatcher(){
            public void afterTextChanged(Editable e){info();}
            public void beforeTextChanged(CharSequence s,int i,int n,int after){}
            public void onTextChanged(CharSequence s,int i,int before,int count){}
        });
        setContentView(layout);
        if(state==null)receive(getIntent());
    }
    @Override protected void onSaveInstanceState(Bundle out){
        out.putString("draft",draft.getText().toString());super.onSaveInstanceState(out);
    }
    @Override protected void onNewIntent(Intent i){super.onNewIntent(i);receive(i);}
    // Import as an unsaved draft. Never replace existing text, or save an incoming intent.
    private void receive(Intent i){
        String extra=i.getStringExtra("append");
        if(extra==null||extra.length()>4096)return;
        try{
            String text=new String(Base64.decode(extra,Base64.URL_SAFE|Base64.NO_WRAP),StandardCharsets.UTF_8);
            if(text.length()==0||draft.length()+text.length()+1>20000){status.setText("未添加，请检查长度");return;}
            draft.append((draft.length()==0?"":"\n")+text);draft.setSelection(draft.length());
        }catch(IllegalArgumentException ignored){status.setText("无法导入");}
    }
}
