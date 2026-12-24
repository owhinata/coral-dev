# セットアップガイド

Coral Dev Board の初期セットアップの手順です。このページの手順は、出荷時の OS の Mendel Linux を対象にしています。Debian 13 への移行は、[Coral Dev Board を Debian 13 に移行する](../technical/debian13_migration.md) を参照してください。

## 必要なもの

- Coral Dev Board
- USB-C ケーブル（データ通信に対応したもの）
- USB シリアルアダプター（初回のセットアップ時に使用）
- microSD カード（OS を書き込み済みのもの、または書き込み用）
- ホスト PC（Linux / macOS）

## 1. Mendel Linux のフラッシュ

!!! note "出荷時の状態"
    新品の Coral Dev Board には、Mendel Linux がプリインストールされています。
    このステップは、OS の再インストールが必要な場合だけ実行してください。

公式ドキュメントの手順に従って、Mendel Linux をフラッシュします。

[Get started with the Dev Board | Coral](https://coral.ai/docs/dev-board/get-started/)

## 2. MDT のインストール

ホスト PC に Mendel Development Tool（mdt）をインストールします。
リポジトリのルートで Python の仮想環境を作成し、依存パッケージをインストールしてください。

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

!!! tip "PATH の設定"
    `.venv/bin` を環境変数 PATH に追加するか、`.venv/bin/mdt` のようにパスを指定して実行してください。

## 3. ボードへの接続

USB-C ケーブルで、ホスト PC と Coral Dev Board を接続します。

```bash
# ボードを検出
mdt devices

# ボードのシェルにログイン
mdt shell
```

!!! note "SSH 鍵の自動管理"
    mdt は、初回の接続時に SSH 鍵を自動で生成し、`~/.config/mdt/keys/mdt.key` に保存します。
    デプロイ用のスクリプトもこの鍵を使うので、SSH 鍵を手動で設定する必要はありません。

## 4. ネットワーク設定

ボードの Wi-Fi を設定します。

```bash
# mdt shell 内で実行
nmcli dev wifi connect <SSID> password <PASSWORD>

# IP アドレスを確認
ip addr show wlan0
```

## 5. アプリのビルド環境 { #cross-compiler }

アプリは、Docker イメージ `coral-rootfs-builder`（[rootfs/Dockerfile](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/rootfs/Dockerfile)）から起動したコンテナの中でビルドします。イメージは Debian 13 で、ボードと同じ GCC 14 と glibc / libstdc++ を使います。コンパイラー、CMake、Ninja、git、mdt はイメージに含まれているので、ビルドのためにホスト PC にインストールするのは、Docker（`sudo` なしで `docker` を実行できること）だけです。

```bash
source apps/coral.sh                                    # シェルごとに 1 回。bash と zsh で使える
coral cmake -G Ninja -S apps/hello_world -B build/hello_world
coral cmake --build build/hello_world                   # ビルド
coral cmake --build build/hello_world --target deploy   # 内容が変わったファイルをボードへ転送
coral cmake --build build/hello_world --target run      # deploy の後に、ボードで実行（Ctrl-C で停止）
coral ctest --test-dir build/hello_world                # テスト。-LE board を指定すると、ボードを使わないテストだけ
```

`coral` は、引数に指定したコマンドをコンテナの中で実行します（[apps/coral.sh](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/coral.sh)）。

- リポジトリの中であれば、どのディレクトリでも実行できます。コンテナは、リポジトリをホスト PC と同じパスでマウントします。そのため、ソースとビルドディレクトリは、リポジトリの中に置いてください（`build/` など）。
- CMake のツールチェーンファイル（`cmake/aarch64-toolchain.cmake`）は、環境変数 `CMAKE_TOOLCHAIN_FILE` で自動的に指定されます。
- コンテナは、ホスト PC のネットワークを共有し、mdt の SSH 鍵のディレクトリ（`~/.config/mdt`）を読み取り専用でマウントします。`deploy`、`run`、ボードを使うテストは、この鍵でボードに SSH 接続します。接続先は mdt で検出します。環境変数 `CORAL_IP` を設定すると、そのアドレスに接続します。
- 初回の実行では、イメージをビルドするので、数分かかります（インターネット接続が必要です）。`rootfs/Dockerfile` を変更すると、次の実行時にイメージがビルドし直されます。
- `~/.bashrc` に `source` の行をフルパスで書くと、新しいシェルでもそのまま使えます。スクリプトからは、`apps/coral.sh cmake ...` の形で実行できます。
- [MobileNetV4](../development/mobilenetv4.md) と [YOLO26](../development/yolo26.md) は、モデルの変換をホスト PC の Python で行います。そのため、この 2 つのアプリは、`coral` を使わずに、ホスト PC の `cmake` で設定してビルドします。`deploy`、`run`、テストがボードに接続する方法は、ほかのアプリと同じです。

!!! note "以前の方法で作成したビルドディレクトリ"
    ホスト PC の `cmake` とツールチェーンファイル `cmake/toolchain-coral-aarch64.cmake` で作成したアプリのビルドディレクトリは、`--fresh` を指定して設定し直してください（例: `coral cmake --fresh -G Ninja -S apps/hello_world -B build/hello_world`）。Edge TPU ランタイムのビルドディレクトリ（`build/edgetpu`）は、`--fresh` では設定し直せません。設定がエラーで終了するので、ディレクトリを削除して（`rm -rf build/edgetpu`）、ビルドし直してください。MobileNetV4 と YOLO26 のビルドディレクトリは、`-URUN_COMMAND` を指定して設定し直してください（例: `cmake -URUN_COMMAND -S apps/yolo26 -B build/yolo26`）。以前のキャッシュには `run` ターゲットのコマンドが保存されていて、そのままでは、入力サイズなどのオプションを変更しても、`run` が実行するコマンドが変わりません。

## 次のステップ

環境の準備ができたら、[Hello World](../development/hello_world.md) でビルドとデプロイを試してください。
