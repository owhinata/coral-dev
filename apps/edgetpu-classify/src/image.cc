#include "image.h"

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iterator>

namespace classify {
namespace {

uint32_t Le32(const uint8_t* p) {
  return p[0] | (p[1] << 8) | (p[2] << 16) |
         (static_cast<uint32_t>(p[3]) << 24);
}

uint16_t Le16(const uint8_t* p) { return p[0] | (p[1] << 8); }

}  // namespace

bool ReadBmp(const std::string& path, Image* image, std::string* error) {
  std::ifstream file(path, std::ios::binary);
  if (!file) {
    *error = "cannot open " + path;
    return false;
  }
  std::vector<uint8_t> data((std::istreambuf_iterator<char>(file)),
                            std::istreambuf_iterator<char>());
  if (data.size() < 54 || data[0] != 'B' || data[1] != 'M') {
    *error = path + " is not a BMP file";
    return false;
  }
  const uint32_t offset = Le32(&data[10]);
  const int32_t width = static_cast<int32_t>(Le32(&data[18]));
  const int32_t height = static_cast<int32_t>(Le32(&data[22]));
  const int bits = Le16(&data[28]);
  const uint32_t compression = Le32(&data[30]);
  // BI_RGB, or BI_BITFIELDS with the usual 32-bit layout.
  if ((bits != 24 && bits != 32) || (compression != 0 && compression != 3) ||
      width <= 0 || height == 0) {
    *error = path + ": only uncompressed 24/32-bit BMP is supported";
    return false;
  }
  const bool bottom_up = height > 0;
  const int rows = bottom_up ? height : -height;
  const int bytes = bits / 8;
  const size_t stride = (static_cast<size_t>(width) * bytes + 3) & ~size_t{3};
  if (offset + stride * rows > data.size()) {
    *error = path + " is truncated";
    return false;
  }
  image->width = width;
  image->height = rows;
  image->rgb.resize(static_cast<size_t>(width) * rows * 3);
  for (int y = 0; y < rows; ++y) {
    const uint8_t* src =
        &data[offset + stride * (bottom_up ? rows - 1 - y : y)];
    uint8_t* dst = &image->rgb[static_cast<size_t>(y) * width * 3];
    for (int x = 0; x < width; ++x, src += bytes, dst += 3) {
      dst[0] = src[2];  // BMP stores BGR(A)
      dst[1] = src[1];
      dst[2] = src[0];
    }
  }
  return true;
}

Image Resize(const Image& src, int width, int height) {
  Image dst;
  dst.width = width;
  dst.height = height;
  dst.rgb.resize(static_cast<size_t>(width) * height * 3);
  const float sx = static_cast<float>(src.width) / width;
  const float sy = static_cast<float>(src.height) / height;
  for (int y = 0; y < height; ++y) {
    const float fy = std::max(0.0f, (y + 0.5f) * sy - 0.5f);
    const int y0 = std::min(static_cast<int>(fy), src.height - 1);
    const int y1 = std::min(y0 + 1, src.height - 1);
    const float wy = fy - y0;
    for (int x = 0; x < width; ++x) {
      const float fx = std::max(0.0f, (x + 0.5f) * sx - 0.5f);
      const int x0 = std::min(static_cast<int>(fx), src.width - 1);
      const int x1 = std::min(x0 + 1, src.width - 1);
      const float wx = fx - x0;
      for (int c = 0; c < 3; ++c) {
        auto at = [&](int xx, int yy) {
          return static_cast<float>(
              src.rgb[(static_cast<size_t>(yy) * src.width + xx) * 3 + c]);
        };
        const float top = at(x0, y0) * (1 - wx) + at(x1, y0) * wx;
        const float bottom = at(x0, y1) * (1 - wx) + at(x1, y1) * wx;
        dst.rgb[(static_cast<size_t>(y) * width + x) * 3 + c] =
            static_cast<uint8_t>(std::lround(top * (1 - wy) + bottom * wy));
      }
    }
  }
  return dst;
}

}  // namespace classify
