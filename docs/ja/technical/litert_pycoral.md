# LiteRT + Python 3.13 で PyCoral を使う

Debian 13 に移行した Coral Dev Board で、システムの Python 3.13 と LiteRT (`ai-edge-litert`) から Edge TPU を使えるようにした記録と手順です。libedgetpu と PyCoral を LiteRT のソースに対してクロスビルドし、ボードの venv にインストールします。

[Debian 13 への移行](debian13_migration.md)で用意した `~/.venvs/pycoral`（Mendel からコピーした Python 3.7）はそのまま残り、新しい環境と共存します。

## 構成

| 部品 | バージョン | 入手元 |
|---|---|---|
| Python | 3.13.5 | Debian 13 のシステム Python |
| LiteRT ランタイム | `ai-edge-litert` 2.4.1 | PyPI |
| LiteRT ソース | v2.4.2 | [google-ai-edge/LiteRT](https://github.com/google-ai-edge/LiteRT) |
| libedgetpu | 16.0（LiteRT v2.4.2 向けビルド） | [feranick/libedgetpu](https://github.com/feranick/libedgetpu) |
| PyCoral | 2.0.3（cp313 向けビルド） | [feranick/pycoral](https://github.com/feranick/pycoral), [feranick/libcoral](https://github.com/feranick/libcoral) |
| カーネルドライバ | gasket / apex | [Mainline カーネル移植](linux_mainline_port.md)のもの |

TensorFlow Lite は LiteRT に改名され、Python ランタイムは `tflite-runtime` から `ai-edge-litert` に替わりました。Google 公式の libedgetpu と PyCoral は 2021 年の TensorFlow Lite 2.5 / Python 3.9 までで更新が止まっているため、コミュニティが維持している feranick 版をベースにしています。固定しているコミットは [versions.env](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/versions.env) にあります。

PyPI の `ai-edge-litert` は 2.4.1 が最新です。LiteRT の v2.4.1 と v2.4.2 の差分は Android とオプション周りだけで、ランタイム本体の `tflite/` は同一のため、v2.4.2 のソースでビルドしたものと組み合わせています。

## 前提

- PC に Docker と git。ソース取得とビルドにネットワークが必要です。
- ボードが Debian 13 / Mainline 7.3.0-imx-coral+ で起動し、`/dev/apex_0` を一般ユーザーが使えること。
- ボードからインターネットに接続できること（pip を使います）。root 権限は不要です。

## ビルド

リポジトリのルートで実行します。成果物は `edgetpu/out/dist/` に出力されます。

```bash
edgetpu/build.sh all
```

`all` は次の 4 段階を順に実行します。個別にも実行できます。

| コマンド | 内容 |
|---|---|
| `edgetpu/build.sh image` | ビルド用 Docker イメージ `coral-edgetpu-builder`（Debian trixie + arm64 クロスコンパイラ）を作成 |
| `edgetpu/build.sh fetch` | 固定コミットのソースを `edgetpu/src/` に取得し、パッチを適用 |
| `edgetpu/build.sh build` | ホスト用 flatc、`libedgetpu.so.1`（std / max）、`_pywrap_coral` をビルド |
| `edgetpu/build.sh package` | `.deb` と PyCoral の wheel を作成 |

出力されるファイルは次のとおりです。

| ファイル | 内容 |
|---|---|
| `pycoral-2.0.3+litert2.4.2-cp313-cp313-linux_aarch64.whl` | PyCoral。`libedgetpu.so.1`（std）を同梱 |
| `libedgetpu1-std_16.0litert2.4.2-1_arm64.deb` | libedgetpu（USB 接続時に動作周波数を抑える版） |
| `libedgetpu1-max_16.0litert2.4.2-1_arm64.deb` | libedgetpu（USB 接続時も最大周波数の版） |
| `libedgetpu-dev_16.0litert2.4.2-1_arm64.deb` | `edgetpu.h` / `edgetpu_c.h` |

std と max の違いは USB Accelerator の動作周波数だけです。Dev Board の Edge TPU は PCIe 接続のため、どちらでも動作は変わりません。

## ボードへのインストール

```bash
edgetpu/install-board.sh
```

[install-board.sh](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/install-board.sh) は wheel をボードに転送し、次を行います。

1. `python3 -m venv --without-pip` で `~/.venvs/litert` を作成（Debian の `python3` には `ensurepip` が無いため、pip は `get-pip.py` で導入）
2. `ai-edge-litert`、Pillow、`opencv-python-headless` を pip でインストール
3. PyCoral の wheel をインストール
4. import と Edge TPU の検出を確認

成功すると次のように表示されます。

```text
python 3.13.5 numpy 2.5.5 Pillow 13.0.0
ai-edge-litert 2.4.1 pycoral 2.0.3
edgetpu runtime: BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:53), RuntimeVersion(14)
edgetpu devices: [{'type': 'pci', 'path': '/dev/apex_0'}]
```

## 使い方

```bash
source ~/.venvs/litert/bin/activate
cd ~/work/pycoral-examples
python classify_image.py -m mobilenet_v2_1.0_224_inat_bird_quant_edgetpu.tflite \
    -l inat_bird_labels.txt -i parrot.jpg
```

PyCoral の API はそのまま使えます。PyCoral を使わず LiteRT から直接デリゲートを読み込む場合は、同梱ライブラリのパスを指定します。

```python
import os
import pycoral.pybind
from ai_edge_litert.interpreter import Interpreter, load_delegate

lib = os.path.join(os.path.dirname(pycoral.pybind.__file__), "libedgetpu.so.1")
interpreter = Interpreter(model_path="model_edgetpu.tflite",
                          experimental_delegates=[load_delegate(lib)])
```

!!! warning "システムの libedgetpu を読み込まない"
    `load_delegate("libedgetpu.so.1")` と名前だけで指定すると、Mendel からコピーした `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`（TensorFlow Lite 2.5 向け）が読み込まれる場合があります。LiteRT 2.4 とは合わないため、同梱ライブラリのパスを指定するか、`pycoral.utils.edgetpu.make_interpreter()` を使ってください。

## 動作確認結果

[PyCoral API Examples](../development/pycoral_examples.md) のサンプルを新しい環境で実行した結果です。

| サンプル | 結果 |
|---|---|
| `classify_image.py` | Scarlet Macaw 0.78516、2 回目 2.83 ms |
| `detect_image.py` | tie 0.840 / person 0.805、2 回目 10.91 ms |
| `semantic_segmentation.py` | 2 回目 86.32 ms |
| `movenet_pose_estimation.py` | キーポイントを出力 |
| `small_object_detection.py` | 検出結果を出力 |
| `imprinting_learning.py` | Top-1 98% |
| `backprop_last_layer.py` | テスト精度 89.37% |
| `edgetpu.run_inference()` | `interpreter.invoke()` と同一の結果 |

同じ `classify_image.py` を Python 3.7 の環境で実行すると 0.75781、2 回目 2.84 ms でした。スコアの差の原因は切り分けていません。

!!! note "パイプライン推論"
    `PipelinedModelRunner` に 2 分割の Inception v3 を 1 台の Edge TPU で流すと、1 フレーム目は正しく、2 フレーム目以降の出力が全ゼロになりました。Python 3.7 の環境でも同じ結果で、原因は未調査です。

## 仕組み

### include パスの読み替え

LiteRT のソースは `tflite/...` を include しますが、libedgetpu / libcoral / pycoral は TensorFlow 時代の `tensorflow/lite/...` を include します。ビルドディレクトリに `tensorflow/lite -> LiteRT/tflite` の[シンボリックリンク](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/CMakeLists.txt#L37-L39)を置くことで、C++ ソースを変更せずにビルドしています。

### PyCoral と LiteRT のバージョンを揃える理由

PyCoral のネイティブ拡張 [`_pywrap_coral`](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/CMakeLists.txt#L169-L203) は、`ai-edge-litert` が作った `tflite::Interpreter` のポインタ（`interpreter._native_handle()`）を受け取り、自分に静的リンクした LiteRT のコードで操作します。`ai-edge-litert` の wheel は TFLite の C++ シンボルを公開していないため、動的リンクはできません。クラスのメモリ配置が一致している必要があるので、wheel と同じバージョンの LiteRT ソースでビルドします。`ai-edge-litert` を更新するときは、`versions.env` の LiteRT も合わせて再ビルドしてください。

Python 拡張は未解決シンボルを許してリンクされるため、[ビルド後に未解決シンボルを検査](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/build.sh#L66-L73)しています。

### libedgetpu の同梱

wheel は `pycoral/pybind/libedgetpu.so.1` を同梱し、`_pywrap_coral` が `RUNPATH=$ORIGIN` で読み込みます。PyCoral 側は[同梱ライブラリを優先する](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/patches/pycoral.patch#L25-L32)ようパッチを当てています。これにより root 権限が不要になり、Mendel 由来のシステムの libedgetpu を使う Python 3.7 の環境と共存できます。

### feranick 版への変更

パッチは 2 本だけです。

| パッチ | 内容 |
|---|---|
| [pycoral.patch](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/patches/pycoral.patch) | `tflite_runtime` より先に `ai_edge_litert` を import、同梱 libedgetpu を優先、依存を `ai-edge-litert` に変更 |
| [libedgetpu.patch](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/patches/libedgetpu.patch) | Debian パッケージのバージョンと依存（`libgcc1` → `libgcc-s1`） |

feranick 版は Bazel で TensorFlow リポジトリを取り込みますが、ここでは LiteRT の CMake ビルドに載せた [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/cef8bcc5175f5157caaa8cb5539dc5c0bfee04bd/edgetpu/CMakeLists.txt) を使います。libedgetpu のソース一覧は feranick 版の `makefile_build/Makefile` と同じです。

## .deb をシステムに入れる場合

C++ から `edgetpu.h` を使うときは、`.deb` をボードに転送して root でインストールします。

```bash
sudo dpkg -i libedgetpu1-std_16.0litert2.4.2-1_arm64.deb libedgetpu-dev_16.0litert2.4.2-1_arm64.deb
```

!!! warning "Python 3.7 の環境への影響"
    `.deb` は `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1` を置き換えます。`~/.venvs/pycoral`（Python 3.7、TensorFlow Lite 2.5）はこのライブラリを使っているため、動かなくなります。残したい場合は、先に元のライブラリを `~/.venvs/pycoral/lib/` にコピーしてください。この環境は activate 時にそのディレクトリを `LD_LIBRARY_PATH` に追加します。この `.deb` のインストールは今回のボードでは検証していません。

## 制限

- `apps/pycoral-examples` と `apps/pycoral-benchmark` の ctest は、ボード上で `python3` を直接呼びます。新しい環境で実行するには `~/.venvs/litert/bin/python` を使うよう変更が必要です。
- Edge TPU 用モデルを作る `edgetpu_compiler` は 2021 年の 16.0 で更新が止まっています。ランタイムを新しくしても、Edge TPU で実行できる演算は増えません。
- CPU 実行用の XNNPACK デリゲートは `ai-edge-litert` 側のものが使われます。PyCoral に静的リンクした LiteRT では無効にしています。
