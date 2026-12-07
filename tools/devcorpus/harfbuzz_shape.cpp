#include <cstdio>
#include <fstream>
#include <iterator>
#include <string>
#include "hb.h"
#include "hb-ot.h"

int main(int argc, char **argv)
{
    if (argc != 3 && argc != 4)
        return 2;
    std::string text;
    if (argc == 4) {
        if (std::string(argv[2]) != "--file")
            return 2;
        std::ifstream input(argv[3], std::ios::binary);
        text.assign(std::istreambuf_iterator<char>(input), {});
        if (!input || text.empty())
            return 1;
    } else {
        text = argv[2];
    }
    hb_blob_t *blob = hb_blob_create_from_file_or_fail(argv[1]);
    if (!blob)
        return 1;
    hb_face_t *face = hb_face_create(blob, 0);
    hb_font_t *font = hb_font_create(face);
    hb_ot_font_set_funcs(font);
    hb_buffer_t *buffer = hb_buffer_create();
    hb_buffer_add_utf8(buffer, text.c_str(), -1, 0, -1);
    hb_buffer_guess_segment_properties(buffer);
    hb_shape(font, buffer, nullptr, 0);
    unsigned count = 0;
    const auto *info = hb_buffer_get_glyph_infos(buffer, &count);
    const auto *pos = hb_buffer_get_glyph_positions(buffer, nullptr);
    for (unsigned i = 0; i < count; ++i)
        std::printf("%u %u %d %d %d %d\n", info[i].codepoint, info[i].cluster,
                    pos[i].x_advance, pos[i].y_advance, pos[i].x_offset, pos[i].y_offset);
    hb_buffer_destroy(buffer);
    hb_font_destroy(font);
    hb_face_destroy(face);
    hb_blob_destroy(blob);
    return count == 0 || std::fflush(stdout) != 0;
}
