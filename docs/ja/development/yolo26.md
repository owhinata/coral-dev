# YOLO26n

[Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/) の最小モデル YOLO26n を Edge TPU で実行するためのアプリです。学習済みモデルを PC 上で 1 つの int8 TFLite モデルに変換し、Edge TPU 用にコンパイルしてボードへ転送します。

YOLO26n には注意機構（attention）が 2 か所あります。Edge TPU コンパイラー 16.0 は、注意機構の演算（行列積と softmax）も Edge TPU に割り当てるので、注意機構を含むモデル全体が Edge TPU で実行されます。測定では、既定の入力サイズ 480 × 480 で、検出処理時間（Edge TPU の推論と Python での後処理の合計）が 1 枚あたり約 25 ms でした。この時間は、カメラ映像（30 fps）の 1 フレームの時間（33.3 ms）に収まります（[測定結果](#results)）。

!!! warning "ライセンス"
    Ultralytics のコードと学習済みの重みは AGPL-3.0 です。変換したモデルにも同じライセンスが適用されるため、このリポジトリには変換済みのモデルを含めていません。モデルは、ビルドディレクトリの中にだけ生成されます。

## 構成

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt) | 環境の作成、データの取得、変換、コンパイル、デプロイ、ctest |
| [requirements.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements.txt) | PC 側の変換環境（PyTorch、Ultralytics、TensorFlow） |
| [src/model.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py) | モデルの再構成（畳み込みだけの区間 + 注意機構）と、擬似量子化 |
| [src/onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py) | ONNX → TensorFlow の変換（畳み込みだけのグラフ用） |
| [src/convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py) | 学習済みモデル → 1 つの int8 TFLite モデル（注意機構を含む） |
| [src/prepare_data.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/prepare_data.py) | COCO → キャリブレーション（量子化の数値範囲を決める処理）用と評価用の配列 |
| [src/yolo26.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py) | 実行部（モデルの実行と後処理）。ボードと PC の両方で使用 |
| [src/detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/detect.py) | ボード上で、画像 1 枚から物体を検出 |
| [src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) | [edgetpuvision](edgetpuvision.md) でカメラの映像から物体を検出するアプリ |
| [src/edgetpuvision_counter.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_counter.py) / [tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py) / [counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py) | 線を横切った物体を数えるアプリ（[物体を数える](#counter)） |
| [src/object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py) | 映像の中の人をモザイクで隠して配信するアプリ（[人を隠す](#blur)） |
| [src/head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py) / [faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py) | 頭を顔のイラストに置き換えて配信するアプリ（[頭を顔のイラストに置き換える](#faces)） |
| [src/edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py) / [gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py) | 姿勢推定で運動の回数を数えるアプリ（[運動の回数を数える](#gym)） |
| [src/board_eval.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/board_eval.py) | ボード上で、評価用の画像すべてに対して検出を実行 |
| [src/evaluate.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/evaluate.py) / [coco.py](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/src/coco.py) | mAP の測定（PC） |
| [src/qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) | 量子化対応学習（QAT）。GPU のあるマシンで実行（任意） |
| [src/fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py) / [prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py) / [train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh) | 頭部検出モデルのデータの取得と学習（[頭部検出モデルを学習する](#head)、任意） |
| [requirements-qat.txt](https://github.com/owhinata/coral-dev/blob/cffa9a766ecdbe9781abe4306293d7e8da0c8737/apps/yolo26/requirements-qat.txt) | QAT 用の学習環境 |

## 前提条件

- x86-64 の Linux の PC。Edge TPU コンパイラーは amd64 向けのバイナリで、CMake の設定時と変換時に PC 上で実行されます
- CMake 3.19 以上、Python 3.12、git、curl、unzip
- インターネット接続。初回のビルドで、PyTorch / TensorFlow（数 GB）、COCO 2017 の一部（1.5 GB）、アノテーション（250 MB）、YOLO26n の重みをダウンロードします
- ボードに `~/.litert`（`ai-edge-litert` + PyCoral）がインストールされていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) 参照）

このアプリは、モデルの変換を PC の Python で行います。そのため、`coral` コマンド（[アプリのビルド環境](../setup/getting_started.md#cross-compiler)）を使わずに、PC の `cmake` で設定してビルドします。`deploy`、`run`、ctest は、PC から mdt の SSH 鍵でボードに接続します。このページのコマンドのうち、`coral` で始まるもの（[edgetpuvision](edgetpuvision.md) のデプロイ）は、コンテナの中で実行します（シェルごとに 1 回、`source apps/coral.sh` を実行しておきます）。

変換に GPU は不要で、PC の CPU で数分かかります（GPU が必要なのは、任意の [QAT](#qat) だけです）。

## ビルド

```bash
cmake -B build/yolo26 -S apps/yolo26
cmake --build build/yolo26                    # 環境の作成、データの取得、変換、コンパイル
cmake --build build/yolo26 --target evaluate  # PC で mAP を測定（4952 枚、数分）
```

`build/yolo26/` に、次のファイルが生成されます。

- `yolo26n_480.tflite` — int8 モデル（CPU 用）
- `yolo26n_480_edgetpu.tflite` — Edge TPU 用のモデル
- `yolo26n_480.json` — 出力テンソルの対応表
- `yolo26n-pose_480.tflite`、`yolo26n-pose_480_edgetpu.tflite`、`yolo26n-pose_480.json` — 姿勢推定モデル YOLO26n-pose（[運動の回数を数える](#gym)）

入力サイズは、`cmake -DSIZE=<値>` で変更できます（32 の倍数）。既定は 480 で、320 と 512 でも動作を確認済みです（[入力サイズ](#size)）。

## デプロイと実行

```bash
cmake --build build/yolo26 --target deploy    # モデルとスクリプトをボードへ転送
cmake --build build/yolo26 --target run       # サンプル画像に対して Edge TPU で検出を実行
cd build/yolo26 && ctest -V                   # Edge TPU と CPU で検出を実行
```

ctest は、最初にテスト `deploy`（`deploy` ターゲットの実行）でファイルを転送してから、各テストを実行します。各テストは、出力のほかに、コマンドの終了ステータスが 0 であることも確認します。

`run` の出力例です。1 回目は、重みを Edge TPU に書き込む時間が加わるため、遅くなります。各行の先頭の値は検出処理時間（推論 + 後処理）で、括弧内はその内訳です（`inference` が推論、`decode` が後処理）。

```
36.2 ms  (inference 34.3, decode 1.8)
24.8 ms  (inference 23.3, decode 1.5)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
24.8 ms  (inference 23.4, decode 1.4)
person: 0.97 [1, 16, 512, 598]
tie: 0.31 [218, 409, 300, 533]
```

検出結果を描画した画像が、ボードの `~/work/yolo26/result.jpg` に保存されます。別の画像で試す場合は、ボード上で次のように実行します。`--cpu` を指定すると、int8 モデルを CPU で実行します（[CPU で実行するとき](#cpu)）。

```bash
cd ~/work/yolo26
~/.litert/bin/python detect.py --model yolo26n_480 --input <画像> --output result.jpg
```

自分のプログラムから使う場合は、[`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L74) を使います。

```python
from PIL import Image
from yolo26 import Detector, letterbox

det = Detector('yolo26n_480')                    # Edge TPU。CPU なら edgetpu=False
image, scale, pad_x, pad_y = letterbox(Image.open('input.jpg'), det.size)
for x1, y1, x2, y2, score, cls in det.detect(image, conf=0.25):
    ...                                          # 座標はモデル入力（480 × 480）の画素
```

### ボード上の精度

評価用の画像（500 枚、約 150 MB）をボードへ転送し、ボードが出力した検出結果を PC で評価します。ボードに `pycocotools` をインストールする必要はありません。

```bash
cmake --build build/yolo26 --target deploy-eval
cmake --build build/yolo26 --target evaluate-board
```

## 変換の内容

### 1. 注意機構の前後で区間に分ける {#split}

YOLO26n は、ストライド 32 の特徴マップ（入力 480 なら 15 × 15）に対して、自己注意を 2 回（10 層目と 22 層目）使います。このアプリは、モデルを注意機構の前後で 3 つの区間に分けます。各区間は、畳み込みだけのグラフとして TensorFlow に変換します（2 と 3）。注意機構は TensorFlow で直接記述し、最後に全体を 1 つのモデルに結合します（[`QSplit`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L152)、[convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L91)）。

```
区間 A  : 画像 → f4, f6, a10, b10, q10, k10, v10, pev10
注意機構: s10 = v10 × softmax(q10・k10) + pev10
区間 B  : f4, f6, a10, b10, s10 → box8, cls8, box16, cls16, cc22, bn22, q22, k22, v22, pev22
注意機構: s22 = v22 × softmax(q22・k22) + pev22
区間 C  : cc22, bn22, s22 → box32, cls32
```

- `q`、`k`、`v` は各位置の query、key、value で、`pev` は位置の項です。注意機構の対象は、225 位置（入力 480 の場合）× 2 ヘッドです。
- 注意機構は、`RESHAPE`、`TRANSPOSE`、`BATCH_MATMUL`、`SOFTMAX` だけで記述します（[`attention`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L47)）。コンパイラー 16.0 は、これらをすべて Edge TPU に割り当てます。
- 元のモデルは、1 つの畳み込みで `q`、`k`、`v` をまとめて出力し、その出力をスライスして分けます。このアプリは、スライスの代わりに、`q`、`k`、`v` をそれぞれ別の畳み込みで出力します（2 と同じ方法、[`tpu_parts`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L280)）。注意機構のスケール 1/√d は、`q` の畳み込みの重みに含めます。
- `box*` / `cls*` は、ストライド 8、16、32 のヘッドの出力です。`box*` は検出枠（バウンディングボックス）の 4 辺までの距離、`cls*` は 80 クラスの信頼度スコアです。
- 入力 320 での測定では、学習なしで注意機構を取り除くと、float の mAP が 29.6 から 18.6 に下がりました。そのため、注意機構は残す必要があります。

!!! note "以前の実装（コンパイラー 14.1）"
    コンパイラー 14.1 は注意機構を Edge TPU に割り当てられず、モデル全体をコンパイルすると内部エラーで失敗しました。そのため、以前の実装では、3 つの区間を別々の Edge TPU モデルにし、注意機構を LiteRT を使ってボードの CPU で計算していました。この実装の検出処理時間は 1 枚あたり約 17 ms（区間 3 つで 14.5 ms、注意機構 1.3 ms、後処理 1.5 ms）で、1 つのモデルにした実装では約 12 ms になりました（どちらも入力 320 での値）。入力 512 では、CPU での注意機構の計算だけで 6.5 ms かかっていました。

### 2. テンソルのスライスを畳み込みに置き換える

元のモデルは、畳み込みの出力をチャネル方向に 2 つに分割する処理（`chunk` / `split`）を多用します。この処理は、TFLite では `STRIDED_SLICE` や `SPLIT` に変換され、Edge TPU への割り当てを妨げます。このアプリは、分割の前の畳み込みを、「前半のチャネルだけを出力する畳み込み」と「後半のチャネルだけを出力する畳み込み」の 2 つに分けています（[`part`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L115)）。計算結果は変わりません。

### 3. ONNX から TensorFlow へ独自の変換器で変換する

[onnx2tf](https://github.com/PINTO0309/onnx2tf) で変換すると、連結（concat）の前後に `TRANSPOSE` が挿入されます。Edge TPU コンパイラー（14.1 と 16.0 のどちらも）は、最初の `TRANSPOSE` より後の演算を CPU に割り当てます。区間で使われる演算は 9 種類だけなので、すべてのテンソルを最初から NHWC で構築する小さな変換器を実装しました（[onnx_tf.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/onnx_tf.py)）。この変換器で変換した区間には、`TRANSPOSE` が 1 つも含まれません。注意機構は ONNX を経由せずに TensorFlow で記述するので、この変換器が扱うのは畳み込みの区間だけです。

Ultralytics のエクスポート（`yolo export format=edgetpu`、onnx2tf を使用）でも、入力 320 と 512 では注意機構まで Edge TPU に割り当てられます。ただし、畳み込みが 350 個（このアプリは 107 個）に増え、`STRIDED_SLICE` なども含まれます。このため、ボードでの推論時間は、320 で 27.3 ms、512 で 64.7 ms でした（このアプリは 10.5 ms と 27.7 ms）。

アップサンプリングには `tf.compat.v1.image.resize_nearest_neighbor` を使います。`tf.image.resize` が生成する `RESIZE_NEAREST_NEIGHBOR` は演算のバージョンが新しく、コンパイラー 14.1 がコンパイルを拒否したためです。

### 4. 重みを出力チャネル単位で量子化する {#per-channel}

TFLite コンバーターの既定の動作と同じく、畳み込みの重みは、出力チャネルごとに別のスケールで量子化します（[convert.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/convert.py#L106-L111)）。

1 つの畳み込みの中でも、BatchNorm を融合した後の重みの絶対値は、出力チャネルごとに大きく異なります（YOLO26n では、絶対値が最大のチャネルと最小のチャネルの比が、畳み込みの中央値で 6 倍、最大で 142 倍）。重みをテンソルごとに 1 つのスケールで量子化すると、重みの小さいチャネルは 255 段階のごく一部しか使えません。全 10,340 チャネルのうち 12 % が 127 段階中 16 段階未満になり、クラスを出力するヘッドの depthwise 畳み込みでは、半分のチャネルが 3〜4 段階でした。出力チャネルごとのスケールなら、どのチャネルもすべての段階を使えます。

次の表は、ボード上の Edge TPU で、評価用の 500 枚に対して測定した mAP50-95 です。

| 重みのスケール | 入力 320 の mAP50-95（%） | 入力 512 の mAP50-95（%） |
|---|---|---|
| テンソルごと | 29.41 | 35.79 |
| 出力チャネルごと（このアプリ） | 31.17 | 37.87 |

!!! note "コンパイラー 14.1 の場合"
    以前使っていたコンパイラー 14.1 は、出力チャネルごとのスケールのモデルをコンパイルできます。しかし、Edge TPU での計算結果が CPU と大きく異なり（クラスの出力で最大 187 段階）、存在しない物体が検出されました（mAP50-95 は、以前の 3 区間の実装で 26.65、CPU では 30.94）。そのため、14.1 を使っていた間は、重みをテンソルごとに量子化し、低下した精度の一部を [QAT](#qat) で回復していました。16.0 では、Edge TPU の結果が CPU とほぼ一致します。

### 5. 後処理

YOLO26 のヘッドは、1 つの物体に 1 つの検出枠だけを出力するように学習されています。NMS は不要で、後処理はスコアの高い順に検出枠を選ぶだけです（[`Detector.detect`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L130)）。クラスのスコアは、uint8 のままスコアのしきい値と比較し、しきい値以上の位置だけを float に変換します。

Edge TPU コンパイラーは、モデルの出力の順序を入れ替え、出力の名前も削除します。そのため、`convert.py` が各出力の形状、スケール、ゼロ点を JSON に記録し、実行時にはその 3 つの値で出力を特定します（[`Detector.find`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L102)）。

量子化後の演算は、`CONV_2D`、`DEPTHWISE_CONV_2D`、`LOGISTIC`、`MUL`、`ADD`、`CONCATENATION`、`MAX_POOL_2D`、`RESIZE_NEAREST_NEIGHBOR`、`PAD`、`QUANTIZE`（以上が区間）と、`RESHAPE`、`TRANSPOSE`、`BATCH_MATMUL`、`SOFTMAX`（注意機構）です。392 個すべてが、1 つの Edge TPU サブグラフに割り当てられます。入力 480 では、重みのうち 3.27 MiB が Edge TPU の SRAM にキャッシュとして格納され、SRAM に収まらない 21 KiB だけが推論のたびに転送されます（入力 320 では 3.08 MiB で、すべてが SRAM に格納されます）。

### 6. CPU で実行するとき {#cpu}

LiteRT は既定で XNNPACK を使います。しかし、XNNPACK の int8 `BATCH_MATMUL` は注意機構を正しく計算できず、PC での mAP が 29.6 から 17.9 に下がりました（先頭 500 枚）。そのため、`--cpu` を指定したときと PC での評価では、XNNPACK を使わずに実行します（[`Detector`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/yolo26.py#L91)）。XNNPACK を使わないので CPU での実行は遅く、測定では、ボードでの検出処理時間が 1 枚あたり約 230 ms でした（入力 480）。Edge TPU で実行する場合には影響しません。

## 量子化対応学習（QAT） {#qat}

[qat.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/qat.py) は、量子化による精度の低下を回復するためのファインチューニングを行います。任意の手順で、GPU のあるマシンで実行します。**既定の設定（入力 480、出力チャネルごとの重み）では効果がなかったため、このアプリは既定では QAT を使いません**（[結果](#qat-results)）。

- **擬似量子化**: 順伝播の中で、TFLite コンバーターと同じ量子化を適用します（重みは出力チャネルごとの対称 int8、活性化はテンソルごとに min/max の範囲で 8 ビット、sigmoid の出力は 1/256 刻み、[`QC`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L91)）。注意機構も、Edge TPU のモデルと同じく、q、k、v、q・k、softmax（1/256 刻み）、softmax と v の積を int8 にします（[`mix`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/model.py#L225)）。逆伝播では、量子化を通さずに勾配をそのまま伝えます（straight-through estimator）。入力 480 で、擬似量子化を適用した学習前のモデルの mAP は 38.14 で、実際の int8 モデルの 38.16（同じ 500 枚）とほぼ一致しました。
- **蒸留**: 元の float モデルのヘッドの出力（検出枠とクラスのスコア）を再現するように学習します。ラベルが不要なので、学習画像には COCO train2017（約 11.7 万枚）を、アノテーションなしで使います。
- **出力**: 通常の float の重みです。量子化は、学習なしの場合と同じく `convert.py` が行います。

### 手順

学習用のマシンに、`src/` のスクリプトと、`prepare_data.py` が生成した配列をコピーします。学習中の経過表示に使う評価画像は先頭の 500 枚だけなので、ボード用の `board480_uint8.npy`（先頭 500 枚）を `val480_uint8.npy` という名前で転送します。学習画像のダウンロードには、MobileNetV4 アプリの [fetch_coco.py](https://github.com/owhinata/coral-dev/blob/eaebfc0d73daf60e2e650100e589ab5c4654369e/apps/mobilenetv4/src/fetch_coco.py) を使います。

```bash
# PC から学習用マシンへ
scp apps/yolo26/src/{qat,model,coco,yolo26}.py apps/mobilenetv4/src/fetch_coco.py \
    apps/yolo26/requirements-qat.txt <host>:yolo26/
ssh <host> mkdir -p yolo26/data/annotations
scp build/yolo26/data/{calib480_uint8,val480_meta}.npy <host>:yolo26/data/
scp build/yolo26/data/board480_uint8.npy <host>:yolo26/data/val480_uint8.npy
scp build/yolo26/data/annotations/instances_val2017.json <host>:yolo26/data/annotations/

# 学習用マシンで（先に GPU 用の PyTorch と torchvision をインストールしておく）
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

`QAT_WEIGHTS` を指定すると、`yolo26n_480_qat.tflite`、`yolo26n_480_qat_edgetpu.tflite`、`yolo26n_480_qat.json` が追加でビルドされ、デプロイ、`evaluate`、`evaluate-board`、ctest（`detect-qat-edgetpu`）の対象になります。edgetpuvision の実行ターゲットも、QAT 版のモデルを使います。

### 結果 {#qat-results}

Ryzen AI Max+ 395（Radeon 8060S、ROCm）で、既定の 3 エポック（5496 ステップ、バッチ 64）を入力 480 で学習したところ、約 2.2 時間（毎秒約 41 枚）かかりました。PyTorch のインストール方法は、[MobileNetV4 のガイド](mobilenetv4.md#qat) の注記を参照してください。

| 時点 | 擬似量子化を適用したモデルの mAP50-95（%、500 枚） |
|---|---|
| 学習前 | 37.90 |
| 1000 ステップ | 36.62 |
| 3000 ステップ | 37.95 |
| 5000 ステップ（最良、保存） | 38.16 |
| 5496 ステップ（終了） | 37.72 |

次の表は、入力 480、出力チャネルごとの量子化での比較です。

| 学習 | 全 4952 枚（PC）の mAP50-95（%） | 先頭 500 枚（PC）の mAP50-95（%） | 先頭 500 枚（Edge TPU）の mAP50-95（%） |
|---|---|---|---|
| 学習なし | 34.05 | 38.16 | 38.46 |
| QAT | 33.76 | 37.44 | 37.26 |

出力チャネルごとの量子化では、学習なしでも float との差が約 2 ポイントしかなく（先頭 500 枚で 40.14 と 38.16）、回復できる余地が小さくなります。また、学習の設定（学習率、損失の重み、学習中に更新する活性化の範囲）は、テンソルごとの量子化のときに決めたものです。テンソルごとの量子化（入力 320）では、QAT によって mAP が 29.41 から 30.33 に上がり（Edge TPU、500 枚）、効果がありました。

## Edge TPU コンパイラー

[MobileNetV4 のアプリ](mobilenetv4.md#edge-tpu)と同じく、Ultralytics が再配布している 16.0 を使います。注意機構を Edge TPU に割り当てること（[1](#split)）と、出力チャネルごとの重みを正しく計算すること（[4](#per-channel)）は、16.0 で可能になりました。上の「変換の内容」の 3 は、以前使っていた 14.1 の制約に合わせたものですが、16.0 でも必要です。

## 測定結果 {#results}

測定条件は、Coral Dev Board（Debian 13、カーネル 7.3、LiteRT 2.4.2、CPU の周波数ガバナーは既定の `schedutil`）、入力サイズ 480 × 480、COCO val2017 です。

### 精度（mAP50-95）

| モデル | 全 4952 枚（PC）の mAP50-95（%） | 先頭 500 枚（PC）の mAP50-95（%） | 先頭 500 枚（Edge TPU）の mAP50-95（%） |
|---|---|---|---|
| YOLO26n（float、元のモデル） | 36.45 | 40.14 | — |
| YOLO26n（int8） | 34.05 | 38.16 | 38.46 |

- Ultralytics が公表している YOLO26n の mAP（40.9）は、入力 640 × 640 での値です。
- 再構成した float モデル（区間 + 注意機構）の出力は、元のモデルと一致します（出力の差は最大 6e-5）。精度の低下は、すべて量子化によるものです。
- Edge TPU と PC（同じ int8 モデルを CPU で実行）の mAP の差は、0.3 ポイント以内でした。

### 処理時間 { #speed }

| 項目 | Edge TPU（ms） | CPU（ms） |
|---|---|---|
| 推論 | 23.4 | 231.1 |
| 後処理 | 1.4 | 1.4 |
| 合計 | 24.8 | 232.5 |

`detect.py` で同じ画像を連続して処理したときの、1 枚あたりの値です（1 回目を除く）。「推論」は、入力テンソルの設定、モデルの実行（`invoke()`）、出力テンソルの取得にかかる時間です。「後処理」は、検出枠のデコードにかかる時間です。「合計」は検出処理時間（推論 + 後処理）で、前処理（レターボックス）は含みません。CPU の値は、XNNPACK を使わずに実行したときの値です（[6. CPU で実行するとき](#cpu)）。

### 入力サイズ {#size}

入力サイズは、`cmake -DSIZE=<値>` で選択できます。別のサイズのモデルをビルドするときは、ビルドディレクトリを分けます。

```bash
cmake -B build/yolo26-320 -S apps/yolo26 -DSIZE=320
cmake --build build/yolo26-320
cmake --build build/yolo26-320 --target deploy      # ボードの ~/work/yolo26/ に yolo26n_320 を追加
```

| 入力サイズ | 1 枚あたりの検出処理時間（Edge TPU） | 全 4952 枚（PC）の mAP50-95（%） | 先頭 500 枚（Edge TPU）の mAP50-95（%） | カメラ映像でのフレームレート（表示なし） |
|---|---|---|---|---|
| 320 | 12.1 ms | 27.53 | 31.17 | 30 fps |
| 480（既定） | 24.8 ms | 34.05 | 38.46 | 30 fps |
| 512 | 29.6 ms | 34.76 | 37.87 | 29.4〜29.8 fps |

- どの値も、int8、出力チャネルごとの重み、学習なしのモデルのものです。どの入力サイズでも、モデル全体が 1 つの Edge TPU サブグラフに割り当てられます。
- 入力 512 では、検出処理時間が 1 枚あたり 29.6 ms でした。Python のほかの処理を加えると、カメラ（30 fps）の 1 フレームの時間（33.3 ms）に対する余裕がなく、ときどきフレームドロップが発生しました（カメラ映像でのフレームレートは 29.4〜29.8 fps）。入力 480 の mAP50-95（全 4952 枚、PC）は 512 より 0.7 ポイント低いだけで、検出処理時間（24.8 ms）が 1 フレームの時間に余裕を持って収まるため、480 を既定にしています。
- Ultralytics のエクスポートは、入力 416 と 480 ではコンパイルに失敗するとされています。このアプリの変換では、480 も問題なくコンパイルできます。
- 以前の既定（入力 320、テンソルごとの重み、QAT）の mAP50-95 は、PC で 27.11、Edge TPU で 30.33 でした。

## edgetpuvision で使う {#edgetpuvision}

[edgetpuvision](edgetpuvision.md) を使い、カメラの映像に対して YOLO26n で物体検出を実行し、結果を HDMI またはブラウザーに表示します。edgetpuvision の SSD MobileNet V2 の代わりに、このアプリのモデルを使います。

```bash
coral cmake --build build/edgetpuvision --target deploy          # 先に edgetpuvision をボードへデプロイ
cmake --build build/yolo26 --target run-edgetpuvision            # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/yolo26 --target run-edgetpuvision-server     # ブラウザーに配信: http://<ボードの IP>:4664/（Ctrl-C で停止）
cd build/yolo26 && ctest -R edgetpuvision                        # 表示なしで 10 秒間実行し、推論が行われたことを確認
```

- edgetpuvision の起動スクリプトが、[src/edgetpuvision_detect.py](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py) を実行します（[edgetpuvision の外のアプリを実行する](edgetpuvision.md#external-app)）。edgetpuvision は、フレームごとに、モデルの入力サイズに縮小した画像を [`render_gen`](https://github.com/owhinata/coral-dev/blob/8141f0d32cbfea0399f725fe45f0d9419b4a5a3e/apps/yolo26/src/edgetpuvision_detect.py#L26) に渡します。`render_gen` は、`yolo26.py` で検出を実行し、SSD と同じオーバーレイで結果を描画します。edgetpuvision 本体は変更していません。
- `run-edgetpuvision` で始まるターゲットは、先にこのアプリの `deploy` を実行します。edgetpuvision は別のプロジェクトなので、自動ではデプロイされません。
- 使うモデルは、QAT 版をビルドした場合（`-DQAT_WEIGHTS=...`）は `yolo26n_480_qat`、それ以外は `yolo26n_480` です（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L201-L208)）。
- `--threshold`（スコアのしきい値）の既定は 0.25 です。ラベルはモデルに合わせてスクリプトに組み込んであるので、`--labels` は不要です。ほかの引数を指定するときは、起動スクリプトを直接呼び出します（[例](edgetpuvision.md#external-app)）。

| 実行方法 | 測定値（1280 × 960） |
|---|---|
| 表示なし（`--displaymode none`、`ctest -R edgetpuvision` と同じ） | 検出処理 30 fps、CPU 約 70 % |
| `run-edgetpuvision-server` | 検出処理 30 fps、配信 30 fps（4 Mbit/s）、CPU 約 250 %（うち、配信のための色変換と x264 が約 175 %） |

検出処理時間は 1 フレームあたり約 25 ms で、カメラ（30 fps）の 1 フレームの時間（33.3 ms）に収まります。測定時は HDMI を接続していなかったため、HDMI への表示（`--displaymode fullscreen`）は未確認です。

### 物体を数える {#counter}

[Ultralytics の ObjectCounter](https://docs.ultralytics.com/guides/object-counting/) と同じように、カメラの映像の中で線を横切った物体を数えます。検出した物体をトラッキングし、同じ物体には同じトラック ID を割り当て続けます。

```bash
coral cmake --build build/edgetpuvision --target deploy       # 先に edgetpuvision をボードへデプロイ
cmake --build build/yolo26 --target run-counter               # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/yolo26 --target run-counter-server        # ブラウザーに配信: http://<ボードの IP>:4664/（Ctrl-C で停止）
cd build/yolo26 && ctest -R counter                           # テスト用の動画で、物体を数えられることを確認
```

画面には、カウント用の線（黄色）、トラッキング中の物体の検出枠とトラック ID、直近の軌跡、IN と OUT の数（クラスごとの数も）が表示されます。線や数えるクラスを変えるときは、起動スクリプトを直接呼び出します。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_counter.py main_server \
    --model ~/work/yolo26/yolo26n_480 --line 0,0.5,1,0.5 --filter person,car --print'
```

| オプション | 内容 |
|---|---|
| `--line X1,Y1,X2,Y2` | カウント用の線。カメラの映像の幅と高さに対する割合で指定する（既定: 中央の縦線 `0.5,0,0.5,1`。上の例は中央の横線） |
| `--filter` | 数えるクラス（カンマ区切り、既定: すべて） |
| `--threshold` | 新しいトラックを開始できる検出のスコア（既定 0.25） |
| `--print` | 数えるたびに 1 行出力する |

- **トラッキング**（[tracker.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/tracker.py#L88)）: ByteTrack と同じ方式のトラッキングを、NumPy だけで実装したものです。物体ごとに、カルマンフィルター（等速度モデル）で次の位置を予測し、検出枠の重なり（IoU）で検出と対応付けます。最初にスコア 0.25 以上の検出を、次に 0.1〜0.25 のスコアの低い検出を対応付けます。そのため、一部が隠れてスコアが下がった物体でも、トラッキングが途切れにくくなります。新しいトラックには、次のフレームでも検出と対応付けられたときに、トラック ID を割り当てます。30 フレームを超えて検出と対応付けられなかったトラックは、削除します。
- **数え方**（[counter.py](https://github.com/owhinata/coral-dev/blob/e491955db955ba5e6a442558db33b5ae5f87c81d/apps/yolo26/src/counter.py#L21)）: 前のフレームから現在のフレームへの物体の中心の移動が線と交差したとき、その物体を 1 回だけ数えます。横長の線を下向きに、または縦長の線を右向きに横切ったときは IN、逆向きのときは OUT です。Ultralytics の ObjectCounter（線の場合）と同じ規則です。
- **テスト**: Ultralytics が Solutions のテストに使っている 2 秒の動画（人が歩く様子、640 × 360）を、CMake の設定時にダウンロードし、ボードへ転送します（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L50-L57)）。この動画では人が画面の上下方向に歩くので、テストでは線を中央の横線（`--line 0,0.5,1,0.5`）にします。動画を `--source` に指定して表示なしで実行し、人を数えたことを確認します。実行結果は、IN 2、OUT 2 でした。

| 実行方法 | 測定値（1280 × 960、カメラ） |
|---|---|
| `run-counter-server` | 配信 30 fps、CPU 約 260 %（検出だけの `run-edgetpuvision-server` は約 250 %） |

トラッキングとカウントの処理による CPU 使用率の増加は、約 10 ポイントでした。

### 人を隠す {#blur}

[Ultralytics の ObjectBlurrer](https://docs.ultralytics.com/guides/object-blurring/) のように、カメラ映像に映った人をモザイクで隠して配信します。

```bash
coral cmake --build build/edgetpuvision --target deploy       # 先に edgetpuvision 本体をデプロイ
cmake --build build/yolo26 --target run-blur-server           # ブラウザーへ配信: http://<ボードの IP>:4664/（Ctrl-C で終了）
cd build/yolo26 && ctest -R blur                              # テスト用の動画の人を隠せることを確認
```

ほかのアプリと違い、モザイクは**エンコードする前の映像の画素**に適用します。edgetpuvision のアプリは、映像をそのまま配信し、検出枠を SVG にしてブラウザーで重ねて表示します。この方法で人を隠しても、元の映像はブラウザーまで届きます。このアプリは、モザイクを適用した後の映像だけを送信するので、隠した人の映像はボードの外に出ません。

そのため、パイプラインは、edgetpuvision のものを使わずに独自に構成します（[object_blurrer.py](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L96)）。edgetpuvision からは、ブラウザーへの配信サーバー（`StreamingServer`）だけを、変更せずにライブラリとして使います。

```
カメラ → (古いフレームを破棄するキュー) → tee ─┬→ I420 に変換（元の解像度） ─────────→ appsink "full"
                                                └→ GPU で縮小、RGB（モデルの入力サイズ）  → appsink "small"
縮小したフレーム: Edge TPU で YOLO26n → 検出枠
同じタイムスタンプの元の解像度のフレーム: 検出枠の中にモザイクを適用 → appsrc → x264 → ブラウザー / ファイル
```

- **同じフレームに適用する**: 物体を検出したフレームそのものにモザイクを適用するので、移動している人に対してモザイクの位置がずれません。フレームを破棄するのは tee の前だけにして、2 つの分岐に必ず同じフレームが届くようにしています。
- **2 つのスレッド**: Edge TPU での検出（[`_on_small`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L185)）と、モザイクの適用とエンコーダーへの受け渡し（[`_mosaic_loop`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L221)）を、別のスレッドで実行します。これにより、前のフレームへのモザイクの適用と、次のフレームの検出を並行して実行します。
- **モザイク**: 検出枠を上下左右に 5 % ずつ広げ、検出枠の短辺の 1/10（8 画素以上）のサイズのブロックで塗りつぶします（[`pixelate`](https://github.com/owhinata/coral-dev/blob/0c672a512fd84bbd4a69c2e31031fe4140acf889/apps/yolo26/src/object_blurrer.py#L61)）。隠す対象がないフレームは、コピーせずにそのままエンコーダーへ渡します。
- **スコアのしきい値の既定は 0.1**: 人の検出漏れのほうが、余分なモザイクより問題が大きいためです。テスト用の動画（多くの人を上から撮影した場面）では、1 フレームあたり、しきい値 0.25 で 12 人、0.1 で 21 人を隠しました。それでも、遠くの小さな人や、重なり合った人の集まりには、検出漏れがあります。

| オプション | 内容 |
|---|---|
| `--filter` | 隠すクラス（カンマ区切り、既定 `person`、`all` ですべて） |
| `--threshold` | 隠す対象にする検出のスコアのしきい値（既定 0.1） |
| `--margin` | 検出枠を広げる割合（既定 0.05） |
| `--block` | モザイクのブロックのサイズ（検出枠の短辺に対する割合、既定 0.1） |
| `--output` | `main` のとき、結果を mp4 ファイルに書き込む |

`run-blur-server` 以外の使い方をするときは、起動スクリプトを直接呼び出します。`main` は、表示も配信もしません。`--output` を指定すると、結果をファイルに書き込みます（HDMI への表示機能はありません）。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/object_blurrer.py main \
    --model ~/work/yolo26/yolo26n_480 --source ~/work/yolo26/counter_demo.mp4 --output ~/work/yolo26/blur_result.mp4 --print'
```

- **テスト**（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L284)）: 物体を数えるテストと同じ動画の人を隠し、結果をボードの `~/work/yolo26/blur_result.mp4` に書き込みます。全 62 フレームが処理されたことと、人を隠したフレームが 1 フレーム以上あることを確認します。

| 実行方法（1280 × 960、カメラ） | 測定値 |
|---|---|
| 表示なし（`main`、エンコードまで） | 入力 480: 29.7〜29.8 fps（検出処理 26.8 ms、モザイク処理 3.8 ms）、入力 320: 30 fps |
| `run-blur-server`、入力 480 | 配信 約 28 fps（隠す対象なし）、約 26 fps（すべてのクラスを隠したとき）、CPU 約 240 % |
| `run-blur-server`、入力 320（`build/yolo26-320`） | 配信 30 fps（隠す対象の有無によらず）、CPU 約 200〜220 % |

入力 480 では、1 フレームの検出処理時間（約 27 ms）がカメラの 1 フレームの時間（33.3 ms）に近く、配信は 30 fps に達しませんでした。検出と映像が独立している edgetpuvision のアプリと違い、検出処理が遅れて処理できなかったフレームは、配信にも含まれないためです。30 fps が必要な場合は、入力 320 を使います（[入力サイズ](#size)）。ただし、テスト用の動画で入力 320 が隠せた人数は、480 の約 6 割（しきい値 0.1 で 1 フレームあたり 12 人）でした。

### 頭を顔のイラストに置き換える {#faces}

映像に映った人の頭を検出し、顔のイラストを重ねて配信します。検出には[頭部検出モデル](#head)を使います。モデルはリポジトリに含まれていないので、先に学習と変換を行い、`build/yolo26/head/` に配置します。

```bash
cmake -B build/yolo26 -S apps/yolo26                          # build/yolo26/head/ のモデルを認識する
coral cmake --build build/edgetpuvision --target deploy       # 先に edgetpuvision 本体をデプロイ
cmake --build build/yolo26 --target run-faces-server          # ブラウザーへ配信: http://<ボードの IP>:4664/（Ctrl-C で終了）
cd build/yolo26 && ctest -R faces                             # テスト用の動画の頭に顔を重ねられることを確認
```

- **パイプライン**: [人を隠す](#blur)と同じパイプラインを使い、モザイクの代わりに顔を描画します（[head_faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/head_faces.py)、[`plan` と `paint`](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/object_blurrer.py#L230)）。エンコードする前の画素を書き換えるので、顔のイラストで覆った部分の元の映像は、ボードの外に出ません。
- **同じ人には同じ顔**: 頭をトラッキングし、人ごとに顔を割り当てます（[`plan`](https://github.com/owhinata/coral-dev/blob/155a3c52f0ca63a263ef91f4599b8807ae113831/apps/yolo26/src/head_faces.py#L96)）。頭は小さく、少し移動するだけで前後のフレームの検出枠が重ならなくなるため、トラッキングには 2 倍に広げた検出枠を使います。それでもトラッキングが途切れると、途中で顔が変わります。
- **検出が途切れたとき**: 最後に検出してから 5 フレームの間は、トラッキングが予測した位置に顔を描画し続けます。検出できない頭には、顔が描画されません。遠くの小さな頭には検出漏れがあるので、確実に隠す必要がある用途には適しません。
- **イラスト**: 人 3 種類、ネコ、クマ、ロボットの 6 種類を、起動時に Pillow で描画します（[faces.py](https://github.com/owhinata/coral-dev/blob/c63e32be4b695da05c6e139c9efd3f9c286226c8/apps/yolo26/src/faces.py)）。`python faces.py sheet.png` を実行すると、一覧を 1 つの画像に出力できます。

| オプション | 内容 |
|---|---|
| `--face` | 自分で用意した画像を使う（背景が透明な PNG、複数指定可）。透明でない部分が頭の検出枠に重なる |
| `--threshold` | 新しく顔を割り当てる検出のスコアのしきい値（既定 0.25） |
| `--margin` | 頭の検出枠を広げる割合（既定 0.1） |
| `--hold` | 検出が途切れてから顔を残すフレーム数（既定 5） |
| `--output` | `main` のとき、結果を mp4 ファイルに書き込む |

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/head_faces.py main_server \
    --model ~/work/yolo26/yolo26n-head_480 --face ~/work/yolo26/my_face.png'
```

`run-faces-server`（1280 × 960、カメラ、映った頭は 0〜2 人）の測定値は、配信 約 28〜30 fps、検出処理 24 ms、トラッキングと顔の描画 7〜10 ms、CPU 約 280 % でした。

### 運動の回数を数える {#gym}

[Ultralytics の AIGym](https://docs.ultralytics.com/guides/workouts-monitoring/) のように、姿勢推定で人の関節の位置を求め、腕立て伏せなどの回数を数えます。

```bash
coral cmake --build build/edgetpuvision --target deploy       # 先に edgetpuvision 本体をデプロイ
cmake --build build/yolo26 --target run-gym                   # HDMI に全画面で表示（Ctrl-C で終了）
cmake --build build/yolo26 --target run-gym-server            # ブラウザーへ配信: http://<ボードの IP>:4664/（Ctrl-C で終了）
cd build/yolo26 && ctest -R 'gym|pose'                        # テスト用の動画で回数を数え、サンプル画像で関節を求める
```

#### 姿勢推定モデル

姿勢推定には、Ultralytics の YOLO26n-pose（人だけを検出し、それぞれの人の 17 個の関節の位置を出力するモデル）を使います。ビルド時に、検出モデルと一緒に変換されます（`yolo26n-pose_480`）。

- **同じ変換**: ヘッドの手前までの層は検出モデルと同じなので、「[変換の内容](#split)」の方法をそのまま使います。ヘッドには、関節の出力が加わります（[`QSplit.head`](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L242)）。
- **関節の出力**: 各ストライドで、関節の x・y（セルからのオフセット、セル単位）と、見えている確率（sigmoid の後）を、別々の出力にします。元のモデルは、1 つの畳み込みで 17 × (x, y, 見えている度合い) を交互に出力します。このアプリは、値の範囲が異なるものを 1 つのテンソルとして量子化しないように、畳み込みを 2 つに分けます（[model.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/model.py#L189)）。
- **Edge TPU**: 注意機構を含むすべての演算が、1 つの Edge TPU サブグラフに割り当てられます。重みは、4.02 MiB がオンチップのキャッシュに格納されます（オフチップは 21 KiB）。
- **実行**: `Detector` は、姿勢推定モデルでは、人の検出枠と一緒に `Detector.keypoints`（人数 × 17 × (x, y, 見えている確率)）も求めます（[yolo26.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/yolo26.py#L166)）。`detect.py` に姿勢推定モデルを指定すると、骨格を描画します。

次の表は、精度の測定結果です（COCO val2017、入力 480、mAP50-95。関節は OKS での値）。

| モデル | 人の検出枠（PC、4952 枚）の mAP50-95（%） | 関節（PC、4952 枚）の mAP50-95（%） | 人の検出枠（Edge TPU、500 枚）の mAP50-95（%） | 関節（Edge TPU、500 枚）の mAP50-95（%） |
|---|---|---|---|---|
| YOLO26n-pose（float） | 39.02 | 50.48 | — | — |
| YOLO26n-pose（int8） | 35.76 | 44.98 | 35.38 | 46.03 |

- 関節の精度は、量子化で約 5.5 ポイント下がりました。そのうち約 1 ポイントは出力の丸め（1〜3 画素刻み）によるもので（先頭 500 枚で確認）、残りはネットワーク内部の量子化によるものです。
- Ultralytics が公表している YOLO26n-pose の精度は、入力 640 での値です。
- 検出処理時間は 1 枚あたり 26.3 ms（推論 24.9 ms、後処理 1.4 ms）で、検出モデル（24.8 ms）とほぼ同じでした。

#### 回数の数え方

回数は、Ultralytics の AIGym と同じ規則で数えます（[gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/gym.py#L24)）。

- 3 つの関節（既定は右の肩・肘・手首）について、中央の関節での角度を求めます。
- 角度が `--up_angle`（既定 145°）を超えると、状態が「up」になります。
- 「up」の後で角度が `--down_angle`（既定 90°）を下回ると、1 回と数え、状態が「down」になります。
- 人ごとに数えるため、[物体を数える](#counter)と同じトラッキングで、人にトラック ID を割り当てます。トラッカーは、各トラックがどの検出と対応付けられたかを保持しているので、その人の関節を取得できます（[edgetpuvision_gym.py](https://github.com/owhinata/coral-dev/blob/79b45a4dac9301f2fe4d60c21570dc5f71d2346b/apps/yolo26/src/edgetpuvision_gym.py#L70)）。

画面には、骨格（見えている確率が 0.5 以上の関節）と、角度を求める 3 つの関節（マゼンタ）が表示されます。中央の関節の横には、トラック ID、角度、回数、状態が表示されます。

| オプション | 内容 |
|---|---|
| `--kpts` | 角度を求める 3 つの関節の番号（既定 `6,8,10`: 右の肩・肘・手首。左腕は `5,7,9`、膝は `11,13,15` など） |
| `--up_angle` / `--down_angle` | 「up」の判定と、1 回の判定に使う角度（既定 145 / 90） |
| `--print` | 1 回数えるごとに 1 行出力する |

- **テスト**（[CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/yolo26/CMakeLists.txt#L278)）: Ultralytics が AIGym のテストに使っている 2 秒の動画（腕立て伏せ 1 回、横から撮影、640 × 360）を、CMake の設定時にダウンロードし、デプロイします。テストは、この動画で 1 回と数えることを確認します。Ultralytics の AIGym（PC、PyTorch）でも、結果は 1 回でした。
- 関節の番号には、カメラに近い側の腕を選びます。この動画で奥側の左腕（`5,7,9`）を使うと、Ultralytics の AIGym でも角度が安定せず、回数を数えられませんでした。

| 実行方法（1280 × 960、カメラ） | 測定値 |
|---|---|
| 表示なし（`--displaymode none`） | CPU 約 70 % |
| `run-gym-server` | 配信 30 fps（4 Mbit/s）、CPU 約 220 % |

## 頭部検出モデルを学習する {#head}

Open Images V7 の「Human head」クラスを使って、人の頭だけを検出する YOLO26n を学習する手順です。学習は GPU のあるマシンで、変換は PC で実行します。学習済みの重みから作成するモデルには AGPL-3.0 が適用されるため、このリポジトリにはスクリプトだけを含めています。

- **データ**（[fetch_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/fetch_heads.py)）: 頭の正解の検出枠（グラウンドトゥルース）が 1 つ以上ある画像を、train 49,308 枚、validation 3,711 枚、test 11,253 枚ダウンロードします。ディスクを約 18 GB 使います。アノテーションのライセンスは CC BY 4.0 で、画像は CC BY 2.0 と表示されています。
- **学習と QAT**（[train_head.sh](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/train_head.sh)）: COCO で学習済みの YOLO26n を、入力 480、60 エポックで学習し、続けて [QAT](#qat) を 3 エポック実行します。QAT の重みは validation の 500 枚で選び、test は使いません。
- **評価用の配列**（[prepare_heads.py](https://github.com/owhinata/coral-dev/blob/2f2a89b09939f4398ebacde938d371ea8044ffbd/apps/yolo26/src/prepare_heads.py)）: `prepare_data.py` と同じ形式なので、`convert.py`、`evaluate.py`、`board_eval.py` をそのまま使えます。

```bash
# PC から学習用マシンへ
scp apps/yolo26/src/{fetch_heads,prepare_heads,qat,model,coco,yolo26}.py apps/yolo26/src/train_head.sh \
    apps/yolo26/requirements-qat.txt <host>:yolo26/

# 学習用マシンで（先に GPU 用の PyTorch と torchvision をインストールしておく）
cd yolo26
pip install -r requirements-qat.txt
python fetch_heads.py heads                     # 約 18 GB
./train_head.sh heads out                       # out/head.pt, out/head_qat.pt
python prepare_heads.py heads data              # test の評価用とキャリブレーション用の配列、約 8 GB

# PC に戻して変換、コンパイル、評価（先に「ビルド」を実行しておく）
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

次の表は、Open Images の test での精度（mAP50-95 / mAP50）と、ボードでの推論時間です。

| モデル | float（PC、11,253 枚）の mAP50-95 / mAP50（%） | int8（PC、11,253 枚）の mAP50-95 / mAP50（%） | Edge TPU（先頭 500 枚）の mAP50-95 / mAP50（%） | Edge TPU の推論時間 |
|---|---|---|---|---|
| YOLO26n、60 エポック | 47.38 / 76.50 | 40.97 / 70.64 | 40.05 / 71.36 | 22.1 ms |
| YOLO26n、60 エポック + QAT | — | **45.02 / 74.70** | **43.03 / 73.98** | 22.0 ms |

- COCO のモデルと違い、量子化による低下が約 6.4 ポイントと大きく、QAT によって約 2.4 ポイントまで縮小しました。
- すべての演算が Edge TPU に割り当てられます。
- クラスは 1 つ（番号 0 = head）ですが、`detect.py` などは COCO のクラス名を使うため、`person` と表示されます。

## 制限事項

- 動作を確認した入力サイズは、320 × 320、480 × 480、512 × 512 です。
- 対象は、検出モデルの YOLO26n と、姿勢推定モデルの YOLO26n-pose（[運動の回数を数える](#gym)）です。セグメンテーションのモデルと、s 以上のサイズのモデルは未確認です。
- Edge TPU と CPU の出力は、わずかに異なります。mAP の差は 0.3 ポイント以内でした。
- COCO のモデルでは、入力 480 と出力チャネルごとの重みの組み合わせで、QAT の効果がありませんでした（[結果](#qat-results)）。[頭部検出モデル](#head)では効果がありました。
- バックボーンを MobileNetV4 Conv-S に置き換える実験は、この YOLO26n の結果を下回ったため、中止しました（[記録](../technical/yolo26_mnv4.md)）。
