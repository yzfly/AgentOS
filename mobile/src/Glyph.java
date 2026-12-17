package io.yzfly.agentos;

import android.graphics.*;
import android.graphics.drawable.Drawable;
import java.util.regex.*;

final class Glyph extends Drawable {
    static final String CAMERA="M3 6H7L9 3H15L17 6H21Q22 6 22 8V18Q22 20 20 20H4Q2 20 2 18V8Q2 6 3 6ZM16 13A4 4 0 1 1 8 13A4 4 0 1 1 16 13",PHOTO="M4 3H20Q21 3 21 4V20Q21 21 20 21H4Q3 21 3 20V4Q3 3 4 3ZM3 17L8 12L12 16L16 10L21 16M10 8A1 1 0 1 1 8 8A1 1 0 1 1 10 8",ROTATE="M3 4V10H9M4 10Q9 0 17 6Q24 12 17 19Q11 24 5 17";
    static final String MENU="M3 6H21M3 12H16M3 18H21", NEW="M14 4H6Q3 4 3 7V18Q3 21 6 21H17Q20 21 20 18V12M10 14L11 10L19 2L22 5L14 13Z",
        PLUS="M5 12H19M12 5V19", UP="M5 11L12 4L19 11M12 4V20", BACK="M15 4L7 12L15 20",
        DOWN="M7 10L12 15L17 10", NEXT="M9 5L16 12L9 19", STOP="M6 6H18V18H6Z",
        GRID="M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z",
        FILE="M6 3H14L19 8V19Q19 21 17 21H6Q4 21 4 19V5Q4 3 6 3ZM14 3V8H19M8 12H15M8 16H13",
        COPY="M8 10Q8 8 10 8H19Q21 8 21 10V19Q21 21 19 21H10Q8 21 8 19ZM4 15Q3 15 3 13V5Q3 3 5 3H13Q15 3 15 4",
        COMPARE="M12 3V21M8 6H5Q3 6 3 8V16Q3 18 5 18H8M16 6H19Q21 6 21 8V16Q21 18 19 18H16M6 10H8M16 10H18M6 14H8M16 14H18",
        CHAT="M6 19L3 21V7Q3 4 6 4H18Q21 4 21 7V16Q21 19 18 19ZM8 10H16M8 14H13",
        MIC="M9 5Q9 2 12 2Q15 2 15 5V11Q15 14 12 14Q9 14 9 11ZM5 10V11Q5 18 12 18Q19 18 19 11V10M12 18V22M9 22H15",
        SOUND="M3 9H7L12 5V19L7 15H3ZM16 9Q19 12 16 15M19 5Q25 12 19 19",
        RELOAD="M4 10C5 4 12 1 17 5L20 8M20 3V8H15M20 14C19 20 12 23 7 19L4 16M4 21V16H9",
        SETTINGS="M3 7H6M11 7H21M3 17H13M18 17H21M6 7A2.5 2.5 0 1 1 11 7A2.5 2.5 0 1 1 6 7M13 17A2.5 2.5 0 1 1 18 17A2.5 2.5 0 1 1 13 17",
        POWER="M3 6H19V18H3ZM22 10V14M12 8L9 12H13L10 16",
        CHECK="M4 12L10 18L20 6", SAVE="M12 3V15M7 10L12 15L17 10M4 16V20H20V16",
        HOME="M3 10L12 3L21 10V20H15V14H9V20H3Z",CLOSE="M5 5L19 19M19 5L5 19";
    private static Path drawPath(String spec){
        Path p=new Path();float x=0,y=0;
        Matcher m=Pattern.compile("([A-Z])([^A-Z]*)").matcher(spec);
        while(m.find()){
            String[] tokens=m.group(2).trim().split(" +");float[] n=new float[tokens.length];
            for(int i=0;i<n.length;i++)if(!tokens[i].isEmpty())n[i]=Float.parseFloat(tokens[i]);
            switch(m.group(1)){
                case "M":p.moveTo(x=n[0],y=n[1]);break;
                case "L":p.lineTo(x=n[0],y=n[1]);break;
                case "H":p.lineTo(x=n[0],y);break;
                case "V":p.lineTo(x,y=n[0]);break;
                case "Q":p.quadTo(n[0],n[1],x=n[2],y=n[3]);break;
                case "C":p.cubicTo(n[0],n[1],n[2],n[3],x=n[4],y=n[5]);break;
                case "Z":p.close();break;
                case "A":
                    float cx=(x+n[5])/2;
                    p.arcTo(cx-n[0],y-n[1],cx+n[0],y+n[1],x<cx?180:0,180,false);
                    x=n[5];y=n[6];break;
                default:throw new IllegalArgumentException(spec);
            }
        }
        return p;
    }
    final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
    final Path path;
    final int size;
    Glyph(String d,int color,int size){
        path=drawPath(d);this.size=size;
        paint.setStyle(d.equals(STOP)?Paint.Style.FILL:Paint.Style.STROKE);paint.setStrokeWidth(1.85f);
        paint.setStrokeCap(Paint.Cap.ROUND);paint.setStrokeJoin(Paint.Join.ROUND);paint.setColor(color);
    }
    public void draw(Canvas c){Rect r=getBounds();int s=c.save();c.translate(r.left,r.top);c.scale(r.width()/24f,r.height()/24f);c.drawPath(path,paint);c.restoreToCount(s);}
    public int getIntrinsicWidth(){return size;} public int getIntrinsicHeight(){return size;}
    public void setAlpha(int a){paint.setAlpha(a);}public void setColorFilter(ColorFilter f){paint.setColorFilter(f);}
    public int getOpacity(){return PixelFormat.TRANSLUCENT;}
}
