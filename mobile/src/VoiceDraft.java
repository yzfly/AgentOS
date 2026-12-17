package io.yzfly.agentos;

/** One recording belongs to one immutable snapshot of a single selection. */
final class VoiceDraft {
    final String thread,before,engine,other;
    final int start,end;
    final boolean compare;
    volatile String first="",second="";
    boolean accepted,alternate,edited;
    VoiceDraft(String thread,String text,int a,int b,String engine,boolean compare){
        this.thread=thread;before=text;this.engine=engine;this.compare=compare;
        other="whisper".equals(engine)?"qwen":"whisper";
        int lo=Math.min(a,b),hi=Math.max(a,b);
        if(lo<0||hi>text.length())lo=hi=text.length();
        // A cursor provided by an IME must not split a surrogate pair.
        if(split(text,lo))lo--;
        if(split(text,hi))hi++;
        start=lo;end=hi;
    }
    private static boolean split(String text,int i){
        return i>0&&i<text.length()&&Character.isSurrogatePair(text.charAt(i-1),text.charAt(i));
    }
    boolean hasChoice(){return !accepted&&!second.isEmpty()&&!first.equals(second);}
    String words(){return alternate&&hasChoice()?second:first;}
    String output(){return before.substring(0,start)+words()+before.substring(end);}
    boolean matches(String id,String draft){return !edited&&thread.equals(id)&&output().equals(draft);}
    boolean unchanged(String id,String draft){return !edited&&thread.equals(id)&&before.equals(draft);}
}
