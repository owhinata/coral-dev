# カメラ物体検出のストリーミング

CSI カメラ（Coral Camera、OV5645）の映像を Edge TPU で物体検出し、検出結果を重ねた映像をブラウザに配信するサンプルです。

```
OV5645 → V4L2 (UYVY 1280x960) → 1 回だけコピーして縮小 (640x480)
       → SSD MobileNet V2 (Edge TPU) → 枠とラベルを描画 → JPEG → HTTP (MJPEG)
```

既定の設定で、取り込み・検出・配信とも 30 fps で動きます。

## 既存のサンプルとの関係

Coral 公式の [examples-camera](https://github.com/google-coral/examples-camera) に、カメラ映像を物体検出するサンプルがあります。

| サンプル | 出力先 |
|---|---|
| `opencv/detect.py` | `cv2.imshow` のウィンドウ |
| `gstreamer/detect.py` | GStreamer のウィンドウ（オーバーレイは SVG） |

どちらもボードにつないだディスプレイに表示するもので、ブラウザへの配信はしません。このリポジトリの構成（Mainline カーネル、Debian 13）では GPU と HDMI が未対応のため、そのままでは使えません。このサンプルは PyCoral の検出 API の使い方を `opencv/detect.py` に合わせ、取り込みと配信を作り直したものです。

## キャプチャバッファの読み出し

[Mainline Linux 7.3 への移植](../technical/linux_mainline_port.md) に書いたとおり、Mainline のドライバのままだとキャプチャバッファからの読み出しは通常のメモリの約 15 倍遅く、1280x960 の 1 フレームをコピーするだけで 18.8 ms かかります。このサンプルは次のようにして読み出しを減らしています。キャプチャバッファをキャッシュ付きにするカーネルパッチ（`kernel/patches/0020`）を入れるとコピーは 2.9 ms になりますが、この作りはそのままでも害はありません。

- **OpenCV の `VideoCapture` を使わない**: V4L2 を直接呼び、`mmap` したバッファを NumPy 配列として扱います。
- **読むのは 1 回、必要な行だけ**: 既定の `--step 2` では 1 行おきにだけコピーします。読む量が半分になり、コピーは 7.8 ms で済みます（パッチありでは 1.0 ms）。列の間引きは、コピー後の通常のメモリ上で行います。
- **コピーしたらすぐバッファを返す**: 色変換、縮小、描画、JPEG 圧縮はすべてコピーに対して行います。推論が遅れても、ドライバのバッファは枯渇しません。
- **取り込みと推論を別スレッドにする**: 推論スレッドは常に最新のフレームだけを処理します。間に合わない分はアプリ側で捨てます。

[camera_detect_stream.py](https://github.com/owhinata/coral-dev/blob/9ad3dc69d633a9b20b03ebe1799512b82f6fafd4/apps/camera-detect-stream/src/camera_detect_stream.py#L104-L125) の `Camera.read()` がバッファを読む唯一の箇所です。

## 前提条件

- CMake 3.16 以上
- インターネット接続（初回のモデルのダウンロード時のみ）
- ボードがカメラ対応のカーネルとデバイスツリーで起動していること（`/dev/video0` が `csi capture`）
- ボードに `~/.venvs/litert`（PyCoral、OpenCV）と `v4l-utils` があり、ユーザーが `video` グループに入っていること（`prepare-rootfs.sh` で作った rootfs は設定済み）

## ビルド・デプロイ・実行

```bash
cmake -B build/camera-detect-stream -S apps/camera-detect-stream   # モデルとラベルをダウンロード
cmake --build build/camera-detect-stream --target deploy           # ボードへ転送
cmake --build build/camera-detect-stream --target run              # 実行（Ctrl-C で停止）
```

起動すると次のように表示されます。PC のブラウザで `http://<ボードの IP>:8080/` を開いてください。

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
    既定ではすべてのネットワークインターフェースで待ち受け、同じネットワークの誰でも映像を見られます。信頼できるネットワークでだけ使ってください。`--host 127.0.0.1` を付けるとボード内からだけ接続できます。

主なオプションです。

| オプション | 既定値 | 内容 |
|---|---|---|
| `--mode` | `1280x960` | センサーのモード（`1280x960`、`1920x1080`、`2592x1944`） |
| `--step` | `2` | バッファを何行・何列おきに読むか（`1`、`2`、`4`） |
| `-m` / `-l` | SSD MobileNet V2 (COCO) | モデルとラベル |
| `-t` | `0.4` | 検出のしきい値 |
| `--device` | 自動 | 使う Edge TPU（`pci:0`、`usb:0` など） |
| `--port` | `8080` | 待ち受けポート |
| `--duration` | `0` | 指定した秒数で終了（0 は無制限） |

ctest では 10 秒間動かし、フレームが処理されたことを確認します。

```bash
cd build/camera-detect-stream && ctest
```

## 測定結果

Coral Dev Board、センサーは 1280x960（30 fps）、内蔵 Edge TPU、カーネルパッチ `0020` ありです。10 秒間動かしたときの値で、時間は直近 30 フレームの平均です。

| `--step` | 配信サイズ | 取り込み | 処理 | バッファのコピー | 色変換・縮小 | 推論 | 描画・JPEG |
|---|---|---|---|---|---|---|---|
| 1 | 1280x960 | 30.0 fps | 22.4 fps | 1.5 ms | 6.0 ms | 11.0 ms | 27.5 ms |
| 2（既定） | 640x480 | 30.0 fps | 30.0 fps | 1.0 ms | 4.1 ms | 11.2 ms | 8.6 ms |
| 4 | 320x240 | 30.0 fps | 30.0 fps | 0.5 ms | 6.2 ms | 12.8 ms | 4.2 ms |

- どの設定でも、ドライバ側のフレームの欠け（`driver_missed_frames`）は 0 でした。
- パッチなしのカーネルでは、バッファのコピーが順に 16.9 ms、7.8 ms、4.2 ms でした。ほかの値はほぼ同じです。
- `--step 1` で処理が 22.4 fps に落ちるのは、1280x960 の JPEG 圧縮に時間がかかるためです。取り込みは 30 fps を保ちます。
- 既定の設定で、ブラウザ 3 つ分の同時接続でも配信は 30 fps でした（6 秒で 181 フレーム）。

1920x1080 と 2592x1944 のモードでは測っていません。
