package io.yzfly.agentos;

import java.util.*;
import org.json.*;

final class PageReport {
    final String goal;
    String notes;
    final List<String> urls=new ArrayList<>(),fields=new ArrayList<>();
    final Map<String,JSONObject> pages=new LinkedHashMap<>();
    final Set<String> excluded=new HashSet<>();
    PageReport(JSONObject p)throws JSONException{
        goal=p.getString("goal");notes=p.getString("notes");
        JSONArray sources=p.getJSONArray("urls"),terms=p.getJSONArray("fields");
        for(int i=0;i<sources.length();i++)urls.add(sources.getString(i));
        for(int i=0;i<terms.length();i++)fields.add(terms.getString(i));
        JSONArray rows=p.optJSONArray("pages");
        if(rows!=null)for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            String url=row.getString("url");
            pages.put(url,row);
            if(row.optBoolean("excluded"))excluded.add(url);
        }
    }
    JSONObject json()throws JSONException{
        JSONArray rows=new JSONArray();
        for(String url:urls){
            JSONObject row=pages.get(url);
            if(row!=null)rows.put(row.put("excluded",excluded.contains(url)));
        }
        return new JSONObject().put("goal",goal).put("notes",notes).put("urls",new JSONArray(urls))
            .put("fields",new JSONArray(fields)).put("pages",rows);
    }
    boolean usable(String url){
        return !excluded.contains(url)&&pages.containsKey(url)&&pages.get(url).has("text");
    }
    int count(){int total=0;for(String url:urls)if(usable(url))total++;return total;}
    boolean demo(){return urls.get(0).startsWith("sample://");}
    final Map<String,String> matches=new HashMap<>();
    String match(String url,String field){
        String key=url+"\n"+field;
        if(!usable(url))return null;
        if(!matches.containsKey(key))matches.put(key,find(url,field));
        return matches.get(key);
    }
    private String find(String url,String field){
        if(!usable(url))return null;
        String text=pages.get(url).optString("text");
        for(String line:text.split("\n")){
            String s=line;
            int index=-1;
            for(int k=0;k<=s.length()-field.length();k++){
                if(s.regionMatches(true,k,field,0,field.length())){index=k;break;}
            }
            if(index>=0){
                int start=Math.max(0,index-60);
                if(Character.isLowSurrogate(s.charAt(start)))start--;
                return PublicPage.clip(s.substring(Math.max(0,start)),240);
            }
        }
        return null;
    }
    boolean differs(String field){
        Set<String> found=new HashSet<>();
        for(String url:urls){
            String s=match(url,field);
            if(s!=null)found.add(s);
        }
        return found.size()>1;
    }
    String summary(){
        List<String> diff=new ArrayList<>(),missing=new ArrayList<>();
        for(String field:fields){
            if(differs(field))diff.add(field);
            for(String url:urls)if(usable(url)&&match(url,field)==null){missing.add(field);break;}
        }
        String info=count()+" / "+urls.size()+" 个来源可用";
        if(!diff.isEmpty())info+="\n摘录不同  ·  "+String.join("、",diff);
        if(!missing.isEmpty())info+="\n有缺项  ·  "+String.join("、",missing);
        return info;
    }
    static String safe(String s){
        StringBuilder b=new StringBuilder();
        for(char c:PublicPage.plain(s).toCharArray()){
            if("\\*{}[]()<>!#|_~&".indexOf(c)>=0||c==96)b.append('\\');
            b.append(c);
        }
        return b.toString();
    }
    String markdown(){
        if(count()==0)throw new IllegalStateException("至少保留一份可用的来源");
        StringBuilder b=new StringBuilder("# "+safe(goal)+"\n\n");
        b.append(demo()?"内置示例，资料为虚构。":"按关键词摘录静态正文。").append("差异需人工核实。\n");
        for(String url:urls){
            JSONObject row=pages.get(url);
            b.append("\n## ").append(urls.indexOf(url)+1).append(" · ");
            if(excluded.contains(url)){b.append("已排除\n");continue;}
            if(row==null){b.append("尚未读取\n");continue;}
            b.append(safe(row.optString("title","未取得正文"))).append("\n\n");
            if(row.has("copy")){
                b.append("[本人关联的网址](<").append(url).append(">) · 网页副本，网址未经核验 · 导入时间 ").append(row.optString("time"))
                    .append("\n\n副本 SHA-256 ").append(row.optString("copy")).append("\n\n");
            }else b.append(demo()?url:"[来源网页](<"+url+">)").append(" · ").append(row.optString("time")).append("\n\n");
            if(row.has("error"))b.append(safe(row.optString("error"))).append("\n");
            else{
                if(row.optBoolean("limited"))b.append("仅检查了部分正文。\n\n");
                for(String field:fields){
                    String quote=match(url,field);
                    b.append("- ").append(safe(field)).append("　").append(quote==null?"未找到":safe(quote)).append("\n");
                }
            }
        }
        b.append("\n## 我的判断\n\n");
        for(String line:notes.split("\n"))b.append(safe(line)).append('\n');
        return b.toString();
    }
}
