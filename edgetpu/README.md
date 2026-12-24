# edgetpu — LiteRT 向け Edge TPU ユーザー空間スタック

Debian 13 (arm64) / Python 3.13 の Coral Dev Board で、LiteRT (`ai-edge-litert`) と
PyCoral を使うためのビルド一式です。PC 上のコンテナ（`apps/coral.sh` の `coral` コマンド）でクロスビルドします。

| 部品 | 元 | 内容 |
|---|---|---|
| LiteRT | `google-ai-edge/LiteRT` v2.4.2 | `tflite/` を XNNPACK 付きの静的ライブラリとしてビルド。C API は共有ライブラリ `libtensorflowlite_c.so.2` にも |
| libedgetpu | `feranick/libedgetpu` | LiteRT の `tflite/` に対してビルド（std / max） |
| PyCoral | `feranick/pycoral` + `feranick/libcoral` | cp313 用ネイティブ拡張 + wheel |

固定しているコミットとバージョンは `versions.env` にあります。

## 使い方

```bash
source apps/coral.sh                                  # シェルごとに 1 回
coral cmake -G Ninja -S edgetpu -B build/edgetpu
coral cmake --build build/edgetpu                     # .deb と wheel を build/edgetpu/dist/ に
coral cmake --build build/edgetpu --target benchmark  # LiteRT の benchmark_model を build/edgetpu/tools/ に（apps/litert-benchmark のビルドでも実行）
edgetpu/install-board.sh    # .deb をシステムに、PyCoral を ~/.litert にインストール
edgetpu/install-board.sh --variant max --accept-max-warning   # max 版に切り替え（std に戻すときは引数なし）
```

ソースは設定時に `versions.env` のコミットで `edgetpu/src/` に取得し、`patches/` を当てます。
CMake、コンパイラ、flatc、パッケージ作成は、すべて `coral` コマンドのコンテナ（`rootfs/Dockerfile`）の中で実行します。
成果物は `build/edgetpu/dist/` に出力されます。`benchmark_model` の使い方は
`docs/ja/development/litert_benchmark.md` を参照してください。

- `pycoral-2.0.3+litert2.4.2.std-cp313-cp313-linux_aarch64.whl` — `libedgetpu.so.1` (std) を同梱
- `pycoral-2.0.3+litert2.4.2.max-cp313-cp313-linux_aarch64.whl` — `libedgetpu.so.1` (max) を同梱
- `libedgetpu1-std` / `libedgetpu1-max` / `libedgetpu-dev` の `.deb`

ボード上では次のように使います。

```bash
source ~/.litert/bin/activate
python classify_image.py ...
```

## 設計メモ

- **include パス**: LiteRT は `tflite/...`、libedgetpu / libcoral / pycoral は
  `tensorflow/lite/...` を include するため、ビルドディレクトリに
  `tensorflow/lite -> LiteRT/tflite` のシンボリックリンクを置いています。
- **バージョンの一致**: PyCoral のネイティブ拡張は、`ai-edge-litert` の wheel が作った
  `tflite::Interpreter` のポインタを受け取り、自分に静的リンクした LiteRT のコードで
  操作します。そのため wheel と同じ LiteRT バージョンのソースでビルドする必要があります。
  PyPI の `ai-edge-litert` は 2.4.1 ですが、v2.4.1 と v2.4.2 で `tflite/` は同一です。
- **libedgetpu の同梱**: wheel 内の `pycoral/pybind/libedgetpu.so.1` を `RUNPATH=$ORIGIN`
  で読み込みます。venv はシステムの libedgetpu のバージョンに左右されず、
  `install-board.sh --venv-only` なら root 権限なしでも使えます。
- **std / max**: 違いは USB Accelerator の動作周波数だけで、PCIe 接続の内蔵 Edge TPU には
  影響しません。`install-board.sh --variant std|max` は `.deb` と wheel を同じ版に揃えて
  入れ替えます。max は USB Accelerator が高温になるため、`--accept-max-warning` を
  付けないと警告を表示して何もせずに終了します。
- **.deb**: `install-board.sh` が `libedgetpu1-std`（または `-max`）と `libedgetpu-dev` をシステムに
  インストールします。C++ から `edgetpu.h` を使う場合や、PyCoral を介さずに
  `load_delegate("libedgetpu.so.1")` する場合に使われます。
