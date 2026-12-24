# LiteRT + Python 3.13 で PyCoral を使う

Debian 13 に移行した Coral Dev Board で、システムの Python 3.13 と LiteRT（`ai-edge-litert`）から Edge TPU を使うための手順と、その環境を構築した記録です。libedgetpu と PyCoral は、LiteRT のソースに対してクロスビルドします。libedgetpu はボードのシステムに、PyCoral はボードの venv にインストールします。

[Debian 13 への移行](debian13_migration.md)の時点では、Mendel からコピーした Python 3.7 の環境（`~/.venvs/pycoral`）を使っていました。その環境は、このページの環境に置き換えて削除しました。

## 構成

| コンポーネント | バージョン | 入手元 |
|---|---|---|
| Python | 3.13.5 | Debian 13 のシステムの Python |
| LiteRT ランタイム | `ai-edge-litert` 2.4.1 | PyPI |
| LiteRT のソース | v2.4.2 | [google-ai-edge/LiteRT](https://github.com/google-ai-edge/LiteRT) |
| LiteRT の C API（C/C++ アプリ用） | `libtensorflowlite_c.so.2`（v2.4.2 からビルド、XNNPACK 付き） | 同上 |
| libedgetpu | 16.0（LiteRT v2.4.2 向けにビルド） | [feranick/libedgetpu](https://github.com/feranick/libedgetpu) |
| PyCoral | 2.0.3（cp313 向けにビルド） | [feranick/pycoral](https://github.com/feranick/pycoral)、[feranick/libcoral](https://github.com/feranick/libcoral) |
| カーネルドライバー | gasket / apex | [Mainline カーネル移植](linux_mainline_port.md)のドライバー |

TensorFlow Lite は LiteRT に改名され、Python のランタイムは `tflite-runtime` から `ai-edge-litert` に変わりました。Google 公式の libedgetpu と PyCoral は、2021 年の TensorFlow Lite 2.5 / Python 3.9 向けのバージョンを最後に、更新されていません。そのため、コミュニティがメンテナンスしている feranick 版をベースにしています。固定しているコミットは、[versions.env](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/versions.env) に書いてあります。

PyPI の `ai-edge-litert` の最新バージョンは 2.4.1 です。LiteRT の v2.4.1 と v2.4.2 の差分は、Android とオプションに関する部分だけです。ランタイム本体の `tflite/` は同一なので、PyPI の wheel と、v2.4.2 のソースからビルドしたバイナリを組み合わせています。

## 前提条件

- PC で Docker を使えること。コンパイラー、git、CMake、Ninja は、コンテナに含まれています。ソースの取得とビルドには、ネットワーク接続が必要です。
- ボードが Debian 13 と Mainline カーネル 7.3.0-imx-coral+ で起動し、一般ユーザーが `/dev/apex_0` を使えること。
- ボードからインターネットに接続できること（pip を使います）。
- ボードの sudo パスワード（`.deb` のインストールに使います）。

## ビルド { #build }

[edgetpu/CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt) を、アプリと同じコンテナ（[アプリのビルド環境](../setup/getting_started.md#cross-compiler)）の中でビルドします。次のコマンドを、リポジトリのルートで実行します。ビルド成果物は `build/edgetpu/dist/` に出力されます。

```bash
source apps/coral.sh    # シェルごとに 1 回
coral cmake -G Ninja -S edgetpu -B build/edgetpu
coral cmake --build build/edgetpu
```

`coral cmake` の設定時と `coral cmake --build` の実行時に、次の処理を行います。

| ステージ | 内容 |
|---|---|
| 設定時 | `versions.env` で固定したコミットのソースを `edgetpu/src/` に取得し、パッチを適用します（固定したコミットかパッチが変わったときだけ、取得し直します）。ビルド中に使う flatc をビルドします。 |
| ビルド | LiteRT（XNNPACK 付き）を 1 回だけビルドします。その LiteRT を使って、`libedgetpu.so.1`（std / max）、`_pywrap_coral`、LiteRT の C API の共有ライブラリ `libtensorflowlite_c.so.2` をビルドします。 |
| ビルド（`packages`） | `.deb` と PyCoral の wheel を作成します。C/C++ アプリのリンク用に、ボードにインストールする `.deb` を `build/edgetpu/sysroot/` に展開します。 |

CMake、コンパイラー、flatc、`.deb` と wheel の作成は、すべて `coral` コマンドのコンテナ（Docker イメージ `coral-rootfs-builder`、Debian trixie + arm64 クロスコンパイラー）の中で実行します。flatc は、ビルド中に PC で実行するため、コンテナの x86-64 のコンパイラーでビルドします。LiteRT の `benchmark_model` は、既定ではビルドしません。`apps/litert-benchmark` のビルドが、`--target benchmark` を指定してビルドします（[LiteRT ベンチマーク](../development/litert_benchmark.md)）。

ビルドは、次のファイルを出力します。

| ファイル | 内容 |
|---|---|
| `pycoral-2.0.3+litert2.4.2.std-cp313-cp313-linux_aarch64.whl` | PyCoral。`libedgetpu.so.1`（std）を同梱 |
| `pycoral-2.0.3+litert2.4.2.max-cp313-cp313-linux_aarch64.whl` | PyCoral。`libedgetpu.so.1`（max）を同梱 |
| `libedgetpu1-std_16.0litert2.4.2-1_arm64.deb` | libedgetpu（USB 接続時に動作周波数を抑える版） |
| `libedgetpu1-max_16.0litert2.4.2-1_arm64.deb` | libedgetpu（USB 接続時も最大周波数で動作する版） |
| `libedgetpu-dev_16.0litert2.4.2-1_arm64.deb` | `edgetpu.h` / `edgetpu_c.h` |
| `libtensorflowlite-c2_2.4.2-1_arm64.deb` | LiteRT の C API（`libtensorflowlite_c.so.2`） |
| `libtensorflowlite-c-dev_2.4.2-1_arm64.deb` | C API と XNNPACK デリゲートのヘッダー（`/usr/include/tflite/`） |

std 版と max 版の違いは、USB Accelerator の動作周波数だけです。Dev Board の Edge TPU は PCIe 接続なので、どちらの版でも動作は変わりません。wheel は、同梱する `libedgetpu.so.1` だけが std 版と max 版で異なります。どちらの版の wheel かは、バージョン文字列の末尾（`.std` / `.max`）で区別できます。

## ボードへのインストール

```bash
edgetpu/install-board.sh
```

[install-board.sh](https://github.com/owhinata/coral-dev/blob/03e24389b14508e944487e8b1e14cd19757d7fc4/edgetpu/install-board.sh) は、`.deb` と wheel をボードに転送し、次の処理を行います。sudo のパスワードは、端末から入力します（環境変数 `CORAL_SUDO_PASSWORD` でも指定できます）。

1. `libedgetpu1-std`（`--variant max` を指定したときは `libedgetpu1-max`）、`libedgetpu-dev`、LiteRT の C API（`libtensorflowlite-c2`、`libtensorflowlite-c-dev`）を、`dpkg -i` でシステムにインストールします。
2. venv `~/.litert` を作成します（`ensurepip` がない場合は、`get-pip.py` で pip をインストールします）。
3. Pillow、`opencv-python-headless`、PyCoral の wheel を、pip でインストールします（`ai-edge-litert` は、wheel の依存パッケージとしてインストールされます）。
4. モジュールの import と、Edge TPU の検出を確認します。

`edgetpu/install-board.sh --venv-only` を実行すると、手順 1 を省略します。wheel が `libedgetpu.so.1` を同梱しているので、PyCoral は root 権限なしでも使えます。

インストールに成功すると、次のように表示されます。

```text
python 3.13.5 numpy 2.5.5 Pillow 13.0.0
ai-edge-litert 2.4.1 pycoral 2.0.3
edgetpu runtime: BuildLabel(COMPILER=14.2.0,DATE=Dec 12 2026,TIME=03:49:53), RuntimeVersion(14)
edgetpu devices: [{'type': 'pci', 'path': '/dev/apex_0'}]
```

## std 版と max 版の切り替え { #std-max }

既定は std 版です。Coral USB Accelerator を最大周波数で動作させるときは、max 版に切り替えます。

```bash
edgetpu/install-board.sh --variant max --accept-max-warning   # max 版に切り替える
edgetpu/install-board.sh                                      # std 版に戻す
```

スクリプトは、`.deb` と wheel の両方を、同じ版に入れ替えます。`libedgetpu1-std` と `libedgetpu1-max` は、同時にインストールできません。そのため、スクリプトは、もう一方の版と `libedgetpu-dev` を削除してから、指定した版と `libedgetpu-dev` をインストールします。PyCoral は wheel に同梱したライブラリを使うので、`.deb` だけを入れ替えても、PyCoral での推論の速度は変わりません。

!!! warning "max 版では USB Accelerator が高温になります"

    `libedgetpu1-max` パッケージは、次の警告への同意を求めます。USB Accelerator は、負荷と動作周波数によっては高温になります。長時間動作させた後に金属部分に触れると、不快感ややけどの恐れがあります。最大周波数では、周囲温度 25 ℃ 以下で使用してください（std 版は 35 ℃ 以下）。

    `--variant max` だけを指定すると、スクリプトはこの警告を表示し、何も変更せずに終了します。`--accept-max-warning` も指定すると、スクリプトは、警告を読んだものとして扱います。パッケージの確認にも、同じ回答を渡します。

次の表は、内蔵 Edge TPU と、Coral Dev Board の USB-A ポートに接続した USB Accelerator で、推論の時間を測定した結果です。値は、推論 100 回の中央値です。モデルの出力は、どの組み合わせでも同じでした。

| モデル | 内蔵 Edge TPU（PCIe） | USB、std 版 | USB、max 版 |
|---|---|---|---|
| MobileNet V2（鳥の分類） | 2.90 ms | 4.47 ms | 2.95 ms |
| SSD MobileNet V2（物体検出） | 11.75 ms | 17.37 ms | 13.98 ms |

Debian の rootfs を作成する `rootfs/build.sh` でも、引数で版を指定できます（`rootfs/build.sh max --accept-max-warning`。[Debian 13 への移行](debian13_migration.md#rootfs)を参照）。

## 使い方

```bash
source ~/.litert/bin/activate
cd ~/work/pycoral-examples
python classify_image.py -m mobilenet_v2_1.0_224_inat_bird_quant_edgetpu.tflite \
    -l inat_bird_labels.txt -i parrot.jpg
```

PyCoral の API は、変更なしで使えます。PyCoral を使わずに LiteRT から直接デリゲートを読み込む場合は、wheel に同梱されたライブラリのパスを指定します。

```python
import os
import pycoral.pybind
from ai_edge_litert.interpreter import Interpreter, load_delegate

lib = os.path.join(os.path.dirname(pycoral.pybind.__file__), "libedgetpu.so.1")
interpreter = Interpreter(model_path="model_edgetpu.tflite",
                          experimental_delegates=[load_delegate(lib)])
```

`.deb` をシステムにインストールしている場合は、`load_delegate("libedgetpu.so.1")` のように名前だけを指定しても、同じビルドのライブラリが読み込まれます。C/C++ のアプリでは、LiteRT の C API（`libtensorflowlite_c.so.2`）と `edgetpu_c.h` を使います（[Edge TPU で画像分類（C++）](../development/edgetpu_classify.md)）。

## 動作確認結果

[PyCoral API Examples](../development/pycoral_examples.md) のサンプルを、新しい環境で実行した結果です。「2 回目」は、2 回目の `interpreter.invoke()` にかかった時間です（1 回目の時間は、Edge TPU へのモデルの読み込みを含みます）。

| サンプル | 結果 |
|---|---|
| `classify_image.py` | Scarlet Macaw 0.78516、2 回目 2.83 ms |
| `detect_image.py` | tie 0.840 / person 0.805、2 回目 10.91 ms |
| `semantic_segmentation.py` | 2 回目 86.32 ms |
| `movenet_pose_estimation.py` | キーポイントを出力しました |
| `small_object_detection.py` | 検出結果を出力しました |
| `imprinting_learning.py` | Top-1 98 % |
| `backprop_last_layer.py` | テスト精度 89.37 % |
| `edgetpu.run_inference()` | `interpreter.invoke()` と同じ結果でした |
| `load_delegate("libedgetpu.so.1")`（システムの `.deb`） | `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1.0` が読み込まれ、結果は Scarlet Macaw 0.78516 でした |

同じ `classify_image.py` を、置き換える前の Python 3.7 の環境で実行したときは、スコアが 0.75781、2 回目の推論が 2.84 ms でした。スコアの差の原因は未確認です。

!!! note "パイプライン推論"
    2 つのセグメントに分割した Inception v3 を、1 台の Edge TPU で `PipelinedModelRunner` を使って実行すると、1 フレーム目の出力は正しく、2 フレーム目以降の出力はすべてゼロになりました。置き換える前の Python 3.7 の環境でも、同じ結果でした。

    原因は `PipelinedModelRunner` ではなく、分割したモデルのセグメントが 1 台の Edge TPU を共有することです。`PipelinedModelRunner` を使わずに、2 つのセグメントの `invoke()` を交互に呼び出すだけで、同じ現象が再現しました。

    - `edgetpu_compiler --num_segments` が出力するセグメントは、同じパラメーターキャッシュトークンを持ちます（確認したモデルでは、両方とも `0xcb25777a4375d7ef` でした）。キャッシュ対象のパラメーターは、5.8 MB と 7.6 MB でした。
    - libedgetpu は、トークンが同じモデルのパラメーターを、Edge TPU のキャッシュに同時に格納できるものとして扱います。[キャッシュの記録を削除するのは、トークンが変わったときだけです](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L374-L378)。キャッシュに格納済みのモデルのパラメーターは、[再転送しません](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc#L401-L416)。
    - そのため、2 つ目のセグメントのパラメーターをキャッシュに格納した後も、1 つ目のセグメントは、パラメーターの再転送なしで実行されます。このとき、1 つ目のセグメントの出力は不正な値になりました（非ゼロの要素数が 32039 から 85865 に変化）。その出力を入力にした 2 つ目のセグメントの出力は、すべてゼロになりました。2 つのセグメントのパラメーターがキャッシュ上で重なっていることが原因と推測していますが、キャッシュ上の配置は未確認です。
    - セグメントの実行の間に、トークンの異なる別のモデルを 1 回実行して、libedgetpu にキャッシュの記録を削除させると、すべてのフレームで正しい結果になりました（この場合は毎回パラメーターを転送するので、セグメントあたりの時間は、約 21 ms / 14 ms から約 35 ms / 32 ms に増えました）。

    分割したモデルは、1 つのセグメントに 1 台の Edge TPU を割り当てて使う前提のものです。PyCoral のサンプル `model_pipelining_classify_image.py` も、Edge TPU の数がセグメント数より少ないとエラーになります。そのため、Edge TPU が 1 台の Coral Dev Board 単体では、分割したモデルをパイプラインで実行できません。分割していないモデルを 1 つのセグメントとして `PipelinedModelRunner` で実行した場合は、すべてのフレームで正しい結果になりました。

    Coral USB Accelerator を USB-A ポートに接続して Edge TPU を 2 台にすると、分割したモデルをパイプラインで実行できました。1 つ目のセグメントを `pci:0`、2 つ目のセグメントを `usb:0` に割り当てた `PipelinedModelRunner` で、20 フレームすべてが正しい結果になりました（1 フレームあたり 28.8 ms）。USB Accelerator 単体では、鳥の分類モデルの 2 回目以降の推論が 4.5〜4.7 ms でした（内蔵 Edge TPU では 2.8 ms。wheel に同梱した libedgetpu は `std` 版。`max` 版での値は[std 版と max 版の切り替え](#std-max)を参照）。Mainline カーネルで USB-A ポートを使うには、`&usb_dwc3_1` に `snps,dis_u3_susphy_quirk` を追加した DTB が必要です。

    これとは別に、feranick 版の libcoral を変更せずに使うと、Edge TPU デリゲートを設定していないインタープリター（CPU 用モデル）を `PipelinedModelRunner` に渡したときに、コンストラクター内でセグメンテーションフォルトが発生します。XNNPACK が有効か無効かは関係しません。

    原因は、libcoral の `SegmentRunner` のコンストラクターが、インタープリターから Edge TPU のコンテキストを取得し、[null かどうかを確認せずに参照している](https://github.com/feranick/libcoral/blob/4e721ac1e0c983b8b8eaffb68093869452c6ecc6/coral/pipeline/internal/segment_runner.h#L80-L86)ことです。Edge TPU デリゲートのないインタープリターでは、このコンテキストが null になります。google-coral 版の libcoral も同じコードです。[libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) で、この 1 か所に null チェックを追加しています。このリポジトリでビルドした wheel では、CPU 用モデルでも、すべてのフレームで正しい結果が返りました。Edge TPU 用モデルの結果は変わりませんでした。

## 仕組み

### include パスの読み替え

LiteRT のソースは `tflite/...` を include します。一方、libedgetpu、libcoral、pycoral は、TensorFlow に含まれていた時期のパス `tensorflow/lite/...` を include します。ビルドディレクトリに `tensorflow/lite -> LiteRT/tflite` の[シンボリックリンク](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L113-L115)を作成して、C++ のソースを変更せずにビルドしています。

### PyCoral と LiteRT のバージョンを揃える理由

PyCoral のネイティブ拡張 [`_pywrap_coral`](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L246-L282) は、`ai-edge-litert` が生成した `tflite::Interpreter` のポインター（`interpreter._native_handle()`）を受け取ります。そして、`_pywrap_coral` に静的リンクした LiteRT のコードで、そのオブジェクトを操作します。`ai-edge-litert` の wheel は TFLite の C++ シンボルを公開していないので、動的リンクはできません。両者でクラスのメモリーレイアウトが一致している必要があるため、wheel と同じバージョンの LiteRT のソースでビルドします。`ai-edge-litert` を更新するときは、`versions.env` の LiteRT のバージョンも合わせて変更し、再ビルドしてください。

Python の拡張モジュールは、未解決のシンボルを許可してリンクされます。そのため、[ビルド後に未解決のシンボルを検査](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt#L284-L289)しています。

### libedgetpu の同梱

wheel は `pycoral/pybind/libedgetpu.so.1` を同梱しています。`_pywrap_coral` は、このライブラリを `RUNPATH=$ORIGIN` で読み込みます。PyCoral には、[同梱したライブラリを優先する](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch#L25-L32)パッチを適用しています。これにより、venv の PyCoral は、システムにインストールされた libedgetpu のバージョンに依存しません。`--venv-only` を指定してインストールすれば、root 権限なしで使えます。

### feranick 版への変更

適用するパッチは、次の 3 つだけです。

| パッチ | 内容 |
|---|---|
| [pycoral.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/pycoral.patch) | `tflite_runtime` より先に `ai_edge_litert` を import、同梱した libedgetpu を優先、依存パッケージを `ai-edge-litert` に変更 |
| [libedgetpu.patch](https://github.com/owhinata/coral-dev/blob/741c1a54e391822320447b8c4d8688ad0f78ad72/edgetpu/patches/libedgetpu.patch) | Debian パッケージのバージョンと依存パッケージ（`libgcc1` → `libgcc-s1`）を変更 |
| [libcoral.patch](https://github.com/owhinata/coral-dev/blob/bb040638fcae17a26025d274faa2c7fd4761fc67/edgetpu/patches/libcoral.patch) | `PipelinedModelRunner` が Edge TPU デリゲートのないインタープリターでクラッシュしないように、null チェックを追加 |

feranick 版は、Bazel で TensorFlow のリポジトリを取得してビルドします。このリポジトリでは、その代わりに、LiteRT の CMake ビルドをベースにした [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/c4ca47cfc46c3f35dfa4c1209274c806321c1fc0/edgetpu/CMakeLists.txt) を使います。libedgetpu のソースファイルの一覧は、feranick 版の `makefile_build/Makefile` と同じです。

## 制限事項

- Edge TPU 用のモデルを生成する `edgetpu_compiler` は、2021 年の 16.0 を最後に更新されていません。ランタイムを新しくしても、Edge TPU で実行できる演算は増えません。
- このページを作成した時点では、PyCoral に静的リンクする LiteRT で XNNPACK を無効にしていました。CPU での実行には、`ai-edge-litert` に含まれる XNNPACK デリゲートが使われました。現在は、XNNPACK 付きでビルドした LiteRT を PyCoral にも静的リンクしています（[ビルド](#build)）。現在の構成で、CPU での実行にどちらの XNNPACK デリゲートが使われるかは未確認です。
