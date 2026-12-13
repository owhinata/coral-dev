# edgetpuvision の調査

`edgetpuvision` は、Mendel Linux に入っている Coral 公式のカメラ用 Python パッケージです。カメラや動画の映像を Edge TPU で分類・検出し、結果を画面に表示するか、ブラウザに配信します。[カメラ物体検出のストリーミング](../development/camera_detect_stream.md) のサンプルを作る際に、流用できるかを調べました。

結論として、GStreamer と GPU（OpenGL ES）に強く依存しており、このリポジトリの構成（Mainline カーネル、Debian 13）ではそのままは動きません。

!!! note "調査の対象と範囲"
    移行前の eMMC バックアップから取り出した Mendel の rootfs に入っている実物（Debian パッケージ `python3-edgetpuvision` 8-1、Python パッケージとしては 7.0）のソースを読んだ結果です。実際に動かしてはいません。配布元のリポジトリは確認していません（パッケージの `copyright` の Source は `https://coral.ai`、GitHub の `google-coral` 配下にはありません）。ライセンスは Apache 2.0 です。

## 構成

| 場所 | 内容 |
|---|---|
| `/usr/bin/edgetpu_detect`、`edgetpu_classify` | 結果をボードにつないだディスプレイに表示 |
| `/usr/bin/edgetpu_detect_server`、`edgetpu_classify_server` | 結果をブラウザに配信 |
| `/usr/bin/edgetpu_demo` | 付属の動画でのデモ（`--device` は画面表示、`--stream` は配信） |
| `/usr/lib/python3/dist-packages/edgetpuvision/` | 本体（約 2100 行）。GStreamer パイプラインの組み立て、推論、SVG の生成、配信サーバー |
| `/usr/lib/aarch64-linux-gnu/gstreamer-1.0/python/` | Python で書かれた GStreamer エレメント 3 つ（`glbox`、`glsvgoverlaysink`、`glsvgoverlaysrc`、計約 1300 行） |

入力は `--source` で指定します。カメラは `/dev/video0:YUY2:640x480:30/1` の形式（デバイス、画素形式、サイズ、フレームレート）で、mp4 や画像ファイルも指定できます。推論は PyCoral（`edgetpu.make_interpreter`、`edgetpu.run_inference`、`detect.get_objects`）を呼びます。`--model` にカンマ区切りで複数のモデルを渡すと、実行中に切り替えられます。

## 仕組み

全体が GStreamer のパイプラインです。カメラ入力を `tee` で 2 つに分け、片方を推論、もう片方を表示または配信に使います。

### 推論側

```
v4l2src → glupload → glfilterbin filter=glbox → video/x-raw,format=RGB,<モデルの入力サイズ> → appsink
```

- 縮小と RGB への変換を GPU で行います。`glbox` は `GstGL.GLFilter` を継承した Python のエレメントで、PyOpenGL（GLES3）でシェーダーを動かします。
- Python に渡るのはモデルの入力サイズの RGB 画像だけです。`appsink` は `max-buffers=1`、`drop=true` で、推論が間に合わないフレームは捨てます。

### 画面表示（`edgetpu_detect`）

- 検出結果は SVG の文字列にします（`svg.py`、`detect.py` の `overlay()`）。
- `glsvgoverlaysink` が librsvg と cairo で SVG を描き、GPU 上で映像に重ねて表示します。DMABUF のバッファを使います。

### ブラウザ配信（`edgetpu_detect_server`）

```
v4l2src → videoconvert → x264enc (ultrafast, zerolatency, key-int-max=5) → h264parse → appsink
```

- 映像はソフトウェアの x264 で H.264（baseline）にします。既定のビットレートは 1 Mbps（`--bitrate`）です。mp4 が入力のときは再エンコードせず、ファイルの H.264 をそのまま送ります。
- 配信サーバーは自前の実装です。Web 用に 4664 番、ほかに TCP の 4665 番と 4666 番で待ち受けます。
- ブラウザには WebSocket（`/stream`）で、Protocol Buffers のメッセージとして H.264 の NAL と SVG を送ります。
- ブラウザ側は JavaScript の H.264 デコーダ（Broadway）で再生し、SVG を映像の上に重ねます。映像そのものには何も描き込みません。

## camera-detect-stream との比較

| 項目 | edgetpuvision | camera-detect-stream |
|---|---|---|
| 縮小・色変換 | GPU（GLES3 のシェーダー） | CPU（行を間引いてコピー） |
| 映像の圧縮 | H.264（x264、既定 1 Mbps） | JPEG（640x480、30 fps で実測約 9 Mbps） |
| 配信 | WebSocket + JavaScript のデコーダ | HTTP の `multipart/x-mixed-replace` |
| 重畳 | ブラウザ側で SVG を重ねる | ボード側で映像に描き込む |
| 依存 | GStreamer、PyGObject、PyOpenGL、cairo、librsvg、protobuf、Weston | OpenCV、v4l-utils |
| コード量 | 約 3500 行 + JavaScript | 約 420 行 |

## このリポジトリの構成で動かない理由

- **GPU が未対応**: Mainline カーネルへの移植では GPU と HDMI が動いていません（[Mainline Linux 7.3 への移植](linux_mainline_port.md)）。推論側のパイプラインは `glupload` と `glbox` が前提で、配信だけを使う場合でも GPU が必要です。
- **依存パッケージが入っていない**: `python3-edgetpuvision` は GStreamer 一式（`gstreamer1.0-gl`、`-plugins-good` / `-bad` / `-ugly`、`python3-gst-1.0`、Python プラグインローダー）、`python3-gi`、`python3-opengl`、`python3-cairo`、`python3-protobuf`、`weston` に依存します。今の rootfs にはどれも入れていません。
- **カメラの形式が違う**: 既定の `--source` は YUY2 の 640x480 または 1280x720 です。Mainline の ov5645 ドライバは UYVY で、解像度は 1280x960、1920x1080、2592x1944 の 3 つだけです。また、撮影前に `media-ctl` で各段のフォーマットを揃える必要があります。
- **PyCoral の版**: `pycoral>=1.0.0` を要求します。API は今の PyCoral 2.0.3 にもありますが、動作は確認していません。

移植するなら、`glupload` と `glbox` をソフトウェアの `videoconvert` と `videoscale` に置き換えることになります。その場合、[キャプチャバッファの読み出しの遅さ](linux_mainline_port.md)が GStreamer の中で同じように効くはずですが、試していません。

## 参考にできる点

- **重畳をブラウザ側で行う**: 映像に描き込まないので、描画と再圧縮の負荷がボードにかかりません。camera-detect-stream では 1280x960 の JPEG 圧縮に約 25 ms かかり、これが律速になっています。
- **H.264 で送る**: 帯域が JPEG の約 1/9 で済みます。ただし i.MX 8M Quad にはハードウェアの H.264 エンコーダがなく、x264 のソフトウェアエンコードになります。CPU 負荷は測っていません。
- **推論用の画像だけを CPU に渡す**: GPU が使える環境では、フル解像度の映像を CPU で読まずに済みます。
