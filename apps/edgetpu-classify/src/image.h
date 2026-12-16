// Minimal image handling for the classification example: BMP input and
// bilinear resizing, so that the app needs no image library.
#ifndef APPS_EDGETPU_CLASSIFY_SRC_IMAGE_H_
#define APPS_EDGETPU_CLASSIFY_SRC_IMAGE_H_

#include <cstdint>
#include <string>
#include <vector>

namespace classify {

// 8-bit RGB pixels, row by row from the top.
struct Image {
  int width = 0;
  int height = 0;
  std::vector<uint8_t> rgb;
};

// Reads an uncompressed 24- or 32-bit BMP. Returns false and sets *error if
// the file cannot be read or has another format.
bool ReadBmp(const std::string& path, Image* image, std::string* error);

// Scales the image to width x height with bilinear interpolation.
Image Resize(const Image& src, int width, int height);

}  // namespace classify

#endif  // APPS_EDGETPU_CLASSIFY_SRC_IMAGE_H_
