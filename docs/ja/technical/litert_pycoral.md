# LiteRT + Python 3.13 で PyCoral を使う

Debian 13 に移行した Coral Dev Board で、システムの Python 3.13 と LiteRT (`ai-edge-litert`) から Edge TPU を使えるようにした記録と手順です。libedgetpu と PyCoral を LiteRT のソースに対してクロスビルドし、libedgetpu はシステムに、PyCoral はボードの venv にインストールします。

[Debian 13 への移行](debian13_migration.md)の時点で使っていた、Mendel からコピーした Python 3.7 の環境（`~/.venvs/pycoral`）はこの環境に置き換え、削除しました。

## 構成

| 部品 | バージョン | 入手元 |
|---|---|---|
| Python | 3.13.5 | Debian 13 のシステム Python |
| LiteRT ランタイム | `ai-edge-litert` 2.4.1 | PyPI |
| LiteRT ソース | v2.4.2 | [google-ai-edge/LiteRT](https://github.com/google-ai-edge/LiteRT) |
| LiteRT C API（C/C++ アプリ用） | `libtensorflowlite_c.so.2`（v2.4.2 からビルド、XNNPACK 付き） | 同上 |
| libedgetpu | 16.0（LiteRT v2.4.2 向けビルド） | [feranick/libedgetpu](https://github.com/feranick/libedgetpu) |
| PyCoral | 2.0.3（cp313 向けビルド） | [feranick/pycoral](https://github.com/feranick/pycoral), [feranick/libcoral](https://github.com/feranick/libcoral) |
| カーネルドライバ | gasket / apex | [Mainline カーネル移植](linux_mainline_port.md)のもの |

TensorFlow Lite は LiteRT に改名され、Python ランタイムは `tflite-runtime` から `ai-edge-litert` に替わりました。Google 公式の libedgetpu と PyCoral は 2021 年の TensorFlow Lite 2.5 / Python 3.9 までで更新が止まっているため、コミュニティが維持している feranick 版をベースにしています。固定しているコミットは [versions.env](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/versions.env) にあります。

PyPI の `ai-edge-litert` は 2.4.1 が最新です。LiteRT の v2.4.1 と v2.4.2 の差分は Android とオプション周りだけで、ランタイム本体の `tflite/` は同一のため、v2.4.2 のソースでビルドしたものと組み合わせています。

## 前提

- PC に Docker と git。ソース取得とビルドにネットワークが必要です。
- ボードが Debian 13 / Mainline 7.3.0-imx-coral+ で起動し、`/dev/apex_0` を一般ユーザーが使えること。
- ボードからインターネットに接続できること（pip を使います）。
- ボードの sudo パスワード（`.deb` のインストールに使います）。

## ビルド { #build }

[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt) を、アプリと同じツールチェーン（[クロスコンパイラ](../setup/getting_started.md#cross-compiler)）でビルドします。リポジトリのルートで実行します。成果物は `build/edgetpu/dist/` に出力されます。

```bash
cmake -G Ninja -B build/edgetpu -S edgetpu -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/edgetpu
```

`cmake` の設定時と `cmake --build` で、次を行います。

| 段階 | 内容 |
|---|---|
| 設定時 | ビルド用 Docker イメージ `coral-edgetpu-builder`（Debian trixie + arm64 クロスコンパイラ）がなければ作成。`versions.env` で固定したコミットのソースを `edgetpu/src/` に取得してパッチを適用（固定コミットかパッチが変わったときだけ取り直す）。ビルドに使う flatc をビルド |
| ビルド | LiteRT（XNNPACK 付き）を 1 回だけビルドし、それを使って `libedgetpu.so.1`（std / max）、`_pywrap_coral`、LiteRT の C API の共有ライブラリ `libtensorflowlite_c.so.2` をビルド |
| ビルド（`packages`） | `.deb` と PyCoral の wheel を作成。C/C++ アプリのリンク用に、ボードに入れる `.deb` を `build/edgetpu/sysroot/` に展開 |

コンパイラ、flatc、`.deb` と wheel の作成は、どれもビルド用のコンテナの中で実行します（`cmake/docker/`）。LiteRT の `benchmark_model` は既定ではビルドせず、`apps/litert-benchmark` のビルド時に `--target benchmark` でビルドします（[LiteRT ベンチマーク](../development/litert_benchmark.md)）。

出力されるファイルは次のとおりです。

| ファイル | 内容 |
|---|---|
| `pycoral-2.0.3+litert2.4.2.std-cp313-cp313-linux_aarch64.whl` | PyCoral。`libedgetpu.so.1`（std）を同梱 |
| `pycoral-2.0.3+litert2.4.2.max-cp313-cp313-linux_aarch64.whl` | PyCoral。`libedgetpu.so.1`（max）を同梱 |
| `libedgetpu1-std_16.0litert2.4.2-1_arm64.deb` | libedgetpu（USB 接続時に動作周波数を抑える版） |
| `libedgetpu1-max_16.0litert2.4.2-1_arm64.deb` | libedgetpu（USB 接続時も最大周波数の版） |
| `libedgetpu-dev_16.0litert2.4.2-1_arm64.deb` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2_2.4.2-1_arm64.deb` | LiteRT の C API（`libtensorflowlite_c.so.2`） |
| `libtensorflowlite-c-dev_2.4.2-1_arm64.deb` | C API と XNNPACK デリゲートのヘッダー（`/usr/include/tflite/`） |

std と max の違いは USB Accelerator の動作周波数だけです。Dev Board の Edge TPU は PCIe 接続のため、どちらでも動作は変わりません。wheel は同梱する `libedgetpu.so.1` だけが違い、バージョン文字列の末尾（`.std` / `.max`）で区別できます。

## ボードへのインストール

```bash
edgetpu/install-board.sh
```

[install-board.sh](https://github.com/owhinata/coral-dev/blob/03e24389b14508e944487e8b1e14cd19757d7fc4/edgetpu/install-board.sh) は `.deb` と wheel をボードに転送し、次を行います。sudo のパスワードは端末から入力します（環境変数 `CORAL_SUDO_PASSWORD` でも指定できます）。

1. `libedgetpu1-std`（`--variant max` なら `libedgetpu1-max`）、`libedgetpu-dev`、LiteRT の C API（`libtensorflowlite-c2`、`libtensorflowlite-c-dev`）を `dpkg -i` でシステムにインストール
2. `~/.litert` を作成（`ensurepip` が無い場合、pip は `get-pip.py` で導入）
3. Pillow、`opencv-python-headless`、PyCoral の wheel を pip でインストール（`ai-edge-litert` は wheel の依存として入ります）
4. import と Edge TPU の検出を確認

`edgetpu/install-board.sh --venv-only` とすると 1 を省略します。wheel が `libedgetpu.so.1` を同梱しているため、PyCoral は root 権限なしでも動作します。

成功すると次のように表示されます。

```text
python 3.13.5 numpy 2.5.5 Pillow 13.0.0
ai-edge-litert 2.4.1 pycoral 2.0.3
edgetpu runtime: BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:53), RuntimeVersion(14)
edgetpu devices: [{'type': 'pci', 'path': '/dev/apex_0'}]
```

## std 版と max 版の切り替え

既定は std 版です。Coral USB Accelerator を最大周波数で動かしたいときは max 版に切り替えます。

```bash
edgetpu/install-board.sh --variant max --accept-max-warning   # max 版にする
edgetpu/install-board.sh                                      # std 版に戻す
```

スクリプトは `.deb` と wheel を同じ版に揃えて入れ替えます。`libedgetpu1-std` と `libedgetpu1-max` は同時にインストールできないため、反対側の版と `libedgetpu-dev` をいったん削除してから入れ直します。PyCoral は wheel に同梱したライブラリを使うので、`.deb` だけを入れ替えても PyCoral の速度は変わりません。

!!! warning "max 版は USB Accelerator が高温になります"

    `libedgetpu1-max` パッケージは、次の警告への同意を求めます。USB Accelerator は負荷と動作周波数によって高温になり、長時間動作させたあとに金属部分に触れると不快感ややけどの恐れがあります。最大周波数では周囲温度 25 °C 以下で使用してください（std 版は 35 °C 以下）。

    `--variant max` だけを指定すると、スクリプトはこの警告を表示して何も変更せずに終了します。`--accept-max-warning` を付けると、警告を読んだものとして扱い、パッケージの確認にも同じ回答を渡します。

Coral Dev Board の USB-A ポートに挿した USB Accelerator で、推論 100 回の中央値を測った結果です。出力はどの組み合わせでも同じでした。

| モデル | 内蔵 Edge TPU (PCIe) | USB、std 版 | USB、max 版 |
|---|---|---|---|
| MobileNet V2（鳥の分類） | 2.90 ms | 4.47 ms | 2.95 ms |
| SSD MobileNet V2（物体検出） | 11.75 ms | 17.37 ms | 13.98 ms |

Debian の rootfs を作る `kernel/debian13/prepare-rootfs.sh` も、4 番目の引数で版を選べます（[Debian 13 への移行](debian13_migration.md) を参照）。

## 使い方

```bash
source ~/.litert/bin/activate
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

`.deb` をシステムにインストールしてあれば、`load_delegate("libedgetpu.so.1")` と名前だけで指定しても同じビルドのライブラリが読み込まれます。C/C++ からは、LiteRT の C API（`libtensorflowlite_c.so.2`）と `edgetpu_c.h` を使います（[Edge TPU で画像分類（C++）](../development/edgetpu_classify.md)）。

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
| `load_delegate("libedgetpu.so.1")`（システムの `.deb`） | `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1.0` が読み込まれ、Scarlet Macaw 0.78516 |

同じ `classify_image.py` を置き換え前の Python 3.7 の環境で実行すると 0.75781、2 回目 2.84 ms でした。スコアの差の原因は切り分けていません。

!!! note "パイプライン推論"
    `PipelinedModelRunner` に 2 分割の Inception v3 を 1 台の Edge TPU で流すと、1 フレーム目は正しく、2 フレーム目以降の出力が全ゼロになります。置き換え前の Python 3.7 の環境でも同じ結果でした。

    原因は `PipelinedModelRunner` ではなく、分割モデルを 1 台の Edge TPU で共有することです。`PipelinedModelRunner` を使わずに 2 つのセグメントを交互に `invoke()` するだけで再現します。

    - `edgetpu_compiler --num_segments` が出力するセグメントは、同じパラメータキャッシュトークンを持ちます（試したモデルでは両方とも `0xcb25777a4375d7ef`）。キャッシュ対象のパラメータは 5.8 MB と 7.6 MB です。
    - libedgetpu は、トークンが同じモデルのパラメータは Edge TPU のキャッシュに同居できるものとして扱い、[トークンが変わったときだけキャッシュの記録を消します](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L374-L378)。一度キャッシュに載せたモデルは[再転送しません](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L401-L416)。
    - そのため 2 つ目のセグメントのパラメータを載せたあと、1 つ目のセグメントは再転送なしで実行されます。1 つ目のセグメントの出力が壊れ（非ゼロ要素数が 32039 から 85865 に変化）、それを入力にした 2 つ目のセグメントの出力が全ゼロになります。2 つのセグメントのパラメータがキャッシュ上で重なっているためと考えられますが、キャッシュ上の配置までは確認していません。
    - セグメントの間にトークンの異なる別モデルを 1 回実行してキャッシュの記録を消させると、全フレームで正しい結果になります（その場合は毎回パラメータを転送するので、セグメントあたり約 21 ms / 14 ms が約 35 ms / 32 ms になります）。

    分割モデルは 1 セグメントに 1 台の Edge TPU を割り当てる前提のもので、PyCoral のサンプル `model_pipelining_classify_image.py` もセグメント数より Edge TPU が少ないとエラーにします。Edge TPU が 1 台の Coral Dev Board 単体では、分割モデルのパイプライン実行はできません。分割していないモデルを 1 セグメントとして `PipelinedModelRunner` に流す場合は、全フレームで正しい結果になります。

    Coral USB Accelerator を USB-A ポートに挿して 2 台にすると動きます。1 つ目のセグメントを `pci:0`、2 つ目を `usb:0` に割り当てた `PipelinedModelRunner` で、20 フレームすべてが正しい結果になりました（28.8 ms/フレーム）。USB Accelerator 単体では、鳥の分類モデルの 2 回目以降の推論が 4.5〜4.7 ms でした（内蔵 Edge TPU は 2.8 ms、wheel 同梱の libedgetpu は `std` 版。`max` 版での値は「std 版と max 版の切り替え」を参照）。Mainline カーネルで USB-A ポートを使うには、`&usb_dwc3_1` に `snps,dis_u3_susphy_quirk` を入れた DTB が必要です。

    別件として、feranick 版の libcoral そのままでは、Edge TPU delegate を付けていないインタープリタ（CPU 用モデル）を `PipelinedModelRunner` に渡すと、コンストラクタ内でセグメンテーションフォルトになります。XNNPACK の有無は関係ありません。

    libcoral の `SegmentRunner` のコンストラクタが、インタープリタから Edge TPU のコンテキストを取り出し、[null かどうかを確かめずに参照している](https://github.com/feranick/libcoral/blob/4e721ac1e0c983b8b8eaffb68093869452c6ecc6/coral/pipeline/internal/segment_runner.h#L80-L86)ためです。Edge TPU delegate のないインタープリタではこのコンテキストが null になります。google-coral 版の libcoral も同じコードです。[libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) でこの 1 か所に null チェックを入れてあり、ここでビルドする wheel では CPU 用モデルも全フレーム正しい結果を返します。Edge TPU 用モデルの結果は変わりません。

## 仕組み

### include パスの読み替え

LiteRT のソースは `tflite/...` を include しますが、libedgetpu / libcoral / pycoral は TensorFlow 時代の `tensorflow/lite/...` を include します。ビルドディレクトリに `tensorflow/lite -> LiteRT/tflite` の[シンボリックリンク](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L103-L105)を置くことで、C++ ソースを変更せずにビルドしています。

### PyCoral と LiteRT のバージョンを揃える理由

PyCoral のネイティブ拡張 [`_pywrap_coral`](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L236-L273) は、`ai-edge-litert` が作った `tflite::Interpreter` のポインタ（`interpreter._native_handle()`）を受け取り、自分に静的リンクした LiteRT のコードで操作します。`ai-edge-litert` の wheel は TFLite の C++ シンボルを公開していないため、動的リンクはできません。クラスのメモリ配置が一致している必要があるので、wheel と同じバージョンの LiteRT ソースでビルドします。`ai-edge-litert` を更新するときは、`versions.env` の LiteRT も合わせて再ビルドしてください。

Python 拡張は未解決シンボルを許してリンクされるため、[ビルド後に未解決シンボルを検査](https://github.com/owhinata/coral-dev/blob/ef1359a31a645e19ffde20b27215b8dd8edd16ba/edgetpu/CMakeLists.txt#L275-L280)しています。

### libedgetpu の同梱

wheel は `pycoral/pybind/libedgetpu.so.1` を同梱し、`_pywrap_coral` が `RUNPATH=$ORIGIN` で読み込みます。PyCoral 側は[同梱ライブラリを優先する](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch#L25-L32)ようパッチを当てています。これにより venv は、システムにインストールされた libedgetpu のバージョンに左右されません。`--venv-only` なら root 権限なしでも使えます。

### feranick 版への変更

パッチは 3 本だけです。

| パッチ | 内容 |
|---|---|
| [pycoral.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch) | `tflite_runtime` より先に `ai_edge_litert` を import、同梱 libedgetpu を優先、依存を `ai-edge-litert` に変更 |
| [libedgetpu.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/libedgetpu.patch) | Debian パッケージのバージョンと依存（`libgcc1` → `libgcc-s1`） |
| [libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) | `PipelinedModelRunner` が Edge TPU delegate のないインタープリタでクラッシュしないよう null チェックを追加 |

feranick 版は Bazel で TensorFlow リポジトリを取り込みますが、ここでは LiteRT の CMake ビルドに載せた [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/CMakeLists.txt) を使います。libedgetpu のソース一覧は feranick 版の `makefile_build/Makefile` と同じです。

## 制限

- Edge TPU 用モデルを作る `edgetpu_compiler` は 2021 年の 16.0 で更新が止まっています。ランタイムを新しくしても、Edge TPU で実行できる演算は増えません。
- CPU 実行用の XNNPACK デリゲートは `ai-edge-litert` 側のものが使われます。PyCoral に静的リンクした LiteRT では無効にしています。
