# YOLO26 + MobileNetV4 バックボーンの実験

YOLO26n のバックボーンを MobileNetV4 Conv-S に替えて COCO で学習し、Edge TPU で動かした実験の記録です。速さと精度のどちらでも [YOLO26n（入力 480）](../development/yolo26.md)に及ばなかったため、ここで打ち切りました。実験用のコードはリポジトリに入れていません。再現に必要な設定は、このページに載せています。

## 結論

| モデル | 入力 | 1 枚（ボード） | mAP50-95（Edge TPU、500 枚） | mAP50-95（PC の int8、4952 枚） |
|---|---|---|---|---|
| **YOLO26n（このリポジトリの既定）** | 480 | **24.8 ms** | **38.46** | **34.05** |
| YOLO26 + MobileNetV4 Conv-S | 640 | 32.4 ms | 36.17 | 32.77 |

- どちらも int8、重みは出力チャネルごとの量子化、Edge TPU コンパイラ 16.0 で、モデル全体が 1 つの Edge TPU サブグラフに載ります。
- MobileNetV4 版は 1 枚 32.4 ms で、カメラの 1 フレーム（33.3 ms）にほとんど余裕がありません。
- 学習後の float の精度（入力 640 で 36.5）が、元の YOLO26n の float（同じ 640 で 40.9）より低く、量子化の損失（float と int8 の差）も YOLO26n より大きいです。QAT や入力の変更では、YOLO26n に追いつく見込みがないと判断しました。

## 動機

始めた時点（コンパイラ 14.1）では、YOLO26n の注意機構は Edge TPU に載らず、CPU で計算していました（1 枚約 20 ms）。畳み込みだけのバックボーンに替えて注意機構を外せば、モデル全体が Edge TPU に載り、浮いた時間で入力を 640 に上げられる、という狙いでした。

その後、コンパイラ 16.0 で YOLO26n の注意機構も Edge TPU に載るようになりました。出力チャネルごとの量子化も正しく動くようになり、YOLO26n のほうが速く、精度も高くなりました。

## モデル

YOLO26n のネックとヘッドはそのまま使い、バックボーンだけを替えました。

- **バックボーン**: [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) の `mobilenetv4_conv_small.e2400_r224_in1k`（ImageNet 学習済み）の、ステムと最初の 4 段です。ストライド 8、16、32 の特徴（64、96、128 チャネル）を出します。
- **注意機構**: 外しました。入力 640 では注意機構の対象が 400 位置になり、当時の構成（CPU で計算）では 1 枚 25 ms 以上かかる見込みだったためです。
- **活性化**: ネックとヘッドも ReLU にしました。未学習のモデルで測ると、SiLU より Edge TPU で速かったためです（入力 320 で 6.82 → 5.05 ms）。
- **パラメータ**: 2.33 M（YOLO26n は 2.4 M）です。

Ultralytics のモデル定義（YAML）は次のとおりです。

```yaml
# YOLO26n neck and head on a MobileNetV4 Conv-S backbone, ReLU, no attention.
nc: 80
end2end: True
reg_max: 1
activation: torch.nn.ReLU()
scales:
  n: [0.50, 0.25, 1024]
backbone:
  - [-1, 1, TorchVision, [128, True]] # 0 MobileNetV4 Conv-S (ImageNet weights)
  - [0, 1, Index, [64, 0]] # 1 P3/8
  - [0, 1, Index, [96, 1]] # 2 P4/16
  - [0, 1, Index, [128, 2]] # 3 P5/32
  - [-1, 1, SPPF, [1024, 5, 3, True]] # 4
head:
  - [-1, 1, nn.Upsample, [None, 2, "nearest"]]
  - [[-1, 2], 1, Concat, [1]]
  - [-1, 2, C3k2, [512, True]] # 7
  - [-1, 1, nn.Upsample, [None, 2, "nearest"]]
  - [[-1, 1], 1, Concat, [1]]
  - [-1, 2, C3k2, [256, True]] # 10 (P3/8)
  - [-1, 1, Conv, [256, 3, 2]]
  - [[-1, 7], 1, Concat, [1]]
  - [-1, 2, C3k2, [512, True]] # 13 (P4/16)
  - [-1, 1, Conv, [512, 3, 2]]
  - [[-1, 4], 1, Concat, [1]]
  - [-1, 2, C3k2, [1024, True]] # 16 (P5/32)
  - [[10, 13, 16], 1, Detect, [nc]]
```

`TorchVision` の名前で、次のモジュールを Ultralytics に差し込みました。Ultralytics は `TorchVision` を、複数の特徴を出すバックボーンとして扱います。

```python
import timm
import torch.nn as nn
import ultralytics.nn.tasks as tasks


class MNv4(nn.Module):
    """-> [P3 (64 ch, stride 8), P4 (96, stride 16), P5 (128, stride 32)]."""

    def __init__(self, pretrained=True):
        super().__init__()
        m = timm.create_model('mobilenetv4_conv_small.e2400_r224_in1k', pretrained=bool(pretrained))
        self.stem = nn.Sequential(m.conv_stem, m.bn1)
        self.blocks = m.blocks[:4]

    def forward(self, x):
        x = self.stem(x)
        y = []
        for i, b in enumerate(self.blocks):
            x = b(x)
            if i in (1, 2):
                y.append(x)
        return y + [x]


tasks.TorchVision = MNv4
```

## 学習

- **データ**: COCO train2017（アノテーション付き）を Ultralytics の形式に並べ直して使いました。
- **設定**: `YOLO('yolo26n-mnv4.yaml').train(data=..., imgsz=640, epochs=100, batch=64, pretrained=False)`。バックボーンは timm の ImageNet の重みから、ネックとヘッドは初期値から学習します。
- **マシン**: Ryzen AI Max+ 395（Radeon 8060S、ROCm）。1 エポック約 33 分、100 エポックで 54.9 時間でした。

学習中の検証値（Ultralytics、COCO val 4952 枚、入力 640、float）です。チェックポイントの `end2end` がオフのため、この値は one-to-many ヘッド + NMS での値です。

| エポック | mAP50 | mAP50-95 |
|---|---|---|
| 3 | 24.7 | 14.4 |
| 14 | 43.8 | 29.5 |
| 25 | 45.4 | 31.0 |
| 31 | 46.3 | 31.7 |
| 94 | 52.0 | 36.3 |
| 100 | 52.2 | 36.5 |

## 変換

[YOLO26n のアプリ](../development/yolo26.md)と同じ流れです。ONNX を経由し、自前の変換器（`onnx_tf.py`）で TensorFlow にしてから、int8 の TFLite にしました。入力と出力は uint8 です。

- **`end2end` をオンにしてから `fuse()` する**: 学習中のチェックポイントでは `end2end` がオフです。そのまま `fuse()` すると、Ultralytics は one-to-one ヘッド（NMS の要らないヘッド）を削除し、one-to-many ヘッドで変換してしまいます。
- **テンソルごとの量子化は使えない**: BatchNorm を畳み込みに融合すると、MobileNetV4 の depthwise 畳み込みではチャネルごとの重みの大きさが大きくばらつきます。重みをテンソルごとに量子化すると、大半のチャネルが 0 に丸められ、mAP がほぼ 0 になりました。隣り合う層の間でチャネルのスケールを付け替える方法（cross-layer equalization、float の計算結果は変わらない）でも、一部しか戻りませんでした。

3 エポック時点の重みで比べた値です（PC、先頭 500 枚、mAP50-95）。

| 量子化 | mAP50-95 |
|---|---|
| float（one-to-one ヘッド） | 16.75 |
| int8、重みはテンソルごと | 0.10 |
| int8、重みはテンソルごと + スケールの付け替え | 5.77 |
| int8、重みは出力チャネルごと | 11.59 |

出力チャネルごとの量子化は、コンパイラ 14.1 では YOLO26n で正しく動きませんでした。ただ、このモデルでは 3 エポック時点の重みで、Edge TPU と PC の差が 0.01 ポイントでした。最終の重みは 16.0 でコンパイルしています。

## 結果

### 速度（未学習のモデル）

始めた時点で、構成を決めるために測った値です。重みは学習前、コンパイラ 14.1、重みはテンソルごとの量子化です。時間は `benchmark_model` での Edge TPU の推論時間で、後処理を含みません。

| 構成 | 入力 | Edge TPU (ms) |
|---|---|---|
| MobileNetV4 + YOLO26 のネックとヘッド（SiLU） | 320 | 6.82 |
| 同上（ReLU） | 320 | 5.05 |
| 同上（ReLU） | 416 | 8.05 |
| 同上（ReLU） | 640 | 15.92 |

### 精度と速度（学習後）

| 時点 | float（PC、500 枚） | int8（PC、500 枚） | int8（Edge TPU、500 枚） | int8（PC、4952 枚） |
|---|---|---|---|---|
| 25 エポック | 33.70 | 28.63 | — | — |
| 100 エポック（最終） | — | — | 36.17 | 32.77 |

最終の重みのモデルについて、ボードでの値です。

- **Edge TPU**: 170 演算すべてが 1 つの Edge TPU サブグラフに載り、重み 2.87 MiB はすべて SRAM に収まりました。
- **1 枚の処理**: 32.4 ms（推論 29.5 ms、後処理 2.8 ms）でした。評価画像の先頭 200 枚を、しきい値 0.25 で処理したときの値です。
- **未学習のモデルより遅い**: 推論 29.5 ms は、未学習のモデルを `benchmark_model` で測った 15.92 ms のほぼ 2 倍です。最終のモデルは、コンパイラ（16.0）、重みの量子化（出力チャネルごと）、測り方（Python からの実行）が違います。どれが効いているのかは調べていません。
