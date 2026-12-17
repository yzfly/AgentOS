// Read-only CPU access on the dedicated Android 12 runtime. No conversion of unsupported formats.
#include <android/hardware_buffer_jni.h>
#include <android/hardware_buffer.h>
#include <string.h>
#include <stdint.h>

JNIEXPORT jint JNICALL Java_io_agentos_stream_Frames_copyBuffer(
        JNIEnv *env, jclass clazz, jobject source, jobject target, jboolean compare) {
    (void)clazz;
    AHardwareBuffer *buffer = AHardwareBuffer_fromHardwareBuffer(env, source);
    if (!buffer) return -1;
    AHardwareBuffer_Desc d = {0};
    AHardwareBuffer_describe(buffer, &d);
    uint64_t usage = d.usage & AHARDWAREBUFFER_USAGE_CPU_READ_MASK;
    if (d.layers != 1 || d.width == 0 || d.height == 0 ||
        d.width > 4096 || d.height > 4096 || d.stride < d.width ||
        d.stride > 8192 || d.format != AHARDWAREBUFFER_FORMAT_R8G8B8A8_UNORM ||
        (d.usage & AHARDWAREBUFFER_USAGE_PROTECTED_CONTENT) ||
        (usage != AHARDWAREBUFFER_USAGE_CPU_READ_RARELY &&
         usage != AHARDWAREBUFFER_USAGE_CPU_READ_OFTEN)) return -1;
    size_t row = (size_t)d.width * 4;
    if ((*env)->GetDirectBufferCapacity(env, target) < (jlong)(row * d.height)) return -1;
    uint8_t *dst = (*env)->GetDirectBufferAddress(env, target);
    if (!dst) return -1;
    void *data = NULL;
    if (AHardwareBuffer_lock(buffer, usage, -1, NULL, &data) != 0) return -1;
    int changed = !compare;
    if (data) {
        const uint8_t *src = data;
        for (uint32_t y = 0; y < d.height; y++) {
            if (!compare || memcmp(dst, src, row) != 0) {
                memcpy(dst, src, row);
                changed = 1;
            }
            dst += row;
            src += (size_t)d.stride * 4;
        }
    }
    if (AHardwareBuffer_unlock(buffer, NULL) != 0 || !data) return -2;
    return changed;
}
