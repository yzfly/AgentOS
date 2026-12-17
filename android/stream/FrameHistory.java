package io.agentos.stream;

import java.util.regex.Pattern;

/** Hints from this Android 12 build only. Unknown formats take the normal capture path. */
final class FrameHistory {
    private static final Pattern COMPONENT=Pattern.compile("([a-zA-Z0-9_.]+)/([a-zA-Z0-9_.$]+)");
    private static final Pattern SUFFIX=Pattern.compile("#[0-9]+");
    static String resolve(String current,String names) {
        if(!current.endsWith("}"))return null;
        int start=current.indexOf(' ',current.indexOf(' ')+1);
        if(start<0 || start>=current.length()-2)return null;
        String title=current.substring(start+1,current.length()-1);
        java.util.regex.Matcher match=COMPONENT.matcher(title);
        if(!match.matches())return null;
        String pkg=match.group(1),cls=match.group(2);
        String expanded=cls.startsWith(".")?pkg+"/"+pkg+cls:title;
        String found=null;
        for(String candidate:names.split("\n")){
            if(candidate.startsWith("SurfaceView") && candidate.contains(pkg+"/"))return null;
            if(!candidate.startsWith(pkg+"/"))continue;
            int sep=candidate.indexOf('#');
            if(found!=null || sep<0 || !SUFFIX.matcher(candidate.substring(sep)).matches())return null;
            String name=candidate.substring(0,sep);
            if(!name.equals(title) && !name.equals(expanded))return null;
            found=candidate;
        }
        return found;
    }

    private static boolean valid(String sample){
        int header=sample.indexOf('\n');
        if(header<1 || header>10)return false;
        for(int i=0;i<header;i++)if(!digit(sample.charAt(i)))return false;
        if(Long.parseLong(sample.substring(0,header))==0)return false;
        int field=0,rows=0,digits=0;
        long value=0;
        boolean submitted=false;
        // SurfaceFlinger appends a blank line after its 127 complete rows.
        int limit=sample.endsWith("\n\n")?sample.length()-1:sample.length();
        for(int i=header+1;i<limit;i++){
            char c=sample.charAt(i);
            if(digit(c)){
                int d=c-'0';
                if(++digits>19 || value>(Long.MAX_VALUE-d)/10)return false;
                value=value*10+d;
                continue;
            }
            if(digits==0 || c!=(field==2?'\n':'\t'))return false;
            if(field==1 && value>0 && value<Long.MAX_VALUE)submitted=true;
            if(++field==3){rows++;field=0;}
            value=0;digits=0;
        }
        return submitted && rows==127 && field==0 && digits==0;
    }
    private static boolean digit(char c){return c>='0' && c<='9';}

    private String sample;
    void reset(){sample=null;}
    boolean repeat(String next){
        if(next.equals(sample))return true;
        sample=valid(next)?next:null;
        return false;
    }
}
