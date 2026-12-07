#include <cstdio>
#include <richdem/common/Array2D.hpp>
#include <richdem/depressions/depressions.hpp>

int main()
{
#if KNC_CORPUS_ROUND2
    constexpr int width = 2048;
#else
    constexpr int width = 512;
#endif
    richdem::Array2D<int> dem(width, width);
    dem.setNoData(-1);
    for (int y = 0; y < width; ++y)
        for (int x = 0; x < width; ++x)
            dem(x, y) = ((x * 31) ^ (y * 73)) % 256;
    richdem::FillDepressions<richdem::Topology::D8>(dem);
    for (int y = 0; y < width; ++y)
        if (std::fwrite(&dem(0, y), sizeof(int), width, stdout) != width)
            return 1;
    return 0;
}
