# YOLO26 + MobileNetV4 バックボーンの実験

YOLO26n のバックボーンを MobileNetV4 Conv-S に置き換えて COCO で学習し、Edge TPU で実行した実験の記録です。測定した範囲では、検出処理時間と精度のどちらも [YOLO26n（入力サイズ 480 × 480）](../development/yolo26.md)に及ばなかったため、この実験は打ち切りました。実験用のコードは、リポジトリに含めていません。再現に必要な設定は、このページに記載しています。

## 結論

| モデル | 入力サイズ | 検出処理時間（ボード、1 枚あたり） | Edge TPU、500 枚での mAP50-95（%） | PC（int8 モデル）、4952 枚での mAP50-95（%） |
|---|---|---|---|---|
| **YOLO26n（このリポジトリの既定）** | 480 × 480 | **24.8 ms** | **38.46** | **34.05** |
| YOLO26 + MobileNetV4 Conv-S | 640 × 640 | 32.4 ms | 36.17 | 32.77 |

検出処理時間は、Edge TPU の推論時間と後処理の時間の合計です。

- どちらのモデルも int8 で、重みを出力チャネルごとに量子化し、Edge TPU コンパイラー 16.0 でコンパイルしました。どちらも、モデル全体が 1 つの Edge TPU サブグラフに割り当てられます。
- MobileNetV4 版の検出処理時間は、1 枚あたり 32.4 ms でした。30 fps のカメラの 1 フレームの時間（33.3 ms）には収まりますが、ほかの処理に使える時間はほとんど残りません。
- 学習後の量子化前（浮動小数点）の mAP50-95 は、入力サイズ 640 × 640 で 36.5 でした。元の YOLO26n の同じ入力サイズでの値（40.9、Ultralytics の公表値）より低い値です。量子化による精度の低下（量子化前と int8 の差）も、YOLO26n より大きくなりました。そのため、QAT や入力サイズの変更では、YOLO26n の精度に達する見込みがないと判断しました。この判断は推測で、QAT と入力サイズの変更の効果は未確認です。

## 動機

実験を始めた時点（コンパイラー 14.1）では、YOLO26n の注意機構（attention）は Edge TPU に割り当てられず、CPU で計算していました（1 枚あたり約 20 ms）。バックボーンを畳み込みだけのものに置き換えて注意機構を取り除けば、モデル全体が Edge TPU に割り当てられます。それによって短縮できる時間を使って、入力サイズを 640 × 640 に上げることが目的でした。

その後、コンパイラー 16.0 では、YOLO26n の注意機構も Edge TPU に割り当てられるようになりました。出力チャネルごとに量子化した重みも、Edge TPU で正しく計算されるようになりました。その結果、測定した範囲では、YOLO26n のほうが検出処理時間が短く、精度も高くなりました。

## モデル

YOLO26n のネックとヘッドはそのまま使い、バックボーンだけを置き換えました。

- **バックボーン**: [timm](https://huggingface.co/timm/mobilenetv4_conv_small.e2400_r224_in1k) の `mobilenetv4_conv_small.e2400_r224_in1k`（ImageNet で学習済み）の、ステムと最初の 4 ステージです。ストライド 8、16、32 の特徴マップ（64、96、128 チャネル）を出力します。
- **注意機構**: 取り除きました。入力サイズ 640 × 640 では、注意機構の対象が 400 位置になります。当時の構成（CPU で計算）では、1 枚あたり 25 ms 以上かかる見込みだったためです。
- **活性化関数**: ネックとヘッドの活性化関数も ReLU にしました。未学習のモデルでの測定では、ReLU のほうが SiLU より Edge TPU の推論時間が短かったためです（入力サイズ 320 × 320 で、SiLU が 6.82 ms、ReLU が 5.05 ms）。
- **パラメーター数**: 2.33 M です（YOLO26n は 2.4 M）。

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

Ultralytics の `TorchVision` を、次のモジュールで置き換えました。Ultralytics は、`TorchVision` という名前のモジュールを、複数の特徴マップを出力するバックボーンとして扱います。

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

- **データ**: COCO train2017（アノテーション付き）を、Ultralytics の形式に合わせて配置し直して使いました。
- **設定**: `YOLO('yolo26n-mnv4.yaml').train(data=..., imgsz=640, epochs=100, batch=64, pretrained=False)` です。バックボーンは timm の ImageNet の重みから、ネックとヘッドは初期値から学習しました。
- **マシン**: Ryzen AI Max+ 395（Radeon 8060S、ROCm）です。学習には、1 エポックあたり約 33 分、100 エポックで 54.9 時間かかりました。

次の表は、学習中の検証での値です（Ultralytics、COCO val 4952 枚、入力サイズ 640 × 640、量子化前の浮動小数点モデル）。チェックポイントでは `end2end` がオフのため、この値は one-to-many ヘッドと NMS を使ったときの値です。

| エポック | mAP50（%） | mAP50-95（%） |
|---|---|---|
| 3 | 24.7 | 14.4 |
| 14 | 43.8 | 29.5 |
| 25 | 45.4 | 31.0 |
| 31 | 46.3 | 31.7 |
| 94 | 52.0 | 36.3 |
| 100 | 52.2 | 36.5 |

## 変換

変換の手順は、[YOLO26n のアプリ](../development/yolo26.md)と同じです。モデルを ONNX にエクスポートし、このリポジトリの変換器（`onnx_tf.py`）で TensorFlow のモデルに変換してから、int8 の TFLite モデルに変換しました。入力と出力は uint8 です。

- **`end2end` をオンにしてから `fuse()` を呼び出す**: 学習中のチェックポイントでは、`end2end` がオフです。オフのまま `fuse()` を呼び出すと、Ultralytics は one-to-one ヘッド（NMS が不要なヘッド）を削除します。その結果、モデルは one-to-many ヘッドで変換されます。
- **重みをテンソルごとに量子化する方法は使えない**: BatchNorm を畳み込みに融合すると、MobileNetV4 の depthwise 畳み込みでは、重みの大きさがチャネルによって大きく異なります。重みをテンソルごとに量子化すると、大半のチャネルの重みが 0 に丸められ、mAP がほぼ 0 になりました。隣り合う層の間でチャネルのスケールを移す方法（cross-layer equalization。float の計算結果は変わらない）を適用しても、精度は一部しか回復しませんでした。

次の表は、3 エポック時点の重みで比較した値です（PC、先頭 500 枚）。

| 量子化 | mAP50-95（%） |
|---|---|
| 量子化前（浮動小数点、one-to-one ヘッド） | 16.75 |
| int8、重みはテンソルごと | 0.10 |
| int8、重みはテンソルごと + cross-layer equalization | 5.77 |
| int8、重みは出力チャネルごと | 11.59 |

コンパイラー 14.1 でコンパイルした YOLO26n では、出力チャネルごとに量子化した重みの計算結果が、Edge TPU と CPU で大きく異なりました（[YOLO26n のガイドの注記](../development/yolo26.md#per-channel)）。一方、このモデルを 3 エポック時点の重みで測定すると、Edge TPU と PC の mAP50-95 の差は 0.01 ポイントでした。最終の重みのモデルは、16.0 でコンパイルしました。

## 結果

### 速度（未学習のモデル）

実験を始めた時点で、モデルの構成を決めるために測定した値です。測定条件は、学習前の重み、コンパイラー 14.1、重みをテンソルごとに量子化したモデルです。時間は `benchmark_model` で測定した Edge TPU の推論時間で、後処理を含みません。

| 構成 | 入力サイズ | Edge TPU の推論時間（ms） |
|---|---|---|
| MobileNetV4 + YOLO26 のネックとヘッド（SiLU） | 320 × 320 | 6.82 |
| 同上（ReLU） | 320 × 320 | 5.05 |
| 同上（ReLU） | 416 × 416 | 8.05 |
| 同上（ReLU） | 640 × 640 | 15.92 |

### 精度と速度（学習後）

表の値は mAP50-95（%）です。

| 時点 | 量子化前（浮動小数点。PC、500 枚） | int8（PC、500 枚） | int8（Edge TPU、500 枚） | int8（PC、4952 枚） |
|---|---|---|---|---|
| 25 エポック | 33.70 | 28.63 | 未測定 | 未測定 |
| 100 エポック（最終） | 未測定 | 未測定 | 36.17 | 32.77 |

次の値は、最終の重みのモデルをボード上で測定したものです。

- **Edge TPU**: 170 個の演算すべてが 1 つの Edge TPU サブグラフに割り当てられ、重み 2.87 MiB はすべて Edge TPU の SRAM に収まりました。
- **検出処理時間**: 1 枚あたり 32.4 ms でした（Edge TPU の推論 29.5 ms、後処理 2.8 ms）。評価用画像の先頭 200 枚を、スコアのしきい値 0.25 で処理したときの値です。
- **未学習のモデルとの差**: Edge TPU の推論時間 29.5 ms は、未学習のモデルを `benchmark_model` で測定した 15.92 ms のほぼ 2 倍です。最終のモデルの測定は、コンパイラー（16.0）、重みの量子化（出力チャネルごと）、測定方法（Python からの実行）が、未学習のモデルの測定と異なります。どの違いが推論時間に影響したかは未確認です。
