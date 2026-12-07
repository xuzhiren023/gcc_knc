#include <stdio.h>
#include <string.h>

#if defined(BLAKE3_WORKLOAD)
#include "blake3.h"

#ifndef BLAKE3_BLOCK_COPIES
#define BLAKE3_BLOCK_COPIES 1
#endif

int main(void) {
    blake3_hasher state;
    unsigned char block[4096], digest[BLAKE3_OUT_LEN];
    size_t size;
    blake3_hasher_init(&state);
    while ((size = fread(block, 1, sizeof block, stdin)) != 0)
        for (int copy = 0; copy < BLAKE3_BLOCK_COPIES; ++copy)
            blake3_hasher_update(&state, block, size);
    if (ferror(stdin))
        return 1;
    blake3_hasher_finalize(&state, digest, sizeof digest);
    for (size_t i = 0; i < sizeof digest; ++i)
        printf("%02x", (unsigned)digest[i]);
    puts("");
}
#elif defined(SODIUM_WORKLOAD)
#include <sodium.h>

static const char *fixture_random_name(void) {
    return "devcorpus-fixture";
}

static void fixture_random_buf(void *buf, size_t size) {
    static const unsigned char seed[randombytes_SEEDBYTES] = {132};
    randombytes_buf_deterministic(buf, size, seed);
}

static uint32_t fixture_random(void) {
    uint32_t value;
    fixture_random_buf(&value, sizeof value);
    return value;
}

int main(void) {
    // The fixed-input workload needs no system entropy during initialization.
    static const randombytes_implementation fixture_rng = {
        .implementation_name = fixture_random_name,
        .random = fixture_random,
        .buf = fixture_random_buf,
    };
    unsigned char seed[crypto_sign_SEEDBYTES] = {131};
    unsigned char secret[crypto_sign_SECRETKEYBYTES], public[crypto_sign_PUBLICKEYBYTES];
    unsigned char signature[crypto_sign_BYTES];
    char line[256], hex[2 * sizeof signature + 1];
    if (randombytes_set_implementation(&fixture_rng) != 0 || sodium_init() < 0 ||
        crypto_sign_seed_keypair(public, secret, seed) != 0)
        return 1;
    while (fgets(line, sizeof line, stdin)) {
        size_t size = strlen(line);
        const unsigned char *message = (const unsigned char *)line;
        if (crypto_sign_detached(signature, NULL, message, size, secret) != 0 ||
            crypto_sign_verify_detached(signature, message, size, public) != 0)
            return 1;
        puts(sodium_bin2hex(hex, sizeof hex, signature, sizeof signature));
    }
    return ferror(stdin) != 0;
}
#else
#include "picohttpparser.h"

int main(void) {
    char request[4096];
    size_t length = 0;
    while (fgets(request + length, sizeof request - length, stdin)) {
        const char *method, *path;
        size_t method_size, path_size, header_count = 16;
        struct phr_header headers[16];
        int minor;
        length += strlen(request + length);
        int consumed = phr_parse_request(request, length, &method, &method_size, &path,
                                         &path_size, &minor, headers, &header_count, 0);
        if (consumed == -2 && length < sizeof request - 1)
            continue;
        if (consumed < 0 || (size_t)consumed != length)
            return 1;
        printf("%.*s %.*s HTTP/1.%d %zu\n", (int)method_size, method, (int)path_size,
               path, minor, header_count);
        length = 0;
    }
    return ferror(stdin) || length != 0;
}
#endif
