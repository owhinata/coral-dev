# YOLO26n

[Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/) の最小モデル YOLO26n を Edge TPU で動かすためのアプリです。学習済みモデルを PC 上で 3 つの int8 TFLite モデルに分割して変換し、Edge TPU 用にコンパイルしてボードへ転送します。

YOLO26n には Edge TPU で実行できない注意機構（attention）が 2 か所あります。このアプリは、モデルをその 2 か所で切り、畳み込みだけの 3 区間を Edge TPU で、注意機構を LiteRT でボードの CPU で実行します。入力 320×320 で、Edge TPU の推論は 3 区間の合計 13.1 ms、Python での前後の処理を含めて 1 枚約 17 ms です（[測定結果](#results)）。

!!! warning "ライセンス"
    Ultralytics のコードと学習済みの重みは AGPL-3.0 です。変換したモデルにも同じライセンスが及ぶため、このリポジトリには変換済みのモデルを入れていません。モデルはビルドディレクトリの中にだけ作られます。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/CMakeLists.txt) | 環境作成、データ取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | PC 側の変換環境（PyTorch、Ultralytics、TensorFlow） |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py) | モデルの 3 分割と、量子化の模擬 |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow の変換（畳み込みだけのグラフ用） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/convert.py) | 学習済みモデル → 3 つの int8 TFLite |
| [src/convert_attention.py](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/convert_attention.py) | 2 か所の注意機構 → CPU 用の float TFLite |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/prepare_data.py) | COCO → 校正用・評価用の配列 |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py) | 実行部（3 区間 + 注意機構 + 後処理）。ボードと PC の両方で使用 |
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

- `yolo26n_320_a.tflite`、`_b.tflite`、`_c.tflite` — int8 モデル（CPU 用）
- `yolo26n_320_a_edgetpu.tflite`、`_b_edgetpu.tflite`、`_c_edgetpu.tflite` — Edge TPU 用
- `yolo26n_320_s10.tflite`、`_s22.tflite` — 注意機構（2 か所）の float モデル（CPU 用）
- `yolo26n_320.json` — 各区間の入出力テンソルの対応表

入力サイズは `cmake -DSIZE=<値>` で変えられます（32 の倍数）。動作を確認したのは既定の 320 です。

## デプロイと実行

```bash
cmake --build build/yolo26 --target deploy    # モデルとスクリプトをボードへ転送
cmake --build build/yolo26 --target run       # サンプル画像を Edge TPU で検出
cd build/yolo26 && ctest -V                   # Edge TPU と CPU で検出
```

`run` の出力例です。1 回目は重みを Edge TPU に書き込むぶん遅くなります。括弧内は内訳（区間 A、注意機構、区間 B、区間 C、後処理）です。

```
27.2 ms  (a 10.2, attention 2.2, b 10.6, c 2.7, decode 1.4)
17.0 ms  (a 6.2, attention 1.4, b 6.6, c 1.6, decode 1.2)
17.1 ms  (a 6.3, attention 1.3, b 6.7, c 1.5, decode 1.2)
17.0 ms  (a 6.2, attention 1.3, b 6.7, c 1.5, decode 1.2)
17.2 ms  (a 6.2, attention 1.4, b 6.6, c 1.7, decode 1.2)
person: 0.97 [14, 15, 505, 600]
tie: 0.50 [217, 410, 301, 539]
```

検出結果を描き込んだ画像がボードの `~/work/yolo26/result.jpg` に保存されます。別の画像で試す場合は、ボード上で次のように実行します。`--cpu` を付けると int8 モデルを CPU で実行します。

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_320 --input <画像> --output result.jpg
```

自分のプログラムから使う場合は [`Detector`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L157) を使います。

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

### 1. 注意機構の位置で 3 つに分ける {#split}

YOLO26n は、ストライド 32（入力 320 なら 10×10）の特徴マップに対して自己注意を 2 回（10 層目と 22 層目）使います。自己注意は行列積と softmax を使い、Edge TPU では実行できません。モデル全体をそのままコンパイルすると、コンパイラが内部エラーで止まります。

学習なしで注意機構を取り除くと、float の mAP が 29.6 → 18.6 に落ちます。そこで、注意機構は残したまま、その前後でモデルを切ります（[`QSplit`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L149)）。

```
区間 A（Edge TPU）: 画像 → f4, f6, a10, b10, qkv10, pev10
        CPU       : s10 = attention(qkv10, pev10)
区間 B（Edge TPU）: f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, qkv22, pev22
        CPU       : s22 = attention(qkv22, pev22)
区間 C（Edge TPU）: cc22, bn22, s22 → box32, cls32
```

- `qkv` は各位置の query、key、value、`pev` は位置の項です。CPU で計算するのは `value × softmax(query・key) + pev` だけで、その前後の畳み込みはすべて Edge TPU 側に入れています。対象は 100 位置 × 2 ヘッドです。
- 注意機構は、それぞれ小さな float の TFLite モデルにして、LiteRT で CPU 実行します（[convert_attention.py](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/convert_attention.py#L18)、[`Attention`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L77)）。入力は前の区間が出した uint8 の `qkv` と `pev`、出力は次の区間の入力にそのまま渡せる uint8 の `s` で、float への変換、注意機構、uint8 への変換が LiteRT の 1 回の呼び出しで済みます。ボードの CPU で 2 か所合わせて約 1.3 ms です。
- `box*` / `cls*` は、ストライド 8、16、32 のヘッドの出力（枠の 4 辺までの距離と、80 クラスの確率）です。
- 3 つのモデルは一度にコンパイルします（co-compilation）。重みは合計 2.85 MiB で、Edge TPU の SRAM に同時に載るので、区間を切り替えても重みの再転送は起きません。

### 2. テンソルの切り出しを畳み込みに置き換える

元のモデルは、畳み込みの出力をチャネル方向に 2 つに切り分ける処理（`chunk` / `split`）を多用します。TFLite では `STRIDED_SLICE` や `SPLIT` になり、Edge TPU への割り当てを妨げます。このアプリは、切り分ける前の畳み込みを「前半のチャネルだけを出す畳み込み」と「後半だけを出す畳み込み」の 2 つに分けています（[`part`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L112)）。計算結果は変わりません。

### 3. ONNX から TensorFlow へ自前で変換する

[onnx2tf](https://github.com/PINTO0309/onnx2tf) で変換すると、連結（concat）の前後に `TRANSPOSE` が入り、Edge TPU コンパイラ（14.1 でも 16.0 でも）はそこから先を CPU に回してしまいます。区間に出てくる演算は 9 種類だけなので、すべてのテンソルを最初から NHWC で組み立てる小さな変換器を用意しました（[onnx_tf.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/onnx_tf.py)）。`TRANSPOSE` は 1 つも入りません。

アップサンプリングには `tf.compat.v1.image.resize_nearest_neighbor` を使います。`tf.image.resize` が出す `RESIZE_NEAREST_NEIGHBOR` は演算のバージョンが新しく、コンパイラ 14.1 に拒否されたためです。

### 4. 重みをテンソル単位で量子化する {#per-tensor}

TFLite コンバーターの既定では、畳み込みの重みは出力チャネルごとに別のスケールで量子化されます。この形式でもコンパイルは通りますが、Edge TPU での計算結果が CPU と大きくずれ（クラスの出力で最大 187 段階）、存在しない物体が検出されました。重みをテンソルごとに 1 つのスケールで量子化すると（[convert.py](https://github.com/owhinata/coral-dev/blob/77312fdc41de2d32296a4ea5cc14d89231e81845/apps/yolo26/src/convert.py#L57)）、調べた区間で Edge TPU と CPU の出力が完全に一致しました。

代わりに精度が約 2 ポイント下がります（PC での mAP が 27.7 → 25.5）。この差の一部は [QAT](#qat) で取り戻せます。

この問題はコンパイラ 14.1 のものでした。16.0 では、出力チャネルごとのスケールでも Edge TPU の結果が CPU とほぼ一致します（ボードの 500 枚での mAP50-95）。

| 重みのスケール | 14.1（Edge TPU） | 16.0（Edge TPU） | CPU（int8） |
|---|---|---|---|
| 出力チャネルごと | 26.65 | 30.75 | 30.94 |
| テンソルごと（このアプリ） | 29.25 | 29.25 | — |

このアプリは、QAT がテンソルごとのスケールを前提に学習するため、テンソルごとのままにしています（QAT の重みを出力チャネルごとで変換すると 28.05 に下がります）。

### 5. 後処理

YOLO26 のヘッドは、1 つの物体に 1 つの枠だけを出すように学習されています。NMS は不要で、確率の高い順に枠を取り出すだけです（[`Detector.detect`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L199)）。

Edge TPU コンパイラは、モデルの入出力の順番を入れ替え、名前も消してしまいます。そこで `convert.py` が、各テンソルの形状・スケール・ゼロ点を JSON に記録し、実行時にはその 3 つの値でテンソルを探します（[`Segment.find`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L123)）。

量子化後の演算は `CONV_2D`、`DEPTHWISE_CONV_2D`、`LOGISTIC`、`MUL`、`ADD`、`CONCATENATION`、`MAX_POOL_2D`、`RESIZE_NEAREST_NEIGHBOR`、`PAD`、`QUANTIZE` で、3 区間の 386 個すべてが Edge TPU に割り当てられます。

## 量子化を考慮した学習（QAT） {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/qat.py) は、量子化で失われる精度を取り戻すための微調整です。任意の手順で、GPU のあるマシンで実行します。

- **量子化の模擬**: 順伝播の中で、TFLite コンバーターと同じ量子化（重みはテンソルごとの対称 int8、活性化はテンソルごとに min/max の範囲で 8 ビット、sigmoid の出力は 1/256 刻み）をかけます（[`QC`](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/model.py#L88)）。逆伝播は量子化を素通しします。学習前の模擬 int8 の mAP は 29.1 で、実際の int8 モデルの 29.4（同じ 500 枚）と近い値です。
- **蒸留**: 元の float モデルのヘッドの出力（枠とクラスのスコア）を真似るように学習します。ラベルが要らないので、学習画像には COCO train2017（約 11.7 万枚）をアノテーションなしで使います。
- **出力**: 普通の float の重みです。量子化そのものは、学習なしの場合と同じく `convert.py` が行います。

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

`QAT_WEIGHTS` を指定すると、`yolo26n_320_qat_{a,b,c}.tflite` と `_edgetpu.tflite`、`yolo26n_320_qat.json` が追加でビルドされ、デプロイ、`evaluate`、`evaluate-board`、ctest（`detect-qat-edgetpu`）の対象になります。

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

[MobileNetV4 のアプリ](mobilenetv4.md#edge-tpu)と同じく、Ultralytics が再配布している 16.0 を使います。上の「変換の内容」の 3 と 4 は、以前使っていた 14.1 の制約に合わせたものです。3 は 16.0 でも必要です。4 は 16.0 では不要ですが、理由は[上](#per-tensor)のとおりです。

## 測定結果 {#results}

Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2）、入力 320×320、COCO val2017 での値です。

### 精度（mAP50-95）

| モデル | 全 4952 枚（PC） | 先頭 500 枚（PC） | 先頭 500 枚（Edge TPU） |
|---|---|---|---|
| YOLO26n（float、元のモデル） | 29.57 | 32.79 | — |
| YOLO26n（int8、学習なし） | 25.44 | 29.39 | 29.25 |
| YOLO26n（int8、QAT） | 27.16 | 30.35 | 30.35 |

- Ultralytics が公表している YOLO26n の mAP は入力 640×640 での値です。320×320 では元の float モデルでも 29.6 になります。
- 3 つに分割した float モデルの出力は、元のモデルと一致します（mAP も同じ 29.57）。精度の低下はすべて量子化によるものです。
- Edge TPU と PC（同じ int8 モデルを CPU で実行）の mAP は 0.1 ポイント以内で一致します。
- 重みをチャネルごとに量子化した int8 モデルは PC で 27.73 ですが、Edge TPU では正しく動きません（[4. 重みをテンソル単位で量子化する](#per-tensor)）。

### 速度

| 項目 | Edge TPU (ms) | CPU 4 スレッド (ms) |
|---|---|---|
| 区間 A | 6.59 | 24.80 |
| 区間 B | 5.69 | 19.04 |
| 区間 C | 0.84 | 1.76 |
| 3 区間の合計 | 13.1 | 45.6 |

上は `benchmark_model` の平均です。`yolo26.py`（Python）で 1 枚を処理すると、Edge TPU で約 17 ms かかります。内訳は、区間 A が 6.3 ms、注意機構（2 回）が 1.3 ms、区間 B が 6.7 ms、区間 C が 1.5 ms、後処理が 1.5 ms です（評価用の 500 枚の平均、合計 17.4 ms）。同じ int8 モデルを CPU で実行すると約 52 ms です。

注意機構を NumPy で計算していたときは 1 枚約 21 ms（注意機構 4.3 ms）でした。

!!! note "CPU の周波数"
    ボードの CPU の周波数は、既定の `schedutil` が負荷に応じて 1.0 GHz と 1.5 GHz を切り替えます。注意機構を LiteRT にすると CPU の空き時間が増え、連続して処理しても 1.0 GHz のままになることがあります。その場合は、Python の処理がすべて遅くなり、1 枚約 20 ms になります。上の値は 1.5 GHz（`performance`）での値です。

区間の間のテンソルは、float に戻さず uint8 のまま受け渡します（[`Segment`](https://github.com/owhinata/coral-dev/blob/dd68c17299965d8a664122a8abad640d437f111d/apps/yolo26/src/yolo26.py#L100)）。前の区間の出力と次の区間の入力でスケールが違う場合だけ、256 要素の表で変換します。クラスの確率も uint8 のまましきい値と比べ、通過した位置だけを float にします。すべてのテンソルを float に戻して量子化し直す実装では 1 枚約 34 ms でした。

## edgetpuvision で使う {#edgetpuvision}

[edgetpuvision](edgetpuvision.md) で、カメラの映像を YOLO26n で検出して HDMI やブラウザに表示します。edgetpuvision の SSD MobileNet V2 の代わりに、このアプリのモデルを使います。

```bash
cmake --build build/edgetpuvision --target deploy                # 先に edgetpuvision をボードへ
cmake --build build/yolo26 --target run-edgetpuvision            # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/yolo26 --target run-edgetpuvision-server     # ブラウザに配信: http://<ボードの IP>:4664/（Ctrl-C で停止）
cd build/yolo26 && ctest -R edgetpuvision                        # 表示なしで 10 秒間動かし、推論が行われたことを確認
```

- [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py) を edgetpuvision の起動スクリプトから動かします（[edgetpuvision の外のアプリを動かす](edgetpuvision.md#external-app)）。edgetpuvision はフレームごとに、モデルの入力サイズに縮小した画像を [`render_gen`](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/src/edgetpuvision_detect.py#L26) に渡します。`render_gen` は `yolo26.py` で検出し、SSD と同じオーバーレイで描画します。edgetpuvision 本体には手を入れていません。
- `run-edgetpuvision` 系のターゲットは、先にこのアプリの `deploy` を行います。edgetpuvision は別のプロジェクトなので、自動ではデプロイされません。
- モデルは、QAT 版を作った場合（`-DQAT_WEIGHTS=...`）は `yolo26n_320_qat`、それ以外は `yolo26n_320` です（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/yolo26/CMakeLists.txt#L184-L204)）。
- `--threshold` の既定は 0.25 です。ラベルはモデルに合わせて内蔵しているので、`--labels` は要りません。ほかの引数は、起動スクリプトを直接呼んで渡します（[例](edgetpuvision.md#external-app)）。

| 実行方法 | 実測（1280x960、QAT 版） |
|---|---|
| 表示なし（`--displaymode none`、`ctest -R edgetpuvision` と同じ） | 推論 30 fps、CPU 約 75 % |
| `run-edgetpuvision-server` | 推論 30 fps、配信 30 fps（4 Mbps）、CPU 約 250 %（うち配信の色変換と x264 が約 175 %） |

1 枚の処理は約 20 ms で、カメラの 30 fps に間に合います。HDMI への表示（`--displaymode fullscreen`）は、HDMI を外した状態だったため未確認です。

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
- **テスト**: Ultralytics が Solutions のテストに使っている 2 秒の動画（人が歩く様子、640x360）を、設定時にダウンロードしてボードに送ります（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/CMakeLists.txt#L48-L55)）。この動画では人が上下に歩くので、線を中央の横線（`--line 0,0.5,1,0.5`）にし、`--source` に指定して表示なしで動かし、人を数えたことを確認します（学習なしのモデルで IN 2、OUT 2）。

| 実行方法 | 実測（1280x960、カメラ） |
|---|---|
| `run-counter-server` | 配信 29.9 fps、CPU 約 260 %（検出だけの `run-edgetpuvision-server` は約 250 %） |

追跡と数える処理で増える CPU は 10 ポイントほどです。

## 制限

- 動作を確認した入力サイズは 320×320 だけです。
- 対象は検出モデルの YOLO26n だけです。セグメンテーションや姿勢推定のモデル、s 以上の大きさは試していません。
- 区間 B の内部には、Edge TPU と CPU の値がわずかに違う層が残っています。mAP には影響していません。
