// Image classification on the Edge TPU with LiteRT's C API and libedgetpu.
//
//   edgetpu_classify --model m_edgetpu.tflite --labels labels.txt --input x.bmp
//
// The Edge TPU comes in as a delegate (edgetpu_c.h); everything else is the
// plain LiteRT C API (tflite/c/c_api.h). With --cpu the model runs on the CPU
// through the XNNPACK delegate (use a model that was not compiled for the Edge
// TPU).

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <numeric>
#include <string>
#include <vector>

#include "edgetpu_c.h"
#include "image.h"
#include "tflite/c/c_api.h"
#include "tflite/delegates/xnnpack/xnnpack_delegate.h"

namespace {

struct Options {
  std::string model;
  std::string labels;
  std::string input;
  int top_k = 3;
  int count = 5;
  int threads = 4;
  bool cpu = false;
};

void Usage(const char* argv0) {
  std::fprintf(stderr,
               "usage: %s --model FILE --input FILE.bmp [--labels FILE] "
               "[--top_k N] [--count N] [--threads N] [--cpu]\n",
               argv0);
  std::exit(2);
}

Options ParseArgs(int argc, char** argv) {
  Options o;
  for (int i = 1; i < argc; ++i) {
    const std::string arg = argv[i];
    auto value = [&]() -> std::string {
      if (i + 1 >= argc) Usage(argv[0]);
      return argv[++i];
    };
    if (arg == "--model") {
      o.model = value();
    } else if (arg == "--labels") {
      o.labels = value();
    } else if (arg == "--input") {
      o.input = value();
    } else if (arg == "--top_k") {
      o.top_k = std::atoi(value().c_str());
    } else if (arg == "--count") {
      o.count = std::atoi(value().c_str());
    } else if (arg == "--threads") {
      o.threads = std::atoi(value().c_str());
    } else if (arg == "--cpu") {
      o.cpu = true;
    } else {
      Usage(argv[0]);
    }
  }
  if (o.model.empty() || o.input.empty() || o.count < 1) Usage(argv[0]);
  return o;
}

// One label per line, the line number is the class index.
std::vector<std::string> ReadLabels(const std::string& path) {
  std::vector<std::string> labels;
  std::ifstream file(path);
  for (std::string line; std::getline(file, line);) labels.push_back(line);
  return labels;
}

[[noreturn]] void Fail(const std::string& message) {
  std::fprintf(stderr, "error: %s\n", message.c_str());
  std::exit(1);
}

// Owners for the C API objects; the interpreter must go before the delegate.
struct ModelDeleter {
  void operator()(TfLiteModel* p) const { TfLiteModelDelete(p); }
};
struct OptionsDeleter {
  void operator()(TfLiteInterpreterOptions* p) const {
    TfLiteInterpreterOptionsDelete(p);
  }
};
struct InterpreterDeleter {
  void operator()(TfLiteInterpreter* p) const { TfLiteInterpreterDelete(p); }
};
using DelegatePtr = std::unique_ptr<TfLiteDelegate, void (*)(TfLiteDelegate*)>;

// The first Edge TPU (on the Dev Board: the PCIe one, /dev/apex_0).
DelegatePtr CreateEdgeTpuDelegate() {
  size_t count = 0;
  edgetpu_device* devices = edgetpu_list_devices(&count);
  if (count == 0) Fail("no Edge TPU found");
  std::printf("Edge TPU: %s (%s), runtime %s\n", devices[0].path,
              devices[0].type == EDGETPU_APEX_PCI ? "PCIe" : "USB",
              edgetpu_version());
  TfLiteDelegate* delegate =
      edgetpu_create_delegate(devices[0].type, devices[0].path, nullptr, 0);
  edgetpu_free_devices(devices);
  if (delegate == nullptr) Fail("cannot open the Edge TPU");
  return DelegatePtr(delegate, edgetpu_free_delegate);
}

// XNNPACK for the CPU. Models quantized to uint8 (like the Coral models) need
// the QU8 flag, otherwise their ops stay on LiteRT's own, slower kernels.
DelegatePtr CreateXnnpackDelegate(int threads) {
  TfLiteXNNPackDelegateOptions options = TfLiteXNNPackDelegateOptionsDefault();
  options.num_threads = threads;
  options.flags |= TFLITE_XNNPACK_DELEGATE_FLAG_QU8;
  return DelegatePtr(TfLiteXNNPackDelegateCreate(&options),
                     TfLiteXNNPackDelegateDelete);
}

double Ms(std::chrono::steady_clock::duration d) {
  return std::chrono::duration<double, std::milli>(d).count();
}

}  // namespace

int main(int argc, char** argv) {
  const Options opt = ParseArgs(argc, argv);
  std::printf("LiteRT %s\n", TfLiteVersion());

  std::unique_ptr<TfLiteModel, ModelDeleter> model(
      TfLiteModelCreateFromFile(opt.model.c_str()));
  if (!model) Fail("cannot load " + opt.model);

  DelegatePtr delegate =
      opt.cpu ? CreateXnnpackDelegate(opt.threads) : CreateEdgeTpuDelegate();
  std::unique_ptr<TfLiteInterpreterOptions, OptionsDeleter> options(
      TfLiteInterpreterOptionsCreate());
  TfLiteInterpreterOptionsSetNumThreads(options.get(), opt.threads);
  TfLiteInterpreterOptionsAddDelegate(options.get(), delegate.get());
  std::unique_ptr<TfLiteInterpreter, InterpreterDeleter> interpreter(
      TfLiteInterpreterCreate(model.get(), options.get()));
  if (!interpreter) Fail("cannot create the interpreter");
  if (TfLiteInterpreterAllocateTensors(interpreter.get()) != kTfLiteOk) {
    Fail("cannot allocate tensors");
  }

  // Input: uint8 [1, height, width, 3].
  TfLiteTensor* input = TfLiteInterpreterGetInputTensor(interpreter.get(), 0);
  if (TfLiteTensorType(input) != kTfLiteUInt8 ||
      TfLiteTensorNumDims(input) != 4 || TfLiteTensorDim(input, 3) != 3) {
    Fail("expected a uint8 [1, H, W, 3] input");
  }
  const int height = TfLiteTensorDim(input, 1);
  const int width = TfLiteTensorDim(input, 2);

  classify::Image image;
  std::string error;
  if (!classify::ReadBmp(opt.input, &image, &error)) Fail(error);
  const classify::Image resized = classify::Resize(image, width, height);
  if (TfLiteTensorCopyFromBuffer(input, resized.rgb.data(),
                                 resized.rgb.size()) != kTfLiteOk) {
    Fail("cannot set the input");
  }

  // The first inference also loads the model onto the Edge TPU.
  for (int i = 0; i < opt.count; ++i) {
    const auto start = std::chrono::steady_clock::now();
    if (TfLiteInterpreterInvoke(interpreter.get()) != kTfLiteOk) {
      Fail("inference failed");
    }
    std::printf("%.2f ms\n", Ms(std::chrono::steady_clock::now() - start));
  }

  // Output: uint8 scores, one per class.
  const TfLiteTensor* output =
      TfLiteInterpreterGetOutputTensor(interpreter.get(), 0);
  if (TfLiteTensorType(output) != kTfLiteUInt8) Fail("expected uint8 output");
  const TfLiteQuantizationParams q = TfLiteTensorQuantizationParams(output);
  const int classes = TfLiteTensorDim(output, TfLiteTensorNumDims(output) - 1);
  const auto* scores = static_cast<const uint8_t*>(TfLiteTensorData(output));
  std::vector<int> order(classes);
  std::iota(order.begin(), order.end(), 0);
  const int k = std::min(opt.top_k, classes);
  std::partial_sort(order.begin(), order.begin() + k, order.end(),
                    [&](int a, int b) { return scores[a] > scores[b]; });

  const std::vector<std::string> labels =
      opt.labels.empty() ? std::vector<std::string>() : ReadLabels(opt.labels);
  std::printf("-------RESULTS--------\n");
  for (int i = 0; i < k; ++i) {
    const int c = order[i];
    const float score = (scores[c] - q.zero_point) * q.scale;
    const std::string name =
        c < static_cast<int>(labels.size()) ? labels[c] : std::to_string(c);
    std::printf("%s: %.5f\n", name.c_str(), score);
  }

  interpreter.reset();  // before the delegate it uses
  return 0;
}
