#pragma once
#include <stdint.h>
#include <stddef.h>
#include <string.h>

typedef unsigned long vImagePixelCount;
typedef uint32_t vImage_Flags;
typedef long vImage_Error;
typedef struct {
    void *data;
    vImagePixelCount height, width;
    size_t rowBytes;
} vImage_Buffer;
enum { kvImageDoNotTile = 16, kvImageNoError = 0, kvImageInvalidParameter = -21773 };

static inline vImage_Error st_argb(const vImage_Buffer *src, const vImage_Buffer *dst,
                                  const uint8_t *map, vImage_Flags flags) {
    if (!src || !dst || !src->data || !dst->data || (flags & ~kvImageDoNotTile) ||
        src->width != dst->width || src->height != dst->height ||
        src->width > src->rowBytes / 4 || dst->width > dst->rowBytes / 4 ||
        (src->height && (src->rowBytes > SIZE_MAX / src->height ||
                         dst->rowBytes > SIZE_MAX / src->height)))
        return kvImageInvalidParameter;
    if (map) for (int i = 0; i < 4; i++) if (map[i] > 3) return kvImageInvalidParameter;
    for (size_t y = 0; y < src->height; y++) {
        const uint8_t *in = (const uint8_t *)src->data + y * src->rowBytes;
        uint8_t *out = (uint8_t *)dst->data + y * dst->rowBytes;
        for (size_t x = 0; x < src->width; x++, in += 4, out += 4) {
            uint8_t p[4];
            memcpy(p, in, 4);
            if (map) {
                for (int i = 0; i < 4; i++) out[i] = p[map[i]];
            } else {
                out[0] = p[0];
                for (int i = 1; i < 4; i++) {
                    int value = p[0] ? (p[i] * 255 + p[0] / 2) / p[0] : 0;
                    out[i] = value > 255 ? 255 : value;
                }
            }
        }
    }
    return kvImageNoError;
}

static inline vImage_Error vImagePermuteChannels_ARGB8888(
    const vImage_Buffer *src, const vImage_Buffer *dst, const uint8_t *map, vImage_Flags flags) {
    return map ? st_argb(src, dst, map, flags) : kvImageInvalidParameter;
}

static inline vImage_Error vImageUnpremultiplyData_ARGB8888(
    const vImage_Buffer *src, const vImage_Buffer *dst, vImage_Flags flags) {
    return st_argb(src, dst, NULL, flags);
}
