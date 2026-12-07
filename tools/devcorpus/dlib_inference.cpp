#include <cstdlib>
#include <iostream>
#include <vector>
#include <dlib/dnn.h>

#ifndef DLIB_WORKLOAD_IMAGES
#define DLIB_WORKLOAD_IMAGES 256
#endif

int main() {
    using namespace dlib;
    using Network = loss_multiclass_log<fc<4, relu<con<8, 3, 3, 1, 1,
        input<matrix<unsigned char>>>>>>;
    std::srand(131);
    Network net;
    std::vector<matrix<unsigned char>> images(DLIB_WORKLOAD_IMAGES, matrix<unsigned char>(16, 16));
    for (unsigned i = 0; i < images.size(); ++i)
        for (long row = 0; row < 16; ++row)
            for (long col = 0; col < 16; ++col)
                images[i](row, col) = (row * (i + 1) + col * (i % 13) + i) % 256;
    const auto labels = net(images);
    for (auto label : labels)
        std::cout << label << '\n';
}
