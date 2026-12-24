# 画像の表示

Coral Dev Board の HDMI 出力に画像を表示する方法を説明します。GStreamer、ImageMagick、OpenCV、Pillow の 4 つの方法を実機で検証し、どの方法でも BMP、JPG、PNG、WebP の画像を表示できることを確認しました。このページの方法は Mendel Linux で検証したもので、このリポジトリの現在の構成（Mainline カーネル、Debian 13）では未確認です（[表示環境](#display-environment)）。

## 表示環境 { #display-environment }

検証に使った Coral Dev Board（Mendel Linux）のディスプレイスタックは、次の構成です。

- **Weston**（Wayland コンポジター）が、既定で実行されます。
- **XWayland** が有効で、X11 のアプリもそのまま実行できます。
- `/dev/fb0` は存在します。ただし、i.MX 8M の表示は DRM/KMS を使うため、`/dev/fb0` に直接書き込むには Weston を停止する必要があります。

現在の構成（Mainline カーネル、Debian 13）でも、Weston は起動時に実行されます。ただし、Weston のソケットは `/run/weston/wayland-1` です。ログインシェルでは、`/etc/profile.d/weston.sh` が、未設定または空の `WAYLAND_DISPLAY` に絶対パス `/run/weston/wayland-1` を設定します。非ログインシェルでは、`XDG_RUNTIME_DIR=/run/weston` と `WAYLAND_DISPLAY=wayland-1` を指定します。また、rootfs の `weston.ini`（`rootfs/files/etc/xdg/weston/weston.ini`）に、XWayland を有効にする設定はありません（[Mainline Linux 7.3 への移植](linux_mainline_port.md)）。このページのコマンドと `/dev/fb0` の記述が現在の構成に当てはまるかは、未確認です。

## 方法 1: GStreamer（推奨）

画像を Wayland のウィンドウとして表示します。Weston を停止する必要はありません。

### インストール

```bash
sudo apt-get install gstreamer1.0-tools
```

### コマンド

```bash
WAYLAND_DISPLAY=wayland-0 XDG_RUNTIME_DIR=/run/user/1000 \
  gst-launch-1.0 filesrc location=<file> ! decodebin ! videoconvert ! imagefreeze ! waylandsink
```

`decodebin` が画像の形式を自動で判別してデコードするため、BMP、JPG、PNG、WebP のどの形式も、同じコマンドで表示できます。

!!! note "画面が再描画されない場合"
    GStreamer を終了した後に、画面が更新されないことがあります。その場合は、`sudo systemctl restart weston` で Weston を再起動すると復旧します。

## 方法 2: ImageMagick

XWayland 経由で画像を表示します。Weston を停止する必要はありません。ウィンドウでは GUI での操作（ズーム、回転、色調整など）ができ、コマンドは 4 つの方法の中で最も短くなります。

### インストール

```bash
sudo apt-get install imagemagick
```

### コマンド

```bash
DISPLAY=:0 display -geometry +0+0 <file>
```

`-geometry +0+0` を指定しないと、ウィンドウが画面の下部に配置され、画像の一部が表示されないことがあります。

## 方法 3: OpenCV (python3-opencv)

XWayland 経由で画像を表示します。Weston を停止する必要はありません。推論結果の描画（矩形、テキストなど）と表示を、1 つのライブラリで実行できます。

### インストール

```bash
sudo apt-get install python3-opencv
```

!!! warning "pip install は使用できません"
    検証した環境（Mendel Linux）では、`pip install opencv-python-headless` は numpy のビルドに失敗しました。apt でインストールしてください。

### コード例

```python
import cv2
import os

os.environ["WAYLAND_DISPLAY"] = "wayland-0"
os.environ["XDG_RUNTIME_DIR"] = "/run/user/1000"

img = cv2.imread("<file>")
cv2.imshow("viewer", img)
cv2.waitKey(0)
cv2.destroyAllWindows()
```

## 方法 4: Pillow + GStreamer

Pillow で画像を読み込み、生のピクセルデータ（raw bytes）に変換して、GStreamer の `rawvideoparse` にパイプで渡す方法です。Pillow はプリインストールされているため、追加のインストールは不要です。GStreamer は必要です。

同じ表示は、GStreamer の `decodebin` だけでもできます。この方法が役に立つのは、**表示の前に Python で画像を処理する場合**だけです。

## 比較

| 方法 | パッケージ | Weston の停止 | 特徴 |
|------|-----------|:-----------:|------|
| GStreamer | `gstreamer1.0-tools` | 不要 | コマンドラインだけで実行できる。パイプラインを柔軟に構成できる |
| ImageMagick | `imagemagick` | 不要 | GUI で操作できる。コマンドが最も短い |
| OpenCV | `python3-opencv`（apt） | 不要 | Python の推論パイプラインに組み込みやすい |
| Pillow + GStreamer | `gstreamer1.0-tools` | 不要 | Python で画像を処理した後に表示できる |

## 対応フォーマット

4 つの方法のすべてで、BMP、JPG、PNG、WebP の表示を実機で確認しました。
