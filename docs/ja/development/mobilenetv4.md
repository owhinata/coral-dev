# MobileNetV4 Conv-S

[MobileNetV4](https://arxiv.org/abs/2404.10518) の最小モデル Conv-S を Edge TPU で動かすためのアプリです。[timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) の学習済みモデルを PC 上で int8 の TFLite に変換し、Edge TPU 用にコンパイルしてボードへ転送します。

Edge TPU での推論は 1.74 ms で、MobileNet v2（2.90 ms）の約 1.7 倍の速さです。精度は、学習なしの変換で MobileNet v2 と同程度、量子化を考慮した学習（QAT）を加えると約 2 ポイント上です（[測定結果](#results)）。変換済みのモデルもリポジトリに入っています（[ビルド済みモデル](#prebuilt)）。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/CMakeLists.txt) | 環境作成、データ取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements.txt) | PC 側の変換環境（PyTorch、timm、onnx2tf、TensorFlow） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) | 学習済みモデル → int8 TFLite |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/prepare_data.py) | ImageNetV2 → 校正用・評価用の配列 |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/evaluate.py) | Top-1 精度の測定（PC とボードの両方で使用） |
| [src/classify.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/classify.py) | ボード上で画像 1 枚を分類 |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) | 量子化を考慮した学習（GPU のあるマシンで実行、任意） |
| [src/fetch_coco.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/fetch_coco.py) | QAT 用の学習画像（COCO）のダウンロード |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements-qat.txt) | QAT 用の学習環境 |
| [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) | 変換済みのモデル |

## ビルド済みモデル {#prebuilt}

変換を実行しなくても、リポジトリの [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) にあるモデルをそのまま使えます。PC 側に PyTorch などは不要です。

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4 --target deploy-prebuilt   # モデルとスクリプトをボードへ転送
cmake --build build/mobilenetv4 --target run               # サンプル画像を Edge TPU で分類
```

| ファイル | 内容 |
|---|---|
| `mobilenetv4_conv_small_quant.tflite` / `_edgetpu.tflite` | 学習なしの変換（[チャネルを均す](#equalize)） |
| `mobilenetv4_conv_small_qat_quant.tflite` / `_edgetpu.tflite` | さらに [QAT](#qat) で微調整したもの |
| `imagenet_labels_1000.txt` | ラベル（1000 クラス） |

元の重みは timm の `mobilenetv4_conv_small.e2400_r224_in1k`（Apache-2.0）です。以降の節は、これらのモデルを自分で作り直す手順です。

## 前提条件

- CMake 3.16 以上、Python 3.12、git、curl
- インターネット接続。初回に PyTorch / TensorFlow（数 GB）と ImageNetV2（1.2 GB）をダウンロードします
- ボードに `~/.litert`（`ai-edge-litert` + PyCoral）が入っていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) 参照）

変換に GPU は不要で、PC の CPU で数分です（GPU が要るのは任意の [QAT](#qat) だけです）。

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

[convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) は次の 3 段階で変換します。

### 1. 入力の正規化を畳み込む

timm のモデルは、平均と標準偏差で正規化した入力を受け取ります。この正規化を最初の畳み込みに畳み込み、画素値（0〜255）をそのまま入力できるようにしています（[`fold_input_norm`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L25)）。ゼロパディングが「平均色」ではなく「黒」になるため画像の端だけ計算が変わりますが、float の精度は 60.61% → 60.52% でほぼ変わりません。

### 2. 残差の流れのチャネルを均す {#equalize}

そのまま量子化すると、精度が約 10 ポイント落ちます。原因は、ブロックをまたいで足し合わされていく残差の流れ（residual stream）にあります。一部のチャネルだけ値の範囲が極端に広く（中央値の約 25 倍）、TFLite はテンソル全体を 1 つの 8 ビットのスケールで表すので、残りのチャネルの分解能が足りなくなります。

そこで、チャネルごとに倍率 `s` を決め、流れに書き込む層（各ブロックの出力側）の出力を `s` で割り、流れを読む層（次のブロックの入力側）の重みに `s` を掛けます（[`equalize_streams`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L48)）。間に活性化関数がないので、float の計算結果は変わりません。量子化後だけ、どのチャネルも十分な分解能を持つようになります。

倍率は `s = (チャネルの範囲 / 代表的な範囲) ^ alpha` です。`alpha` は均す強さで、既定値は 0.5 です。

| alpha | int8 の Top-1 |
|---|---|
| 0（均さない） | 50.71% |
| 0.5（既定） | 58.86% |
| 0.75 | 58.55% |
| 1.0（完全に均す） | 57.77% |

`alpha` は `cmake -DEQ_ALPHA=<値>` で変えられます。ブロック内部のテンソルにも同じ処理を試しましたが、精度は上がらなかったので、対象は残差の流れだけにしています。

### 3. TFLite への変換と量子化

PyTorch → ONNX → SavedModel（[onnx2tf](https://github.com/PINTO0309/onnx2tf)）→ TFLite の順に変換し、TFLite コンバーターで完全整数量子化します（[`to_tflite`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L83)）。校正には ImageNetV2 の各クラス 2 枚から 500 枚を使います。

量子化後の演算は `CONV_2D`、`DEPTHWISE_CONV_2D`、`ADD`、`PAD`、`MEAN`、`FULLY_CONNECTED`、`QUANTIZE` だけで、65 個すべてが Edge TPU に割り当てられます。重みは 4.02 MiB で、Edge TPU の SRAM に収まります。

## 量子化を考慮した学習（QAT） {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) は、変換で失われる精度をさらに取り戻すための微調整です。任意の手順で、GPU のあるマシンで実行します。

- **出発点**: `convert.py` が量子化するのと同じモデル（正規化を畳み込み、残差の流れを均したもの）から始め、BatchNorm を畳み込みに畳み込みます。
- **量子化の模擬**: 順伝播の中で、TFLite コンバーターと同じ量子化（重みはチャネルごとの対称 int8、活性化はテンソルごとに min/max の範囲で 8 ビット）をかけます（[`Net`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py#L106)）。逆伝播は量子化を素通しします。
- **蒸留**: 元の float モデルの出力を真似るように学習します。ラベルが要らないので、学習画像には COCO train2017（約 11.7 万枚）を使います。ImageNet の学習データは不要です。
- **出力**: 普通の float の重みです。量子化そのものは、学習なしの場合と同じく `convert.py` が行います。

### 手順

学習用のマシンに `src/` の 3 つのスクリプトと、`prepare_data.py` が作った配列を置きます。

```bash
# PC から学習用マシンへ
scp apps/mobilenetv4/src/{qat,convert,fetch_coco}.py apps/mobilenetv4/requirements-qat.txt <host>:mnv4/
scp build/mobilenetv4/data/{calib_uint8,eval_uint8,eval_labels}.npy <host>:mnv4/data/

# 学習用マシンで（先に GPU 用の PyTorch を入れておく）
cd mnv4
pip install -r requirements-qat.txt
python fetch_coco.py coco                       # COCO train2017, 18 GB
python qat.py --images coco --data data --out qat.pt

# PC に戻して変換、コンパイル、デプロイ
scp <host>:mnv4/qat.pt build/mobilenetv4/qat.pt
cmake -B build/mobilenetv4 -S apps/mobilenetv4 -DQAT_WEIGHTS=$PWD/build/mobilenetv4/qat.pt
cmake --build build/mobilenetv4
cmake --build build/mobilenetv4 --target evaluate
cmake --build build/mobilenetv4 --target deploy
```

`QAT_WEIGHTS` を指定すると、`mobilenetv4_conv_small_qat_quant.tflite` と `_edgetpu.tflite` が追加でビルドされ、デプロイと ctest（`classify-qat-edgetpu`、`accuracy-qat-edgetpu`）の対象になります。

### 学習の経過

Ryzen AI Max+ 395（Radeon 8060S、ROCm）での例です。既定の 2 エポック（1832 ステップ、バッチ 128）で約 14 分、毎秒約 290 枚でした。

| 時点 | 模擬量子化での Top-1 |
|---|---|
| 学習前 | 58.94% |
| 400 ステップ | 59.67% |
| 800 ステップ | 59.84% |
| 1832 ステップ（終了） | 60.17% |

終了時の重みを実際に TFLite に変換すると 60.50% で、`qat.py` の中の模擬量子化の値と近い値になります。

!!! note "Strix Halo（Radeon 8060S）での PyTorch"
    pytorch.org の `rocm6.4` 版と、AMD 配布の ROCm 6.4.4 版の wheel は、この GPU 用のカーネルを含まず動きませんでした。動作を確認したのは、Strix Halo 専用の nightly（`pip install --index-url https://rocm.nightlies.amd.com/v2/gfx1151/ torch torchvision`）と、AMD 配布の ROCm 7.2.4 版の wheel です。後者は ROCm 本体を同梱しないので、ROCm 7.2.4 のランタイムが別に必要です。

## Edge TPU コンパイラ {#edge-tpu}

Coral の apt リポジトリ（`packages.cloud.google.com/apt` の `coral-edgetpu-stable`）は 2026 年 12 月時点で 404 を返し、`edgetpu-compiler` パッケージは入手できません。このアプリは、Google が最後に出したバージョン 16.0 を使います。[Ultralytics](https://github.com/ultralytics/assets/releases/tag/v0.0.0) が `edgetpu-compiler` 16.0 の Debian パッケージの中身を改変せずに再配布しており、Ultralytics 自身も Edge TPU 向けのエクスポートでこれをダウンロードしています。

[cmake/edgetpu-compiler.cmake](https://github.com/owhinata/coral-dev/blob/77312fdc41de2d32296a4ea5cc14d89231e81845/cmake/edgetpu-compiler.cmake) が、設定（configure）のときに一度だけ `edgetpu/compiler/` にダウンロードし、SHA-256 を確かめて展開します。`build/` の外に置くのは、ビルドディレクトリを消しても取り直さずに済むようにするためです（git の管理対象外）。ローダーと libc を同梱しているので、apt や sudo は要りません。

以前は、アーカイブされた [google-coral/edgetpu](https://github.com/google-coral/edgetpu) リポジトリに残っている 14.1 を使っていました。このモデルは 14.1 でも 16.0 でも全演算が Edge TPU に載り、ボードでの精度も同じです。推論時間は 14.1 の 1.66 ms から 1.74 ms に延びました。

## 測定結果 {#results}

Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2）での値です。推論時間は `benchmark_model` の平均、精度は ImageNetV2 の Top-1 です。

| モデル | Edge TPU (ms) | CPU 4 スレッド (ms) | Top-1（PC、8000 枚） | Top-1（Edge TPU、2000 枚） |
|---|---|---|---|---|
| MobileNetV4 Conv-S（int8、QAT） | 1.74 | 13.01 | 60.50% | 59.20% |
| MobileNetV4 Conv-S（int8、学習なし） | 1.74 | 13.13 | 58.86% | 57.25% |
| MobileNet v2（int8、Coral 配布） | 2.90 | 23.05 | 58.54% | 56.15% |
| MobileNetV4 Conv-S（float） | — | — | 60.61% | — |

- ImageNetV2 は元の ImageNet の検証セットより 10 ポイント強低く出るデータセットです。論文の値（73.8%）とは直接比べられません。
- 同じ 2000 枚を PC で評価すると、学習なしが 57.15%、QAT が 59.30%、MobileNet v2 が 56.45% で、どれも Edge TPU の値と 0.3 ポイント以内で一致します。
- 8000 枚での Top-1 の標準誤差は約 0.55 ポイント、2000 枚では約 1.1 ポイントです。学習なしの変換は、倍率を決める画像の選び方でも int8 の精度が 58.6〜59.7% の範囲で変わりました。学習なしの版と MobileNet v2 の精度差は誤差の範囲です。
- QAT 版は float との差が 0.1 ポイントまで縮まり、MobileNet v2 を PC で 2.0 ポイント、Edge TPU で 3.1 ポイント上回ります。
