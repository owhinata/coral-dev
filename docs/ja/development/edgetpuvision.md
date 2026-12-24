# edgetpuvision

Coral 公式のカメラ用パッケージ [edgetpuvision](https://coral.googlesource.com/edgetpuvision) を、このリポジトリの構成（Mainline カーネル、Debian 13、Weston）で実行できるように移植したアプリです。CSI カメラ（OV5645）の映像に対して Edge TPU で分類または物体検出を実行し、結果を HDMI の画面に表示するか、ブラウザーに配信します。

```
OV5645 → v4l2src (UYVY 1280x960, DMABUF) → glupload ─┬→ overlaycomposition → glimagesink（画面）
                                                      └→ glbox（GPU で縮小）→ appsink → Edge TPU → SVG
```

縮小と色変換は GPU（etnaviv）で実行します。CPU に渡すのは、モデルの入力サイズに縮小した画像だけです。仕組みの詳細は [edgetpuvision の調査](../technical/edgetpuvision.md) を参照してください。

| アプリ | 出力先 | 測定結果（カメラの解像度 1280 × 960） |
|---|---|---|
| `detect` | HDMI（Weston） | 表示 30 fps、推論 30 fps（全画面表示では推論 約 29 fps） |
| `classify` | HDMI（Weston） | 表示 30 fps、推論 30 fps |
| `detect_server` | ブラウザー（`http://<ボードの IP>:4664/`） | 配信 30 fps、推論 30 fps、CPU 使用率 約 210 % |
| `classify_server` | ブラウザー | 配信 30 fps、推論 30 fps、CPU 使用率 約 175 % |

表の「推論」は、1 秒間に推論を実行したフレーム数です。表の CPU 使用率は、配信のビットレートの既定値が上流と同じ 1000000 bit/s だった時点で記録した値です。現在の既定値（4000000 bit/s）でのアプリ全体の CPU 使用率は未測定です。

i.MX 8M Quad にはハードウェアの H.264 エンコーダーがないため、配信では 1280 × 960 の映像を x264 でソフトウェアエンコードします。30 fps で配信するには、キャプチャバッファーをキャッシュ付きのメモリーにするカーネルパッチ（`kernel/patches/0020`）が必要です。測定では、このパッチを適用していないカーネルでの配信は約 15 fps でした（[理由](../technical/edgetpuvision.md#30-fps)）。

## 構成

上流のソースはリポジトリに含めません。ビルド時に、固定したコミットを取得してパッチを適用します。ボードに転送する部分（`edgetpuvision/`、`plugins/python/`、`LICENSE`）は、`apps/edgetpuvision/src/` にも展開します。そのため、`src/` はボードの `~/work/edgetpuvision/` と同じ構成になり、パッチを適用した後のコードを `src/` で読めます（展開したファイルは `.gitignore` で除外しています）。パッチを変更するか `src/edgetpuvision/` を削除すると、ビルド時に展開し直すため、展開したファイルへの変更は失われます。コードを変更するときは、パッチとして追加してください。

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/edgetpuvision/CMakeLists.txt) | 上流（コミット `d17d7fdf`）の取得、パッチの適用、モデルのダウンロード、デプロイ |
| [patches/0001-port-to-debian-13.patch](https://github.com/owhinata/coral-dev/blob/d6354ce67feb39260927f28718fc88ecf896fa3a/apps/edgetpuvision/patches/0001-port-to-debian-13.patch) | 移植のための変更 |
| [src/edgetpuvision.sh](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/edgetpuvision/src/edgetpuvision.sh) | ボード上で実行する起動スクリプト。カメラ（`media-ctl`）と環境変数を設定する |
| [src/run_app.py](https://github.com/owhinata/coral-dev/blob/399bfef8cb8936cc7d7f2db3483ba89fb54c9f8d/apps/edgetpuvision/src/run_app.py) | PyCoral の venv の Python で、システムの GStreamer（`gi`）なども使えるようにしてアプリを起動する。edgetpuvision の外のアプリも起動できる |
| [src/setup-board.sh](https://github.com/owhinata/coral-dev/blob/51b0e2bd60ea97fd5b5236f92651820162358fe0/apps/edgetpuvision/src/setup-board.sh) | 必要なパッケージをボードにインストールする |

## 前提条件

- PC で Docker を使えること（CMake、Ninja、git はコンテナに含まれています。[アプリのビルド環境](../setup/getting_started.md#cross-compiler) を参照）と、インターネット接続（初回の取得とモデルのダウンロード時）
- ボードが、GPU、HDMI、カメラに対応したカーネルで起動し、Weston が実行中であること（[Mainline Linux 7.3 への移植](../technical/linux_mainline_port.md)）。ブラウザーへの配信だけを使う場合も、GPU での縮小に Weston の画面を使います
- ボードに `~/.litert`（PyCoral）があること
- GStreamer などのパッケージがボードにインストールされていること。`rootfs/build.sh` または以前の `prepare-rootfs.sh` で作成した rootfs には、インストール済みです。これらのパッケージを `prepare-rootfs.sh` に追加する前に作成した rootfs では、デプロイ後に 1 回だけ次のコマンドを実行します

    ```bash
    mdt shell
    sudo bash ~/work/edgetpuvision/setup-board.sh
    ```

## ビルド・デプロイ・実行

```bash
source apps/coral.sh                                                # シェルごとに 1 回
coral cmake -G Ninja -S apps/edgetpuvision -B build/edgetpuvision   # モデルとラベルをダウンロード
coral cmake --build build/edgetpuvision --target deploy             # 取得、パッチ適用、ボードへ転送
coral cmake --build build/edgetpuvision --target run                # 物体検出を HDMI に全画面表示（Ctrl-C で停止）
coral cmake --build build/edgetpuvision --target run-server         # 物体検出をブラウザーに配信（Ctrl-C で停止）
```

`run-server` を実行したときは、PC のブラウザーで `http://<ボードの IP>:4664/` を開きます。

ほかのアプリを実行するときや、引数を指定するときは、起動スクリプトを直接実行します。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh classify'
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode window --threshold 0.4'
scripts/run.sh 'ETV_DURATION=10 bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode none --print'
```

| 引数・環境変数 | 内容 |
|---|---|
| `--displaymode fullscreen` / `window` / `none` | 全画面（既定）、ウィンドウ、表示なし（`detect` と `classify` の引数） |
| `--source` | 既定は `/dev/video0:UYVY:1280x960:30/1`。解像度は `1280x960`、`1920x1080`、`2592x1944` から選ぶ |
| `--model`、`--labels` | 既定は、アプリと一緒にデプロイしたモデルとラベル（検出は SSD MobileNet V2、分類は MobileNet V2） |
| `--print` | 推論のフレームレートと結果を標準出力に出力する |
| `--bitrate` | 配信のビットレート（`*_server` の引数。既定は 4000000 bit/s）。上流の既定は 1000000 bit/s で、1280 × 960 ではブロックノイズが目立つ。測定では、x264 の CPU 使用率は 1 Mbit/s で約 160 %、4 Mbit/s で約 175 % で、ほぼ変わらなかった |
| `ETV_DURATION` | 指定した秒数の経過後に終了する。このときの終了ステータスは 0 |

## テスト

```bash
coral ctest --test-dir build/edgetpuvision
```

ctest は、ファイルをボードへ転送した後に、表示なしで物体検出を 10 秒間実行し、推論が実行されたことと、終了ステータスが 0 であることを確認します。

## edgetpuvision の外のアプリを実行する {#external-app}

起動スクリプトは、edgetpuvision の外に置いたアプリも実行できます。引数には、`edgetpuvision.apps` の `run_app()`（表示）または `run_server()`（配信）を呼び出す Python ファイルと、そのファイルの中の関数名を指定します。このファイルのディレクトリが Python のモジュール検索パスの先頭に追加されるので、アプリは同じディレクトリにあるファイルを import できます。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh ~/work/yolo26/edgetpuvision_detect.py main_server --model ~/work/yolo26/yolo26n_320_qat'
```

関数名が `server` で終わるときは、`*_server` と同じく、`--bitrate` の既定値が 4 Mbit/s になります。`--model` と `--labels` に既定値はありません。YOLO26n での使い方は、[YOLO26n のアプリ](yolo26.md#edgetpuvision)を参照してください。

## 上流からの変更点

| 変更 | 理由 |
|---|---|
| 表示のエレメントを、`glsvgoverlaysink` から `overlaycomposition` + `glimagesink` に置き換える | 元のエレメントは OpenGL ES 3 と PyGObject の内部動作に依存していて、etnaviv（ES 2.0）と現在の PyGObject では動作しない。SVG は librsvg と cairo で描画し、シンクが GPU で映像に重ねる |
| 推論用の画像を RGBA で読み出し、`videoconvert` でアルファチャネルを削除する | etnaviv で読み出せる形式が RGBA だけのため |
| appsink の前に `queue` を追加し、推論のコールバックを別のスレッドで実行する | GPU での縮小と推論を並行して実行し、検出を 30 fps にするため |
| カメラ表示のパイプラインで、RGBA への色変換を `tee` の前で 1 回だけ実行する | 表示側と推論側で別々に変換すると、GPU が 30 fps で処理できる量を超えるため |
| 表示シンクの QoS を無効にし、遅れたフレームも表示する | GPU の負荷が高いと、フレームが期限より遅れてシンクに届く。QoS が有効だと、上流のエレメントがフレームを破棄し、変更前の測定では表示が約 27 fps だった |
| オーバーレイの更新を毎秒 15 回までに制限し、内容のある範囲だけを GPU に転送する | オーバーレイを更新するたびに、テクスチャの転送で GPU の完了待ちが発生する。フレームごとに更新すると、表示が 30 fps に達しないため |
| 配信パイプラインの推論側の `queue` を、満杯のときにバッファーを破棄する設定（`leaky`）にする | 推論が遅れても、映像の配信を妨げないため |
| `v4l2src` に `io-mode=dmabuf` を指定する | キャプチャバッファーを CPU でコピーせずに、GPU にインポートするため |
| 全画面表示のために、Gtk のウィンドウに `glimagesink` を埋め込み、GL のディスプレイをすべてのエレメントで共有する | Wayland の `glimagesink` 単体には、全画面表示の機能がないため |
| メインループを GLib のメインループにし、Gtk は画面に表示するときだけ読み込む | 配信サーバーのスレッドから Gtk が Wayland に接続すると、プロトコルエラーが発生するため |
| `VideoInfo.from_caps()`、`collections.Sequence`、`Structure.get_value()` を置き換える | GStreamer 1.26、Python 3.13、PyGObject 3.50 では使えないため |
| H.264 のバッファーをコピーしてから、配信キューに追加する | 元のコードは、マップを解除した後のメモリーを参照していたため |
| サーバーの終了待ちを、`signal.pause()` からポーリングに変更する | シグナルがメインスレッド以外のスレッドに配送されると、終了しないことがあるため |
| `messages_pb2.py` を protoc 3.21 で再生成する | 元のファイルは、現在の protobuf では読み込めないため |
| `--source` の既定値を UYVY 1280 × 960 に変更する | Mainline の ov5645 ドライバーの形式に合わせるため |

## 制限事項

- 動画ファイルや画像ファイルを `--source` に指定する使い方は未確認です。
- 起動時に、`Cannot copy External OES textures` というエラーが 1 回出力されることがあります。動作には影響しません。
