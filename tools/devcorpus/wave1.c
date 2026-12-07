#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void require(int ok, const char *message)
{
    if (!ok) {
        fprintf(stderr, "%s\n", message);
        exit(EXIT_FAILURE);
    }
}

static FILE *open_file(const char *name, const char *mode)
{
    FILE *file = fopen(name, mode);
    require(file != NULL, name);
    return file;
}

static void write_bytes(FILE *file, const void *data, size_t size)
{
    require(fwrite(data, 1, size, file) == size, "output write failed");
}

#if defined(WORK_XXHASH)
#include "xxhash.h"

static void print_digest(const XXH3_state_t *state)
{
    XXH128_canonical_t digest;
    XXH128_canonicalFromHash(&digest, XXH3_128bits_digest(state));
    for (size_t i = 0; i < sizeof(digest.digest); ++i)
        printf("%02x", digest.digest[i]);
    putchar('\n');
}

int main(void)
{
    enum { chunk = 1 << 20, key_size = 16 };
    unsigned char *data = malloc(chunk);
    XXH3_state_t *state = XXH3_createState();
    FILE *input = open_file("hash.bin", "rb");
    require(data && state, "hash allocation failed");
    for (unsigned pass = 0; pass < 8; ++pass) {
        rewind(input);
        require(XXH3_128bits_reset_withSeed(state, pass) == XXH_OK, "hash reset");
        size_t count;
        while ((count = fread(data, 1, chunk, input)) != 0)
            require(XXH3_128bits_update(state, data, count) == XXH_OK, "hash update");
        require(!ferror(input), "hash input read failed");
        print_digest(state);
    }
    fclose(input);

    input = open_file("keys.bin", "rb");
    require(XXH3_128bits_reset(state) == XXH_OK, "key digest reset");
    size_t count;
    while ((count = fread(data, key_size, chunk / key_size, input)) != 0)
        for (size_t i = 0; i < count; ++i) {
            XXH64_canonical_t key;
            XXH64_canonicalFromHash(&key, XXH64(data + i * key_size, key_size, 0));
            require(XXH3_128bits_update(state, key.digest, sizeof(key.digest)) == XXH_OK,
                    "key digest update");
        }
    require(!ferror(input), "key input read failed");
    print_digest(state);
    fclose(input);
    XXH3_freeState(state);
    free(data);
    return ferror(stdout) != 0;
}
#elif defined(WORK_ROARING)
#include "roaring.h"

int main(void)
{
    enum { count = 1400, values = 16384 };
    uint32_t *keys = malloc(values * sizeof(*keys));
    roaring_bitmap_t *maps[count];
    FILE *input = open_file("bitmaps.bin", "rb");
    require(keys != NULL, "bitmap input allocation failed");
    for (size_t i = 0; i < count; ++i) {
        require(fread(keys, sizeof(*keys), values, input) == values, "bitmap input truncated");
        maps[i] = roaring_bitmap_of_ptr(values, keys);
        require(maps[i] != NULL, "bitmap allocation failed");
        roaring_bitmap_run_optimize(maps[i]);
    }
    fclose(input);
    free(keys);
    for (size_t offset = 1; offset <= 10; ++offset)
        for (size_t i = 0; i < count; ++i) {
            roaring_bitmap_t *other = maps[(i + offset) % count];
            roaring_bitmap_t *merged = roaring_bitmap_or(maps[i], other);
            require(merged != NULL, "bitmap union failed");
            size_t bytes = roaring_bitmap_portable_size_in_bytes(merged);
            char *serialized = malloc(bytes);
            require(serialized != NULL, "bitmap serialization allocation failed");
            require(roaring_bitmap_portable_serialize(merged, serialized) == bytes,
                    "bitmap serialization size changed");
            uint64_t fnv = UINT64_C(14695981039346656037);
            for (size_t j = 0; j < bytes; ++j)
                fnv = (fnv ^ (unsigned char)serialized[j]) * UINT64_C(1099511628211);
            printf("%" PRIu64 " %" PRIu64 " %016" PRIx64 "\n",
                   roaring_bitmap_and_cardinality(maps[i], other),
                   roaring_bitmap_get_cardinality(merged), fnv);
            free(serialized);
            roaring_bitmap_free(merged);
        }
    for (size_t i = 0; i < count; ++i)
        roaring_bitmap_free(maps[i]);
    return ferror(stdout) != 0;
}
#elif defined(WORK_DEFLATE)
#include "libdeflate.h"

int main(void)
{
    enum { chunk = 4 << 20 };
    struct libdeflate_compressor *encoder = libdeflate_alloc_compressor(6);
    struct libdeflate_decompressor *decoder = libdeflate_alloc_decompressor();
    require(encoder && decoder, "zlib codec allocation failed");
    size_t capacity = libdeflate_zlib_compress_bound(encoder, chunk);
    unsigned char *data = malloc(chunk), *decoded = malloc(chunk), *encoded = malloc(capacity);
    require(data && decoded && encoded, "zlib buffer allocation failed");
    FILE *input = open_file("mixed.bin", "rb"), *output = open_file("streams.zlib", "wb");
    size_t count, blocks = 0;
    while ((count = fread(data, 1, chunk, input)) != 0) {
        size_t bytes = libdeflate_zlib_compress(encoder, data, count, encoded, capacity);
        require(bytes != 0, "zlib compression failed");
        require(libdeflate_zlib_decompress(decoder, encoded, bytes, decoded, count, NULL)
                == LIBDEFLATE_SUCCESS && memcmp(data, decoded, count) == 0, "zlib round trip differs");
        write_bytes(output, encoded, bytes);
        ++blocks;
    }
    require(!ferror(input) && blocks == 50, "zlib input read failed or incomplete");
    require(fclose(output) == 0, "zlib output close failed");
    puts("round trip exact for all 50 streams");
    fclose(input);
    libdeflate_free_compressor(encoder);
    libdeflate_free_decompressor(decoder);
    free(data);
    free(decoded);
    free(encoded);
    return 0;
}
#elif defined(WORK_WEBP)
#include "webp/decode.h"
#include "webp/encode.h"
#ifdef WEBP_USE_SSE2
#include "src/dsp/cpu.h"
extern VP8CPUInfo VP8GetCPUInfo;
static int simde_cpu(CPUFeature feature) { return feature == kSSE2; }
#endif

int main(int argc, char **argv)
{
#ifdef WEBP_USE_SSE2
    VP8GetCPUInfo = simde_cpu;
#endif
    FILE *input = open_file("images.ppm", "rb");
    FILE *webp = open_file("images.webp", "wb"), *pam = open_file("images.pam", "wb");
    WebPConfig config;
    require(WebPConfigPreset(&config, WEBP_PRESET_DEFAULT, 75.0f), "WebP configuration failed");
    config.thread_level = argc == 2 && strcmp(argv[1], "-mt") == 0;
    for (int image = 0; image < 20; ++image) {
        WebPPicture picture;
        WebPMemoryWriter writer;
        int w, h;
        require(fscanf(input, "P6\n%d %d\n255", &w, &h) == 2 && getc(input) == '\n'
                && w == 1024 && h == 1024, "PPM header differs");
        size_t pixels = (size_t)w * h;
        uint8_t *rgb = malloc(3 * pixels);
        require(rgb && fread(rgb, 3, pixels, input) == pixels, "PPM raster truncated");
        require(WebPPictureInit(&picture), "WebP picture initialization failed");
        WebPMemoryWriterInit(&writer);
        picture.width = w;
        picture.height = h;
        picture.writer = WebPMemoryWrite;
        picture.custom_ptr = &writer;
        require(WebPPictureImportRGB(&picture, rgb, 3 * w) && WebPEncode(&config, &picture),
                "WebP encoding failed");
        write_bytes(webp, writer.mem, writer.size);
        int decoded_w, decoded_h;
        uint8_t *rgba = WebPDecodeRGBA(writer.mem, writer.size, &decoded_w, &decoded_h);
        require(rgba && decoded_w == w && decoded_h == h, "WebP decode failed");
        require(fprintf(pam, "P7\nWIDTH %d\nHEIGHT %d\nDEPTH 4\nMAXVAL 255\n"
                             "TUPLTYPE RGB_ALPHA\nENDHDR\n", w, h) > 0, "PAM header write failed");
        write_bytes(pam, rgba, 4 * pixels);
        WebPFree(rgba);
        WebPPictureFree(&picture);
        WebPMemoryWriterClear(&writer);
        free(rgb);
    }
    require(fclose(webp) == 0 && fclose(pam) == 0, "WebP output close failed");
    fclose(input);
    return 0;
}
#endif
