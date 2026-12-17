// The engine runs in a user's session, with cwd set to the read-only model tree.
#include <stdio.h>
#include <string.h>
#include <sherpa-onnx/c-api/c-api.h>

int main(int argc,char **argv) {
    if(argc!=3) return 2;
    SherpaOnnxOfflineRecognizerConfig c={0};
    c.feat_config.sample_rate=16000;
    c.feat_config.feature_dim=80;
    c.decoding_method="greedy_search";
    c.model_config.provider="cpu";
    c.model_config.num_threads=2;
    if(!strcmp(argv[1],"whisper")){
        c.model_config.tokens="whisper/tiny-tokens.txt";
        c.model_config.whisper.encoder="whisper/tiny-encoder.int8.onnx";
        c.model_config.whisper.decoder="whisper/tiny-decoder.int8.onnx";
        c.model_config.whisper.language="";
        c.model_config.whisper.task="transcribe";
    }else if(!strcmp(argv[1],"qwen")){
        SherpaOnnxOfflineQwen3ASRModelConfig *q=&c.model_config.qwen3_asr;
        q->conv_frontend="qwen/conv_frontend.onnx";
        q->encoder="qwen/encoder.int8.onnx";
        q->decoder="qwen/decoder.int8.onnx";
        q->tokenizer="qwen/tokenizer";
        q->max_total_len=1024;
        q->max_new_tokens=192;
    }else return 2;
    const SherpaOnnxWave *wave=SherpaOnnxReadWave(argv[2]);
    if(!wave || wave->num_samples<=0) return 3;
    const SherpaOnnxOfflineRecognizer *r=SherpaOnnxCreateOfflineRecognizer(&c);
    if(!r) return 4;
    const SherpaOnnxOfflineStream *s=SherpaOnnxCreateOfflineStream(r);
    if(!s) return 5;
    SherpaOnnxAcceptWaveformOffline(s,wave->sample_rate,wave->samples,wave->num_samples);
    SherpaOnnxDecodeOfflineStream(r,s);
    const SherpaOnnxOfflineRecognizerResult *result=SherpaOnnxGetOfflineStreamResult(s);
    if(!result || !result->text) return 6;
    puts(result->text);
    SherpaOnnxDestroyOfflineRecognizerResult(result);
    SherpaOnnxDestroyOfflineStream(s);
    SherpaOnnxDestroyOfflineRecognizer(r);
    SherpaOnnxFreeWave(wave);
    return 0;
}
