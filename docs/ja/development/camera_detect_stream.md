# カメラ物体検出のストリーミング

CSI カメラ（Coral Camera、OV5645）の映像に対して Edge TPU で物体検出を実行し、検出結果を重ねた映像をブラウザーに配信するサンプルです。

```
OV5645 → V4L2 (UYVY 1280x960) → 1 回だけコピーして縮小 (640x480)
       → SSD MobileNet V2 (Edge TPU) → 検出枠とラベルを描画 → JPEG → HTTP (MJPEG)
```

既定の設定では、キャプチャ、検出、配信のすべてが 30 fps で動作します（[測定結果](#results)）。

## 既存のサンプルとの関係

Coral 公式の [examples-camera](https://github.com/google-coral/examples-camera) に、カメラ映像に対して物体検出を実行するサンプルがあります。

| サンプル | 出力先 |
|---|---|
| `opencv/detect.py` | `cv2.imshow` のウィンドウ |
| `gstreamer/detect.py` | GStreamer のウィンドウ（オーバーレイは SVG） |

どちらも、ボードに接続したディスプレイに映像を表示します。ブラウザーへの配信機能はありません。このサンプルを作成した時点では、このリポジトリの構成（Mainline カーネル、Debian 13）が GPU と HDMI に未対応だったため、どちらもそのままでは使えませんでした。現在は GPU と HDMI が動作します（[Mainline Linux 7.3 への移植](../technical/linux_mainline_port.md)）が、公式のサンプルがこの構成で動作するかは未確認です。このサンプルは、PyCoral の検出 API の使い方を `opencv/detect.py` に合わせ、キャプチャと配信の処理を新しく実装したものです。

## キャプチャバッファーの読み出し

[Mainline Linux 7.3 への移植](../technical/linux_mainline_port.md) に書いたとおり、Mainline のドライバーをそのまま使うと、キャプチャバッファーからの読み出しは通常のメモリーの約 15 倍遅くなります。測定では、1280 × 960 の 1 フレームのコピーに 18.8 ms かかりました。このサンプルは、次の方法で読み出しの量を減らしています。キャプチャバッファーをキャッシュ付きにするカーネルパッチ（`kernel/patches/0020`）を適用すると、同じコピーは 2.9 ms になりました。この実装は、パッチを適用したカーネルでもそのまま使えます。

- **OpenCV の `VideoCapture` を使わない**: V4L2 の API を直接呼び出し、`mmap` でマップしたバッファーを NumPy 配列として扱います。
- **読み出しは 1 回で、必要な行だけ**: 既定の `--step 2` では、1 行おきにコピーします。読み出す量が半分になり、測定ではコピーが 7.8 ms でした（パッチありでは 1.0 ms）。列の間引きは、コピー先の通常のメモリー上で行います。
- **コピーの直後にバッファーをドライバーに返す**: 色変換、縮小、描画、JPEG 圧縮は、すべてコピーしたデータに対して行います。推論が遅れても、ドライバーのバッファーは不足しません。
- **キャプチャと推論を別のスレッドで実行する**: 推論スレッドは、常に最新のフレームだけを処理します。推論スレッドが 1 フレームを処理している間に複数のフレームが届くと、最後のフレーム以外は次のフレームで上書きされ、処理されません。

[camera_detect_stream.py](https://github.com/owhinata/coral-dev/blob/9ad3dc69d633a9b20b03ebe1799512b82f6fafd4/apps/camera-detect-stream/src/camera_detect_stream.py#L104-L125) の `Camera.read()` が、バッファーを読み出す唯一の箇所です。

## 前提条件

- PC で Docker を使えること。CMake と Ninja は、コンテナに含まれています（[アプリのビルド環境](../setup/getting_started.md#cross-compiler) を参照）
- インターネット接続（初回に、モデルとラベルファイルをダウンロードするときと、Docker イメージを作成するときに使います）
- ボードが、カメラに対応したカーネルとデバイスツリーで起動していること（`/dev/video0` が `csi capture`）
- ボードに `~/.litert`（PyCoral、OpenCV）と `v4l-utils` があり、ユーザーが `video` グループに属していること（`rootfs/build.sh` または以前の `prepare-rootfs.sh` で作成した rootfs では設定済み）

## ビルド・デプロイ・実行

```bash
source apps/coral.sh                                                              # シェルごとに 1 回
coral cmake -G Ninja -S apps/camera-detect-stream -B build/camera-detect-stream   # モデルとラベルをダウンロード
coral cmake --build build/camera-detect-stream --target deploy                    # ボードへ転送
coral cmake --build build/camera-detect-stream --target run                       # 実行（Ctrl-C で停止）
```

起動すると、次のように表示されます。PC のブラウザーで `http://<ボードの IP>:8080/` を開いてください。

```
Serving on http://0.0.0.0:8080/ (sensor 1280x960, stream 640x480)
{"capture_fps": 30.0, "driver_missed_frames": 0, "buffer_copy_ms": 1.0, "processed_fps": 30.0, ...}
```

| URL | 内容 |
|---|---|
| `/` | 映像と統計を表示するページ |
| `/stream` | MJPEG ストリーム（`multipart/x-mixed-replace`） |
| `/snapshot.jpg` | 最新の 1 フレーム |
| `/stats` | 統計（JSON） |

!!! warning "認証はありません"
    既定では、ボードのすべての IPv4 アドレス（`0.0.0.0`）で待ち受けます。ボードに到達できるネットワーク上の誰でも映像を見られるので、信頼できるネットワークでだけ使ってください。`--host 127.0.0.1` を指定すると、ボード上からだけ接続できます。

主なオプションです。

| オプション | 既定値 | 内容 |
|---|---|---|
| `--mode` | `1280x960` | センサーのモード（`1280x960`、`1920x1080`、`2592x1944`） |
| `--step` | `2` | バッファーを読み出す行と列の間隔（`1`、`2`、`4`） |
| `-m` / `-l` | SSD MobileNet V2 (COCO) | モデルとラベル |
| `-t` | `0.4` | スコアのしきい値 |
| `--device` | 自動 | 使用する Edge TPU（`pci:0`、`usb:0` など） |
| `--port` | `8080` | 待ち受けポート |
| `--duration` | `0` | 指定した秒数の経過後に終了（0 は無制限） |

ctest は、ファイルをボードへ転送した後に、アプリを 10 秒間実行し、フレームが処理されたことと、アプリの終了ステータスが 0 であることを確認します。

```bash
coral ctest --test-dir build/camera-detect-stream
```

## 測定結果 { #results }

測定条件は、Coral Dev Board、センサーのモード 1280 × 960（30 fps）、内蔵 Edge TPU、カーネルパッチ `0020` ありです。アプリを 10 秒間実行したときの値で、時間は直近 30 フレームの平均です。「検出処理」は、Edge TPU の推論（`interpreter.invoke()`）と後処理（`detect.get_objects()`）の合計です。

| `--step` | 配信サイズ | キャプチャ | 処理 | バッファーのコピー | 色変換・縮小 | 検出処理 | 描画・JPEG 圧縮 |
|---|---|---|---|---|---|---|---|
| 1 | 1280 × 960 | 30.0 fps | 22.4 fps | 1.5 ms | 6.0 ms | 11.0 ms | 27.5 ms |
| 2（既定） | 640 × 480 | 30.0 fps | 30.0 fps | 1.0 ms | 4.1 ms | 11.2 ms | 8.6 ms |
| 4 | 320 × 240 | 30.0 fps | 30.0 fps | 0.5 ms | 6.2 ms | 12.8 ms | 4.2 ms |

- どの設定でも、ドライバー側のフレームドロップ（`driver_missed_frames`）は 0 でした。
- パッチなしのカーネルでは、バッファーのコピーが、表の上の行から順に 16.9 ms、7.8 ms、4.2 ms でした。ほかの値はほぼ同じでした。
- `--step 1` で処理のフレームレートが 22.4 fps に下がったのは、1280 × 960 の JPEG 圧縮に時間がかかるためです。キャプチャは 30 fps のままでした。
- 既定の設定では、3 つのクライアントが同時に接続しても、配信は 30 fps でした（6 秒で 181 フレーム）。

1920 × 1080 と 2592 × 1944 のモードは未測定です。
