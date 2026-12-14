# edgetpuvision の調査

`edgetpuvision` は、Mendel Linux に入っている Coral 公式のカメラ用 Python パッケージです。カメラや動画の映像を Edge TPU で分類・検出し、結果を画面に表示するか、ブラウザに配信します。[カメラ物体検出のストリーミング](../development/camera_detect_stream.md) のサンプルを作る際に、流用できるかを調べました。

結論として、GStreamer と GPU（OpenGL ES）に強く依存しており、このリポジトリの構成（Mainline カーネル、Debian 13）ではそのままは動きません。その後 GPU と HDMI が動くようになったので、パッチを当てて動かせるようにしました。使い方は [edgetpuvision](../development/edgetpuvision.md) を参照してください。

!!! note "調査の対象と範囲"
    移行前の eMMC バックアップから取り出した Mendel の rootfs に入っている実物（Debian パッケージ `python3-edgetpuvision` 8-1、Python パッケージとしては 7.0）のソースを読んだ結果です。「構成」「仕組み」「比較」の各節は、この元の実装（Mendel 上では動かしていません）について書いています。配布元のリポジトリは [coral.googlesource.com/edgetpuvision](https://coral.googlesource.com/edgetpuvision) で、コミット `d17d7fdf`（2021-10-04）が Mendel のものと同じ内容です（GitHub の `google-coral` 配下にはありません）。ライセンスは Apache 2.0 です。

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

## このリポジトリの構成でそのまま動かない理由

調査した時点では GPU と HDMI が未対応でした。その後どちらも動くようになり（[Mainline Linux 7.3 への移植](linux_mainline_port.md)）、次の点に手を入れて移植しました。変更の一覧は [edgetpuvision](../development/edgetpuvision.md) にあります。

- **OpenGL ES 3 が必要**: `glsvgoverlaysink` は頂点配列オブジェクトなど ES 3 の機能を使います。etnaviv（GC7000）は ES 2.0 までです。また、クエリの参照カウントを直接書き換えるなど PyGObject の内部動作に依存していて、今の PyGObject では動きません。表示は GStreamer 標準の `overlaycomposition` と `glimagesink` に置き換えました。
- **RGB での読み出しができない**: 推論側は GPU のテクスチャを RGB で読み出します。etnaviv で読み出せるのは RGBA だけなので、RGBA で読んで `videoconvert` でアルファを落とします。
- **依存パッケージが入っていない**: GStreamer 一式（`gstreamer1.0-gl`、`-plugins-good` / `-bad` / `-ugly`、`python3-gst-1.0`、Python プラグインローダー）、`python3-gi`、`python3-opengl`、`python3-cairo`、`gir1.2-gtk-3.0`、`gir1.2-rsvg-2.0` が必要です。`prepare-rootfs.sh` に追加しました。これらはシステムの `python3` 用なので、PyCoral の venv からはシステムのパッケージのパスを後ろに追加して使います。
- **カメラの形式が違う**: 既定の `--source` は YUY2 の 640x480 または 1280x720 です。Mainline の ov5645 ドライバは UYVY で、解像度は 1280x960、1920x1080、2592x1944 の 3 つだけです。また、取り込みの前に `media-ctl` で各エンティティに形式を設定する必要があります。
- **API の変更**: `GstVideo.VideoInfo.from_caps()`、`collections.Sequence` など、GStreamer 1.26 と Python 3.13 でなくなった API を使っています。Protocol Buffers の生成済みファイルも今の protobuf では読み込めません。

PyCoral の API（`pycoral.adapters`、`pycoral.utils.edgetpu`）は 2.0.3 でそのまま使えました。

### 30 fps にするために必要だったこと {#30-fps}

カメラは 30 fps、検出モデルの推論は 11〜12 ms ですが、移植した直後は配信が約 15 fps、検出が約 22 fps でした。原因は 2 つあり、それぞれ次のように直しました。

**配信: キャプチャバッファの読み出しが遅い。** 推論と画面表示は、`v4l2src` を `io-mode=dmabuf` にして `glupload` がバッファを GPU に直接取り込むので、CPU はフル解像度の映像を読みません。配信だけは元のコードのとおり `videoconvert ! x264enc` で、CPU がキャプチャバッファを読みます。このバッファは [キャッシュを使わないメモリ](linux_mainline_port.md) だったため、UYVY から I420 への変換に 1 フレーム 41 ms かかっていました（x264 自体は 1280x960 を 30 fps で圧縮できます）。カーネル側でキャプチャバッファをキャッシュ付きのメモリにしたところ（`kernel/patches/0020`）、同じ変換が 3.9 ms になり、配信は 30 fps になりました。

| 経路（1280x960） | パッチなし | パッチあり |
|---|---|---|
| キャプチャのみ | 30 fps | 30 fps |
| キャプチャ + `videoconvert`（UYVY → I420） | 24 fps（41 ms/フレーム） | 30 fps（3.9 ms/フレーム） |
| キャプチャ + `videoconvert` + `x264enc` | 15 fps | 30 fps |

カーネルを変えずに済ませる方法も試しましたが、30 fps には届きませんでした。

- 色変換を GPU で行い RGBA で読み戻す: 1280x960 の読み戻しが間に合わず、配信 8 fps、検出 16 fps に下がりました。
- `videoconvert n-threads=4`: 配信 24 fps、検出 20 fps で、CPU を約 280 % 使います。

**検出: 推論のコールバックが GPU の処理を待たせている。** 元のパイプラインでは、`glbox`（GPU での縮小）と appsink のコールバック（推論、結果の取り出し、SVG の生成）が同じスレッドで順番に動きます。検出では GPU 側に約 16 ms、コールバックに約 33 ms かかり、合計約 50 ms で 20 fps 前後になっていました。appsink の前に `queue` を入れてコールバックを別スレッドにすると、両者が並行して動き、30 fps になります。

ただし `queue` を入れるだけでは終了時に固まります。Python のコールバックが GL のバッファを解放するとき GL スレッドを待ちますが、その GL スレッドは Python で書かれた `glbox` を動かすために Python のロック（GIL）を待つからです。そこで `queue` の手前に `videoconvert` を置き、GPU からの読み戻しと RGBA → RGB の変換を C の要素で済ませて、コールバックには通常のメモリだけを渡すようにしました。

```
... ! glfilterbin filter=glbox ! video/x-raw,format=RGBA ! videoconvert ! video/x-raw,format=RGB
    ! queue max-size-buffers=1 leaky=downstream ! appsink
```

**画面表示: GPU の待ち時間。** HDMI に表示すると、分類は 30 fps でしたが、検出は画面に描かれるフレームが約 27 fps でした（推論は 28〜30 fps）。GStreamer の GL エレメントはすべて 1 本の GL スレッドで動きます。このスレッドは時間の約 75 % を GPU の完了待ち（etnaviv の `WAIT_FENCE` と `GEM_CPU_PREP`）に使っていて、空きが 1.5 % しかありませんでした。

- **QoS による間引き**: フレームが表示シンクに期限より 12〜42 ms 遅れて届き、シンクが出す QoS イベントを受けた上流の GL エレメントがフレームを捨てていました。シンクの `qos` を無効、`max-lateness` を -1 にして、遅れたフレームも表示します。
- **色変換の重複**: UYVY から RGBA への変換（1280x960）を、表示側と推論側がそれぞれ行っていました。`tee` の前で 1 回にまとめています。
- **オーバーレイの転送**: 検出枠を描いた画像は、更新のたびに新しいテクスチャとして GPU に転送され、そのたびに GL スレッドが GPU を待ちます。オーバーレイを止めたままにすると表示は 30 fps、毎フレーム更新すると 28.5 fps でした。更新を毎秒 15 回までにし、内容のある範囲だけを切り出して転送します。枠の更新は最大で 1 フレーム（33 ms）遅れます。

| `detect`（1280x960、HDMI 1920x1080） | 変更前 | 変更後 |
|---|---|---|
| 全画面: 表示 / 推論 | 26.7 fps / 約 29 fps | 29.8〜30.0 fps / 約 29 fps |
| ウィンドウ: 表示 / 推論 | 27.1 fps / 30 fps | 30 fps / 30 fps |

表示のフレームレートは、表示シンクが描画したフレームの時刻（`GST_DEBUG=basesink:5` のログ）から、起動直後の 3 秒を除いて求めました。全画面の検出では GL スレッドにまだ余裕がなく、推論は 30 fps に少し届きません。オーバーレイを内容のあるタイルごとに分けて転送する方法も試しましたが、矩形 1 つごとに GPU 待ちが発生し、表示は 15 fps に下がりました。

## 参考にできる点

- **重畳をブラウザ側で行う**: 映像に描き込まないので、描画と再圧縮の負荷がボードにかかりません。camera-detect-stream では 1280x960 の JPEG 圧縮に約 25 ms かかり、これが律速になっています。
- **H.264 で送る**: 帯域が JPEG の約 1/9 で済みます。ただし i.MX 8M Quad にはハードウェアの H.264 エンコーダがなく、x264 のソフトウェアエンコードになります。CPU 負荷は測っていません。
- **推論用の画像だけを CPU に渡す**: GPU が使える環境では、フル解像度の映像を CPU で読まずに済みます。
