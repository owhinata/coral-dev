# YOLO26n

[Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/) の最小モデル YOLO26n を Edge TPU で動かすためのアプリです。学習済みモデルを PC 上で 1 つの int8 TFLite モデルに変換し、Edge TPU 用にコンパイルしてボードへ転送します。

YOLO26n には注意機構（attention）が 2 か所あります。Edge TPU コンパイラ 16.0 は、注意機構の演算（行列積と softmax）も Edge TPU に割り当てるので、注意機構を含むモデル全体が Edge TPU で動きます。入力 320×320 で、Python での後処理を含めて 1 枚約 12 ms です（[測定結果](#results)）。

!!! warning "ライセンス"
    Ultralytics のコードと学習済みの重みは AGPL-3.0 です。変換したモデルにも同じライセンスが及ぶため、このリポジトリには変換済みのモデルを入れていません。モデルはビルドディレクトリの中にだけ作られます。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/CMakeLists.txt) | 環境作成、データ取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | PC 側の変換環境（PyTorch、Ultralytics、TensorFlow） |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/model.py) | モデルの組み直し（畳み込みだけの区間 + 注意機構）と、量子化の模擬 |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow の変換（畳み込みだけのグラフ用） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py) | 学習済みモデル → 1 つの int8 TFLite（注意機構を含む） |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/prepare_data.py) | COCO → 校正用・評価用の配列 |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py) | 実行部（モデル + 後処理）。ボードと PC の両方で使用 |
| [src/detect.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/detect.py) | ボード上で画像 1 枚から物体を検出 |
| [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py) | [edgetpuvision](edgetpuvision.md) でカメラの映像を検出するアプリ |
| [src/edgetpuvision_counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/edgetpuvision_counter.py) / [tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py) / [counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py) | 線を横切った物体を数えるアプリ（[物体を数える](#counter)） |
| [src/board_eval.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/board_eval.py) | ボード上で評価用の画像をまとめて検出 |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/evaluate.py) / [coco.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/coco.py) | mAP の測定（PC） |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/qat.py) | 量子化を考慮した学習（GPU のあるマシンで実行、任意） |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements-qat.txt) | QAT 用の学習環境 |

## 前提条件

- CMake 3.16 以上、Python 3.12、git、curl、unzip
- インターネット接続。初回に PyTorch / TensorFlow（数 GB）、COCO 2017 の一部（1.5 GB）、アノテーション（250 MB）、YOLO26n の重みをダウンロードします
- ボードに `~/.litert`（`ai-edge-litert` + PyCoral）が入っていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) 参照）

変換に GPU は不要で、PC の CPU で数分です（GPU が要るのは任意の [QAT](#qat) だけです）。

## ビルド

```bash
cmake -B build/yolo26 -S apps/yolo26
cmake --build build/yolo26                    # 環境作成、データ取得、変換、コンパイル
cmake --build build/yolo26 --target evaluate  # PC で mAP を測定（4952 枚、数分）
```

`build/yolo26/` に次のファイルができます。

- `yolo26n_320.tflite` — int8 モデル（CPU 用）
- `yolo26n_320_edgetpu.tflite` — Edge TPU 用
- `yolo26n_320.json` — 出力テンソルの対応表

入力サイズは `cmake -DSIZE=<値>` で変えられます（32 の倍数）。動作を確認したのは既定の 320 と 512 です（[入力 512](#size512)）。

## デプロイと実行

```bash
cmake --build build/yolo26 --target deploy    # モデルとスクリプトをボードへ転送
cmake --build build/yolo26 --target run       # サンプル画像を Edge TPU で検出
cd build/yolo26 && ctest -V                   # Edge TPU と CPU で検出
```

`run` の出力例です。1 回目は重みを Edge TPU に書き込むぶん遅くなります。括弧内は内訳（推論、後処理）です。

```
19.6 ms  (inference 18.1, decode 1.4)
11.4 ms  (inference 10.3, decode 1.1)
11.4 ms  (inference 10.3, decode 1.1)
11.3 ms  (inference 10.2, decode 1.1)
11.7 ms  (inference 10.5, decode 1.1)
person: 0.97 [14, 20, 507, 600]
tie: 0.50 [217, 410, 301, 536]
```

検出結果を描き込んだ画像がボードの `~/work/yolo26/result.jpg` に保存されます。別の画像で試す場合は、ボード上で次のように実行します。`--cpu` を付けると int8 モデルを CPU で実行します（[CPU で実行するとき](#cpu)）。

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_320 --input <画像> --output result.jpg
```

自分のプログラムから使う場合は [`Detector`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L74) を使います。

```python
from PIL import Image
from yolo26 import Detector, letterbox

det = Detector('yolo26n_320')                    # Edge TPU。CPU なら edgetpu=False
image, scale, pad_x, pad_y = letterbox(Image.open('input.jpg'), det.size)
for x1, y1, x2, y2, score, cls in det.detect(image, conf=0.25):
    ...                                          # 座標はモデル入力（320×320）の画素
```

### ボード上の精度

評価用の画像（500 枚、約 150 MB）を転送し、ボードが出した検出結果を PC で採点します。ボードには `pycocotools` を入れずに済みます。

```bash
cmake --build build/yolo26 --target deploy-eval
cmake --build build/yolo26 --target evaluate-board
```

## 変換の内容

### 1. 注意機構の前後で区間に分ける {#split}

YOLO26n は、ストライド 32（入力 320 なら 10×10）の特徴マップに対して自己注意を 2 回（10 層目と 22 層目）使います。このアプリは、モデルを注意機構の前後で 3 つの区間に分けます。区間は畳み込みだけのグラフとして TensorFlow に変換し（2 と 3）、注意機構は TensorFlow で直接書いて、最後に 1 つのモデルにつなぎます（[`QSplit`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/model.py#L152)、[convert.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py#L91)）。

```
区間 A  : 画像 → f4, f6, a10, b10, q10, k10, v10, pev10
注意機構: s10 = v10 × softmax(q10・k10) + pev10
区間 B  : f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, q22, k22, v22, pev22
注意機構: s22 = v22 × softmax(q22・k22) + pev22
区間 C  : cc22, bn22, s22 → box32, cls32
```

- `q`、`k`、`v` は各位置の query、key、value、`pev` は位置の項です。注意機構の対象は 100 位置（入力 320 の場合）× 2 ヘッドです。
- 注意機構は `RESHAPE`、`TRANSPOSE`、`BATCH_MATMUL`、`SOFTMAX` だけで書きます（[`attention`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py#L47)）。コンパイラ 16.0 は、これらをすべて Edge TPU に割り当てます。
- 元のモデルは 1 つの畳み込みで `q`、`k`、`v` をまとめて出し、あとで切り分けます。このアプリは、切り分けの代わりに `q`、`k`、`v` をそれぞれ別の畳み込みで出します（2 と同じ考え方、[`tpu_parts`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/model.py#L272)）。注意機構のスケール 1/√d は、`q` の畳み込みの重みに含めます。
- `box*` / `cls*` は、ストライド 8、16、32 のヘッドの出力（枠の 4 辺までの距離と、80 クラスの確率）です。
- 学習なしで注意機構を取り除くと、float の mAP が 29.6 → 18.6 に落ちます。注意機構は残す必要があります。

!!! note "以前の作り（コンパイラ 14.1）"
    コンパイラ 14.1 は注意機構を Edge TPU に割り当てられず、モデル全体をコンパイルすると内部エラーで止まりました。そのため以前は、3 つの区間を別々の Edge TPU モデルにし、注意機構を LiteRT でボードの CPU で計算していました。1 枚約 17 ms（区間 3 つで 14.5 ms、注意機構 1.3 ms、後処理 1.5 ms）で、1 つのモデルにしたことで約 12 ms になりました。入力 512 では、CPU での注意機構だけで 6.5 ms かかっていました。

### 2. テンソルの切り出しを畳み込みに置き換える

元のモデルは、畳み込みの出力をチャネル方向に 2 つに切り分ける処理（`chunk` / `split`）を多用します。TFLite では `STRIDED_SLICE` や `SPLIT` になり、Edge TPU への割り当てを妨げます。このアプリは、切り分ける前の畳み込みを「前半のチャネルだけを出す畳み込み」と「後半だけを出す畳み込み」の 2 つに分けています（[`part`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L112)）。計算結果は変わりません。

### 3. ONNX から TensorFlow へ自前で変換する

[onnx2tf](https://github.com/PINTO0309/onnx2tf) で変換すると、連結（concat）の前後に `TRANSPOSE` が入り、Edge TPU コンパイラ（14.1 でも 16.0 でも）はそこから先を CPU に回してしまいます。区間に出てくる演算は 9 種類だけなので、すべてのテンソルを最初から NHWC で組み立てる小さな変換器を用意しました（[onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py)）。区間には `TRANSPOSE` が 1 つも入りません。注意機構は ONNX を経由せずに TensorFlow で書くので、この変換器は畳み込みの区間だけを扱います。

Ultralytics の書き出し（`yolo export format=edgetpu`、onnx2tf を使用）でも、入力 320 と 512 では注意機構まで Edge TPU に割り当てられます。ただし、畳み込みが 350 個（このアプリは 107 個）に増え、`STRIDED_SLICE` なども入るため、ボードでの推論は 320 で 27.3 ms、512 で 64.7 ms でした（このアプリは 10.5 ms と 27.7 ms）。

アップサンプリングには `tf.compat.v1.image.resize_nearest_neighbor` を使います。`tf.image.resize` が出す `RESIZE_NEAREST_NEIGHBOR` は演算のバージョンが新しく、コンパイラ 14.1 に拒否されたためです。

### 4. 重みをテンソル単位で量子化する {#per-tensor}

TFLite コンバーターの既定では、畳み込みの重みは出力チャネルごとに別のスケールで量子化されます。この形式でもコンパイルは通りますが、Edge TPU での計算結果が CPU と大きくずれ（クラスの出力で最大 187 段階）、存在しない物体が検出されました。重みをテンソルごとに 1 つのスケールで量子化すると（[convert.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/convert.py#L115)）、調べた区間で Edge TPU と CPU の出力が完全に一致しました。

代わりに精度が約 2 ポイント下がります（PC での mAP が 27.7 → 25.5）。この差の一部は [QAT](#qat) で取り戻せます。

この問題はコンパイラ 14.1 のものでした。16.0 では、出力チャネルごとのスケールでも Edge TPU の結果が CPU とほぼ一致します（ボードの 500 枚での mAP50-95）。

| 重みのスケール | 14.1（Edge TPU） | 16.0（Edge TPU） | CPU（int8） |
|---|---|---|---|
| 出力チャネルごと | 26.65 | 30.75 | 30.94 |
| テンソルごと（このアプリ） | 29.25 | 29.25 | — |

このアプリは、QAT がテンソルごとのスケールを前提に学習するため、テンソルごとのままにしています（QAT の重みを出力チャネルごとで変換すると 28.05 に下がります）。表の値は、以前の 3 区間の作りで測ったものです。

### 5. 後処理

YOLO26 のヘッドは、1 つの物体に 1 つの枠だけを出すように学習されています。NMS は不要で、確率の高い順に枠を取り出すだけです（[`Detector.detect`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L130)）。クラスの確率は uint8 のまましきい値と比べ、通過した位置だけを float にします。

Edge TPU コンパイラは、モデルの出力の順番を入れ替え、名前も消してしまいます。そこで `convert.py` が、各出力の形状・スケール・ゼロ点を JSON に記録し、実行時にはその 3 つの値で出力を探します（[`Detector.find`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L102)）。

量子化後の演算は `CONV_2D`、`DEPTHWISE_CONV_2D`、`LOGISTIC`、`MUL`、`ADD`、`CONCATENATION`、`MAX_POOL_2D`、`RESIZE_NEAREST_NEIGHBOR`、`PAD`、`QUANTIZE`（以上が区間）と `RESHAPE`、`TRANSPOSE`、`BATCH_MATMUL`、`SOFTMAX`（注意機構）で、392 個すべてが 1 つの Edge TPU サブグラフに割り当てられます。重みは 3.08 MiB で、すべて Edge TPU の SRAM に載ります。

### 6. CPU で実行するとき {#cpu}

LiteRT は既定で XNNPACK を使いますが、XNNPACK の int8 `BATCH_MATMUL` では注意機構の計算がずれ、PC での mAP が 29.6 → 17.9 に落ちました（先頭 500 枚）。`--cpu` や PC での評価では、XNNPACK を使わずに実行します（[`Detector`](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/yolo26.py#L91)）。その代わり CPU では遅くなり、ボードで 1 枚約 100 ms かかります。Edge TPU で実行する場合は関係ありません。

## 量子化を考慮した学習（QAT） {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/qat.py) は、量子化で失われる精度を取り戻すための微調整です。任意の手順で、GPU のあるマシンで実行します。

- **量子化の模擬**: 順伝播の中で、TFLite コンバーターと同じ量子化（重みはテンソルごとの対称 int8、活性化はテンソルごとに min/max の範囲で 8 ビット、sigmoid の出力は 1/256 刻み）をかけます（[`QC`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L88)）。逆伝播は量子化を素通しします。学習前の模擬 int8 の mAP は 29.1 で、実際の int8 モデルの 29.4（同じ 500 枚）と近い値です。
- **蒸留**: 元の float モデルのヘッドの出力（枠とクラスのスコア）を真似るように学習します。ラベルが要らないので、学習画像には COCO train2017（約 11.7 万枚）をアノテーションなしで使います。
- **出力**: 普通の float の重みです。量子化そのものは、学習なしの場合と同じく `convert.py` が行います。
- **注意機構**: 学習中は float のまま計算します。Edge TPU のモデルでは注意機構も int8 で計算するので、学習と少し違いますが、QAT の効果は残っています（[測定結果](#results)）。

### 手順

学習用のマシンに `src/` のスクリプトと、`prepare_data.py` が作った配列を置きます。学習画像のダウンロードには、MobileNetV4 アプリの [fetch_coco.py](https://github.com/owhinata/coral-dev/blob/eaebfc0d73daf60e2e650100e589ab5c4654369e/apps/mobilenetv4/src/fetch_coco.py) を使います。

```bash
# PC から学習用マシンへ
scp apps/yolo26/src/{qat,model,coco,yolo26}.py apps/mobilenetv4/src/fetch_coco.py \
    apps/yolo26/requirements-qat.txt <host>:yolo26/
ssh <host> mkdir -p yolo26/data/annotations
scp build/yolo26/data/{calib320_uint8,val320_uint8,val320_meta}.npy <host>:yolo26/data/
scp build/yolo26/data/annotations/instances_val2017.json <host>:yolo26/data/annotations/

# 学習用マシンで（先に GPU 用の PyTorch と torchvision を入れておく）
cd yolo26
pip install -r requirements-qat.txt
python fetch_coco.py coco                       # COCO train2017, 18 GB
python qat.py --images coco --data data --out qat.pt

# PC に戻して変換、コンパイル、デプロイ
scp <host>:yolo26/qat.pt build/yolo26/qat.pt
cmake -B build/yolo26 -S apps/yolo26 -DQAT_WEIGHTS=$PWD/build/yolo26/qat.pt
cmake --build build/yolo26
cmake --build build/yolo26 --target evaluate
cmake --build build/yolo26 --target deploy
```

`QAT_WEIGHTS` を指定すると、`yolo26n_320_qat.tflite`、`yolo26n_320_qat_edgetpu.tflite`、`yolo26n_320_qat.json` が追加でビルドされ、デプロイ、`evaluate`、`evaluate-board`、ctest（`detect-qat-edgetpu`）の対象になります。

`val320_uint8.npy` は 1.5 GB あります。学習中の経過表示に使うのは先頭の 500 枚だけです。

### 学習の経過

Ryzen AI Max+ 395（Radeon 8060S、ROCm）での例です。既定の 3 エポック（5496 ステップ、バッチ 64）で約 1 時間、毎秒約 95 枚でした。PyTorch の入れ方は [MobileNetV4 のガイド](mobilenetv4.md#qat) の注記を参照してください。

| 時点 | 模擬量子化での mAP50-95（500 枚） |
|---|---|
| 学習前 | 29.13 |
| 1000 ステップ | 30.16 |
| 3000 ステップ | 30.30 |
| 5496 ステップ（終了） | 30.92 |

損失の重みと学習率を変えた別の設定（クラスの重み 1、学習率 2e-5、2 エポック）でも、全画像での mAP は 26.77 で、既定の設定（27.15）との差は 0.4 ポイントでした。

## Edge TPU コンパイラ

[MobileNetV4 のアプリ](mobilenetv4.md#edge-tpu)と同じく、Ultralytics が再配布している 16.0 を使います。注意機構を Edge TPU に割り当てられるのは 16.0 からです（[1](#split)）。上の「変換の内容」の 3 と 4 は、以前使っていた 14.1 の制約に合わせたものです。3 は 16.0 でも必要です。4 は 16.0 では不要ですが、理由は[上](#per-tensor)のとおりです。

## 測定結果 {#results}

Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2、CPU の周波数は既定の `schedutil`）、入力 320×320、COCO val2017 での値です。

### 精度（mAP50-95）

| モデル | 全 4952 枚（PC） | 先頭 500 枚（PC） | 先頭 500 枚（Edge TPU） |
|---|---|---|---|
| YOLO26n（float、元のモデル） | 29.57 | 32.79 | — |
| YOLO26n（int8、学習なし） | 25.43 | 29.58 | 29.41 |
| YOLO26n（int8、QAT） | 27.11 | 30.33 | 30.33 |

- Ultralytics が公表している YOLO26n の mAP は入力 640×640 での値です。320×320 では元の float モデルでも 29.6 になります。
- 組み直した float モデル（区間 + 注意機構）の出力は、元のモデルと一致します（出力の差は最大 3e-5）。精度の低下はすべて量子化によるものです。
- Edge TPU と PC（同じ int8 モデルを CPU で実行）の mAP は 0.2 ポイント以内で一致します。
- 注意機構を int8 にしても、以前の 3 区間の作り（注意機構は CPU の float）と精度は変わりません（Edge TPU で 29.25 → 29.41、QAT は 30.35 → 30.33）。
- 重みをチャネルごとに量子化した int8 モデルは PC で 27.73 ですが、Edge TPU では正しく動きません（[4. 重みをテンソル単位で量子化する](#per-tensor)）。

### 速度

| 項目 | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| 推論 | 10.5 | 101.0 |
| 後処理 | 1.5 | 1.2 |
| 合計 | 12.1 | 102.2 |

`detect.py` で同じ画像を続けて処理したときの値です（1 回目を除く）。評価用の 500 枚では、1 枚平均 12.8 ms（推論 10.9 ms）でした。CPU は XNNPACK を使わない値です（[6. CPU で実行するとき](#cpu)）。

### 入力 512 {#size512}

入力を 512×512 にすると、精度が 6〜7 ポイント上がります。モデル全体が Edge TPU に載り、重みも SRAM に収まるのは 320 と同じです。

```bash
cmake -B build/yolo26-512 -S apps/yolo26 -DSIZE=512
cmake --build build/yolo26-512
cmake --build build/yolo26-512 --target deploy      # ボードの ~/work/yolo26/ に yolo26n_512 を追加
```

| 入力 | 1 枚（Edge TPU） | 全 4952 枚（PC） | 先頭 500 枚（PC） | 先頭 500 枚（Edge TPU） |
|---|---|---|---|---|
| 320 | 12.1 ms | 25.43 | 29.58 | 29.41 |
| 512 | 29.6 ms（推論 27.7 ms） | 32.40 | 36.36 | 35.79 |

どちらも int8、学習なしの値です。カメラの映像（1280x960）を表示なしで処理すると、512 でも推論 30 fps（カメラの上限）、CPU 約 71 % です。edgetpuvision で使う場合は、`build/yolo26-512` のターゲット（`run-edgetpuvision` など）を使うか、`--model ~/work/yolo26/yolo26n_512` を指定します。QAT は 320 でだけ学習しています。

## edgetpuvision で使う {#edgetpuvision}

[edgetpuvision](edgetpuvision.md) で、カメラの映像を YOLO26n で検出して HDMI やブラウザに表示します。edgetpuvision の SSD MobileNet V2 の代わりに、このアプリのモデルを使います。

```bash
cmake --build build/edgetpuvision --target deploy                # 先に edgetpuvision をボードへ
cmake --build build/yolo26 --target run-edgetpuvision            # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/yolo26 --target run-edgetpuvision-server     # ブラウザに配信: http://<ボードの IP>:4664/（Ctrl-C で停止）
cd build/yolo26 && ctest -R edgetpuvision                        # 表示なしで 10 秒間動かし、推論が行われたことを確認
```

- [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/src/edgetpuvision_detect.py) を edgetpuvision の起動スクリプトから動かします（[edgetpuvision の外のアプリを動かす](edgetpuvision.md#external-app)）。edgetpuvision はフレームごとに、モデルの入力サイズに縮小した画像を [`render_gen`](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py#L26) に渡します。`render_gen` は `yolo26.py` で検出し、SSD と同じオーバーレイで描画します。edgetpuvision 本体には手を入れていません。
- `run-edgetpuvision` 系のターゲットは、先にこのアプリの `deploy` を行います。edgetpuvision は別のプロジェクトなので、自動ではデプロイされません。
- モデルは、QAT 版を作った場合（`-DQAT_WEIGHTS=...`）は `yolo26n_320_qat`、それ以外は `yolo26n_320` です（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/CMakeLists.txt#L174-L191)）。
- `--threshold` の既定は 0.25 です。ラベルはモデルに合わせて内蔵しているので、`--labels` は要りません。ほかの引数は、起動スクリプトを直接呼んで渡します（[例](edgetpuvision.md#external-app)）。

| 実行方法 | 実測（1280x960、QAT 版） |
|---|---|
| 表示なし（`--displaymode none`、`ctest -R edgetpuvision` と同じ） | 推論 30 fps、CPU 約 40 % |
| `run-edgetpuvision-server` | 推論 30 fps、配信 30 fps（4 Mbps）、CPU 約 220 %（うち配信の色変換と x264 が約 175 %） |

1 枚の処理は約 12 ms で、カメラの 30 fps に十分間に合います。HDMI への表示（`--displaymode fullscreen`）は、HDMI を外した状態だったため未確認です。

### 物体を数える {#counter}

[Ultralytics の ObjectCounter](https://docs.ultralytics.com/guides/object-counting/) と同じように、カメラの映像の中で線を横切った物体を数えます。検出した物体を追跡し、同じ物体には同じ番号を振り続けます。

```bash
cmake --build build/edgetpuvision --target deploy             # 先に edgetpuvision をボードへ
cmake --build build/yolo26 --target run-counter               # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/yolo26 --target run-counter-server        # ブラウザに配信: http://<ボードの IP>:4664/（Ctrl-C で停止）
cd build/yolo26 && ctest -R counter                           # テスト用の動画で、数えられることを確認
```

画面には、数える線（黄色）、追跡中の物体の枠と番号、最近の軌跡、IN と OUT の数（クラスごとにも）が出ます。線や数えるクラスを変えるときは、起動スクリプトを直接呼びます。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_counter.py main_server \
    --model ~/work/yolo26/yolo26n_320_qat --line 0,0.5,1,0.5 --filter person,car --print'
```

| 引数 | 内容 |
|---|---|
| `--line X1,Y1,X2,Y2` | 数える線。カメラの映像の幅と高さに対する割合（既定: 中央の縦線 `0.5,0,0.5,1`。上の例は中央の横線） |
| `--filter` | 数えるクラス（カンマ区切り、既定: すべて） |
| `--threshold` | 追跡を始められる検出の信頼度（既定 0.25） |
| `--print` | 数えるたびに 1 行出力する |

- **追跡**（[tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py#L88)）: ByteTrack と同じ考え方の追跡を NumPy だけで書いたものです。物体ごとにカルマンフィルタ（等速度）で次の位置を予測し、枠の重なり（IoU）で検出と対応付けます。まず信頼度 0.25 以上の検出、次に 0.1〜0.25 の弱い検出の順に対応付けるので、一部が隠れて信頼度が下がった物体も追跡が途切れにくくなります。新しい追跡は、次のフレームでも対応が取れたときに番号を振ります。30 フレーム見失うと捨てます。
- **数え方**（[counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py#L21)）: 前のフレームから今のフレームへの物体の中心の移動が線と交われば、その物体を 1 回だけ数えます。横長の線を下向きに、縦長の線を右向きに横切れば IN、逆なら OUT です。Ultralytics の ObjectCounter（線の場合）と同じ規則です。
- **テスト**: Ultralytics が Solutions のテストに使っている 2 秒の動画（人が歩く様子、640x360）を、設定時にダウンロードしてボードに送ります（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cff2835fffa5727e32c57725357a22f04122e897/apps/yolo26/CMakeLists.txt#L47-L54)）。この動画では人が上下に歩くので、線を中央の横線（`--line 0,0.5,1,0.5`）にし、`--source` に指定して表示なしで動かし、人を数えたことを確認します（学習なしのモデルで IN 2、OUT 2）。

| 実行方法 | 実測（1280x960、カメラ） |
|---|---|
| `run-counter-server` | 配信 30 fps、CPU 約 230 %（検出だけの `run-edgetpuvision-server` は約 220 %） |

追跡と数える処理で増える CPU は 10 ポイントほどです。

## 制限

- 動作を確認した入力サイズは 320×320 と 512×512 です。
- 対象は検出モデルの YOLO26n だけです。セグメンテーションや姿勢推定のモデル、s 以上の大きさは試していません。
- Edge TPU と CPU の出力はわずかに違います。mAP の差は 0.2 ポイント以内です。
- QAT は注意機構を float のまま学習します（Edge TPU では int8 で計算します）。
