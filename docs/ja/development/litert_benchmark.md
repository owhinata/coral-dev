# LiteRT ベンチマーク

LiteRT 付属のベンチマークツール [`benchmark_model`](https://github.com/google-ai-edge/LiteRT/tree/v2.4.2/tflite/tools/benchmark) をボードで使えるようにしたものです。Python を介さずに、モデル単体の推論時間を Edge TPU と CPU（XNNPACK）で測れます。

[pycoral ベンチマーク](pycoral_benchmark.md) との違いは、測定が C++ だけで完結することと、スレッド数や演算ごとのプロファイルなど `benchmark_model` のオプションがそのまま使えることです。

## 構成

| ファイル | 内容 |
|---|---|
| [edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L314-L322) | `benchmark` ターゲットで `benchmark_model` をクロスビルド |
| [apps/litert-benchmark/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/d777934c3157696f1813e0b2e3dcb0d493344109/apps/litert-benchmark/CMakeLists.txt) | `benchmark_model` のビルド、モデルのダウンロード、デプロイ、ctest |
| [apps/litert-benchmark/src/litert-benchmark.sh](https://github.com/owhinata/coral-dev/blob/fcfd2bf99ba25c524cbbf6d5caa677b9708923f9/apps/litert-benchmark/src/litert-benchmark.sh) | 複数モデルをまとめて測り、表にするスクリプト |

`benchmark_model` は、libedgetpu / PyCoral と同じ LiteRT のビルド（XNNPACK 付き）から作ります。`apps/litert-benchmark` をビルドすると、`build/edgetpu` の `benchmark` ターゲットをビルドします（初回は十数分かかります。`build/edgetpu` が未設定なら、`apps/litert-benchmark` の設定時に設定します）。Edge TPU は外部デリゲートとして `--external_delegate_path` に `libedgetpu.so.1` を渡して使います。

## 前提条件

- ボードに `libedgetpu1-std` または `libedgetpu1-max` が入っていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) 参照）
- CMake 3.16 以上、インターネット接続（初回のモデルダウンロード時のみ）

## ビルドとデプロイ

```bash
cmake -B build/litert-benchmark -S apps/litert-benchmark # モデルをダウンロード
cmake --build build/litert-benchmark                     # benchmark_model をビルド
cmake --build build/litert-benchmark --target deploy     # ボードの ~/work/litert-benchmark/ へ転送
```

モデルは pycoral ベンチマークと同じ 6 種類（CPU 版と Edge TPU 版）です。

## 実行

```bash
cmake --build build/litert-benchmark --target run        # Edge TPU で全モデル
cd build/litert-benchmark && ctest -V                    # Edge TPU と CPU の両方
ctest -V -L edgetpu                                      # Edge TPU のみ
```

ボード上で直接実行することもできます。

```bash
cd ~/work/litert-benchmark
./litert-benchmark.sh                          # Edge TPU で全モデル
./litert-benchmark.sh --device cpu --threads 4 # CPU で全モデル
./litert-benchmark.sh --device cpu --threads 1 mobilenet_v2_1.0_224_quant.tflite
```

| オプション | 既定値 | 内容 |
|---|---|---|
| `--device edgetpu\|cpu` | `edgetpu` | `edgetpu` は `*_edgetpu.tflite` を Edge TPU で、`cpu` は通常のモデルを CPU で実行 |
| `--threads N` | 4 | CPU のスレッド数 |
| `--runs N` | 50 | 計測する最小の実行回数 |

### benchmark_model を直接使う

スクリプトにないオプションは `benchmark_model` に直接渡します。一覧は `./benchmark_model --help` で確認できます。

```bash
# Edge TPU
./benchmark_model --graph=mobilenet_v2_1.0_224_quant_edgetpu.tflite \
    --external_delegate_path=/usr/lib/aarch64-linux-gnu/libedgetpu.so.1

# CPU、演算ごとのプロファイル付き
./benchmark_model --graph=mobilenet_v2_1.0_224_quant.tflite \
    --num_threads=4 --enable_op_profiling=true
```

CMake でビルドした `benchmark_model` は、結果をファイルに書き出す `--result_file_path` など protobuf を使う出力には対応していません。

## 測定結果

Coral Dev Board（i.MX 8M Quad、Debian 13、カーネル 7.3、LiteRT 2.4.2、libedgetpu max 版）での推論時間の平均です。CPU は 4 スレッドです。

| モデル | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| inception_v1_224_quant | 4.39 | 88.80 |
| inception_v4_299_quant | 99.98 | 737.69 |
| mobilenet_v1_1.0_224_quant | 2.66 | 35.31 |
| mobilenet_v2_1.0_224_quant | 2.90 | 23.05 |
| ssd_mobilenet_v1_coco_quant_postprocess | 7.41 | 77.27 |
| ssd_mobilenet_v2_face_quant_postprocess | 6.18 | 57.79 |
