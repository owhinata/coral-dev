# edgetpu — LiteRT 向け Edge TPU ユーザー空間スタック

Debian 13 (arm64) / Python 3.13 の Coral Dev Board で、LiteRT (`ai-edge-litert`) と
PyCoral を使うためのビルド一式です。PC 上の Docker でクロスビルドします。

| 部品 | 元 | 内容 |
|---|---|---|
| LiteRT | `google-ai-edge/LiteRT` v2.4.2 | `tflite/` を静的ライブラリとしてビルド |
| libedgetpu | `feranick/libedgetpu` | LiteRT の `tflite/` に対してビルド（std / max） |
| PyCoral | `feranick/pycoral` + `feranick/libcoral` | cp313 用ネイティブ拡張 + wheel |

固定しているコミットとバージョンは `versions.env` にあります。

## 使い方

```bash
edgetpu/build.sh all        # image + fetch + build + package
edgetpu/install-board.sh    # ボードに ~/.venvs/litert を作成してインストール
```

成果物は `edgetpu/out/dist/` に出力されます。

- `pycoral-2.0.3+litert2.4.2-cp313-cp313-linux_aarch64.whl` — `libedgetpu.so.1` (std) を同梱
- `libedgetpu1-std` / `libedgetpu1-max` / `libedgetpu-dev` の `.deb`

ボード上では次のように使います。

```bash
source ~/.venvs/litert/bin/activate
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
  で読み込みます。root 権限が不要で、Mendel 由来の
  `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`（`~/.venvs/pycoral` の Python 3.7 用）と
  共存できます。
- **.deb**: システム全体に入れる場合用です。入れると Mendel 由来の libedgetpu を
  置き換えるため、Python 3.7 の venv は動かなくなります。
