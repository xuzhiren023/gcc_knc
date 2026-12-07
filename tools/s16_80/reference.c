/* Host-only MPFR sum of hexadecimal card operands. Fail if the chosen
   precision rounds any operand or partial sum on the observed dataset. */
#include <mpfr.h>
#include <stdio.h>

int main(void)
{
    mpfr_t sum, term;
    mpfr_inits2(384, sum, term, (mpfr_ptr)0);
    mpfr_set_zero(sum, 1);
    char word[128];
    size_t count = 0;
    while (scanf("%127s", word) == 1) {
        char *end;
        if (mpfr_strtofr(term, word, &end, 0, MPFR_RNDN) || end == word || *end
            || !mpfr_number_p(term) || mpfr_add(sum, sum, term, MPFR_RNDN))
            return 1;
        ++count;
    }
    if (!count || ferror(stdin)) return 2;
    mpfr_printf("%Ra\n", sum);
    mpfr_clears(sum, term, (mpfr_ptr)0);
    return 0;
}
