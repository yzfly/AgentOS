package io.yzfly.agentos;

final class Benchmark {
    private Benchmark(){}
    static boolean correct(String answer){
        String compact=answer.trim().replaceAll("\\s+","").replace("**","")
            .replace("。",".").replace("＋","+").replace("＝","=");
        return compact.matches("(?:(?:19[+]23|23[+]19)=)?42[.]?");
    }
}
