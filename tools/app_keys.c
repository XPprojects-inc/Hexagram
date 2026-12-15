/*
 * The build supplies two random shares of a binary record. This avoids putting
 * readable credentials in the app resources. Both shares are shipped: this is
 * obfuscation, not a security boundary against someone controlling the device.
 */
#include <stdint.h>
#include <stddef.h>
#ifdef __ANDROID__
#include <jni.h>
#endif

static const volatile uint8_t first[52] = { FIRST_SHARE };
static const volatile uint8_t second[52] = { SECOND_SHARE };

#ifdef _WIN32
/* No CRT or other imports are needed by the standalone Windows DLL. */
int __stdcall DllMainCRTStartup(void *instance, unsigned int reason, void *reserved) {
    return 1;
}
__declspec(dllexport)
#else
static
#endif
void hexagram_config(uint8_t *output) {
    for (size_t i = 0; i < sizeof(first); i++) {
        output[i] = first[i] ^ second[i];
    }
}

#ifdef __ANDROID__
JNIEXPORT jbyteArray JNICALL
Java_app_hexagram_MainActivity_00024Host_appConfig(JNIEnv *env, jclass cls) {
    uint8_t data[sizeof(first)];
    jbyteArray result = (*env)->NewByteArray(env, sizeof(data));
    if (!result) return NULL;
    hexagram_config(data);
    (*env)->SetByteArrayRegion(env, result, 0, sizeof(data), (const jbyte *)data);
    for (size_t i = 0; i < sizeof(data); i++) ((volatile uint8_t *)data)[i] = 0;
    return result;
}
#endif
