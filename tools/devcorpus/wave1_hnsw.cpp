#include <fstream>
#include <iostream>
#include <vector>
#include "hnswlib/hnswlib.h"

int main(int argc, char **argv)
{
    if (argc != 2)
        return 1;
    const int dim = std::stoi(argv[1]);
    if (dim != 100 && dim != 128)
        return 1;
    constexpr int points = 50000, queries = 5000, k = 10;
    std::ifstream input("vectors.bin", std::ios::binary);
    std::vector<float> row(dim);
    hnswlib::L2Space space(dim);
    hnswlib::HierarchicalNSW<float> index(&space, points, 8, 24, 150);
    for (int i = 0; i < points; ++i) {
        if (!input.read(reinterpret_cast<char *>(row.data()), dim * sizeof(float)))
            return 1;
        index.addPoint(row.data(), i);
    }
    index.setEf(40);
    unsigned hits = 0;
    for (int i = 0; i < queries; ++i) {
        uint32_t truth[k];
        if (!input.read(reinterpret_cast<char *>(row.data()), dim * sizeof(float))
            || !input.read(reinterpret_cast<char *>(truth), sizeof(truth)))
            return 1;
        auto found = index.searchKnnCloserFirst(row.data(), k);
        if (found.size() != k)
            return 1;
        for (const auto &match : found) {
            std::cout << match.second << ' ';
            hits += std::find(truth, truth + k, match.second) != truth + k;
        }
        std::cout << '\n';
    }
    std::cout << "recall@10 " << hits << '/' << queries * k << '\n';
    return !std::cout;
}
