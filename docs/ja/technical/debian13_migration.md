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

Edge TPU は、LiteRT 向けにビルドした libedgetpu と PyCoral で使います。移行スクリプトは、`libedgetpu1-std` と `libedgetpu-dev` の `.deb` をシステムにインストールします。また、`/home/mendel/.litert` に venv を作成し、`ai-edge-litert` と PyCoral をインストールします。ビルド方法と仕組みは、[LiteRT + Python 3.13 で PyCoral を使う](litert_pycoral.md) を参照してください。使うときは、ボード上で次のコマンドを実行します。

```bash
source ~/.litert/bin/activate
python -c 'import numpy, PIL.Image, ai_edge_litert, pycoral.utils.edgetpu'
```

!!! note "移行時の構成との違い"
    今回の移行を実施した時点では、Mendel からコピーした Python 3.7 と古い PyCoral / libedgetpu を、`~/.venvs/pycoral` で使っていました。その後、ボードを上記の構成に変更し、スクリプトも同じ構成に合わせて変更しました。変更後のスクリプトは、次の範囲で確認しました。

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
- 元の Mendel の環境に、`mendel` ユーザーの SSH 鍵、Wi-Fi の設定、`mdt-services`、`usb-gadget` があること。`prepare-rootfs.sh` はこれらをコピーするので、移行後の Debian だけからは rootfs を新規に作成できません。
- [Mainline カーネル移植](linux_mainline_port.md)のカーネル 7.3.0-imx-coral+ が元のボードで動作していて、`kernel/out/` に Image と DTB があること。Wi-Fi の board data と DTB は、ボード固有のものを使います。
- `edgetpu/` をビルドして作成した、`build/edgetpu/dist/` の `.deb` と PyCoral の wheel（[手順](litert_pycoral.md#build)）。
- PC に、Docker、`sgdisk`、`partprobe`、`mkimage`（u-boot-tools）、`e2fsprogs`、`python3`、SSH、`gzip` と、バックアップを保存できる空き容量があること。ボードは、ネットワークに接続している必要があります。
- PC のコマンドは、リポジトリのルートで実行します。ボードの IP アドレスを自動で検出できない場合は、`export CORAL_IP=<ボードのIP>` で指定します。

## 1. Debian 13 の rootfs を準備する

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

## 2. 試験用 SD カードを作成して起動する

[Coral の公式フラッシュパッケージ](https://coral.ai/docs/dev-board/reflash/)から `recovery.img` を展開します。PC で `lsblk` を実行して試験用 SD のデバイスを特定し、そのすべてのパーティションをアンマウントしてください。次のコマンドの `<sd-device>` には、**消去してよいカード全体**のデバイス（例: `/dev/sda`）を指定します。

```bash
sudo kernel/debian13/write-sd.sh --write <sd-device> <recovery.img> \
  build/debian13-rootfs.tar kernel/out/arch/arm64/boot/Image \
  kernel/out/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dtb
```

このコマンドは、指定したディスクの内容を消去します。書き込みが終わったら、ボードの電源を切り、試験用 SD を挿入して、ブートスイッチを SD モード（1 ON・2 OFF・3 ON・4 ON）にします。シリアルコンソールのログを確認しながら、ボードを起動します。起動後に、Wi-Fi、SSH、`mdt devices` と、venv を有効にした `python` での実際のモデルの推論を確認してください。時刻の同期が完了するまでは、APT の署名の検証に失敗することがあります。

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

ボードにログインし、次のコマンドを実行します。スクリプトは、SD にある既存のファイルを上書きせず、eMMC の `/home` にだけあるファイルを SD にコピーします。SD に PyCoral の venv（`~/.litert`）がすでにある場合は、eMMC の venv を統合せず、SD の venv をそのまま残します。SSH 鍵が eMMC と SD で異なる場合は、スクリプトがエラーで終了します。内容を確認してから、手動で統合してください。

```bash
sudo bash /home/mendel/debian13-build/restore-home.sh --mount-home
sudo reboot
```

再起動後に、`findmnt /home`、元のデータ、SSH、推論を確認します。変更前の `fstab` は、`/etc/fstab.before-home-sd` に保存されています。

変更後のスクリプトで確認した範囲は、冒頭の「移行時の構成との違い」を参照してください。
