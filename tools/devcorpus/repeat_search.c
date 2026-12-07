/* Price searches on the actual B10 growing-prefix trace, excluding input I/O. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "picohttpparser.h"

struct result {
    const char *method, *path;
    size_t mlen, plen, nheaders;
    int minor, consumed;
    struct phr_header headers[16];
};

static void parse(const char *p, size_t n, size_t previous, struct result *r)
{
    r->nheaders = 16;
    r->consumed = phr_parse_request(p, n, &r->method, &r->mlen, &r->path, &r->plen,
                                    &r->minor, r->headers, &r->nheaders, previous);
}

static void compare(const struct result *a, const struct result *b)
{
    if (a->consumed != b->consumed) abort();
    if (a->consumed == -2) return; /* branch.c consumes only this status. */
    if (a->consumed < 0 || a->mlen != b->mlen || a->plen != b->plen ||
        a->method != b->method || a->path != b->path || a->minor != b->minor ||
        a->nheaders != b->nheaders) abort();
    for (size_t i = 0; i < a->nheaders; ++i) {
        const struct phr_header *x = &a->headers[i], *y = &b->headers[i];
        if (x->name != y->name || x->name_len != y->name_len ||
            x->value != y->value || x->value_len != y->value_len) abort();
    }
}

int main(int argc, char **argv)
{
    if (argc != 2) return 1;
    FILE *input = fopen(argv[1], "rb");
    if (!input || fseek(input, 0, SEEK_END)) return 1;
    long len = ftell(input);
    if (len <= 0 || fseek(input, 0, SEEK_SET)) return 1;
    char *data = malloc(len);
    if (!data || fread(data, 1, len, input) != (size_t)len) return 1;
    fclose(input);
    /* Record the same line boundaries as the driver's fgets. */
    size_t *ends = calloc(len, sizeof(*ends)), calls = 0;
    if (!ends) return 1;
    for (long i = 0; i < len; ++i)
        if (data[i] == '\n') ends[calls++] = i + 1;
    const int repeats = 128;
    for (int pass = -1; pass < 8; ++pass) {
        struct timespec a, b;
        clock_gettime(CLOCK_MONOTONIC, &a);
        size_t complete = 0, growing = 0;
        int fast = pass >= 0 && (pass % 4 == 1 || pass % 4 == 2);
        for (int rep = 0; rep < (pass < 0 ? 1 : repeats); ++rep) {
            size_t start = 0, prev = 0;
            for (size_t i = 0; i < calls; ++i) {
                struct result r, second;
                size_t n = ends[i] - start;
                if (n >= 4096) abort();
                parse(data + start, n, fast ? prev : 0, &r);
                if (pass < 0) {
                    parse(data + start, n, prev, &second);
                    compare(&r, &second);
                }
                growing += prev != 0;
                if (r.consumed == -2) prev = n;
                else if (r.consumed == (int)n) { start = ends[i]; prev = 0; ++complete; }
                else abort();
            }
            if (start != (size_t)len) abort();
        }
        clock_gettime(CLOCK_MONOTONIC, &b);
        if (pass < 0) printf("calls %zu growing %zu completed %zu\n", calls, growing, complete);
        else printf("B10 pass %d last_len %d seconds per fixture %.9f\n", pass, fast,
                    ((b.tv_sec-a.tv_sec) + (b.tv_nsec-a.tv_nsec)*1e-9) / repeats);
    }
    free(ends);
    free(data);
    return 0;
}
