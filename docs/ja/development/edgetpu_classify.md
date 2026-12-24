# Edge TPU で画像分類（C++）

`apps/edgetpu-classify/` は、C++ から Edge TPU を使うサンプルです。推論には LiteRT の C API（`libtensorflowlite_c.so.2`）を使い、Edge TPU は libedgetpu（`edgetpu_c.h`）のデリゲートとしてインタープリターに追加します。どちらのライブラリも、ボードのシステムにインストールした共有ライブラリを使います。

このサンプルは、MobileNet V2 で画像を分類し、スコアが上位のクラスを表示します。`--cpu` を指定すると、同じ処理を CPU（XNNPACK）で実行します。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/edgetpu-classify/CMakeLists.txt) | ビルド、モデルのダウンロード、デプロイ、ctest |
| [src/main.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/main.cc) | LiteRT の C API と、Edge TPU または XNNPACK のデリゲートによる分類 |
| [src/image.h](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.h) / [image.cc](https://github.com/owhinata/coral-dev/blob/7c3b8146aaa08e7cec239820d6ba2fbccb1312a4/apps/edgetpu-classify/src/image.cc) | BMP の読み込みとリサイズ（アプリが画像ライブラリに依存しないようにするため） |
| [cmake/coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/cmake/coral-edgetpu.cmake) | libedgetpu と LiteRT をリンクするための、共通の CMake モジュール |

## 前提条件

- PC で Docker を使えること。クロスコンパイラー、CMake、Ninja、git は、コンテナに含まれています（[アプリのビルド環境](../setup/getting_started.md#cross-compiler) を参照）。アプリの設定時に、`cmake/edgetpu-build.cmake` が、同じコンテナの中で `edgetpu/` のプロジェクトを設定してビルドします。このプロジェクトは、ソースを git で取得します
- インターネット接続。初回の設定では、モデルとテストデータのダウンロードのほかに、Docker イメージの作成と、`edgetpu/` のビルドに使うソース（LiteRT など）の取得に使います
- ボードに libedgetpu と LiteRT の C API がインストールされていること（`edgetpu/install-board.sh` でインストールします。[LiteRT + PyCoral](../technical/litert_pycoral.md) を参照）

ボードにインストールするパッケージは、次の 4 つです。

| パッケージ | 内容 |
|---|---|
| `libedgetpu1-std`（または `-max`） | `libedgetpu.so.1` |
| `libedgetpu-dev` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2` | `libtensorflowlite_c.so.2`（LiteRT v2.4.2 の C API、XNNPACK 付き） |
| `libtensorflowlite-c-dev` | C API と XNNPACK デリゲートのヘッダー（`/usr/include/tflite/`） |

## ビルド

次のコマンドを、リポジトリのルートで実行します。

```bash
source apps/coral.sh    # シェルごとに 1 回
coral cmake -G Ninja -S apps/edgetpu-classify -B build/edgetpu-classify
coral cmake --build build/edgetpu-classify
```

初回の `coral cmake` は、次の 2 つの処理を自動で実行します。

- `build/edgetpu/` で libedgetpu と LiteRT をビルドし、ボードにインストールするものと同じ `.deb` を `build/edgetpu/sysroot/` に展開します（2026-12-24 の測定では、ソースを取得済みの状態で、16 スレッドの PC でのこのビルドに 3 分 52 秒かかりました。ソースの取得と Docker イメージの作成を含む時間は未測定です）。アプリは、この sysroot の中のライブラリをリンクします。
- モデル（`mobilenet_v2_1.0_224_quant_edgetpu.tflite`、CPU 用の `mobilenet_v2_1.0_224_quant.tflite`）、ラベル、サンプル画像を [google-coral/test_data](https://github.com/google-coral/test_data) からダウンロードします。

## デプロイと実行

```bash
coral cmake --build build/edgetpu-classify --target deploy  # 実行ファイル、モデル、画像をボードへ転送
coral cmake --build build/edgetpu-classify --target run     # Edge TPU で分類
coral ctest --test-dir build/edgetpu-classify -V             # Edge TPU と CPU で分類
```

次は、`run` の出力例です。`ms` の行は、推論（`TfLiteInterpreterInvoke()` の呼び出し）1 回ごとの時間です。1 回目の推論は、モデルを Edge TPU に書き込む処理を含みます。この例では、1 回目の推論に 2 回目以降より長い時間がかかりました。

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

`LiteRT 2.19.0` は、C API の `TfLiteVersion()` が返す値です。LiteRT v2.4.2 のソースは、TensorFlow から引き継いだこのバージョン番号を返します。

ボード上でアプリを直接実行するときのオプションは、次のとおりです。

```
edgetpu_classify --model FILE --input FILE.bmp [--labels FILE] [--top_k N] [--count N] [--threads N] [--cpu]
```

## 自分のアプリで使う

`CMakeLists.txt` で共通の CMake モジュールをインクルードし、`coral::edgetpu` をリンクします。LiteRT（`coral::litert`）も、同時にリンクされます。

```cmake
cmake_minimum_required(VERSION 3.16)
project(my_app CXX)

include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-edgetpu.cmake)

add_executable(my_app src/main.cc)
target_link_libraries(my_app PRIVATE coral::edgetpu)
```

| ターゲット | 内容 |
|---|---|
| `coral::edgetpu` | `libedgetpu.so.1`、`edgetpu_c.h` / `edgetpu.h`。`coral::litert` も同時にリンクする |
| `coral::litert` | `libtensorflowlite_c.so.2`、`tflite/c/c_api.h`、`tflite/delegates/xnnpack/xnnpack_delegate.h` |

コードの流れは、次のとおりです（エラー処理は省略しています）。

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

libedgetpu が公開している関数は、Edge TPU のデバイス管理とデリゲートの関数（15 個）だけです。モデルの読み込みと CPU での演算を行うインタープリターは、libedgetpu に含まれていません。ボード上の LiteRT は、Python の wheel（`ai-edge-litert`）に含まれるものだけでした。そのため、C/C++ 用に LiteRT の C API を共有ライブラリとしてビルドし、`.deb` でシステムにインストールしています。

- **C API を使う**: C++ の API は ABI が安定していないため、バージョンの異なるライブラリとは組み合わせて使えません。C API は、2.x の間で互換性が保たれます。SONAME は `libtensorflowlite_c.so.2` です。上流のビルドは SONAME にバージョン番号を含めないため、このリポジトリのビルドで追加しています（[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L291-L306)）。
- **バージョンをそろえる**: C API のライブラリは、libedgetpu のビルドに使ったものと同じ LiteRT v2.4.2 のソースからビルドします。
- **ヘッダー**: C API のヘッダーは、互いを `tflite/...` のパスでインクルードします。`edgetpu_c.h` は、`tensorflow/lite/c/common.h` をインクルードします。`libtensorflowlite-c-dev` は、必要な 16 個のヘッダーを `/usr/include/tflite/` にインストールし、`/usr/include/tensorflow/lite` を `tflite` へのシンボリックリンクにします。

### sysroot

[coral-edgetpu.cmake](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/cmake/coral-edgetpu.cmake) は、`build/edgetpu/sysroot/` のライブラリとヘッダーを、インポートターゲット `coral::edgetpu` / `coral::litert` として定義します。sysroot は、[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L308-L321) がボード用の `.deb` を展開したものです。そのため、アプリは、ボードにインストールされるものと同じライブラリをリンクします。

アプリの `coral cmake` の設定時に、このモジュールが、同じコンテナの中で `build/edgetpu` を設定し（初回だけ）、ビルドします。`build/edgetpu` が最新の状態なら、このビルドは何も行いません。`edgetpu/versions.env` またはパッチを変更した場合も、このときにソースの再取得とビルドが行われます。

### CPU では XNNPACK の QU8 を有効にする

Coral のモデルは、uint8 に量子化されています。XNNPACK のデリゲートは、既定では uint8 の演算を処理しません。その場合、uint8 の演算は、LiteRT の組み込みの実装で実行されます。測定では、この実装での推論時間は、QU8 を有効にした XNNPACK より長くなりました（[測定結果](#results)）。`--cpu` を指定すると、アプリは `TFLITE_XNNPACK_DELEGATE_FLAG_QU8` を指定した XNNPACK のデリゲートを明示的に作成します。

## 測定結果 { #results }

測定条件は、Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2、libedgetpu max 版）、モデル MobileNet V2、入力画像 `grace_hopper.bmp` です。推論時間は、`TfLiteInterpreterInvoke()` の呼び出し 1 回の時間で、画像の読み込みとリサイズを含みません。CPU の行は、4 スレッドで測定しました。

| 実行先 | 推論時間 | 1 位のクラスとスコア |
|---|---|---|
| Edge TPU | 2.79 ms | military uniform 0.914 |
| CPU（XNNPACK、QU8 あり） | 23.0 ms | military uniform 0.914 |
| CPU（QU8 なし） | 38.0 ms | military uniform 0.883 |

Edge TPU と CPU（XNNPACK、QU8 あり）の推論時間は、`benchmark_model` での測定値（Edge TPU 2.90 ms、CPU 23.05 ms、[LiteRT ベンチマーク](litert_benchmark.md)）と同程度でした。

## 制限事項

- 入力画像は、非圧縮の 24 ビットまたは 32 ビットの BMP だけです。アプリは、縦横比を保たずに、画像をモデルの入力サイズにリサイズします。
- 入力と出力が uint8 の分類モデルだけに対応しています。
