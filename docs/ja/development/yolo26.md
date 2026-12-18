# YOLO26n

[Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/) の最小モデル YOLO26n を Edge TPU で動かすためのアプリです。学習済みモデルを PC 上で 1 つの int8 TFLite モデルに変換し、Edge TPU 用にコンパイルしてボードへ転送します。

YOLO26n には注意機構（attention）が 2 か所あります。Edge TPU コンパイラ 16.0 は、注意機構の演算（行列積と softmax）も Edge TPU に割り当てるので、注意機構を含むモデル全体が Edge TPU で動きます。既定の入力 480×480 で、Python での後処理を含めて 1 枚約 25 ms、カメラの 30 fps に間に合います（[測定結果](#results)）。

!!! warning "ライセンス"
    Ultralytics のコードと学習済みの重みは AGPL-3.0 です。変換したモデルにも同じライセンスが及ぶため、このリポジトリには変換済みのモデルを入れていません。モデルはビルドディレクトリの中にだけ作られます。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/CMakeLists.txt) | 環境作成、データ取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | PC 側の変換環境（PyTorch、Ultralytics、TensorFlow） |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py) | モデルの組み直し（畳み込みだけの区間 + 注意機構）と、量子化の模擬 |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow の変換（畳み込みだけのグラフ用） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py) | 学習済みモデル → 1 つの int8 TFLite（注意機構を含む） |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/prepare_data.py) | COCO → 校正用・評価用の配列 |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py) | 実行部（モデル + 後処理）。ボードと PC の両方で使用 |
| [src/detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/detect.py) | ボード上で画像 1 枚から物体を検出 |
| [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) | [edgetpuvision](edgetpuvision.md) でカメラの映像を検出するアプリ |
| [src/edgetpuvision_counter.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_counter.py) / [tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py) / [counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py) | 線を横切った物体を数えるアプリ（[物体を数える](#counter)） |
| [src/object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py) | 映像の中の人をモザイクで隠して配信するアプリ（[人を隠す](#blur)） |
| [src/head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py) / [faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py) | 頭を顔のイラストに置き換えて配信するアプリ（[頭を顔のイラストに置き換える](#faces)） |
| [src/edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py) / [gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py) | 姿勢推定で運動の回数を数えるアプリ（[運動の回数を数える](#gym)） |
| [src/board_eval.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/board_eval.py) | ボード上で評価用の画像をまとめて検出 |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/evaluate.py) / [coco.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/coco.py) | mAP の測定（PC） |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) | 量子化を考慮した学習（GPU のあるマシンで実行、任意） |
| [src/fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py) / [prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py) / [train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh) | 頭部検出モデルのデータ取得と学習（[頭部検出モデルを学習する](#head)、任意） |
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

- `yolo26n_480.tflite` — int8 モデル（CPU 用）
- `yolo26n_480_edgetpu.tflite` — Edge TPU 用
- `yolo26n_480.json` — 出力テンソルの対応表
- `yolo26n-pose_480.tflite`、`yolo26n-pose_480_edgetpu.tflite`、`yolo26n-pose_480.json` — 姿勢推定モデル YOLO26n-pose（[運動の回数を数える](#gym)）

入力サイズは `cmake -DSIZE=<値>` で変えられます（32 の倍数）。既定は 480 で、320 と 512 でも動作を確認しています（[入力サイズ](#size)）。

## デプロイと実行

```bash
cmake --build build/yolo26 --target deploy    # モデルとスクリプトをボードへ転送
cmake --build build/yolo26 --target run       # サンプル画像を Edge TPU で検出
cd build/yolo26 && ctest -V                   # Edge TPU と CPU で検出
```

`run` の出力例です。1 回目は重みを Edge TPU に書き込むぶん遅くなります。括弧内は内訳（推論、後処理）です。

```
36.2 ms  (inference 34.3, decode 1.8)
24.8 ms  (inference 23.3, decode 1.5)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
person: 0.97 [1, 16, 512, 598]
tie: 0.31 [218, 409, 300, 533]
```

検出結果を描き込んだ画像がボードの `~/work/yolo26/result.jpg` に保存されます。別の画像で試す場合は、ボード上で次のように実行します。`--cpu` を付けると int8 モデルを CPU で実行します（[CPU で実行するとき](#cpu)）。

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_480 --input <画像> --output result.jpg
```

自分のプログラムから使う場合は [`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L74) を使います。

```python
from PIL import Image
from yolo26 import Detector, letterbox

det = Detector('yolo26n_480')                    # Edge TPU。CPU なら edgetpu=False
image, scale, pad_x, pad_y = letterbox(Image.open('input.jpg'), det.size)
for x1, y1, x2, y2, score, cls in det.detect(image, conf=0.25):
    ...                                          # 座標はモデル入力（480×480）の画素
```

### ボード上の精度

評価用の画像（500 枚、約 150 MB）を転送し、ボードが出した検出結果を PC で採点します。ボードには `pycocotools` を入れずに済みます。

```bash
cmake --build build/yolo26 --target deploy-eval
cmake --build build/yolo26 --target evaluate-board
```

## 変換の内容

### 1. 注意機構の前後で区間に分ける {#split}

YOLO26n は、ストライド 32（入力 480 なら 15×15）の特徴マップに対して自己注意を 2 回（10 層目と 22 層目）使います。このアプリは、モデルを注意機構の前後で 3 つの区間に分けます。区間は畳み込みだけのグラフとして TensorFlow に変換し（2 と 3）、注意機構は TensorFlow で直接書いて、最後に 1 つのモデルにつなぎます（[`QSplit`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L152)、[convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L91)）。

```
区間 A  : 画像 → f4, f6, a10, b10, q10, k10, v10, pev10
注意機構: s10 = v10 × softmax(q10・k10) + pev10
区間 B  : f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, q22, k22, v22, pev22
注意機構: s22 = v22 × softmax(q22・k22) + pev22
区間 C  : cc22, bn22, s22 → box32, cls32
```

- `q`、`k`、`v` は各位置の query、key、value、`pev` は位置の項です。注意機構の対象は 225 位置（入力 480 の場合）× 2 ヘッドです。
- 注意機構は `RESHAPE`、`TRANSPOSE`、`BATCH_MATMUL`、`SOFTMAX` だけで書きます（[`attention`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L47)）。コンパイラ 16.0 は、これらをすべて Edge TPU に割り当てます。
- 元のモデルは 1 つの畳み込みで `q`、`k`、`v` をまとめて出し、あとで切り分けます。このアプリは、切り分けの代わりに `q`、`k`、`v` をそれぞれ別の畳み込みで出します（2 と同じ考え方、[`tpu_parts`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L280)）。注意機構のスケール 1/√d は、`q` の畳み込みの重みに含めます。
- `box*` / `cls*` は、ストライド 8、16、32 のヘッドの出力（枠の 4 辺までの距離と、80 クラスの確率）です。
- 学習なしで注意機構を取り除くと、float の mAP が 29.6 → 18.6 に落ちます。注意機構は残す必要があります。

!!! note "以前の作り（コンパイラ 14.1）"
    コンパイラ 14.1 は注意機構を Edge TPU に割り当てられず、モデル全体をコンパイルすると内部エラーで止まりました。そのため以前は、3 つの区間を別々の Edge TPU モデルにし、注意機構を LiteRT でボードの CPU で計算していました。1 枚約 17 ms（区間 3 つで 14.5 ms、注意機構 1.3 ms、後処理 1.5 ms）で、1 つのモデルにしたことで約 12 ms になりました。入力 512 では、CPU での注意機構だけで 6.5 ms かかっていました。

### 2. テンソルの切り出しを畳み込みに置き換える

元のモデルは、畳み込みの出力をチャネル方向に 2 つに切り分ける処理（`chunk` / `split`）を多用します。TFLite では `STRIDED_SLICE` や `SPLIT` になり、Edge TPU への割り当てを妨げます。このアプリは、切り分ける前の畳み込みを「前半のチャネルだけを出す畳み込み」と「後半だけを出す畳み込み」の 2 つに分けています（[`part`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L115)）。計算結果は変わりません。

### 3. ONNX から TensorFlow へ自前で変換する

[onnx2tf](https://github.com/PINTO0309/onnx2tf) で変換すると、連結（concat）の前後に `TRANSPOSE` が入り、Edge TPU コンパイラ（14.1 でも 16.0 でも）はそこから先を CPU に回してしまいます。区間に出てくる演算は 9 種類だけなので、すべてのテンソルを最初から NHWC で組み立てる小さな変換器を用意しました（[onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py)）。区間には `TRANSPOSE` が 1 つも入りません。注意機構は ONNX を経由せずに TensorFlow で書くので、この変換器は畳み込みの区間だけを扱います。

Ultralytics の書き出し（`yolo export format=edgetpu`、onnx2tf を使用）でも、入力 320 と 512 では注意機構まで Edge TPU に割り当てられます。ただし、畳み込みが 350 個（このアプリは 107 個）に増え、`STRIDED_SLICE` なども入るため、ボードでの推論は 320 で 27.3 ms、512 で 64.7 ms でした（このアプリは 10.5 ms と 27.7 ms）。

アップサンプリングには `tf.compat.v1.image.resize_nearest_neighbor` を使います。`tf.image.resize` が出す `RESIZE_NEAREST_NEIGHBOR` は演算のバージョンが新しく、コンパイラ 14.1 に拒否されたためです。

### 4. 重みを出力チャネル単位で量子化する {#per-channel}

TFLite コンバーターの既定どおり、畳み込みの重みは出力チャネルごとに別のスケールで量子化します（[convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L106-L111)）。

1 つの畳み込みの中でも、BatchNorm を融合した後の重みの大きさは出力チャネルごとに大きく違います（YOLO26n では、最大のチャネルと最小のチャネルの差が畳み込みの中央値で 6 倍、最大で 142 倍）。重みをテンソルごとに 1 つのスケールで量子化すると、重みの小さいチャネルは 255 段階のごく一部しか使えません。全 10,340 チャネルのうち 12 % が 127 段階中 16 段階未満になり、クラスを出すヘッドの depthwise 畳み込みでは半分のチャネルが 3〜4 段階でした。出力チャネルごとのスケールなら、どのチャネルも全段階を使えます。

| 重みのスケール（ボードの 500 枚、mAP50-95） | 320 | 512 |
|---|---|---|
| テンソルごと | 29.41 | 35.79 |
| 出力チャネルごと（このアプリ） | 31.17 | 37.87 |

!!! note "コンパイラ 14.1 のとき"
    以前使っていたコンパイラ 14.1 は、出力チャネルごとのスケールのモデルをコンパイルはしますが、Edge TPU での計算結果が CPU と大きくずれ（クラスの出力で最大 187 段階）、存在しない物体が検出されました（以前の 3 区間の作りで 26.65、CPU では 30.94）。そのため 14.1 の間は重みをテンソルごとに量子化し、失われた精度の一部を [QAT](#qat) で取り戻していました。16.0 では Edge TPU の結果が CPU とほぼ一致します。

### 5. 後処理

YOLO26 のヘッドは、1 つの物体に 1 つの枠だけを出すように学習されています。NMS は不要で、確率の高い順に枠を取り出すだけです（[`Detector.detect`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L130)）。クラスの確率は uint8 のまましきい値と比べ、通過した位置だけを float にします。

Edge TPU コンパイラは、モデルの出力の順番を入れ替え、名前も消してしまいます。そこで `convert.py` が、各出力の形状・スケール・ゼロ点を JSON に記録し、実行時にはその 3 つの値で出力を探します（[`Detector.find`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L102)）。

量子化後の演算は `CONV_2D`、`DEPTHWISE_CONV_2D`、`LOGISTIC`、`MUL`、`ADD`、`CONCATENATION`、`MAX_POOL_2D`、`RESIZE_NEAREST_NEIGHBOR`、`PAD`、`QUANTIZE`（以上が区間）と `RESHAPE`、`TRANSPOSE`、`BATCH_MATMUL`、`SOFTMAX`（注意機構）で、392 個すべてが 1 つの Edge TPU サブグラフに割り当てられます。入力 480 では、重みの 3.27 MiB が Edge TPU の SRAM に載り、SRAM に入りきらない 21 KiB だけを推論のたびに転送します（320 では 3.08 MiB で、すべて SRAM に載ります）。

### 6. CPU で実行するとき {#cpu}

LiteRT は既定で XNNPACK を使いますが、XNNPACK の int8 `BATCH_MATMUL` では注意機構の計算がずれ、PC での mAP が 29.6 → 17.9 に落ちました（先頭 500 枚）。`--cpu` や PC での評価では、XNNPACK を使わずに実行します（[`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L91)）。その代わり CPU では遅くなり、ボードで 1 枚約 230 ms（入力 480）かかります。Edge TPU で実行する場合は関係ありません。

## 量子化を考慮した学習（QAT） {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) は、量子化で失われる精度を取り戻すための微調整です。任意の手順で、GPU のあるマシンで実行します。**既定の設定（入力 480、出力チャネルごとの重み）では効果がなかったため、このアプリは既定では使いません**（[結果](#qat-results)）。

- **量子化の模擬**: 順伝播の中で、TFLite コンバーターと同じ量子化（重みは出力チャネルごとの対称 int8、活性化はテンソルごとに min/max の範囲で 8 ビット、sigmoid の出力は 1/256 刻み）をかけます（[`QC`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L91)）。注意機構も、Edge TPU のモデルと同じく q、k、v、q・k、softmax（1/256 刻み）、その v との積を int8 にします（[`mix`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L225)）。逆伝播は量子化を素通しします。入力 480 で、学習前の模擬 int8 の mAP は 38.14 で、実際の int8 モデルの 38.16（同じ 500 枚）と一致します。
- **蒸留**: 元の float モデルのヘッドの出力（枠とクラスのスコア）を真似るように学習します。ラベルが要らないので、学習画像には COCO train2017（約 11.7 万枚）をアノテーションなしで使います。
- **出力**: 普通の float の重みです。量子化そのものは、学習なしの場合と同じく `convert.py` が行います。

### 手順

学習用のマシンに `src/` のスクリプトと、`prepare_data.py` が作った配列を置きます。学習中の経過表示に使う評価画像は先頭の 500 枚だけなので、ボード用の `board480_uint8.npy`（先頭 500 枚）を `val480_uint8.npy` として送ります。学習画像のダウンロードには、MobileNetV4 アプリの [fetch_coco.py](https://github.com/owhinata/coral-dev/blob/eaebfc0d73daf60e2e650100e589ab5c4654369e/apps/mobilenetv4/src/fetch_coco.py) を使います。

```bash
# PC から学習用マシンへ
scp apps/yolo26/src/{qat,model,coco,yolo26}.py apps/mobilenetv4/src/fetch_coco.py \
    apps/yolo26/requirements-qat.txt <host>:yolo26/
ssh <host> mkdir -p yolo26/data/annotations
scp build/yolo26/data/{calib480_uint8,val480_meta}.npy <host>:yolo26/data/
scp build/yolo26/data/board480_uint8.npy <host>:yolo26/data/val480_uint8.npy
scp build/yolo26/data/annotations/instances_val2017.json <host>:yolo26/data/annotations/

# 学習用マシンで（先に GPU 用の PyTorch と torchvision を入れておく）
cd yolo26
pip install -r requirements-qat.txt
python fetch_coco.py coco                       # COCO train2017, 18 GB
python qat.py --images coco --data data --size 480 --out qat.pt

# PC に戻して変換、コンパイル、デプロイ
scp <host>:yolo26/qat.pt build/yolo26/qat.pt
cmake -B build/yolo26 -S apps/yolo26 -DQAT_WEIGHTS=$PWD/build/yolo26/qat.pt
cmake --build build/yolo26
cmake --build build/yolo26 --target evaluate
cmake --build build/yolo26 --target deploy
```

`QAT_WEIGHTS` を指定すると、`yolo26n_480_qat.tflite`、`yolo26n_480_qat_edgetpu.tflite`、`yolo26n_480_qat.json` が追加でビルドされ、デプロイ、`evaluate`、`evaluate-board`、ctest（`detect-qat-edgetpu`）の対象になります。edgetpuvision の実行ターゲットも QAT 版を使います。

### 結果 {#qat-results}

Ryzen AI Max+ 395（Radeon 8060S、ROCm）で、既定の 3 エポック（5496 ステップ、バッチ 64）を入力 480 で学習すると、約 2.2 時間（毎秒約 41 枚）でした。PyTorch の入れ方は [MobileNetV4 のガイド](mobilenetv4.md#qat) の注記を参照してください。

| 時点 | 模擬量子化での mAP50-95（500 枚） |
|---|---|
| 学習前 | 37.90 |
| 1000 ステップ | 36.62 |
| 3000 ステップ | 37.95 |
| 5000 ステップ（最良、保存） | 38.16 |
| 5496 ステップ（終了） | 37.72 |

| 入力 480、出力チャネルごと | 全 4952 枚（PC） | 先頭 500 枚（PC） | 先頭 500 枚（Edge TPU） |
|---|---|---|---|
| 学習なし | 34.05 | 38.16 | 38.46 |
| QAT | 33.76 | 37.44 | 37.26 |

出力チャネルごとの量子化では、学習なしでも float との差が約 2 ポイントしかなく（先頭 500 枚で 40.14 と 38.16）、取り戻す余地が小さいうえ、学習の設定（学習率、損失の重み、学習中に更新する活性化の範囲）はテンソルごとの量子化のときに決めたものです。テンソルごとの量子化（入力 320）では、QAT で 29.41 → 30.33（Edge TPU、500 枚）と効果がありました。

## Edge TPU コンパイラ

[MobileNetV4 のアプリ](mobilenetv4.md#edge-tpu)と同じく、Ultralytics が再配布している 16.0 を使います。注意機構を Edge TPU に割り当てられるのも（[1](#split)）、出力チャネルごとの重みを正しく計算できるのも（[4](#per-channel)）、16.0 からです。上の「変換の内容」の 3 は、以前使っていた 14.1 の制約に合わせたものですが、16.0 でも必要です。

## 測定結果 {#results}

Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2、CPU の周波数は既定の `schedutil`）、入力 480×480、COCO val2017 での値です。

### 精度（mAP50-95）

| モデル | 全 4952 枚（PC） | 先頭 500 枚（PC） | 先頭 500 枚（Edge TPU） |
|---|---|---|---|
| YOLO26n（float、元のモデル） | 36.45 | 40.14 | — |
| YOLO26n（int8） | 34.05 | 38.16 | 38.46 |

- Ultralytics が公表している YOLO26n の mAP（40.9）は入力 640×640 での値です。
- 組み直した float モデル（区間 + 注意機構）の出力は、元のモデルと一致します（出力の差は最大 6e-5）。精度の低下はすべて量子化によるものです。
- Edge TPU と PC（同じ int8 モデルを CPU で実行）の mAP は 0.3 ポイント以内で一致します。

### 速度

| 項目 | Edge TPU (ms) | CPU (ms) |
|---|---|---|
| 推論 | 23.4 | 231.1 |
| 後処理 | 1.4 | 1.4 |
| 合計 | 24.8 | 232.5 |

`detect.py` で同じ画像を続けて処理したときの値です（1 回目を除く）。CPU は XNNPACK を使わない値です（[6. CPU で実行するとき](#cpu)）。

### 入力サイズ {#size}

入力サイズは `cmake -DSIZE=<値>` で選べます。別のサイズを作るときは、ビルドディレクトリを分けます。

```bash
cmake -B build/yolo26-320 -S apps/yolo26 -DSIZE=320
cmake --build build/yolo26-320
cmake --build build/yolo26-320 --target deploy      # ボードの ~/work/yolo26/ に yolo26n_320 を追加
```

| 入力 | 1 枚（Edge TPU） | 全 4952 枚（PC） | 先頭 500 枚（Edge TPU） | カメラ（表示なし） |
|---|---|---|---|---|
| 320 | 12.1 ms | 27.53 | 31.17 | 30 fps |
| 480（既定） | 24.8 ms | 34.05 | 38.46 | 30 fps |
| 512 | 29.6 ms | 34.76 | 37.87 | 29.4〜29.8 fps |

- どれも int8、出力チャネルごとの重み、学習なしの値で、モデル全体が 1 つの Edge TPU サブグラフに載ります。
- 512 は 1 枚 29.6 ms で、カメラの 1 フレーム（33.3 ms）に対して Python の残りの処理を含めると余裕がなく、ときどきフレームを落とします。480 は 512 より 0.7 ポイント低いだけで、30 fps に余裕を持って間に合うため、既定にしています。
- Ultralytics の書き出しでは 416 と 480 はコンパイルに失敗するとされていますが、このアプリの変換では 480 も問題なくコンパイルできます。
- 以前の既定の 320（テンソルごとの重みと QAT）は、PC で 27.11、Edge TPU で 30.33 でした。

## edgetpuvision で使う {#edgetpuvision}

[edgetpuvision](edgetpuvision.md) で、カメラの映像を YOLO26n で検出して HDMI やブラウザに表示します。edgetpuvision の SSD MobileNet V2 の代わりに、このアプリのモデルを使います。

```bash
cmake --build build/edgetpuvision --target deploy                # 先に edgetpuvision をボードへ
cmake --build build/yolo26 --target run-edgetpuvision            # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/yolo26 --target run-edgetpuvision-server     # ブラウザに配信: http://<ボードの IP>:4664/（Ctrl-C で停止）
cd build/yolo26 && ctest -R edgetpuvision                        # 表示なしで 10 秒間動かし、推論が行われたことを確認
```

- [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) を edgetpuvision の起動スクリプトから動かします（[edgetpuvision の外のアプリを動かす](edgetpuvision.md#external-app)）。edgetpuvision はフレームごとに、モデルの入力サイズに縮小した画像を [`render_gen`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py#L26) に渡します。`render_gen` は `yolo26.py` で検出し、SSD と同じオーバーレイで描画します。edgetpuvision 本体には手を入れていません。
- `run-edgetpuvision` 系のターゲットは、先にこのアプリの `deploy` を行います。edgetpuvision は別のプロジェクトなので、自動ではデプロイされません。
- モデルは、QAT 版を作った場合（`-DQAT_WEIGHTS=...`）は `yolo26n_480_qat`、それ以外は `yolo26n_480` です（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/CMakeLists.txt#L174-L191)）。
- `--threshold` の既定は 0.25 です。ラベルはモデルに合わせて内蔵しているので、`--labels` は要りません。ほかの引数は、起動スクリプトを直接呼んで渡します（[例](edgetpuvision.md#external-app)）。

| 実行方法 | 実測（1280x960） |
|---|---|
| 表示なし（`--displaymode none`、`ctest -R edgetpuvision` と同じ） | 推論 30 fps、CPU 約 70 % |
| `run-edgetpuvision-server` | 推論 30 fps、配信 30 fps（4 Mbps）、CPU 約 250 %（うち配信の色変換と x264 が約 175 %） |

1 枚の処理は約 25 ms で、カメラの 30 fps に間に合います。HDMI への表示（`--displaymode fullscreen`）は、HDMI を外した状態だったため未確認です。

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
    --model ~/work/yolo26/yolo26n_480 --line 0,0.5,1,0.5 --filter person,car --print'
```

| 引数 | 内容 |
|---|---|
| `--line X1,Y1,X2,Y2` | 数える線。カメラの映像の幅と高さに対する割合（既定: 中央の縦線 `0.5,0,0.5,1`。上の例は中央の横線） |
| `--filter` | 数えるクラス（カンマ区切り、既定: すべて） |
| `--threshold` | 追跡を始められる検出の信頼度（既定 0.25） |
| `--print` | 数えるたびに 1 行出力する |

- **追跡**（[tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py#L88)）: ByteTrack と同じ考え方の追跡を NumPy だけで書いたものです。物体ごとにカルマンフィルタ（等速度）で次の位置を予測し、枠の重なり（IoU）で検出と対応付けます。まず信頼度 0.25 以上の検出、次に 0.1〜0.25 の弱い検出の順に対応付けるので、一部が隠れて信頼度が下がった物体も追跡が途切れにくくなります。新しい追跡は、次のフレームでも対応が取れたときに番号を振ります。30 フレーム見失うと捨てます。
- **数え方**（[counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py#L21)）: 前のフレームから今のフレームへの物体の中心の移動が線と交われば、その物体を 1 回だけ数えます。横長の線を下向きに、縦長の線を右向きに横切れば IN、逆なら OUT です。Ultralytics の ObjectCounter（線の場合）と同じ規則です。
- **テスト**: Ultralytics が Solutions のテストに使っている 2 秒の動画（人が歩く様子、640x360）を、設定時にダウンロードしてボードに送ります（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/CMakeLists.txt#L47-L54)）。この動画では人が上下に歩くので、線を中央の横線（`--line 0,0.5,1,0.5`）にし、`--source` に指定して表示なしで動かし、人を数えたことを確認します（IN 2、OUT 2）。

| 実行方法 | 実測（1280x960、カメラ） |
|---|---|
| `run-counter-server` | 配信 30 fps、CPU 約 260 %（検出だけの `run-edgetpuvision-server` は約 250 %） |

追跡と数える処理で増える CPU は 10 ポイントほどです。

### 人を隠す {#blur}

[Ultralytics の ObjectBlurrer](https://docs.ultralytics.com/guides/object-blurring/) のように、カメラ映像に映った人をモザイクで隠して配信します。

```bash
cmake --build build/edgetpuvision --target deploy             # 先に edgetpuvision 本体を
cmake --build build/yolo26 --target run-blur-server           # ブラウザへ配信: http://<ボードの IP>:4664/（Ctrl-C で終了）
cd build/yolo26 && ctest -R blur                              # テスト用の動画の人を隠せることを確かめる
```

ほかのアプリと違い、モザイクは**エンコードする前の映像の画素**にかけます。edgetpuvision のアプリは、映像はそのまま配信し、枠を SVG にしてブラウザで重ねています。この方法で隠しても、元の映像はブラウザまで届いてしまいます。このアプリは隠した後の映像だけを送るので、隠した人はボードの外に出ません。

そのため、パイプラインは edgetpuvision を使わずに自前で組みます（[object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L96)）。edgetpuvision からは、ブラウザへの配信サーバー（`StreamingServer`）だけを、変更せずにライブラリとして使います。

```
カメラ → (古いフレームを捨てるキュー) → tee ─┬→ I420 に変換（元の大きさ） ─────────→ appsink "full"
                                              └→ GPU で縮小、RGB（モデルの入力の大きさ）→ appsink "small"
縮小したフレーム: Edge TPU で YOLO26n → 枠
同じタイムスタンプの元の大きさのフレーム: 枠の中をモザイクに → appsrc → x264 → ブラウザ / ファイル
```

- **同じフレームにかける**: 枠を検出したフレームそのものにモザイクをかけるので、動いている人からモザイクがずれません。フレームを捨てるのは tee の前だけにして、2 つの分岐に必ず同じフレームが届くようにしています。
- **2 つのスレッド**: Edge TPU での検出（[`_on_small`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L185)）と、モザイクとエンコーダーへの受け渡し（[`_mosaic_loop`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L221)）を別のスレッドで行い、前のフレームのモザイクと次のフレームの検出を重ねます。
- **モザイク**: 枠を上下左右に 5 % 広げ、枠の短い辺の 1/10（8 画素以上）の大きさのマスで塗ります（[`pixelate`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L61)）。隠すものがないフレームは、コピーせずにそのままエンコーダーへ渡します。
- **しきい値の既定は 0.1**: 人を見落とすほうが、余分なモザイクより困るためです。テスト用の動画（上から見た人の多い場面）では、1 フレームあたり 0.25 で 12 人、0.1 で 21 人を隠しました。それでも、遠くの小さな人や、人が重なった集まりは見落とします。

| オプション | 意味 |
|---|---|
| `--filter` | 隠すクラス（カンマ区切り、既定 `person`、`all` ですべて） |
| `--threshold` | 隠す検出のスコア（既定 0.1） |
| `--margin` | 枠を広げる割合（既定 0.05） |
| `--block` | モザイクのマスの大きさ（枠の短い辺に対する割合、既定 0.1） |
| `--output` | `main` のとき、結果を mp4 に書く |

`run-blur-server` 以外の使い方は、起動スクリプトを直接呼びます。`main` は表示も配信もせず、`--output` で結果をファイルに書きます（HDMI への表示はありません）。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/object_blurrer.py main \
    --model ~/work/yolo26/yolo26n_480 --source ~/work/yolo26/counter_demo.mp4 --output ~/work/yolo26/blur_result.mp4 --print'
```

- **テスト**（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/CMakeLists.txt#L266)）: 物体を数えるテストと同じ動画の人を隠し、ボードの `~/work/yolo26/blur_result.mp4` に書きます。全 62 フレームで、人を隠したことを確かめます。

| 実行方法（1280x960、カメラ） | 実測 |
|---|---|
| 表示なし（`main`、エンコードまで） | 入力 480: 29.7〜29.8 fps（検出 26.8 ms、モザイク 3.8 ms）、入力 320: 30 fps |
| `run-blur-server`、入力 480 | 配信 約 28 fps（隠すものなし）、約 26 fps（すべてのクラスを隠したとき）、CPU 約 240 % |
| `run-blur-server`、入力 320（`build/yolo26-320`） | 配信 30 fps（隠すものの有無によらず）、CPU 約 200〜220 % |

入力 480 では、1 フレームの検出（約 27 ms）がカメラの 1 フレーム（33.3 ms）に近く、配信は 30 fps に届きません。検出と映像が別々の edgetpuvision のアプリと違い、検出が間に合わないフレームは配信からも抜けるためです。30 fps が必要なら入力 320 を使います（[入力サイズ](#size)）。ただし 320 は、テスト用の動画で隠せた人が 480 の 6 割ほど（しきい値 0.1 で 1 フレームあたり 12 人）でした。

### 頭を顔のイラストに置き換える {#faces}

映像に映った人の頭を見つけて、顔のイラストを重ねて配信します。検出には[頭部検出モデル](#head)を使います。モデルはリポジトリに入っていないので、先に学習と変換を済ませて `build/yolo26/head/` に置きます。

```bash
cmake -B build/yolo26 -S apps/yolo26                          # build/yolo26/head/ のモデルを見つける
cmake --build build/edgetpuvision --target deploy             # 先に edgetpuvision 本体を
cmake --build build/yolo26 --target run-faces-server          # ブラウザへ配信: http://<ボードの IP>:4664/（Ctrl-C で終了）
cd build/yolo26 && ctest -R faces                             # テスト用の動画の頭に顔を重ねられることを確かめる
```

- **パイプライン**: [人を隠す](#blur)と同じものを使い、モザイクの代わりに顔を描きます（[head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py)、[`plan` と `paint`](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/object_blurrer.py#L230)）。エンコードする前の画素を書き換えるので、重ねた顔の下はボードの外に出ません。
- **同じ人には同じ顔**: 頭を追跡し、人ごとに顔を割り当てます（[`plan`](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py#L56)）。頭は小さく、少し動くだけで前後の枠が重ならなくなるため、追跡には 2 倍に広げた枠を使います。それでも追跡が切れると、途中で顔が変わります。
- **見失ったとき**: 最後に検出してから 5 フレームは、動きを予測した位置に顔を描き続けます。検出できない頭には顔が付きません。遠くの小さな頭は見落とすので、確実に隠したい用途には向きません。
- **イラスト**: 人 3 種類、ネコ、クマ、ロボットの 6 種類を、起動時に Pillow で描きます（[faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py)）。`python faces.py sheet.png` で一覧を画像にできます。

| オプション | 意味 |
|---|---|
| `--face` | 自分で用意した画像を使う（背景が透明な PNG、複数可）。透明でない部分が頭の枠に重なります |
| `--threshold` | 新しく顔を付ける検出のスコア（既定 0.25） |
| `--margin` | 頭の枠を広げる割合（既定 0.1） |
| `--hold` | 見失ってから顔を残すフレーム数（既定 5） |
| `--output` | `main` のとき、結果を mp4 に書く |

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/head_faces.py main_server \
    --model ~/work/yolo26/yolo26n-head_480 --face ~/work/yolo26/my_face.png'
```

`run-faces-server`（1280x960、カメラ、映った頭は 0〜2 人）の実測は、配信 約 28〜30 fps、検出 24 ms、顔の描画 7〜10 ms、CPU 約 280 % です。

### 運動の回数を数える {#gym}

[Ultralytics の AIGym](https://docs.ultralytics.com/guides/workouts-monitoring/) のように、姿勢推定で人の関節の位置を求め、腕立て伏せなどの回数を数えます。

```bash
cmake --build build/edgetpuvision --target deploy             # 先に edgetpuvision 本体を
cmake --build build/yolo26 --target run-gym                   # HDMI に全画面で表示（Ctrl-C で終了）
cmake --build build/yolo26 --target run-gym-server            # ブラウザへ配信: http://<ボードの IP>:4664/（Ctrl-C で終了）
cd build/yolo26 && ctest -R 'gym|pose'                        # テスト用の動画で回数を数える、サンプル画像で関節を求める
```

#### 姿勢推定モデル

姿勢推定には、Ultralytics の YOLO26n-pose（人だけを見つけ、それぞれの 17 個の関節の位置を出すモデル）を使います。ビルドで検出モデルと一緒に変換されます（`yolo26n-pose_480`）。

- **同じ変換**: ヘッドの手前までの層は検出モデルと同じなので、「[変換の内容](#split)」の仕組みをそのまま使います。ヘッドには関節の出力が加わります（[`QSplit.head`](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L242)）。
- **関節の出力**: 各ストライドで、関節の x・y（セルからのずれ、セル単位）と、見えている確率（sigmoid の後）を別々の出力にします。元のモデルは 1 つの畳み込みで 17 × (x, y, 見えている度合い) を交互に出しますが、値の範囲が違うものを 1 つのテンソルで量子化しないよう、畳み込みを 2 つに分けます（[model.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L189)）。
- **Edge TPU**: 注意機構も含めて全演算が 1 つの Edge TPU サブグラフに載り、重み 4.02 MiB がオンチップに収まります（オフチップ 21 KiB）。
- **実行**: `Detector` は、姿勢推定モデルでは人の枠と一緒に `Detector.keypoints`（人数 × 17 × (x, y, 見えている確率)）も求めます（[yolo26.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/yolo26.py#L166)）。`detect.py` に渡すと、骨格を描きます。

精度（COCO val2017、入力 480、mAP50-95。関節は OKS での値）:

| モデル | 人の枠（PC、4952 枚） | 関節（PC、4952 枚） | 人の枠（Edge TPU、500 枚） | 関節（Edge TPU、500 枚） |
|---|---|---|---|---|
| YOLO26n-pose（float） | 39.02 | 50.48 | — | — |
| YOLO26n-pose（int8） | 35.76 | 44.98 | 35.38 | 46.03 |

- 関節の精度は量子化で約 5.5 ポイント下がります。出力の丸め（1〜3 画素刻み）によるのはそのうち約 1 ポイントで（先頭 500 枚で確認）、残りはネットワーク内部の量子化によるものです。
- Ultralytics が公表している YOLO26n-pose の精度は、入力 640 での値です。
- 速度は 1 枚 26.3 ms（推論 24.9 ms、後処理 1.4 ms）で、検出モデル（24.8 ms）とほぼ同じです。

#### 回数の数え方

回数は Ultralytics の AIGym と同じ規則で数えます（[gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py#L24)）。

- 3 つの関節（既定は右の肩・肘・手首）がなす、真ん中の関節の角度を求めます。
- 角度が `--up_angle`（既定 145°）を超えると「up」になります。
- 「up」のあとで `--down_angle`（既定 90°）を下回ると 1 回と数え、「down」になります。
- 人ごとに数えるため、[物体を数える](#counter)と同じ追跡で人に番号を振ります。追跡は、どの検出と対応したかを覚えているので、その人の関節を取り出せます（[edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py#L70)）。

画面には、骨格（見えている確率 0.5 以上の関節）と、角度を測る 3 つの関節（マゼンタ）、真ん中の関節の横に番号・角度・回数・段階が出ます。

| オプション | 意味 |
|---|---|
| `--kpts` | 角度を測る 3 つの関節の番号（既定 `6,8,10`: 右の肩・肘・手首。左腕は `5,7,9`、膝は `11,13,15` など） |
| `--up_angle` / `--down_angle` | 「up」と 1 回の判定の角度（既定 145 / 90） |
| `--print` | 1 回数えるごとに 1 行出す |

- **テスト**（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/CMakeLists.txt#L310)）: Ultralytics が AIGym のテストに使っている 2 秒の動画（腕立て伏せ 1 回、横から撮影、640x360）を、設定時にダウンロードしてデプロイします。この動画で 1 回数えることを確かめます。Ultralytics の AIGym（PC、PyTorch）でも 1 回です。
- 関節の番号は、カメラに近い側の腕を選びます。この動画で奥側の左腕（`5,7,9`）を使うと、Ultralytics の AIGym でも角度がぶれて数えられません。

| 実行方法（1280x960、カメラ） | 実測 |
|---|---|
| 表示なし（`--displaymode none`） | CPU 約 70 % |
| `run-gym-server` | 配信 30 fps（4 Mbps）、CPU 約 220 % |

## 頭部検出モデルを学習する {#head}

Open Images V7 の「Human head」で、人の頭だけを見つける YOLO26n を学習する手順です。学習は GPU のあるマシンで、変換は PC で行います。学習済みの重みから作るモデルは AGPL-3.0 になるため、このリポジトリにはスクリプトだけを入れています。

- **データ**（[fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py)）: 頭の枠が 1 つ以上ある画像を、train 49,308 枚、validation 3,711 枚、test 11,253 枚ダウンロードします。ディスクは約 18 GB 使います。アノテーションは CC BY 4.0、画像は CC BY 2.0 と表示されています。
- **学習と QAT**（[train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh)）: COCO で学習済みの YOLO26n から、入力 480、60 エポックで学習し、続けて [QAT](#qat) を 3 エポック行います。QAT の重みは validation の 500 枚で選び、test は使いません。
- **評価用の配列**（[prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py)）: `prepare_data.py` と同じ形式なので、`convert.py`、`evaluate.py`、`board_eval.py` がそのまま使えます。

```bash
# PC から学習用マシンへ
scp apps/yolo26/src/{fetch_heads,prepare_heads,qat,model,coco,yolo26}.py apps/yolo26/src/train_head.sh \
    apps/yolo26/requirements-qat.txt <host>:yolo26/

# 学習用マシンで（先に GPU 用の PyTorch と torchvision を入れておく）
cd yolo26
pip install -r requirements-qat.txt
python fetch_heads.py heads                     # 約 18 GB
./train_head.sh heads out                       # out/head.pt, out/head_qat.pt
python prepare_heads.py heads data              # test の評価用と校正用の配列、約 8 GB

# PC に戻して変換、コンパイル、評価（先に「ビルド」を済ませておく）
mkdir -p build/yolo26/head
scp -r <host>:yolo26/out/head.pt <host>:yolo26/out/head_qat.pt <host>:yolo26/data build/yolo26/head/
cd build/yolo26/head
../venv/bin/python ../../../apps/yolo26/src/convert.py --weights head.pt --qat head_qat.pt \
    --calib data/calib480_uint8.npy --out yolo26n-head_480
../../../edgetpu/compiler/usr/bin/edgetpu_compiler -s -o . yolo26n-head_480.tflite
../venv/bin/python ../../../apps/yolo26/src/evaluate.py yolo26n-head_480 --data data

# ボードへ（build/yolo26/head/ のモデルも一緒に転送される）
cd ../../..
cmake -B build/yolo26 -S apps/yolo26
cmake --build build/yolo26 --target deploy
```

Open Images の test での精度（mAP50-95 / mAP50）と、ボードでの推論時間です。

| モデル | float（PC、11,253 枚） | int8（PC、11,253 枚） | Edge TPU（先頭 500 枚） | 推論時間 |
|---|---|---|---|---|
| YOLO26n、60 エポック | 47.38 / 76.50 | 40.97 / 70.64 | 40.05 / 71.36 | 22.1 ms |
| YOLO26n、60 エポック + QAT | — | **45.02 / 74.70** | **43.03 / 73.98** | 22.0 ms |

- COCO のモデルと違って量子化による低下が約 6.4 ポイントと大きく、QAT で約 2.4 ポイントまで縮みました。
- 全演算が Edge TPU に載ります。
- クラスは 1 つ（番号 0 = head）ですが、`detect.py` などは COCO のクラス名を使うため、`person` と表示されます。

## 制限

- 動作を確認した入力サイズは 320×320、480×480、512×512 です。
- 対象は検出モデルの YOLO26n だけです。セグメンテーションや姿勢推定のモデル、s 以上の大きさは試していません。
- Edge TPU と CPU の出力はわずかに違います。mAP の差は 0.3 ポイント以内です。
- COCO のモデルでは、入力 480 と出力チャネルごとの重みのとき、QAT の効果がありませんでした（[結果](#qat-results)）。[頭部検出モデル](#head)では効果がありました。
- バックボーンを MobileNetV4 Conv-S に替える実験は、この YOLO26n に及ばず打ち切りました（[記録](../technical/yolo26_mnv4.md)）。
