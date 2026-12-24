# LiteRT ベンチマーク

このアプリは、LiteRT に付属するベンチマークツール [`benchmark_model`](https://github.com/google-ai-edge/LiteRT/tree/v2.4.2/tflite/tools/benchmark) を、ボードで実行できるようにしたものです。Python を使わずに、モデル単体の推論時間を、Edge TPU と CPU（XNNPACK）で測定できます。

[pycoral ベンチマーク](pycoral_benchmark.md) との違いは、測定が C++ のプログラムだけで完結することと、スレッド数や演算ごとのプロファイルなどの `benchmark_model` のオプションを、そのまま使えることです。

## 構成

| ファイル | 内容 |
|---|---|
| [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L323-L331) | `benchmark` ターゲットで `benchmark_model` をクロスビルド |
| [apps/litert-benchmark/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/litert-benchmark/CMakeLists.txt) | `benchmark_model` のビルド、モデルのダウンロード、デプロイ、ctest |
| [apps/litert-benchmark/src/litert-benchmark.sh](https://github.com/owhinata/coral-dev/blob/fcfd2bf99ba25c524cbbf6d5caa677b9708923f9/apps/litert-benchmark/src/litert-benchmark.sh) | 複数のモデルを続けて測定し、結果を表の形で出力するスクリプト |

`benchmark_model` は、libedgetpu と PyCoral のビルドに使う LiteRT のビルド（XNNPACK 付き）から生成します。`apps/litert-benchmark` をビルドすると、`build/edgetpu` の `benchmark` ターゲットがビルドされます。2026-12-24 の測定では、ソースを取得済みの状態で、`build/edgetpu` の既定のターゲット（libedgetpu、LiteRT、パッケージ）のビルドに 3 分 52 秒かかりました。`benchmark` ターゲットのビルドの時間は未測定です。`build/edgetpu` が未設定のときは、`apps/litert-benchmark` の設定時に `build/edgetpu` も設定します。Edge TPU は、外部デリゲートとして使います。`--external_delegate_path` に `libedgetpu.so.1` を指定します。

## 前提条件

- ボードに `libedgetpu1-std` または `libedgetpu1-max` がインストールされていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) を参照）
- PC で Docker を使えること。クロスコンパイラー、CMake、Ninja、git は、コンテナに含まれています（[アプリのビルド環境](../setup/getting_started.md#cross-compiler) を参照）。アプリの設定時に、`cmake/edgetpu-build.cmake` が、`benchmark_model` をビルドする `edgetpu/` のプロジェクトを、同じコンテナの中で設定します。このプロジェクトは、ソースを git で取得します
- インターネット接続。初回の設定とビルドでは、モデルのダウンロードのほかに、Docker イメージの作成と、`edgetpu/` のビルドに使うソース（LiteRT など）の取得に使います

## ビルドとデプロイ

```bash
source apps/coral.sh                                                      # シェルごとに 1 回
coral cmake -G Ninja -S apps/litert-benchmark -B build/litert-benchmark   # モデルをダウンロード
coral cmake --build build/litert-benchmark                                # benchmark_model をビルド
coral cmake --build build/litert-benchmark --target deploy                # ボードの ~/work/litert-benchmark/ へ転送
```

モデルは、pycoral ベンチマークと同じ 6 種類です。それぞれに、CPU 版と Edge TPU 版があります。

## 実行

```bash
coral cmake --build build/litert-benchmark --target run         # Edge TPU ですべてのモデルを実行
coral ctest --test-dir build/litert-benchmark -V                # Edge TPU と CPU の両方
coral ctest --test-dir build/litert-benchmark -V -L edgetpu     # Edge TPU のみ
```

スクリプトを、ボード上で直接実行することもできます。

```bash
cd ~/work/litert-benchmark
./litert-benchmark.sh                          # Edge TPU ですべてのモデルを実行
./litert-benchmark.sh --device cpu --threads 4 # CPU ですべてのモデルを実行
./litert-benchmark.sh --device cpu --threads 1 mobilenet_v2_1.0_224_quant.tflite
```

| オプション | 既定値 | 内容 |
|---|---|---|
| `--device edgetpu\|cpu` | `edgetpu` | `edgetpu` は `*_edgetpu.tflite` を Edge TPU で実行し、`cpu` は通常のモデルを CPU で実行 |
| `--threads N` | 4 | CPU のスレッド数 |
| `--runs N` | 50 | 測定する実行回数の最小値 |

### benchmark_model を直接使う

スクリプトにないオプションを使うときは、`benchmark_model` を直接実行して指定します。オプションの一覧は、`./benchmark_model --help` で確認できます。

```bash
# Edge TPU
./benchmark_model --graph=mobilenet_v2_1.0_224_quant_edgetpu.tflite \
    --external_delegate_path=/usr/lib/aarch64-linux-gnu/libedgetpu.so.1

# CPU、演算ごとのプロファイル付き
./benchmark_model --graph=mobilenet_v2_1.0_224_quant.tflite \
    --num_threads=4 --enable_op_profiling=true
```

CMake でビルドした `benchmark_model` は、protobuf を使う出力に対応していません。たとえば、結果をファイルに出力する `--result_file_path` は使えません。

## 測定結果

測定条件は、Coral Dev Board（i.MX 8M Quad）、Debian 13、カーネル 7.3、LiteRT 2.4.2、libedgetpu の max 版です。表の値は、`benchmark_model` が出力した推論時間の平均（`Inference (avg)`）です。モデルの初期化（`Init`）と初回の推論（`First inference`）の時間は含みません。CPU は 4 スレッドで測定しました。

| モデル | Edge TPU の推論時間（ms） | CPU の推論時間（ms） |
|---|---|---|
| inception_v1_224_quant | 4.39 | 88.80 |
| inception_v4_299_quant | 99.98 | 737.69 |
| mobilenet_v1_1.0_224_quant | 2.66 | 35.31 |
| mobilenet_v2_1.0_224_quant | 2.90 | 23.05 |
| ssd_mobilenet_v1_coco_quant_postprocess | 7.41 | 77.27 |
| ssd_mobilenet_v2_face_quant_postprocess | 6.18 | 57.79 |
