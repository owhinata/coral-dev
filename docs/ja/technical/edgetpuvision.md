# edgetpuvision の調査

`edgetpuvision` は、Mendel Linux に付属する、Coral 公式のカメラ用 Python パッケージです。カメラや動画の映像に対して Edge TPU で分類または検出を実行し、結果を画面に表示するか、ブラウザーに配信します。[カメラ物体検出のストリーミング](../development/camera_detect_stream.md) のサンプルを作成する際に、流用できるかを調査しました。

結論として、`edgetpuvision` は GStreamer と GPU（OpenGL ES）に強く依存しており、このリポジトリの構成（Mainline カーネル、Debian 13）では、そのままでは動作しません。その後、GPU と HDMI が動作するようになったので、パッチを適用して、この構成で実行できるようにしました。使い方は [edgetpuvision](../development/edgetpuvision.md) を参照してください。

!!! note "調査の対象と範囲"
    このページは、移行前の eMMC バックアップから抽出した Mendel の rootfs にあるパッケージ（Debian パッケージ `python3-edgetpuvision` 8-1、Python パッケージとしては 7.0）のソースを読んだ結果です。「構成」「仕組み」「比較」の各節は、この元の実装について書いています。元の実装は、Mendel 上では実行していません。配布元のリポジトリは [coral.googlesource.com/edgetpuvision](https://coral.googlesource.com/edgetpuvision) です。そのコミット `d17d7fdf`（2021-10-04）が、Mendel のパッケージと同じ内容です。このリポジトリは、GitHub の `google-coral` 配下にはありません。ライセンスは Apache 2.0 です。

## 構成

| 場所 | 内容 |
|---|---|
| `/usr/bin/edgetpu_detect`、`edgetpu_classify` | 結果を、ボードに接続したディスプレイに表示 |
| `/usr/bin/edgetpu_detect_server`、`edgetpu_classify_server` | 結果をブラウザーに配信 |
| `/usr/bin/edgetpu_demo` | 付属の動画を使うデモ（`--device` は画面表示、`--stream` は配信） |
| `/usr/lib/python3/dist-packages/edgetpuvision/` | パッケージ本体（約 2100 行）。GStreamer パイプラインの構築、推論、SVG の生成、配信サーバー |
| `/usr/lib/aarch64-linux-gnu/gstreamer-1.0/python/` | Python で実装された GStreamer エレメント 3 つ（`glbox`、`glsvgoverlaysink`、`glsvgoverlaysrc`、合計約 1300 行） |

入力は `--source` で指定します。カメラは、`/dev/video0:YUY2:640x480:30/1` の形式（デバイス、ピクセルフォーマット、解像度、フレームレート）で指定します。mp4 ファイルと画像ファイルも指定できます。推論には、PyCoral の API（`edgetpu.make_interpreter`、`edgetpu.run_inference`、`detect.get_objects`）を使います。`--model` にカンマ区切りで複数のモデルを指定すると、実行中にモデルを切り替えられます。

## 仕組み

処理の全体が、GStreamer のパイプラインとして実装されています。カメラ入力を `tee` で 2 つのブランチに分岐し、一方を推論に、もう一方を表示または配信に使います。

### 推論側

```
v4l2src → glupload → glfilterbin filter=glbox → video/x-raw,format=RGB,<モデルの入力サイズ> → appsink
```

- 縮小と RGB への変換は、GPU で行います。`glbox` は、`GstGL.GLFilter` を継承した Python のエレメントです。PyOpenGL（GLES3）でシェーダーを実行します。
- Python のコードに渡るのは、モデルの入力サイズの RGB 画像だけです。`appsink` の設定は `max-buffers=1`、`drop=true` です。`appsink` が保持するフレームは 1 つで、推論がそのフレームを取り出す前に新しいフレームが届くと、`appsink` は保持している古いフレームを破棄します。

### 画面表示（`edgetpu_detect`）

- 検出結果は、SVG の文字列に変換します（`svg.py`、`detect.py` の `overlay()`）。
- `glsvgoverlaysink` が、librsvg と cairo で SVG を描画し、GPU 上で映像に重ねて表示します。バッファーには DMABUF を使います。

### ブラウザー配信（`edgetpu_detect_server`）

```
v4l2src → videoconvert → x264enc (ultrafast, zerolatency, key-int-max=5) → h264parse → appsink
```

- 映像は、ソフトウェアエンコーダーの x264 で H.264（baseline）にエンコードします。既定のビットレートは 1 Mbit/s（`--bitrate`）です。入力が mp4 ファイルのときは、再エンコードせず、ファイルの H.264 ストリームをそのまま送信します。
- 配信サーバーは、パッケージ独自の実装です。Web 用に 4664 番のポートで、そのほかに TCP の 4665 番と 4666 番のポートで待ち受けます。
- ブラウザーには、WebSocket（`/stream`）で、H.264 の NAL ユニットと SVG を Protocol Buffers のメッセージとして送信します。
- ブラウザー側は、JavaScript の H.264 デコーダー（Broadway）で映像を再生し、その上に SVG を重ねます。映像そのものには、何も描画しません。

## camera-detect-stream との比較

| 項目 | edgetpuvision | camera-detect-stream |
|---|---|---|
| 縮小・色変換 | GPU（GLES3 のシェーダー） | CPU（行を間引いてコピー） |
| 映像の圧縮 | H.264（x264、既定 1 Mbit/s） | JPEG（640 × 480、30 fps での実測は約 9 Mbit/s） |
| 配信 | WebSocket + JavaScript のデコーダー | HTTP の `multipart/x-mixed-replace` |
| オーバーレイ | ブラウザー側で SVG を重ねる | ボード側で映像に描画する |
| 依存 | GStreamer、PyGObject、PyOpenGL、cairo、librsvg、protobuf、Weston | OpenCV、v4l-utils |
| コード量 | 約 3500 行 + JavaScript | 約 420 行 |

## このリポジトリの構成でそのままでは動作しない理由

調査した時点では、このリポジトリの構成は GPU と HDMI に未対応でした。その後、どちらも動作するようになりました（[Mainline Linux 7.3 への移植](linux_mainline_port.md)）。そこで、次の点を変更して `edgetpuvision` を移植しました。変更の一覧は [edgetpuvision](../development/edgetpuvision.md) にあります。

- **OpenGL ES 3 が必要**: `glsvgoverlaysink` は、頂点配列オブジェクトなど、ES 3 の機能を使います。etnaviv（GC7000）が対応しているのは ES 2.0 までです。また、`glsvgoverlaysink` は、クエリの参照カウントを直接書き換えるなど、PyGObject の内部動作に依存しています。そのため、現在の PyGObject では動作しません。表示は、GStreamer 標準の `overlaycomposition` と `glimagesink` に置き換えました。
- **RGB での読み出しができない**: 推論側は、GPU のテクスチャを RGB で読み出します。etnaviv で読み出せる形式は RGBA だけです。そのため、RGBA で読み出し、`videoconvert` でアルファチャネルを削除します。
- **依存パッケージがインストールされていない**: GStreamer 一式（`gstreamer1.0-gl`、`-plugins-good` / `-bad` / `-ugly`、`python3-gst-1.0`、Python プラグインローダー）、`python3-gi`、`python3-opengl`、`python3-cairo`、`gir1.2-gtk-3.0`、`gir1.2-rsvg-2.0` が必要です。これらのパッケージは、rootfs のパッケージの一覧（`rootfs/packages`）に含まれています。これらは、システムの `python3` 用のパッケージです。PyCoral の venv からは、システムのパッケージのパスをモジュールの検索パスの末尾に追加して使います。
- **カメラの形式が違う**: 既定の `--source` は、YUY2 の 640 × 480 または 1280 × 720 です。Mainline の ov5645 ドライバーが出力する形式は UYVY で、解像度は 1280 × 960、1920 × 1080、2592 × 1944 の 3 つだけです。また、キャプチャの前に、`media-ctl` で各エンティティに形式を設定する必要があります。
- **API の変更**: `GstVideo.VideoInfo.from_caps()`、`collections.Sequence` など、GStreamer 1.26 と Python 3.13 では使えなくなった API を使っています。Protocol Buffers の生成済みファイルも、現在の protobuf では読み込めません。

PyCoral の API（`pycoral.adapters`、`pycoral.utils.edgetpu`）は、2.0.3 でそのまま使えました。

### 30 fps にするために必要だった変更 {#30-fps}

カメラのフレームレートは 30 fps で、検出モデルの推論時間は、測定では 11〜12 ms でした。しかし、移植した直後は、配信が約 15 fps、検出の推論が約 22 fps でした。この節の「推論」のフレームレートは、1 秒間に推論を実行したフレーム数です。原因は 2 つあり、それぞれ次のように修正しました。

**配信: キャプチャバッファーの読み出し速度の不足。** `v4l2src` には `io-mode=dmabuf` を設定しています。推論と画面表示のブランチでは、`glupload` がバッファーを GPU に直接インポートするので、CPU はフル解像度の映像を読み出しません。配信のブランチだけは、元のコードと同じ `videoconvert ! x264enc` で、CPU がキャプチャバッファーを読み出します。このバッファーは [キャッシュを使わないメモリー](linux_mainline_port.md) だったため、測定では、UYVY から I420 への変換に 1 フレームあたり 41 ms かかりました（x264 のエンコード自体は、1280 × 960 で 30 fps を維持できました）。カーネル側でキャプチャバッファーをキャッシュ付きのメモリーに変更すると（`kernel/patches/0020`）、同じ変換が 3.9 ms になり、配信は 30 fps になりました。

| 経路（1280 × 960） | パッチなし | パッチあり |
|---|---|---|
| キャプチャのみ | 30 fps | 30 fps |
| キャプチャ + `videoconvert`（UYVY → I420） | 24 fps（41 ms/フレーム） | 30 fps（3.9 ms/フレーム） |
| キャプチャ + `videoconvert` + `x264enc` | 15 fps | 30 fps |

カーネルを変更しない次の方法も試しましたが、どちらも 30 fps に達しませんでした。

- 色変換を GPU で行い、RGBA で読み戻す: 1280 × 960 の読み戻しでは 30 fps を維持できず、配信が 8 fps、検出の推論が 16 fps に下がりました。
- `videoconvert n-threads=4`: 配信が 24 fps、検出の推論が 20 fps で、CPU 使用率は約 280 % でした。

**検出: 推論のコールバックによる GPU の処理のブロック。** 元のパイプラインでは、`glbox`（GPU での縮小）と appsink のコールバック（推論、検出結果の取得、SVG の生成）を、同じスレッドが順番に実行します。検出の測定では、GPU 側に約 16 ms、コールバックに約 33 ms かかりました。合計は約 50 ms で、検出の推論は 20 fps 前後でした。appsink の前に `queue` を追加してコールバックを別のスレッドで実行すると、両者が並行して実行され、検出の推論は 30 fps になりました。

ただし、`queue` を追加するだけでは、アプリが終了時にハングします。Python のコールバックは、GL のバッファーを解放するときに GL スレッドを待ちます。その GL スレッドは、Python で実装された `glbox` を実行するために Python のロック（GIL）を待つので、デッドロックになります。そこで、`queue` の手前に `videoconvert` を配置しました。GPU からの読み戻しと RGBA → RGB の変換を C で実装されたエレメントで行い、コールバックには通常のメモリーだけを渡します。

```
... ! glfilterbin filter=glbox ! video/x-raw,format=RGBA ! videoconvert ! video/x-raw,format=RGB
    ! queue max-size-buffers=1 leaky=downstream ! appsink
```

**画面表示: GPU の待ち時間。** HDMI に表示すると、分類は 30 fps でしたが、検出では、画面に描画されるフレームが約 27 fps でした（推論は 28〜30 fps）。GStreamer の GL エレメントは、すべて 1 つの GL スレッドで実行されます。測定では、このスレッドは時間の約 75 % を GPU の完了待ち（etnaviv の `WAIT_FENCE` と `GEM_CPU_PREP`）に使っていて、アイドル時間は 1.5 % だけでした。

- **QoS によるフレームドロップ**: フレームは、表示シンクに期限より 12〜42 ms 遅れて届いていました。シンクが送信する QoS イベントを受けて、上流の GL エレメントがフレームを破棄していました。シンクの `qos` を無効にし、`max-lateness` を -1 に設定して、遅れたフレームも表示するようにしました。
- **色変換の重複**: UYVY から RGBA への変換（1280 × 960）を、表示側と推論側のブランチがそれぞれ行っていました。この変換を、`tee` の前で 1 回だけ行うようにしました。
- **オーバーレイの転送**: 検出枠を描画した画像は、更新のたびに新しいテクスチャとして GPU に転送されます。そのたびに、GL スレッドが GPU を待ちます。測定では、オーバーレイの更新を停止した状態で表示は 30 fps、毎フレーム更新すると 28.5 fps でした。そこで、更新を毎秒 15 回までに制限し、内容のある範囲だけを切り出して転送するようにしました。検出枠の更新は、最大で 1 フレーム（33 ms）遅れます。

| `detect`（1280 × 960、HDMI 1920 × 1080） | 変更前 | 変更後 |
|---|---|---|
| 全画面: 表示 / 推論 | 26.7 fps / 約 29 fps | 29.8〜30.0 fps / 約 29 fps |
| ウィンドウ: 表示 / 推論 | 27.1 fps / 30 fps | 30 fps / 30 fps |

表示のフレームレートは、表示シンクがフレームを描画した時刻（`GST_DEBUG=basesink:5` のログ）から、起動直後の 3 秒を除いて算出しました。全画面の検出では、変更後も GL スレッドに余裕がなく、推論は 30 fps をわずかに下回りました。オーバーレイを、内容のあるタイルごとに分けて転送する方法も試しました。この方法では、矩形 1 つごとに GPU 待ちが発生し、表示は 15 fps に下がりました。

## 参考にできる点

- **オーバーレイをブラウザー側で行う**: ボードは映像に描画しないので、描画と再圧縮の負荷がボードにかかりません。camera-detect-stream の測定では、1280 × 960 の JPEG 圧縮に約 25 ms かかり、これがボトルネックでした。
- **H.264 で送信する**: 必要な帯域は、JPEG の約 1/9 です。ただし、i.MX 8M Quad にはハードウェアの H.264 エンコーダーがないため、x264 によるソフトウェアエンコードになります。調査した時点では、CPU 負荷は未測定でした。移植後に測定した CPU 使用率は、[edgetpuvision](../development/edgetpuvision.md) にあります。
- **推論用の画像だけを CPU に渡す**: GPU を使える環境では、CPU がフル解像度の映像を読み出す必要がありません。
