# Coral Dev Board を Debian 13 に移行する

初代の Coral Dev Board（i.MX 8MQ / Phanbell）を、eMMC の Mendel Linux 5 から Debian 13 に移行した記録と、同じ構成を再作成する手順です。最初に、別の SD カード（試験用 SD カード）から Debian 13 を起動して確認します。次に、eMMC を PC にバックアップしてから、eMMC を書き換えます。最後に、元の `/home` 用 SD カードを戻します。

!!! warning "ボード固有のスクリプト"
    このページのスクリプトは、今回のボードのパーティション構成と UUID を前提にしています。`install-emmc.sh` と `restore-home.sh` は、構成が異なるとエラーで終了します。別のボードで使うときは、シリアルコンソールを接続したうえで、`lsblk -f` で実機の構成を確認し、スクリプトを修正してください。

## 確認した構成と制限事項

| 項目 | 今回の結果 |
|---|---|
| `/` | eMMC の `mmcblk0p2`、Debian 13.7 |
| `/boot` | eMMC の `mmcblk0p1`、既存の U-Boot と Mainline 7.3.0-imx-coral+ |
| `/home` | 元の SD カードの `mmcblk1p1`、UUID `395738a2-5c37-4441-aa21-78126cbb9a0c` |
| Wi-Fi / mdt | Wi-Fi 接続、`mdt devices`、`mdt exec` を確認 |
| Edge TPU / PyCoral | 一般ユーザーで `/dev/apex_0` を使った推論を確認 |
| 時刻 | RTC が動作しないため、`systemd-timesyncd` を使用 |

USB gadget のサービスは起動しましたが、USB 経由の mdt 接続は未確認です。Debian のシステムの `python3` は、バージョン 3.13 です。

Edge TPU は、LiteRT 向けにビルドした libedgetpu と PyCoral で使います。`rootfs/build.sh` は、`libedgetpu1-std`、`libedgetpu-dev`、LiteRT の C API（`libtensorflowlite-c2`、`libtensorflowlite-c-dev`）の `.deb` をシステムにインストールします。また、`/home/mendel/.litert` に venv を作成し、`ai-edge-litert` と PyCoral をインストールします。ビルド方法と仕組みは、[LiteRT + Python 3.13 で PyCoral を使う](litert_pycoral.md) を参照してください。使うときは、ボード上で次のコマンドを実行します。

```bash
source ~/.litert/bin/activate
python -c 'import numpy, PIL.Image, ai_edge_litert, pycoral.utils.edgetpu'
```

!!! note "移行時の構成との違い"
    今回の移行を実施した時点では、Mendel からコピーした Python 3.7 と古い PyCoral / libedgetpu を、`~/.venvs/pycoral` で使っていました。その後、ボードを上記の構成に変更し、スクリプトも同じ構成に合わせて変更しました。変更後のスクリプトは、次の範囲で確認しました。これらは、ボード上で rootfs を作成する[以前の方法](#rootfs-on-board)での確認です。`rootfs/build.sh` で確認した範囲は、[手順 1](#rootfs) を参照してください。

    - 移行済みの Debian のボード上で、`prepare-rootfs.sh` を最初から最後まで実行し、成功しました。このとき、Mendel を判定するための `/lib/firmware/bdwlan30.bin` の存在チェックだけを外しました。移行前の eMMC のバックアップ（Mendel）には、このファイルを含めて、スクリプトが参照するファイルがすべて存在します。
    - 生成した rootfs に chroot し、その中の `~/.litert` で、Edge TPU による分類と検出が動作しました（Scarlet Macaw 0.78516、2 回目の推論時間 2.84 ms）。
    - rootfs を PC にエクスポートしました。そのアーカイブは、`write-sd.sh` のアーカイブの検査を通過しました。

    - `write-sd.sh` でその rootfs を試験用 SD に書き込み、その SD から起動しました。Wi-Fi 接続、`mdt devices`、一般ユーザーでの `/dev/apex_0` の利用、Edge TPU による分類と検出（Scarlet Macaw 0.78516、2 回目の推論時間 2.95 ms）を確認しました。

    - その SD から起動した状態で `install-emmc.sh` を実行し、eMMC の rootfs を書き換えました。その後、eMMC から起動し、推論を確認しました。
    - `restore-home.sh` で、元の `/home` 用 SD に eMMC の `/home` のファイルを統合し、その SD を `/home` にマウントしました。再起動後に、`/home` のマウント、`mdt devices`、分類、検出、imprinting（Top-1 98 %）を確認しました。

    - その後、移行前の eMMC のバックアップから抽出した Mendel の rootfs を、試験用 SD から起動しました。このとき、eMMC を参照する `fstab` の行と、U-Boot を書き込むサービスだけを無効にしました。その Mendel 上で、変更を加えていない `prepare-rootfs.sh` を実行し、成功しました。このときのスクリプトは、apt のパッケージ一覧に `git`、`vim`、`less`、`patch` を追加したものです。生成した rootfs にはこれらのパッケージが含まれていて、chroot での Edge TPU による分類が動作し（Scarlet Macaw 0.78516、2 回目の推論時間 2.84 ms）、`write-sd.sh` のアーカイブの検査も通過しました。

    - カメラ対応（`v4l-utils`、`video` グループ、カーネルのカメラ用モジュール）を追加した後、同じ方法で Mendel を試験用 SD から起動し、変更を加えていない `prepare-rootfs.sh` を実行しました。その rootfs を `write-sd.sh` で試験用 SD に書き込み、その SD から起動しました。`running`、Wi-Fi、`/dev/apex_0`、分類（Scarlet Macaw 0.78516、2.9 ms）、`mendel` ユーザーでのカメラのキャプチャ、カメラ映像の Edge TPU による分類（25.0 fps）を確認しました。

    - 続けて、その SD から起動した状態で `install-emmc.sh` を実行して eMMC の rootfs を書き換え、eMMC から起動しました。`restore-home.sh` で `/home` 用 SD をマウントしました。再起動後に、`/home` のマウント、`running`、分類と検出（Scarlet Macaw 0.78516、tie 0.840 / person 0.805）、カメラのキャプチャ、カメラ映像の Edge TPU による分類（25.0 fps）を確認しました。

    - Wi-Fi の規制データベース（`wireless-regdb`）、カメラの画素クロックの修正（パッチ `0021`）、edgetpuvision 用のパッケージ、max 版の libedgetpu を追加した後、移行済みの Debian のボード上で、`prepare-rootfs.sh` を max 版の指定で最初から最後まで実行しました（`/lib/firmware/bdwlan30.bin` の存在チェックだけを外しました）。`export-rootfs.sh` と `write-sd.sh` でその rootfs を試験用 SD に書き込み、その SD から起動しました。`running`、5 GHz のチャネル 100（DFS）への Wi-Fi 接続、`/dev/apex_0`、カメラのキャプチャ（30.0 fps、120 フレームで古い行は 0）、PyCoral のサンプル 5 件、edgetpuvision の検出（ディスプレイなしで 30.0 fps、配信サーバーの応答）を確認しました。

    - 続けて、その SD から起動した状態で `install-emmc.sh` を実行して eMMC の rootfs を書き換え、eMMC から起動しました。`restore-home.sh` で `/home` 用 SD をマウントしました。再起動後に、`/home` のマウント、`running`、チャネル 100 への Wi-Fi 接続、カメラのキャプチャ、PyCoral のサンプル 7 件（転移学習を含む）、edgetpuvision の検出（ディスプレイなしで 30.0 fps）を確認しました。その後、起動した状態で HDMI を接続し（ホットプラグ）、edgetpuvision の画面表示（検出と分類のどちらも 30.0 fps）と `mdt devices` も確認しました。

    `backup-emmc.sh` は再実行していません。

## 前提条件

- シリアルコンソール、**試験用 SD カード**（8 GB 以上。`/home` 用とは別の、消去してよいカード）、既存の `/home` 用 SD カード。
- PC に、mdt の SSH 鍵（`~/.config/mdt/keys/mdt.key`）があること。`rootfs/build.sh` は、その公開鍵を `mendel` ユーザーの SSH 鍵として登録します。
- [Mainline カーネル移植](linux_mainline_port.md)のカーネル 7.3.0-imx-coral+ がビルド済みで、`kernel/out/` に Image と DTB があり、`kernel/out/modules-staging/` にカーネルモジュールがあること（`kernel/build.sh install`）。DTB は、ボード固有のものを使います。
- PC に、Docker、`sgdisk`、`partprobe`、`mkimage`（u-boot-tools）、`e2fsprogs`、`python3`、`unzip`、SSH、`gzip` と、バックアップを保存できる空き容量があること。PC のカーネルは、Linux 6.7 以上である必要があります（`rootfs/build.sh` が、コンテナの中の QEMU で arm64 のプログラムを実行するため）。rootfs の作成には、インターネット接続が必要です。
- 手順 3 以降では、ボードがネットワークに接続している必要があります。PC のコマンドは、リポジトリのルートで実行します。ボードの IP アドレスを自動で検出できない場合は、`export CORAL_IP=<ボードのIP>` で指定します。

## 1. Debian 13 の rootfs を作成する { #rootfs }

rootfs は、PC で作成します。次のコマンドは、最初に `mendel` ユーザーのパスワードを 2 回尋ねます。このパスワードは、sudo とシリアルコンソールのログインで使います。

```bash
rootfs/build.sh
```

libedgetpu を max 版にする場合は、`rootfs/build.sh max --accept-max-warning` を実行します。max 版では USB Accelerator が高温になるため、[警告](litert_pycoral.md#std-max)を読んでから指定してください。省略すると std 版になります。

スクリプト（[rootfs/build.sh](https://github.com/owhinata/coral-dev/blob/7185dbe802b62f730eb0dd670de7b8184ed246a9/rootfs/build.sh)）は、次の処理を行います。

| 処理 | 内容 |
|---|---|
| Mendel Linux のファイルの取得 | 公式のフラッシュパッケージ（586 MB）を `rootfs/dl/` にダウンロードし（初回のみ）、SHA-256 を確認します。その中の rootfs のイメージから、mdt のサービス（`mdt-keymaster`、`usb-gadget`）と Wi-Fi のファームウェアを抽出します |
| Edge TPU ランタイムのビルド | `build/edgetpu` をビルドします（[LiteRT + Python 3.13 で PyCoral を使う](litert_pycoral.md#build)）。ビルド済みで変更がなければ、何も行いません |
| パッケージのインストール | Docker のコンテナの中で mmdebstrap を実行し、[rootfs/packages](https://github.com/owhinata/coral-dev/blob/f3bbea26b99b4f8c564f84f81f7e5dc1a7fa6a1c/rootfs/packages) のパッケージを Debian 13 のリポジトリ（更新とセキュリティ更新を含む）からインストールします。arm64 のプログラムは、コンテナの中の QEMU で実行されます |
| 設定 | カーネルモジュールと [rootfs/files/](https://github.com/owhinata/coral-dev/blob/06a894ddb7d2391c8b8126f0ff432c9a953c03ac/rootfs/files) のファイルを配置し、`mendel` ユーザー（入力したパスワード、PC の mdt の公開鍵）を作成します。libedgetpu と LiteRT の C API の `.deb` をインストールし、PyCoral の venv（`/home/mendel/.litert`）を作成して、サービスを有効にします（[rootfs/in-container.sh](https://github.com/owhinata/coral-dev/blob/7185dbe802b62f730eb0dd670de7b8184ed246a9/rootfs/in-container.sh)） |

結果は、`build/rootfs/` に出力されます。

| ファイル | 内容 |
|---|---|
| `rootfs.tar` | rootfs（約 1.6 GB） |
| `packages.txt` | インストールされた Debian パッケージとバージョンの一覧 |
| `python-packages.txt` | venv の Python パッケージとバージョンの一覧 |

`rootfs.tar` は、パスワードのハッシュを含みます。そのため、所有者だけが読めるパーミッションで作成されます。慎重に扱ってください。スクリプトは、パスワードそのものを保存しません。

- この rootfs には、Wi-Fi の接続設定が含まれません。起動後に、シリアルコンソールでログインし、`nmcli` で接続します（[セットアップガイド](../setup/getting_started.md)の「ネットワーク設定」）。
- SSH のホスト鍵は、rootfs に含まれません。ボードが `ssh.service` を起動するときに、生成されます。
- パスワードを尋ねずに実行するには、環境変数 `MENDEL_PASSWORD_HASH` に、パスワードのハッシュ（`openssl passwd -6` の出力など）を設定します。mdt の鍵の代わりに別の公開鍵を登録するには、`SSH_KEY` に、公開鍵を 1 個だけ含むファイルを指定します。

!!! warning "確認した範囲（2026-12-24）"
    `rootfs/build.sh` で作成した rootfs でのボードの起動は、未確認です。起動時の SSH のホスト鍵の生成も、ボードでは未確認です。確認した範囲は、次のとおりです。

    - PC（AMD Ryzen 7 8840U、16 スレッド、メモリー 16 GB）で、std 版と max 版を 1 回ずつ作成しました（`curl` と `wget` を追加する前）。所要時間は、7 分 19 秒と 7 分 24 秒でした。フラッシュパッケージのダウンロード、Docker イメージの作成、`build/edgetpu` のビルドは、済んだ状態で測定しました。
    - 作成したアーカイブは、どちらも、`write-sd.sh` が書き込みの前に確認する 4 個のファイル（venv、PyCoral、mdt のサービス、カーネルモジュール）を含んでいました。`write-sd.sh` での書き込みは、行っていません。
    - `curl` と `wget` を `rootfs/packages` に追加する前の測定では、max 版の rootfs のパッケージは 587 個で、動作中のボード（以前の方法で作成した rootfs。libedgetpu は max 版）と、名前がすべて一致しました。13 個のパッケージは、Debian の更新により、ボードより新しいバージョンでした（Debian 13.8）。
    - mdt のサービスと設定の 11 ファイル、Wi-Fi のファームウェアの 4 ファイル、`modules.dep` は、SHA-256 がボードのものと一致しました。`/etc/passwd` と `/etc/group` も、ボードと同じ内容でした。
    - `curl` と `wget` を追加した後に、std 版を作成し直しました（7 分 45 秒）。パッケージは 589 個で、`curl` と `wget` が含まれていました。このときは、`SSH_KEY` で指定した公開鍵が登録されることも確認しました。
    - max 版の rootfs（`curl` と `wget` を追加する前のもの）を PC の QEMU で実行しました。`ssh-keygen -A` がホスト鍵を 3 種類生成し、`sshd -t` が成功しました。`~/.litert` の Python で、`ai_edge_litert`、PyCoral、OpenCV を import できました。

### 以前の方法: Mendel のボード上で作成する { #rootfs-on-board }

`rootfs/build.sh` を追加する前は、Mendel Linux が動作しているボード上で rootfs を作成していました。冒頭の「移行時の構成との違い」にある起動と推論の確認は、この方法で作成した rootfs で行ったものです。この方法には、次の前提があります。

- 元の Mendel の環境に、`mendel` ユーザーの SSH 鍵、Wi-Fi の設定、`mdt-services`、`usb-gadget` があること。`prepare-rootfs.sh` はこれらをコピーするので、移行後の Debian だけからは rootfs を新規に作成できません。
- カーネル 7.3.0-imx-coral+ が、元のボードで動作していること。
- `edgetpu/` をビルドして作成した、`build/edgetpu/dist/` の `.deb` と PyCoral の wheel（[手順](litert_pycoral.md#build)）があること。

PC で arm64 の Debian のベースイメージを取得し、元の Mendel のボードに転送します。イメージの取得には、ネットワーク接続が必要です。

```bash
mkdir -p build
docker pull --platform linux/arm64 debian:13
docker create --platform linux/arm64 --name coral-debian13-base debian:13
docker export -o build/debian13-arm64-base.tar coral-debian13-base
docker rm coral-debian13-base
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  build/debian13-arm64-base.tar:base.tar \
  kernel/debian13/prepare-rootfs.sh:prepare-rootfs.sh
for f in build/edgetpu/dist/libedgetpu1-std_*_arm64.deb build/edgetpu/dist/libedgetpu-dev_*_arm64.deb \
         build/edgetpu/dist/pycoral-*.std-cp313-cp313-linux_aarch64.whl; do
  CORAL_DEPLOY_DIR=/home/mendel/debian13-build/edgetpu-dist scripts/deploy.sh "$f:$(basename "$f")"
done
```

`mdt shell` などでボードにログインし、次のコマンドを実行します。出力先には、存在しないディレクトリを指定してください。スクリプトが失敗しても、途中まで作成されたファイルは自動では削除されません。

```bash
sudo bash /home/mendel/debian13-build/prepare-rootfs.sh \
  /home/mendel/debian13-build/base.tar /home/mendel/debian13-build/rootfs \
  /home/mendel/debian13-build/edgetpu-dist
```

libedgetpu を max 版にする場合は、上の転送のコマンドの `std` を `max` に置き換え、`prepare-rootfs.sh` のコマンドの末尾に `max --accept-max-warning` を追加します。max 版では USB Accelerator が高温になるため、[警告](litert_pycoral.md#std-max)を読んでから指定してください。省略すると std 版になります。

スクリプトは、ボードの既存のアカウントのパスワードのハッシュ、SSH 公開鍵、NetworkManager の接続プロファイル、Wi-Fi のファームウェア、カーネルモジュール、mdt のサービスを rootfs にコピーします。また、libedgetpu の `.deb` と PyCoral の venv を rootfs にインストールします。rootfs と、次の手順で作成する tar は、接続プロファイルなどの秘密情報を含むので、慎重に扱ってください。

PC で、ボードから rootfs を取得します。ボードの sudo のパスワードは端末から入力します。スクリプトはパスワードを保存しません。

```bash
kernel/debian13/export-rootfs.sh /home/mendel/debian13-build/rootfs build/debian13-rootfs.tar
```

この方法で作成したアーカイブは、`build/debian13-rootfs.tar` です。手順 2 の `write-sd.sh` には、`build/rootfs/rootfs.tar` の代わりにこのファイルを指定します。

## 2. 試験用 SD カードを作成して起動する

[Coral の公式フラッシュパッケージ](https://coral.ai/docs/dev-board/reflash/)から、`recovery.img` を展開します。フラッシュパッケージは、`rootfs/build.sh` が `rootfs/dl/` にダウンロードしたものを使えます。

```bash
unzip -j rootfs/dl/enterprise-eagle-20211117215217.zip '*/recovery.img' -d build
```

PC で `lsblk` を実行して試験用 SD のデバイスを特定し、そのすべてのパーティションをアンマウントしてください。次のコマンドの `<sd-device>` には、**消去してよいカード全体**のデバイス（例: `/dev/sda`）を指定します。

```bash
sudo kernel/debian13/write-sd.sh --write <sd-device> build/recovery.img \
  build/rootfs/rootfs.tar kernel/out/arch/arm64/boot/Image \
  kernel/out/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dtb
```

このコマンドは、指定したディスクの内容を消去します。書き込みが終わったら、ボードの電源を切り、試験用 SD を挿入して、ブートスイッチを SD モード（1 ON・2 OFF・3 ON・4 ON）にします。シリアルコンソールのログを確認しながら、ボードを起動します。`rootfs/build.sh` で作成した rootfs では、最初に、シリアルコンソールでログインして Wi-Fi に接続します。起動後に、Wi-Fi、SSH、`mdt devices` と、venv を有効にした `python` での実際のモデルの推論を確認してください。時刻の同期が完了するまでは、APT の署名の検証に失敗することがあります。

## 3. eMMC を PC にバックアップする

ボードが試験用 SD から起動している状態で、PC で次のコマンドを実行します。保存先には、存在しないディレクトリを指定します。ボードの sudo のパスワードを入力すると、スクリプトは eMMC のユーザー領域とブート領域 0・1 をそれぞれ圧縮して保存し、展開後のバイト数とチェックサムを検証します。バックアップには個人情報が含まれます。

```bash
kernel/debian13/backup-emmc.sh backups/emmc-before-debian13
```

今回のバックアップは `backups/emmc-before-debian13/` にあり、`SHA256SUMS` で再検証できます。これは eMMC のバックアップで、別の `/home` 用 SD カードのデータは含みません。復元するときは、試験用 SD など、eMMC 以外のデバイスから起動し、書き込み先のデバイスと、ブート領域の書き込み保護を確認する必要があります。

## 4. eMMC に移行する

バックアップの成功と、試験用 SD からの起動を確認してから、PC からスクリプトを転送します。

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/install-emmc.sh:install-emmc.sh
```

試験用 SD から起動しているボードにログインし、次のコマンドを実行します。スクリプトは、eMMC のルートパーティションをフォーマットし、試験用 SD の rootfs をコピーします。その前に、既存の eMMC の `/boot` を読み取り専用でマウントし、カーネルと DTB が試験用 SD のものと一致する場合だけ処理を続けます。パーティションテーブルと eMMC の U-Boot は書き換えません。

```bash
sudo bash /home/mendel/debian13-build/install-emmc.sh --write-emmc
sudo poweroff
```

電源を外し、ブートスイッチを eMMC モード（1 ON・2 OFF・3 OFF・4 OFF）に戻して起動します。`findmnt /`、`findmnt /boot`、`mdt devices` と、PyCoral での推論を確認します。試験用 SD は、復旧用に保管しておけます。

## 5. 元の `/home` 用 SD を戻す

ボードをシャットダウンして電源を外し、試験用 SD を元の `/home` 用 SD カードに交換して、eMMC モードで起動します。`lsblk -f` で SD カードの UUID を確認し、PC からスクリプトを転送します。

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/restore-home.sh:restore-home.sh
```

ボードにログインし、次のコマンドを実行します。スクリプトは、SD にある既存のファイルを上書きせず、eMMC の `/home` にだけあるファイルを SD にコピーします。SD に PyCoral の venv（`~/.litert`）がすでにある場合は、eMMC の venv を統合せず、SD の venv をそのまま残します。SSH 鍵（`authorized_keys`）が eMMC と SD で異なる場合は、スクリプトがエラーで終了します。内容を確認してから、手動で統合してください。比較では、改行コードと空行の違いを無視します。どちらかのファイルを読み取れない場合と、有効な公開鍵が 1 個もない場合も、スクリプトはエラーで終了します（`ssh-keygen` で検査します）。

```bash
sudo bash /home/mendel/debian13-build/restore-home.sh --mount-home
sudo reboot
```

再起動後に、`findmnt /home`、元のデータ、SSH、推論を確認します。変更前の `fstab` は、`/etc/fstab.before-home-sd` に保存されています。

変更後のスクリプトで確認した範囲は、冒頭の「移行時の構成との違い」を参照してください。
