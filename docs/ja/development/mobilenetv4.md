# MobileNetV4 Conv-S

[MobileNetV4](https://arxiv.org/abs/2404.10518) の最小モデル Conv-S を Edge TPU で動かすためのアプリです。[timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) の学習済みモデルを PC 上で int8 の TFLite に変換し、Edge TPU 用にコンパイルしてボードへ転送します。

Edge TPU での推論は 1.67 ms で、MobileNet v2（2.90 ms）の約 1.7 倍の速さです。精度は MobileNet v2 と同程度です（[測定結果](#results)）。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/CMakeLists.txt) | 環境作成、データ取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/requirements.txt) | PC 側の変換環境（PyTorch、timm、onnx2tf、TensorFlow） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py) | 学習済みモデル → int8 TFLite |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/prepare_data.py) | ImageNetV2 → 校正用・評価用の配列 |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/evaluate.py) | Top-1 精度の測定（PC とボードの両方で使用） |
| [src/classify.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/classify.py) | ボード上で画像 1 枚を分類 |

## 前提条件

- CMake 3.16 以上、Python 3.12、git、curl
- インターネット接続。初回に PyTorch / TensorFlow（数 GB）と ImageNetV2（1.2 GB）をダウンロードします
- ボードに `~/.litert`（`ai-edge-litert` + PyCoral）が入っていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) 参照）

GPU は不要です。変換は PC の CPU で数分です。

## ビルド

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4                    # 環境作成、データ取得、変換、コンパイル
cmake --build build/mobilenetv4 --target evaluate  # PC で精度を測定
```

`build/mobilenetv4/` に次の 2 つができます。

- `mobilenetv4_conv_small_quant.tflite` — int8 モデル（CPU 用）
- `mobilenetv4_conv_small_quant_edgetpu.tflite` — Edge TPU 用

入力は 224×224 の RGB 画像（uint8、画素値そのまま）、出力は ImageNet の 1000 クラスです。Coral 配布のモデルと違い、先頭に `background` クラスはありません。ラベルは `imagenet_labels_1000.txt` を使います。

## デプロイと実行

```bash
cmake --build build/mobilenetv4 --target deploy    # モデルとスクリプトをボードへ転送
cmake --build build/mobilenetv4 --target run       # サンプル画像を Edge TPU で分類
cd build/mobilenetv4 && ctest -V -E accuracy       # Edge TPU と CPU で分類
```

`run` の出力例です。1 回目は重みを Edge TPU に書き込むぶん遅くなります。

```
12.98 ms
1.62 ms
1.59 ms
1.59 ms
1.59 ms
macaw: 0.88056
lorikeet: 0.02534
bee eater: 0.00282
```

ボード上の精度を測る場合は、評価用の画像（2000 枚、約 300 MB）も転送します。

```bash
cmake --build build/mobilenetv4 --target deploy-eval
cd build/mobilenetv4 && ctest -V -R accuracy
```

推論時間は [LiteRT ベンチマーク](litert_benchmark.md) で測れます。

```bash
# ボード上で
~/work/litert-benchmark/litert-benchmark.sh ~/work/mobilenetv4/mobilenetv4_conv_small_quant_edgetpu.tflite
```

## 変換の内容

[convert.py](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py) は次の 3 段階で変換します。

### 1. 入力の正規化を畳み込む

timm のモデルは、平均と標準偏差で正規化した入力を受け取ります。この正規化を最初の畳み込みに畳み込み、画素値（0〜255）をそのまま入力できるようにしています（[`fold_input_norm`](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py#L23)）。ゼロパディングが「平均色」ではなく「黒」になるため画像の端だけ計算が変わりますが、float の精度は 60.61% → 60.52% でほぼ変わりません。

### 2. 残差の流れのチャネルを均す {#equalize}

そのまま量子化すると、精度が約 10 ポイント落ちます。原因は、ブロックをまたいで足し合わされていく残差の流れ（residual stream）にあります。一部のチャネルだけ値の範囲が極端に広く（中央値の約 25 倍）、TFLite はテンソル全体を 1 つの 8 ビットのスケールで表すので、残りのチャネルの分解能が足りなくなります。

そこで、チャネルごとに倍率 `s` を決め、流れに書き込む層（各ブロックの出力側）の出力を `s` で割り、流れを読む層（次のブロックの入力側）の重みに `s` を掛けます（[`equalize_streams`](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py#L46)）。間に活性化関数がないので、float の計算結果は変わりません。量子化後だけ、どのチャネルも十分な分解能を持つようになります。

倍率は `s = (チャネルの範囲 / 代表的な範囲) ^ alpha` です。`alpha` は均す強さで、既定値は 0.5 です。

| alpha | int8 の Top-1 |
|---|---|
| 0（均さない） | 50.71% |
| 0.5（既定） | 58.86% |
| 0.75 | 58.55% |
| 1.0（完全に均す） | 57.77% |

`alpha` は `cmake -DEQ_ALPHA=<値>` で変えられます。ブロック内部のテンソルにも同じ処理を試しましたが、精度は上がらなかったので、対象は残差の流れだけにしています。

### 3. TFLite への変換と量子化

PyTorch → ONNX → SavedModel（[onnx2tf](https://github.com/PINTO0309/onnx2tf)）→ TFLite の順に変換し、TFLite コンバーターで完全整数量子化します（[`to_tflite`](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/src/convert.py#L81)）。校正には ImageNetV2 の各クラス 2 枚から 500 枚を使います。

量子化後の演算は `CONV_2D`、`DEPTHWISE_CONV_2D`、`ADD`、`PAD`、`MEAN`、`FULLY_CONNECTED`、`QUANTIZE` だけで、65 個すべてが Edge TPU に割り当てられます。重みは 4.02 MiB で、Edge TPU の SRAM に収まります。

## Edge TPU コンパイラ

Coral の apt リポジトリ（`packages.cloud.google.com/apt` の `coral-edgetpu-stable`）は 2026 年 12 月時点で 404 を返し、`edgetpu-compiler` パッケージは入手できません。このアプリは、アーカイブされた [google-coral/edgetpu](https://github.com/google-coral/edgetpu) リポジトリに残っているバージョン 14.1 のバイナリを、コミットを固定して取得します（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/14aa4d482417a112d64aefe5ec5c04d0d4b2f5f6/apps/mobilenetv4/CMakeLists.txt#L23)）。apt で配布されていた 16.0 より古い版ですが、このモデルは問題なくコンパイルでき、ボードの libedgetpu（ランタイムバージョン 14）で動作します。

## 測定結果 {#results}

Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2）での値です。推論時間は `benchmark_model` の平均、精度は ImageNetV2 の Top-1 です。

| モデル | Edge TPU (ms) | CPU 4 スレッド (ms) | Top-1（PC、8000 枚） | Top-1（Edge TPU、2000 枚） |
|---|---|---|---|---|
| MobileNetV4 Conv-S（int8） | 1.67 | 13.13 | 58.86% | 57.25% |
| MobileNet v2（int8、Coral 配布） | 2.90 | 23.05 | 58.54% | — |
| MobileNetV4 Conv-S（float） | — | — | 60.61% | — |

- ImageNetV2 は元の ImageNet の検証セットより 10 ポイント強低く出るデータセットです。論文の値（73.8%）とは直接比べられません。
- 同じ 2000 枚を PC で評価すると 57.15% で、Edge TPU の 57.25% と一致します。MobileNet v2 は同じ 2000 枚で 56.45% です。
- 8000 枚での Top-1 の標準誤差は約 0.55 ポイントです。また、倍率を決める画像の選び方で int8 の精度は 58.6〜59.7% の範囲で変わりました。MobileNet v2 との精度差は誤差の範囲です。
- 量子化を考慮した学習（QAT）を COCO の画像での蒸留として試したところ、60.12% まで上がりました（学習なしの同条件 59.74% に対して +0.4 ポイント）。効果が小さいので、このアプリには含めていません。
