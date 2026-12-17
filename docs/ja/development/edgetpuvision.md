# edgetpuvision

Coral 公式のカメラ用パッケージ [edgetpuvision](https://coral.googlesource.com/edgetpuvision) を、このリポジトリの構成（Mainline カーネル、Debian 13、Weston）で動かします。CSI カメラ（OV5645）の映像を Edge TPU で分類・検出し、結果を HDMI の画面に表示するか、ブラウザに配信します。

```
OV5645 → v4l2src (UYVY 1280x960, DMABUF) → glupload ─┬→ overlaycomposition → glimagesink（画面）
                                                      └→ glbox（GPU で縮小）→ appsink → Edge TPU → SVG
```

縮小と色変換は GPU（etnaviv）で行い、CPU に渡すのはモデルの入力サイズの画像だけです。仕組みの詳細は [edgetpuvision の調査](../technical/edgetpuvision.md) を参照してください。

| アプリ | 出力先 | 実測（1280x960） |
|---|---|---|
| `detect` | HDMI（Weston） | 表示 30 fps、推論 30 fps（全画面では推論 約 29 fps） |
| `classify` | HDMI（Weston） | 表示 30 fps、推論 30 fps |
| `detect_server` | ブラウザ（`http://<ボードの IP>:4664/`） | 配信 30 fps、推論 30 fps、CPU 約 210 % |
| `classify_server` | ブラウザ | 配信 30 fps、推論 30 fps、CPU 約 175 % |

i.MX 8M Quad にはハードウェアの H.264 エンコーダがないので、配信は 1280x960 を x264 でソフトウェアエンコードします。30 fps で配信するには、キャプチャバッファをキャッシュ付きのメモリにするカーネルパッチ（`kernel/patches/0020`）が必要です。このパッチがないカーネルでは、配信は約 15 fps にとどまります（[理由](../technical/edgetpuvision.md#30-fps)）。

## 構成

上流のソースはリポジトリに含めず、固定したコミットを取得してパッチを当てます。

| ファイル | 内容 |
|---|---|
| [CMakeLists.txt](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/CMakeLists.txt) | 上流（コミット `d17d7fdf`）の取得、パッチ適用、モデルのダウンロード、デプロイ |
| [patches/0001-port-to-debian-13.patch](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/patches/0001-port-to-debian-13.patch) | 移植のための変更 |
| [src/edgetpuvision.sh](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/src/edgetpuvision.sh) | ボード側の起動スクリプト。カメラの設定（`media-ctl`）と環境変数の設定を行う |
| [src/run_app.py](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/src/run_app.py) | PyCoral の venv から、システムの GStreamer（`gi`）なども使えるようにして起動する |
| [src/setup-board.sh](https://github.com/owhinata/coral-dev/blob/965e668b8239e87f909290bc20ee18ac4304c5e6/apps/edgetpuvision/src/setup-board.sh) | 必要なパッケージをボードに入れる |
| [src/yolo26_detect.py](https://github.com/owhinata/coral-dev/blob/b7368d508a8954a01f90a8f99d9f20c667a5b757/apps/edgetpuvision/src/yolo26_detect.py) | YOLO26n（[YOLO26n のアプリ](yolo26.md)）で検出する `yolo26` / `yolo26_server` |

## 前提条件

- CMake 3.16 以上、git、インターネット接続（初回の取得とモデルのダウンロード時）
- ボードが GPU・HDMI・カメラ対応のカーネルで起動し、Weston が動いていること（[Mainline Linux 7.3 への移植](../technical/linux_mainline_port.md)）。ブラウザ配信だけを使う場合も、GPU での縮小に Weston の画面を使います
- ボードに `~/.litert`（PyCoral）があること
- GStreamer などのパッケージ。`prepare-rootfs.sh` で作った rootfs には入っています。それ以前に作ったボードでは、デプロイ後に一度だけ次を実行します

    ```bash
    mdt shell
    sudo bash ~/work/edgetpuvision/setup-board.sh
    ```

## ビルド・デプロイ・実行

```bash
cmake -B build/edgetpuvision -S apps/edgetpuvision            # モデルとラベルをダウンロード
cmake --build build/edgetpuvision --target deploy            # 取得、パッチ適用、ボードへ転送
cmake --build build/edgetpuvision --target run               # 物体検出を HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/edgetpuvision --target run-server        # 物体検出をブラウザに配信（Ctrl-C で停止）
```

`run-server` のときは、PC のブラウザで `http://<ボードの IP>:4664/` を開きます。

ほかのアプリや引数は、起動スクリプトを直接呼びます。

```bash
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh classify'
scripts/run.sh 'bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode window --threshold 0.4'
scripts/run.sh 'ETV_DURATION=10 bash ~/work/edgetpuvision/edgetpuvision.sh detect --displaymode none --print'
```

| 引数・環境変数 | 内容 |
|---|---|
| `--displaymode fullscreen` / `window` / `none` | 全画面（既定）、ウィンドウ、表示なし（`detect`、`classify`） |
| `--source` | 既定は `/dev/video0:UYVY:1280x960:30/1`。サイズは 1280x960、1920x1080、2592x1944 から選ぶ |
| `--model`、`--labels` | 既定は一緒にデプロイしたモデル（検出は SSD MobileNet V2、分類は MobileNet V2） |
| `--print` | 推論のレートと結果を標準出力に出す |
| `--bitrate` | 配信のビットレート（既定 4000000 bit/s、`*_server`。上流の既定は 1000000 で、1280x960 ではブロックノイズが目立つ。x264 の CPU 使用率は 1 Mbps で約 160 %、4 Mbps で約 175 % とほぼ変わらない） |
| `ETV_DURATION` | 指定した秒数で終了する |

## テスト

```bash
cd build/edgetpuvision && ctest
```

表示なしで 10 秒間検出を動かし、推論が行われたことを確認します。`edgetpuvision-yolo26` は YOLO26n で同じことを確認します（先に YOLO26n のアプリをデプロイしておく）。

## YOLO26n で検出する {#yolo26}

SSD MobileNet V2 の代わりに、[YOLO26n のアプリ](yolo26.md)が作ったモデルで検出します。アプリ名は `yolo26`（HDMI）と `yolo26_server`（ブラウザ）です。

```bash
cmake --build build/yolo26 --target deploy                     # 先に YOLO26n のモデルと実行部をボードへ
cmake --build build/edgetpuvision --target deploy
cmake --build build/edgetpuvision --target run-yolo26          # HDMI に全画面表示（Ctrl-C で停止）
cmake --build build/edgetpuvision --target run-yolo26-server   # ブラウザに配信（Ctrl-C で停止）
```

- モデルと実行部（`yolo26.py`）は YOLO26n のアプリが `~/work/yolo26/` に置いたものを使います。ライセンス（AGPL-3.0）の都合で、このアプリからはモデルを転送しません。場所は環境変数 `YOLO26_DIR` で変えられます。
- QAT 版（`yolo26n_320_qat`）があればそれを、なければ `yolo26n_320` を使います。`--model ~/work/yolo26/yolo26n_320` のように接頭辞で指定することもできます。
- `--threshold` の既定は 0.25 です。ラベルはモデルに合わせて内蔵しているので、`--labels` は要りません。
- 描画は SSD と同じオーバーレイを使います（[`render_gen`](https://github.com/owhinata/coral-dev/blob/b7368d508a8954a01f90a8f99d9f20c667a5b757/apps/edgetpuvision/src/yolo26_detect.py#L22)）。

| アプリ | 実測（1280x960） |
|---|---|
| `yolo26`（表示なし、`--displaymode none`） | 推論 30 fps |
| `yolo26_server` | 推論 約 26 fps、CPU 約 310 %（同じ条件で `detect_server` は 30 fps、約 190 %） |

1 枚の処理は約 20 ms で、カメラの 30 fps に間に合います。配信では x264 のエンコードと CPU を取り合うので、推論が 30 fps を下回ります。HDMI への表示（`yolo26`、`--displaymode fullscreen`）は、HDMI を外した状態だったため未確認です。

## 上流からの変更点

| 変更 | 理由 |
|---|---|
| 表示を `glsvgoverlaysink` から `overlaycomposition` + `glimagesink` に置き換え | 元のエレメントは OpenGL ES 3 と PyGObject の内部動作に依存しており、etnaviv（ES 2.0）と今の PyGObject では動かない。SVG は librsvg と cairo で描き、シンクが GPU で重ねる |
| 推論用の画像を RGBA で読み出し、`videoconvert` でアルファを落とす | etnaviv で読み出せる形式が RGBA だけのため |
| appsink の前に `queue` を入れ、推論のコールバックを別スレッドにする | GPU での縮小と推論を並行させ、検出を 30 fps にするため |
| カメラ表示のパイプラインで、RGBA への色変換を `tee` の前で 1 回だけ行う | 表示側と推論側で別々に変換すると GPU が 30 fps に間に合わないため |
| 表示シンクの QoS を無効にし、遅れたフレームも表示する | GPU が混むとフレームが期限に遅れ、QoS が上流でフレームを間引いて表示が約 27 fps になるため |
| オーバーレイの更新を毎秒 15 回までにし、内容のある範囲だけを転送する | オーバーレイを更新するたびにテクスチャの転送で GPU 待ちが発生し、毎フレーム更新すると表示が 30 fps に届かないため |
| 配信パイプラインの推論側の `queue` を、あふれたら捨てる設定にする | 推論が遅れても映像の配信を止めないため |
| `v4l2src` を `io-mode=dmabuf` にする | キャプチャバッファを CPU でコピーせず GPU に取り込むため |
| 全画面表示は Gtk のウィンドウに `glimagesink` を埋め込み、GL のディスプレイを全エレメントで共有 | Wayland の `glimagesink` 単体には全画面表示がないため |
| メインループを GLib にし、Gtk は画面表示のときだけ読み込む | 配信サーバーのスレッドから Gtk が Wayland に接続するとプロトコルエラーになるため |
| `VideoInfo.from_caps()`、`collections.Sequence`、`Structure.get_value()` の置き換え | GStreamer 1.26、Python 3.13、PyGObject 3.50 で使えなくなったため |
| H.264 のバッファをコピーしてから配信キューに入れる | マップを解除したあとのメモリを参照していたため |
| サーバーの終了待ちを `signal.pause()` からポーリングに変更 | シグナルがメインスレッド以外に届くと終了しないことがあるため |
| `messages_pb2.py` を protoc 3.21 で再生成 | 元のファイルは今の protobuf で読み込めないため |
| `--source` の既定を UYVY 1280x960 に変更 | Mainline の ov5645 ドライバの形式に合わせるため |

## 制限事項

- 動画ファイルや画像ファイルを `--source` に指定する使い方は確認していません。
- 起動時に `Cannot copy External OES textures` というエラーが 1 回出ることがあります。動作には影響しません。
