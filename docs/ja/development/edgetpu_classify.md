# Edge TPU で画像分類（C++）

`apps/edgetpu-classify/` は、C++ から Edge TPU を使うサンプルです。LiteRT の C API（`libtensorflowlite_c.so.2`）で推論し、Edge TPU は libedgetpu（`edgetpu_c.h`）のデリゲートとして組み込みます。どちらのライブラリも、ボードのシステムにインストールした共有ライブラリを使います。

MobileNet V2 で画像を分類し、上位のクラスを表示します。`--cpu` を付けると、同じ処理を CPU（XNNPACK）で実行します。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/CMakeLists.txt) | ビルド、モデルの取得、デプロイ、ctest |
| [src/main.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/main.cc) | LiteRT の C API と Edge TPU / XNNPACK のデリゲートで分類 |
| [src/image.h](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.h) / [image.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.cc) | BMP の読み込みと縮小（画像ライブラリを使わないため） |
| [cmake/coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/cmake/coral-edgetpu.cmake) | libedgetpu と LiteRT をリンクするための共通モジュール |

## 前提条件

- PC に Docker（クロスコンパイラはイメージの中で動きます。[クロスコンパイラ](../setup/getting_started.md#cross-compiler)参照）
- ボードに libedgetpu と LiteRT の C API がインストールされていること（`edgetpu/install-board.sh`、[LiteRT + PyCoral](../technical/litert_pycoral.md)参照）

ボードに入るパッケージは次の 4 つです。

| パッケージ | 内容 |
|---|---|
| `libedgetpu1-std`（または `-max`） | `libedgetpu.so.1` |
| `libedgetpu-dev` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2` | `libtensorflowlite_c.so.2`（LiteRT v2.4.2 の C API、XNNPACK 付き） |
| `libtensorflowlite-c-dev` | C API と XNNPACK デリゲートのヘッダー（`/usr/include/tflite/`） |

## ビルド

リポジトリのルートで実行します。

```bash
cmake -G Ninja -B build/edgetpu-classify -S apps/edgetpu-classify \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/edgetpu-classify
```

初回の `cmake` は、次の 2 つを自動で行います。

- `build/edgetpu/` で libedgetpu と LiteRT をビルドし、ボードに入れるのと同じ `.deb` を `build/edgetpu/sysroot/` に展開します（初回は十数分）。アプリはこの中のライブラリにリンクします。
- モデル（`mobilenet_v2_1.0_224_quant_edgetpu.tflite`、CPU 用の `mobilenet_v2_1.0_224_quant.tflite`）、ラベル、サンプル画像を [google-coral/test_data](https://github.com/google-coral/test_data) から取得します。

## デプロイと実行

```bash
cmake --build build/edgetpu-classify --target deploy  # 実行ファイル、モデル、画像をボードへ転送
cmake --build build/edgetpu-classify --target run     # Edge TPU で分類
cd build/edgetpu-classify && ctest -V                 # Edge TPU と CPU で分類
```

`run` の出力例です。1 回目はモデルを Edge TPU に書き込むぶん遅くなります。

```
LiteRT 2.19.0
Edge TPU: /dev/apex_0 (PCIe), runtime BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:56), RuntimeVersion(14)
13.50 ms
2.83 ms
2.80 ms
2.80 ms
2.80 ms
-------RESULTS--------
military uniform: 0.91406
suit, suit of clothes: 0.01172
racket, racquet: 0.00781
```

`LiteRT 2.19.0` は C API の `TfLiteVersion()` の値です。LiteRT v2.4.2 のソースは、TensorFlow 由来のこの番号を返します。

ボード上で直接実行する場合のオプションは次のとおりです。

```
edgetpu_classify --model FILE --input FILE.bmp [--labels FILE] [--top_k N] [--count N] [--threads N] [--cpu]
```

## 自分のアプリで使う

`CMakeLists.txt` で共通モジュールを読み込み、`coral::edgetpu` をリンクします。LiteRT（`coral::litert`）も一緒にリンクされます。

```cmake
cmake_minimum_required(VERSION 3.16)
project(my_app CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-edgetpu.cmake)

add_executable(my_app src/main.cc)
target_link_libraries(my_app PRIVATE coral::edgetpu)
```

| ターゲット | 内容 |
|---|---|
| `coral::edgetpu` | `libedgetpu.so.1`、`edgetpu_c.h` / `edgetpu.h`。`coral::litert` を含む |
| `coral::litert` | `libtensorflowlite_c.so.2`、`tflite/c/c_api.h`、`tflite/delegates/xnnpack/xnnpack_delegate.h` |

コードの流れは次のとおりです（エラー処理は省略）。

```cpp
#include "edgetpu_c.h"
#include "tflite/c/c_api.h"

TfLiteModel* model = TfLiteModelCreateFromFile("model_edgetpu.tflite");

size_t n;
edgetpu_device* devices = edgetpu_list_devices(&n);
TfLiteDelegate* delegate = edgetpu_create_delegate(devices[0].type, devices[0].path, nullptr, 0);
edgetpu_free_devices(devices);

TfLiteInterpreterOptions* options = TfLiteInterpreterOptionsCreate();
TfLiteInterpreterOptionsAddDelegate(options, delegate);
TfLiteInterpreter* interpreter = TfLiteInterpreterCreate(model, options);
TfLiteInterpreterAllocateTensors(interpreter);

TfLiteTensorCopyFromBuffer(TfLiteInterpreterGetInputTensor(interpreter, 0), pixels, size);
TfLiteInterpreterInvoke(interpreter);
const TfLiteTensor* output = TfLiteInterpreterGetOutputTensor(interpreter, 0);

TfLiteInterpreterDelete(interpreter);  // デリゲートより先に解放する
edgetpu_free_delegate(delegate);
TfLiteInterpreterOptionsDelete(options);
TfLiteModelDelete(model);
```

## 仕組み

### LiteRT を共有ライブラリにする理由

libedgetpu が公開しているのは、Edge TPU のデバイス管理とデリゲートの関数（15 個）だけです。モデルの読み込みや CPU の演算を行うインタープリターは含まれていません。ボードの LiteRT は Python の wheel（`ai-edge-litert`）の中にしかないため、C/C++ 用に LiteRT の C API を共有ライブラリとしてビルドし、`.deb` でシステムにインストールしています。

- **C API を使う**: C++ の API は ABI が安定していないため、バージョンの異なるライブラリと組み合わせると壊れます。C API は 2.x の間で互換性が保たれます。SONAME は `libtensorflowlite_c.so.2` です（上流のビルドには版番号がないため付けています。[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L282-L297)）。
- **バージョンを揃える**: libedgetpu をビルドしたのと同じ LiteRT v2.4.2 のソースからビルドします。
- **ヘッダー**: C API のヘッダーは互いを `tflite/...` で参照し、`edgetpu_c.h` は `tensorflow/lite/c/common.h` を参照します。`libtensorflowlite-c-dev` は `/usr/include/tflite/` に必要な 16 個のヘッダーを入れ、`/usr/include/tensorflow/lite` を `tflite` へのシンボリックリンクにしています。

### sysroot

[coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/cmake/coral-edgetpu.cmake) は、`build/edgetpu/sysroot/` のライブラリとヘッダーを `coral::edgetpu` / `coral::litert` として定義します。sysroot は [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L299-L312) がボード用の `.deb` を展開したもので、アプリはボードにインストールされるものと同じライブラリにリンクします。

アプリの `cmake` の設定時に、`build/edgetpu` を設定（初回だけ）してビルドします。最新なら何もしません。`edgetpu/versions.env` やパッチを変更した場合も、ここでソースの取り直しとビルドが行われます。

### CPU では XNNPACK の QU8 を有効にする

Coral のモデルは uint8 で量子化されています。XNNPACK のデリゲートは、既定では uint8 の演算を受け持たず、LiteRT 自身の遅い実装で計算されます。`--cpu` では、`TFLITE_XNNPACK_DELEGATE_FLAG_QU8` を付けた XNNPACK のデリゲートを明示的に作っています。

## 測定結果

Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2、libedgetpu max 版）、`grace_hopper.bmp` での 1 回の推論時間です。CPU は 4 スレッドです。

| 実行先 | 推論時間 | 1 位のクラス |
|---|---|---|
| Edge TPU | 2.79 ms | military uniform 0.914 |
| CPU（XNNPACK、QU8 あり） | 23.0 ms | military uniform 0.914 |
| CPU（QU8 なし） | 38.0 ms | military uniform 0.883 |

`benchmark_model` での値（Edge TPU 2.90 ms、CPU 23.05 ms、[LiteRT ベンチマーク](litert_benchmark.md)）と同程度です。

## 制限

- 入力画像は非圧縮の 24 / 32 ビット BMP だけです。縦横比は保たずに、モデルの入力サイズに縮小します。
- 入出力が uint8 の分類モデルだけを扱います。
