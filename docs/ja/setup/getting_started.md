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

## 5. クロスコンパイラー { #cross-compiler }

C/C++ のアプリは、Docker イメージ `coral-edgetpu-builder`（[edgetpu/docker/Dockerfile](https://github.com/owhinata/coral-dev/blob/main/edgetpu/docker/Dockerfile)）の中のクロスコンパイラーでビルドします。イメージは Debian 13 で、ボードと同じ GCC 14 と glibc / libstdc++ を使います。

クロスコンパイラーは Docker イメージの中にあるので、ホスト PC にコンパイラーをインストールする必要はありません。ホスト PC には、Docker（`sudo` なしで `docker` を実行できること）、CMake と、このガイドのコマンド例（`-G Ninja`）で使う Ninja が必要です。

- ツールチェーンファイル `cmake/toolchain-coral-aarch64.cmake` を指定して `cmake` を実行すると、イメージがない場合と、Dockerfile が変更された場合に、その時点でイメージをビルドします（初回は数分かかります。イメージのビルドには、インターネット接続が必要です）。
- CMake が呼び出すコンパイラーは、イメージの中のコンパイラーを実行するラッパー（`cmake/docker/`）です。ラッパーは、リポジトリをホスト PC と同じパスでコンテナにマウントします。そのため、ソースとビルドディレクトリは、リポジトリの中に置いてください（`build/` など）。
- ラッパーは、ユーザーとリポジトリの組ごとにコンテナ（`coral-builder-<uid>-<番号>`）を 1 つ起動したままにし、コンパイルのたびに `docker exec` でコンパイラーを実行します。この方法は、コンパイルのたびにコンテナを起動する方法より高速です。測定では、1000 ファイルの C++ のビルド（16 並列）が 73 秒から 32 秒になりました（コンテナ内で直接ビルドした場合は 19 秒でした）。コンテナは、30 分間使われないと自動で終了します。イメージを再作成したときは、次に `cmake` の設定を実行した時点で、コンテナが新しいイメージのものに置き換わります。

## 次のステップ

環境の準備ができたら、[Hello World](../development/hello_world.md) でビルドとデプロイを試してください。
