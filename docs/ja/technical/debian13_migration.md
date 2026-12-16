# Coral Dev Board を Debian 13 に移行する

初代 Coral Dev Board（i.MX 8MQ / Phanbell）で、Mendel Linux 5 の eMMC から Debian 13 に移行した記録と再作成手順です。先に別の SD カードで試し、eMMC を PC にバックアップしてから書き換えます。最後に元の `/home` 用 SD カードを戻します。

!!! warning "対象の確認"
    以下のスクリプトは今回のボードのパーティション構成と UUID を前提とします。`install-emmc.sh` と `restore-home.sh` は別の構成では停止します。別のボードに流用するときは、シリアルコンソールと `lsblk -f` で実機の構成を調べ、スクリプトを見直してください。

## 確認した構成と制限

| 項目 | 今回の結果 |
|---|---|
| `/` | eMMC `mmcblk0p2`、Debian 13.7 |
| `/boot` | eMMC `mmcblk0p1`、既存 U-Boot と Mainline 7.3.0-imx-coral+ |
| `/home` | 元の SD カード `mmcblk1p1`、UUID `395738a2-5c37-4441-aa21-78126cbb9a0c` |
| Wi-Fi / mdt | Wi-Fi 接続と `mdt devices` / `mdt exec` を確認 |
| Edge TPU / PyCoral | `/dev/apex_0` を一般ユーザーで利用し、推論を確認 |
| 時刻 | RTC が動作しないため `systemd-timesyncd` を使用 |

USB gadget のサービスは起動しましたが、USB 経由の mdt 接続は未検証です。Debian のシステム `python3` は 3.13 です。

Edge TPU は、LiteRT 向けにビルドした libedgetpu と PyCoral で使います。移行スクリプトは `libedgetpu1-std` と `libedgetpu-dev` の `.deb` をシステムにインストールし、`/home/mendel/.litert` に venv を作成して `ai-edge-litert` と PyCoral を入れます。ビルド方法と仕組みは [LiteRT + Python 3.13 で PyCoral を使う](litert_pycoral.md) を参照してください。利用時はボード上で次を実行します。

```bash
source ~/.litert/bin/activate
python -c 'import numpy, PIL.Image, ai_edge_litert, pycoral.utils.edgetpu'
```

!!! note "移行時の構成との違い"
    今回の移行を実施した時点では、Mendel からコピーした Python 3.7 と古い PyCoral / libedgetpu を `~/.venvs/pycoral` で使っていました。その後ボードを上記の構成に入れ替え、スクリプトも合わせて変更しています。変更後のスクリプトは次の範囲で確認しました。

    - `prepare-rootfs.sh` を移行済みの Debian ボード上で通し実行し、成功（Mendel 判定用の `/lib/firmware/bdwlan30.bin` の存在チェックだけ外して実行）。移行前の eMMC バックアップ（Mendel）には、このファイルを含めスクリプトが参照するファイルがすべて存在します。
    - 生成した rootfs に chroot し、その中の `~/.litert` で Edge TPU の分類・検出が動作（Scarlet Macaw 0.78516、2 回目 2.84 ms）。
    - rootfs を PC にエクスポートし、`write-sd.sh` のアーカイブ検査を通過。

    - `write-sd.sh` でその rootfs を試験用 SD に書き込み、SD から起動。Wi-Fi 接続、`mdt devices`、`/dev/apex_0` の一般ユーザー利用、Edge TPU の分類・検出（Scarlet Macaw 0.78516、2 回目 2.95 ms）を確認。

    - SD から起動した状態で `install-emmc.sh` を実行して eMMC の rootfs を書き直し、eMMC から起動して推論を確認。
    - `restore-home.sh` で元の `/home` 用 SD を統合・マウントし、再起動後に `/home` のマウント、`mdt devices`、分類・検出・imprinting（Top-1 98%）を確認。

    - その後、移行前の eMMC バックアップから取り出した Mendel の rootfs を試験用 SD から起動し（eMMC を参照する `fstab` の行と U-Boot 書き込みサービスだけ無効化）、その上で無改変の `prepare-rootfs.sh` を実行して成功。`git` `vim` `less` `patch` を apt 一覧に追加した版で、生成した rootfs にこれらが入り、chroot での Edge TPU 分類が動作（Scarlet Macaw 0.78516、2 回目 2.84 ms）、`write-sd.sh` のアーカイブ検査も通過。

    - カメラ対応（`v4l-utils`、`video` グループ、カーネルのカメラ用モジュール）を足したあと、同じ方法で Mendel を試験用 SD から起動し、無改変の `prepare-rootfs.sh` を実行。その rootfs を `write-sd.sh` で試験用 SD に書き込んで起動し、`running`、Wi-Fi、`/dev/apex_0`、分類（Scarlet Macaw 0.78516、2.9 ms）、`mendel` ユーザーでのカメラ撮影と、カメラ映像の Edge TPU 分類（25.0 fps）を確認。

    - 続けて、その SD から `install-emmc.sh` を実行して eMMC の rootfs を書き直し、eMMC から起動。`restore-home.sh` で `/home` 用 SD をマウントし、再起動後に `/home` のマウント、`running`、分類・検出（Scarlet Macaw 0.78516、tie 0.840 / person 0.805）、カメラ撮影とカメラ映像の Edge TPU 分類（25.0 fps）を確認。

    - Wi-Fi の規制データベース（`wireless-regdb`）、カメラの画素クロック修正（パッチ `0021`）、edgetpuvision 用のパッケージ、max 版の libedgetpu を足したあと、移行済みの Debian ボード上で `prepare-rootfs.sh` を max 版として通し実行（`/lib/firmware/bdwlan30.bin` の存在チェックだけ外して実行）。`export-rootfs.sh` と `write-sd.sh` でその rootfs を試験用 SD に書き込んで起動し、`running`、5 GHz チャネル 100（DFS）への Wi-Fi 接続、`/dev/apex_0`、カメラ撮影（30.0 fps、120 フレームで古い行 0）、PyCoral サンプル 5 件、edgetpuvision の検出（画面なしで 30.0 fps、配信サーバーの応答）を確認。

    - 続けて、その SD から `install-emmc.sh` を実行して eMMC の rootfs を書き直し、eMMC から起動。`restore-home.sh` で `/home` 用 SD をマウントし、再起動後に `/home` のマウント、`running`、チャネル 100 への Wi-Fi 接続、カメラ撮影、PyCoral サンプル 7 件（転移学習を含む）、edgetpuvision の検出（画面なしで 30.0 fps）を確認。あとから HDMI をつないで（ホットプラグ）、edgetpuvision の画面表示（検出・分類とも 30.0 fps）と `mdt devices` も確認。

    `backup-emmc.sh` は再実行していません。

## 前提

- シリアルコンソール、電源を切って交換できる **試験用 SD カード**（8 GB 以上）と既存の `/home` 用 SD カード。
- Mendel を保存した元の環境で `mendel` の SSH 鍵、Wi-Fi 設定、`mdt-services`、`usb-gadget` が利用可能なこと。`prepare-rootfs.sh` はこれらをコピーするため、移行済み Debian だけからの新規作成には使えません。
- [Mainline カーネル移植](linux_mainline_port.md)の 7.3.0-imx-coral+ が元のボードで稼働し、`kernel/out/` に Image と DTB があること。ボード固有の Wi-Fi board data と DTB を使います。
- `edgetpu/` をビルドして作成した `build/edgetpu/dist/` の `.deb` と PyCoral の wheel（[手順](litert_pycoral.md#build)）。
- PC に Docker、`sgdisk`、`partprobe`、`mkimage`（u-boot-tools）、`e2fsprogs`、`python3`、SSH、`gzip`、十分なバックアップ空き領域。ボードにネットワーク接続が必要です。
- コマンドはリポジトリのルートから実行します。IP が自動検出できない場合は `export CORAL_IP=<ボードのIP>` を指定します。

## 1. Debian 13 rootfs を準備

PC で arm64 ベースを取得し、元の Mendel ボードに転送します。イメージ取得にネットワークが必要です。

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

ボードに `mdt shell` などでログインし、以下を実行します。出力先は存在しないディレクトリにしてください。失敗時の途中ファイルは自動削除しません。

```bash
sudo bash /home/mendel/debian13-build/prepare-rootfs.sh \
  /home/mendel/debian13-build/base.tar /home/mendel/debian13-build/rootfs \
  /home/mendel/debian13-build/edgetpu-dist
```

libedgetpu を max 版にする場合は、上の転送で `std` を `max` に読み替え、`prepare-rootfs.sh` の末尾に `max --accept-max-warning` を付けます。max 版は USB Accelerator が高温になるため、[警告](litert_pycoral.md#std-max)を読んでから指定してください。省略時は std 版です。

ボードのパスワード、SSH 公開鍵、NetworkManager 接続設定、Wi-Fi ファームウェア、カーネルモジュール、mdt サービスを rootfs にコピーし、libedgetpu の `.deb` と PyCoral の venv をインストールします。接続設定などの秘密情報を含むため、rootfs と次の tar は慎重に扱ってください。

PC 側で rootfs を取得します。sudo のパスワードは端末から入力し、保存しません。

```bash
kernel/debian13/export-rootfs.sh /home/mendel/debian13-build/rootfs build/debian13-rootfs.tar
```

## 2. 試験用 SD カードを作成して起動

[Coral の公式フラッシュパッケージ](https://coral.ai/docs/dev-board/reflash/)から `recovery.img` を取り出します。PC で `lsblk` を使って試験用 SD のデバイスを特定し、全パーティションをアンマウントしてください。以下の `<sd-device>` は**消去してよいカード全体**（例: `/dev/sda`）です。

```bash
sudo kernel/debian13/write-sd.sh --write <sd-device> <recovery.img> \
  build/debian13-rootfs.tar kernel/out/arch/arm64/boot/Image \
  kernel/out/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dtb
```

このコマンドは指定ディスクを消去します。書き込み後に電源を切り、試験用 SD を挿入してスイッチを SD モード（1 ON・2 OFF・3 ON・4 ON）にし、シリアルログを監視しながら起動します。Wi-Fi、SSH、`mdt devices`、venv を有効にした `python` と実際のモデルでの推論を確認してください。時刻同期が完了するまでは APT の署名確認に失敗することがあります。

## 3. eMMC を PC にバックアップ

試験用 SD から起動中に PC で実行します。保存先は存在しないディレクトリを指定します。sudo パスワードを入力すると、eMMC 本体とブート領域 0・1 をそれぞれ圧縮し、展開後のバイト数とチェックサムを検証します。バックアップには個人情報が含まれます。

```bash
kernel/debian13/backup-emmc.sh backups/emmc-before-debian13
```

今回のバックアップは `backups/emmc-before-debian13/` にあり、`SHA256SUMS` で再検査できます。これは eMMC のバックアップです。別の `/home` 用 SD カードのデータは含みません。復元には試験用 SD などで起動し、対象デバイスとブート領域の書き込み保護を確認する必要があります。

## 4. eMMC に移行

バックアップの成功と試験起動を確認したうえで、PC からスクリプトを転送します。

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/install-emmc.sh:install-emmc.sh
```

試験用 SD で起動中のボードにログインし、実行します。この操作は eMMC の rootfs を初期化します。既存の eMMC `/boot` を読み取り専用で確認し、カーネル・DTB が試験用 SD と一致する場合のみ進みます。パーティションテーブルと eMMC の U-Boot は書き換えません。

```bash
sudo bash /home/mendel/debian13-build/install-emmc.sh --write-emmc
sudo poweroff
```

電源を外し、eMMC モード（1 ON・2 OFF・3 OFF・4 OFF）に戻して起動します。`findmnt /`、`findmnt /boot`、`mdt devices` と PyCoral 推論を確認します。試験用 SD は切り戻し用に保管できます。

## 5. 元の `/home` 用 SD を戻す

安全に電源を切って元の SD カードに交換し、eMMC モードで起動します。`lsblk -f` で UUID を確認し、PC から転送します。

```bash
CORAL_DEPLOY_DIR=/home/mendel/debian13-build scripts/deploy.sh \
  kernel/debian13/restore-home.sh:restore-home.sh
```

ボードにログインして実行します。既存のファイルは上書きせず、eMMC `/home` の新規ファイルだけを SD に追加します。SD に PyCoral venv（`~/.litert`）が既にある場合は統合せず、そのまま残します。SSH 鍵が異なる場合は停止するので、内容を確認してから手動で統合してください。

```bash
sudo bash /home/mendel/debian13-build/restore-home.sh --mount-home
sudo reboot
```

再起動後に `findmnt /home` と元のデータ、SSH、推論を確認します。元の `fstab` は `/etc/fstab.before-home-sd` に保存されます。

再実行用スクリプトで確認した範囲は、冒頭の「移行時の構成との違い」を参照してください。
