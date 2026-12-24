# MobileNetV4 Conv-S

[MobileNetV4](https://arxiv.org/abs/2404.10518) の最小のモデルである Conv-S を、Edge TPU で実行するためのアプリです。[timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) の学習済みモデルを PC 上で int8 の TFLite モデルに変換し、Edge TPU 用にコンパイルして、ボードへ転送します。

測定では、Edge TPU の推論時間は 1.74 ms で、MobileNet v2（2.90 ms）の約 1.7 倍の速度でした。Top-1 精度は、学習なしの変換では MobileNet v2 と同程度でした。量子化対応学習（QAT）を追加すると、MobileNet v2 より約 2 ポイント高くなりました（[測定結果](#results)）。変換済みのモデルは、リポジトリにも含まれています（[ビルド済みモデル](#prebuilt)）。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/mobilenetv4/CMakeLists.txt) | 変換環境の作成、データの取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements.txt) | PC 上の変換環境（PyTorch、timm、onnx2tf、TensorFlow） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) | 学習済みモデル → int8 の TFLite モデル |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/prepare_data.py) | ImageNetV2 → キャリブレーション用と評価用の配列 |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/evaluate.py) | Top-1 精度の測定（PC とボードの両方で使用） |
| [src/classify.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/classify.py) | ボード上で画像 1 枚を分類 |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) | 量子化対応学習（QAT）。任意の手順で、GPU のあるマシンで実行 |
| [src/fetch_coco.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/fetch_coco.py) | QAT 用の学習画像（COCO）のダウンロード |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/requirements-qat.txt) | QAT 用の学習環境 |
| [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) | 変換済みのモデル |

## ビルド済みモデル {#prebuilt}

変換を実行しなくても、リポジトリの [models/](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/models) にあるモデルをそのまま使えます。この場合、PC に PyTorch などの変換環境は不要です。

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4 --target deploy-prebuilt   # モデルとスクリプトをボードへ転送
# サンプル画像を Edge TPU で分類
scripts/run.sh 'cd ~/work/mobilenetv4 && ~/.litert/bin/python classify.py --labels imagenet_labels_1000.txt --input parrot.jpg --model mobilenetv4_conv_small_quant_edgetpu.tflite'
```

`scripts/run.sh` のコマンドは、リポジトリのルートで実行します。ボード上で実行する内容は、`run` ターゲットが実行するコマンド（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/mobilenetv4/CMakeLists.txt#L141-L142)）と同じです。

`run`、`deploy`、ctest は、`model` ターゲットをビルドします。そのため、変換環境の作成とモデルの変換を実行します。ビルド済みモデルだけを使う場合は、これらを使わずに、上のコマンドで実行します。

| ファイル | 内容 |
|---|---|
| `mobilenetv4_conv_small_quant.tflite` / `_edgetpu.tflite` | 学習なしの変換（[チャネルの等化](#equalize)を適用） |
| `mobilenetv4_conv_small_qat_quant.tflite` / `_edgetpu.tflite` | さらに [QAT](#qat) でファインチューニングしたモデル |
| `imagenet_labels_1000.txt` | ラベル（1000 クラス） |

元の重みは、timm の `mobilenetv4_conv_small.e2400_r224_in1k`（Apache-2.0）です。以降の節では、これらのモデルを再作成する手順を説明します。

## 前提条件

- x86-64 の Linux の PC。Edge TPU コンパイラーは amd64 向けのバイナリで、CMake の設定時と変換時に PC 上で実行されます
- CMake 3.19 以上、Python 3.12、git、curl
- インターネット接続。初回のビルドで、PyTorch / TensorFlow（数 GB）と ImageNetV2（1.2 GB）をダウンロードします
- ボードに `~/.litert`（`ai-edge-litert` + PyCoral）がインストールされていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) を参照）

このアプリは、モデルの変換を PC の Python で行います。そのため、`coral` コマンド（[アプリのビルド環境](../setup/getting_started.md#cross-compiler)）を使わずに、PC の `cmake` で設定してビルドします。`deploy`、`run`、ctest は、PC から mdt の SSH 鍵でボードに接続します。

変換に GPU は不要です。変換は PC の CPU で実行し、数分で完了します。GPU が必要なのは、任意の手順である [QAT](#qat) だけです。

## ビルド

```bash
cmake -B build/mobilenetv4 -S apps/mobilenetv4
cmake --build build/mobilenetv4                    # 環境作成、データ取得、変換、コンパイル
cmake --build build/mobilenetv4 --target evaluate  # PC で精度を測定
```

`build/mobilenetv4/` に、次の 2 つのファイルが生成されます。

- `mobilenetv4_conv_small_quant.tflite` — int8 モデル（CPU 用）
- `mobilenetv4_conv_small_quant_edgetpu.tflite` — Edge TPU 用のモデル

入力は 224 × 224 の RGB 画像（uint8、正規化していない画素値）で、出力は ImageNet の 1000 クラスです。Coral が配布しているモデルと違い、先頭に `background` クラスはありません。ラベルには `imagenet_labels_1000.txt` を使います。

## デプロイと実行

```bash
cmake --build build/mobilenetv4 --target deploy    # モデルとスクリプトをボードへ転送
cmake --build build/mobilenetv4 --target run       # サンプル画像を Edge TPU で分類
cd build/mobilenetv4 && ctest -V -E accuracy       # Edge TPU と CPU で分類
```

ctest は、最初にテスト `deploy`（`deploy` ターゲットの実行）でファイルを転送してから、各テストを実行します。各テストは、出力のほかに、コマンドの終了ステータスが 0 であることも確認します。

`run` の出力例です。先頭の 5 行は、推論（`invoke()`）1 回ごとの時間です。1 回目の推論は、重みを Edge TPU に書き込む処理を含むため、2 回目以降より長くなります。最後の 3 行は、確率が高い順に並べた 3 つのクラスと、その確率です。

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

ボード上で精度を測定する場合は、評価用の画像（2000 枚、約 300 MB）もボードへ転送します。

```bash
cmake --build build/mobilenetv4 --target deploy-eval
cd build/mobilenetv4 && ctest -V -R accuracy
```

推論時間は、[LiteRT ベンチマーク](litert_benchmark.md) で測定できます。

```bash
# ボード上で
~/work/litert-benchmark/litert-benchmark.sh ~/work/mobilenetv4/mobilenetv4_conv_small_quant_edgetpu.tflite
```

## 変換の内容

[convert.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py) は、次の 3 つのステップで変換します。

### 1. 入力の正規化を畳み込みに融合する

timm のモデルは、平均と標準偏差で正規化した入力を受け取ります。この正規化を最初の畳み込みに融合し、画素値（0〜255）をそのまま入力できるようにしています（[`fold_input_norm`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L25)）。融合後は、ゼロパディングの値が「平均色」ではなく「黒」に相当するため、画像の端の計算だけが変わります。測定では、float モデルの Top-1 精度は 60.61 % から 60.52 % になり、ほぼ変わりませんでした。

### 2. 残差ストリームのチャネルを等化する {#equalize}

このモデルをそのまま量子化すると、Top-1 精度が約 10 ポイント下がりました。原因は、残差ストリーム（residual stream。同じステージのブロックをまたいで加算されていくテンソル）にあります。残差ストリームでは、一部のチャネルだけ値の範囲が極端に広くなっています（中央値の約 25 倍）。TFLite は、テンソル全体を 1 つの 8 ビットのスケールで表すので、残りのチャネルの分解能が不足します。

そこで、チャネルごとに倍率 `s` を決めて、チャネルの値の範囲をそろえます（等化）。残差ストリームに書き込む層（各ブロックの出力側）の出力を `s` で割り、残差ストリームを読み出す層（次のブロックの入力側）の重みに `s` を掛けます（[`equalize_streams`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L48)）。2 つの層の間に活性化関数がないので、float の計算結果は変わりません。変わるのは量子化後の結果だけで、どのチャネルも十分な分解能を持つようになります。

倍率は `s = (チャネルの範囲 / 代表的な範囲) ^ alpha` です。`alpha` は等化の強さで、既定値は 0.5 です。

| alpha | int8 モデルの Top-1 精度 |
|---|---|
| 0（等化なし） | 50.71 % |
| 0.5（既定） | 58.86 % |
| 0.75 | 58.55 % |
| 1.0（完全に等化） | 57.77 % |

`alpha` は `cmake -DEQ_ALPHA=<値>` で変更できます。ブロック内部のテンソルにも同じ処理を試しましたが、精度は上がりませんでした。そのため、等化の対象は残差ストリームだけにしています。

### 3. TFLite への変換と量子化

PyTorch → ONNX → SavedModel（[onnx2tf](https://github.com/PINTO0309/onnx2tf)）→ TFLite の順に変換し、TFLite コンバーターで完全整数量子化を行います（[`to_tflite`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/convert.py#L83)）。キャリブレーション（量子化の数値範囲を決める処理）には、ImageNetV2 の各クラスから 2 枚ずつ選んだ画像のうち、500 枚を使います。

量子化後のモデルの演算は、`CONV_2D`、`DEPTHWISE_CONV_2D`、`ADD`、`PAD`、`MEAN`、`FULLY_CONNECTED`、`QUANTIZE` だけです。65 個の演算は、すべて Edge TPU に割り当てられます。重みは 4.02 MiB で、Edge TPU の SRAM に収まります。

## 量子化対応学習（QAT） {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py) は、変換で下がった精度をさらに回復するために、モデルをファインチューニングします。任意の手順で、GPU のあるマシンで実行します。

- **出発点**: `convert.py` が量子化するモデルと同じモデル（入力の正規化を融合し、残差ストリームを等化したもの）から始め、BatchNorm を畳み込みに融合します。
- **擬似量子化**: 順伝播では、TFLite コンバーターと同じ量子化（重みはチャネルごとの対称 int8、活性化はテンソルごとに min/max の範囲の 8 ビット）を適用します（[`Net`](https://github.com/owhinata/coral-dev/blob/fcda8f00759199e9d182ba67d6e7898ff2044b54/apps/mobilenetv4/src/qat.py#L106)）。逆伝播では、量子化を恒等関数として扱い、勾配をそのまま伝えます（straight-through estimator）。
- **蒸留**: 元の float モデルの出力を再現するように学習します。ラベルが不要なので、学習画像には COCO train2017（約 11.7 万枚）を使います。ImageNet の学習データは必要ありません。
- **出力**: 通常の float の重みです。量子化は、学習なしの場合と同じく `convert.py` が行います。

### 手順

学習用のマシンに、`src/` の 3 つのスクリプトと、`prepare_data.py` が作成した配列をコピーします。

```bash
# PC から学習用マシンへ
scp apps/mobilenetv4/src/{qat,convert,fetch_coco}.py apps/mobilenetv4/requirements-qat.txt <host>:mnv4/
scp build/mobilenetv4/data/{calib_uint8,eval_uint8,eval_labels}.npy <host>:mnv4/data/

# 学習用マシンで（先に GPU 用の PyTorch をインストールしておく）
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

`QAT_WEIGHTS` を指定すると、`mobilenetv4_conv_small_qat_quant.tflite` と `_edgetpu.tflite` が追加でビルドされます。この 2 つのモデルは、デプロイと ctest（`classify-qat-edgetpu`、`accuracy-qat-edgetpu`）の対象になります。

### 学習の経過

Ryzen AI Max+ 395（Radeon 8060S、ROCm）で実行したときの例です。既定の 2 エポック（1832 ステップ、バッチサイズ 128）の学習に約 14 分かかり、処理速度は毎秒約 290 枚でした。

| 時点 | 擬似量子化での Top-1 精度 |
|---|---|
| 学習前 | 58.94 % |
| 400 ステップ | 59.67 % |
| 800 ステップ | 59.84 % |
| 1832 ステップ（終了） | 60.17 % |

終了時の重みを TFLite に変換して量子化したモデルの Top-1 精度は 60.50 % で、`qat.py` の擬似量子化での値に近い値でした。

!!! note "Strix Halo（Radeon 8060S）での PyTorch"
    pytorch.org の `rocm6.4` 用の wheel と、AMD が配布している ROCm 6.4.4 用の wheel は、この GPU 用のカーネルを含まず、動作しませんでした。動作を確認したのは、Strix Halo 専用の nightly（`pip install --index-url https://rocm.nightlies.amd.com/v2/gfx1151/ torch torchvision`）と、AMD が配布している ROCm 7.2.4 用の wheel です。ROCm 7.2.4 用の wheel は ROCm 本体を同梱していないので、ROCm 7.2.4 のランタイムを別にインストールする必要があります。

## Edge TPU コンパイラー {#edge-tpu}

Coral の apt リポジトリ（`packages.cloud.google.com/apt` の `coral-edgetpu-stable`）は、2026 年 12 月時点で 404 を返し、`edgetpu-compiler` パッケージを入手できません。このアプリは、Google が最後にリリースしたバージョン 16.0 を使います。[Ultralytics](https://github.com/ultralytics/assets/releases/tag/v0.0.0) が、`edgetpu-compiler` 16.0 の Debian パッケージの内容を改変せずに再配布しています。Ultralytics 自身も、Edge TPU 向けのエクスポートでこのファイルをダウンロードしています。

[cmake/edgetpu-compiler.cmake](https://github.com/owhinata/coral-dev/blob/77312fdc41de2d32296a4ea5cc14d89231e81845/cmake/edgetpu-compiler.cmake) が、CMake の設定（configure）時に一度だけアーカイブをダウンロードし、SHA-256 を検証して、`edgetpu/compiler/` に展開します。`build/` の外に置くのは、ビルドディレクトリを削除しても再ダウンロードが不要になるようにするためです（このディレクトリは git の管理対象外です）。コンパイラーはローダーと libc を同梱しているので、apt や sudo は不要です。

以前は、アーカイブされた [google-coral/edgetpu](https://github.com/google-coral/edgetpu) リポジトリに残っている 14.1 を使っていました。このモデルは、14.1 でも 16.0 でも、すべての演算が Edge TPU に割り当てられ、ボード上での精度も同じでした。Edge TPU の推論時間は、14.1 の 1.66 ms から 16.0 の 1.74 ms に増えました。

## 測定結果 {#results}

測定条件は、Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2）です。推論時間は `benchmark_model` での平均で、精度は ImageNetV2 での Top-1 です。

| モデル | Edge TPU の推論時間（ms） | CPU の推論時間（4 スレッド、ms） | Top-1（PC、8000 枚） | Top-1（Edge TPU、2000 枚） |
|---|---|---|---|---|
| MobileNetV4 Conv-S（int8、QAT） | 1.74 | 13.01 | 60.50 % | 59.20 % |
| MobileNetV4 Conv-S（int8、学習なし） | 1.74 | 13.13 | 58.86 % | 57.25 % |
| MobileNet v2（int8、Coral 配布） | 2.90 | 23.05 | 58.54 % | 56.15 % |
| MobileNetV4 Conv-S（量子化前、浮動小数点） | — | — | 60.61 % | — |

- ImageNetV2 は、元の ImageNet の検証セットより精度が 10 ポイント強低くなるデータセットです。そのため、この表の値は、論文の値（73.8 %）と直接比較できません。
- 同じ 2000 枚を PC で評価した値は、学習なしのモデルが 57.15 %、QAT のモデルが 59.30 %、MobileNet v2 が 56.45 % でした。どのモデルも、Edge TPU での値との差は 0.3 ポイント以内でした。
- 8000 枚での Top-1 の標準誤差は約 0.55 ポイントで、2000 枚では約 1.1 ポイントです。学習なしの変換では、倍率を決める画像の選び方によっても、int8 モデルの精度が 58.6〜59.7 % の範囲で変わりました。学習なしのモデルと MobileNet v2 の精度の差は、この誤差の範囲内です。
- QAT のモデルでは、量子化前（浮動小数点）との差が 0.1 ポイントまで縮まりました。MobileNet v2 と比べると、PC で 2.0 ポイント、Edge TPU で 3.1 ポイント高い値でした。
