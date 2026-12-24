# /home を SD カードに移行する

## 概要

Coral Dev Board の eMMC（7.3 GB）は、既定では /（5.1 GB）と /home（2.0 GB）に分割されています。
AI モデルなどのサイズの大きいファイルを扱うには、/home の容量が不足します。
このページの手順では、eMMC のパーティションを /boot と / の 2 つに再構成し、SD カードを /home としてマウントします。
この手順は、Mendel Linux を対象にしています。Debian 13 に移行するときの /home 用 SD カードの扱いは、[Coral Dev Board を Debian 13 に移行する](../technical/debian13_migration.md) を参照してください。

!!! warning "eMMC のデータは引き継がれません"
    この手順は、eMMC のパーティションテーブルを置き換え、rootfs を書き込み直します（手順 5）。eMMC の / と /home にあったデータは、引き継がれません。手順 7 で SD カードにコピーする /home は、書き込み直した後の rootfs の中の /home です。
    必要なデータは、作業を始める前に別の媒体（ホスト PC など）にバックアップし、バックアップから読み出せることを確認してください。バックアップしたデータは、手順 7 で SD カードを /home にマウントした後に復元します。バックアップと復元のコマンドは、データの量と保存先によって異なるため、このページには含めていません。

### 最終構成

| デバイス | マウントポイント | サイズ | 用途 |
|---|---|---|---|
| mmcblk0p1 (eMMC) | /boot | 128 MB | ブートパーティション |
| mmcblk0p2 (eMMC) | / | 約 7.1 GB | ルートファイルシステム |
| mmcblk1p1 (SD) | /home | SD カードの容量 | ホームディレクトリ |

## 前提条件

- SD カード（16 GB 以上を推奨）
- USB シリアルアダプター（U-Boot のコンソール用）
- USB-C ケーブル（OTG ポートに接続、fastboot 用）
- ホスト PC に `fastboot` がインストールされていること

## 1. フラッシュパッケージの入手

Mendel Linux のフラッシュパッケージをダウンロードして展開します。

```bash
curl -O https://dl.google.com/coral/mendel/enterprise/enterprise-eagle-20211117215217.zip
unzip enterprise-eagle-20211117215217.zip
```

パッケージには、次のファイルが含まれています。

| ファイル | 説明 |
|---|---|
| `recovery.img` | U-Boot のイメージ（SD カードからの起動用） |
| `u-boot.imx` | ブートローダー |
| `boot_arm64.img` | カーネル + initramfs |
| `rootfs_arm64.img` | ルートファイルシステム（Android sparse image） |
| `partition-table-8gb.img` | 既定の GPT パーティションテーブル |
| `flash.sh` | フラッシュ用のスクリプト |

## 2. カスタムパーティションテーブルの作成

eMMC の既定のパーティション構成（boot + misc + home + rootfs）を、boot + rootfs の 2 パーティションの構成に変更します。
そのためのカスタム GPT を作成します。

```bash
# eMMC のサイズに合わせた仮想ディスクを作成（8 GB の eMMC = 15269888 セクター）
truncate -s $((15269888 * 512)) disk-custom.img

# パーティションテーブルを作成
sgdisk -Z disk-custom.img
sgdisk \
  -n 1:16384:278527 -t 1:8300 -c 1:boot \
  -n 2:278528:0 -t 2:8300 -c 2:rootfs \
  disk-custom.img
```

!!! warning "PARTUUID の一致"
    カーネルは、PARTUUID でルートパーティションを特定します。
    元のパーティションテーブルで rootfs パーティションの PARTUUID を確認し、カスタム GPT に同じ値を設定する必要があります。この手順では、boot パーティションにも、元のパーティションテーブルと同じ値を設定します。

    ```bash
    # 元のパーティションテーブルの各パーティションの番号、名前、PARTUUID を表示（Python で GPT を解析）
    python3 -c "
    import uuid
    with open('enterprise-eagle-20211117215217/partition-table-8gb.img', 'rb') as f:
        data = f.read()
    for i in range(128):
        entry = data[1024 + i * 128 : 1024 + (i + 1) * 128]
        if len(entry) < 128 or entry[:16] == bytes(16):
            continue
        name = entry[56:128].decode('utf-16-le').rstrip('\x00')
        print(i + 1, name, uuid.UUID(bytes_le=entry[16:32]))
    "
    ```

    出力は、`boot`、`misc`、`home`、`rootfs` の 4 行です。`boot` の行の PARTUUID を `-u 1:` に、`rootfs` の行の PARTUUID を `-u 2:` に指定してください。

    ```bash
    sgdisk -Z disk-custom.img
    sgdisk \
      -n 1:16384:278527 -t 1:8300 -c 1:boot \
      -u 1:<boot の PARTUUID> \
      -n 2:278528:0 -t 2:8300 -c 2:rootfs \
      -u 2:<rootfs の PARTUUID> \
      disk-custom.img
    ```

仮想ディスクから、GPT のイメージを抽出します。

```bash
dd if=disk-custom.img of=partition-table-custom.img bs=512 count=34
dd if=disk-custom.img of=partition-table-custom.img bs=512 \
  skip=$((15269888 - 33)) count=33 seek=34
```

## 3. fstab の修正

rootfs イメージ内の fstab を、新しいパーティション構成に合わせて修正します。

この作業には、`simg2img` / `img2simg`（`android-sdk-libsparse-utils` パッケージ）が必要です。

```bash
sudo apt install android-sdk-libsparse-utils
```

```bash
# sparse image を raw image に変換
simg2img enterprise-eagle-20211117215217/rootfs_arm64.img rootfs_raw.img

# マウントして fstab を修正
sudo mkdir -p /mnt/rootfs
sudo mount -o loop rootfs_raw.img /mnt/rootfs
```

fstab を次の内容に書き換えます。

```bash
sudo tee /mnt/rootfs/etc/fstab << 'EOF'
/dev/mmcblk0p2 / ext4 noatime,defaults 0 1
/dev/mmcblk0p1 /boot ext2 noatime,defaults 0 2
tmpfs /var/log tmpfs defaults 0 0
EOF
```

```bash
sudo umount /mnt/rootfs

# raw image を sparse image に変換
img2simg rootfs_raw.img rootfs_custom.img
```

## 4. SD カードから起動

recovery.img を SD カードに書き込みます。`dd` は、指定したデバイスの内容を上書きします。書き込む前に、`lsblk` で `<device>` が SD カードであることと、そのパーティションがマウントされていないことを確認してください。マウントされている場合は、アンマウントしてから書き込みます。

```bash
# <device> は SD カードのデバイスパス（例: /dev/sda）
sudo dd if=enterprise-eagle-20211117215217/recovery.img of=<device> bs=4M status=progress
sync
```

次の順に、ボードを設定します。

1. ボードの電源を切ります。
2. ブートスイッチを SD モードに変更します。

    | スイッチ | 1 | 2 | 3 | 4 |
    |---|---|---|---|---|
    | SD モード | ON | OFF | ON | ON |

3. SD カードを挿入します。
4. USB シリアルアダプターを接続します。
5. USB-C ケーブルを OTG ポートに接続します。
6. 電源を入れます。

シリアルコンソール（115200 bps）に U-Boot のプロンプト（`=>`）が表示されたら、次のコマンドを入力します。

```
fastboot 0
```

## 5. eMMC のフラッシュ

ホスト PC から、fastboot で eMMC をフラッシュします。各ステップの間に、シリアルコンソールでコマンドを入力する必要があります。

```bash
# ステップ 1: ブートローダーを書き込む
sudo fastboot flash bootloader0 enterprise-eagle-20211117215217/u-boot.imx
sudo fastboot reboot-bootloader
# → シリアルコンソールで fastboot 0 を入力

# ステップ 2: カスタムパーティションテーブルを書き込む
sudo fastboot flash gpt partition-table-custom.img
sudo fastboot reboot-bootloader
# → シリアルコンソールで fastboot 0 を入力

# ステップ 3: カーネルと rootfs を書き込む
sudo fastboot flash boot enterprise-eagle-20211117215217/boot_arm64.img
sudo fastboot flash rootfs rootfs_custom.img
sudo fastboot reboot
```

## 6. eMMC から起動

1. ボードの電源を切ります。
2. SD カードを取り外します。
3. ブートスイッチを eMMC モードに戻します。

    | スイッチ | 1 | 2 | 3 | 4 |
    |---|---|---|---|---|
    | eMMC モード | ON | OFF | OFF | OFF |

4. 電源を入れます。

起動後に、ファイルシステムの構成を確認します。

```bash
df -h
```

期待される出力は、次のとおりです。

```
Filesystem      Size  Used Avail Use% Mounted on
/dev/root       7.1G  1.5G  5.3G  22% /
...
/dev/mmcblk0p1  124M   30M   88M  26% /boot
```

## 7. SD カードを /home にマウント

SD カードをボードに挿入し、次のコマンドで /home 用にセットアップします。`fdisk` と `mkfs.ext4` は、SD カードの内容を消去します。実行する前に、`lsblk` で `/dev/mmcblk1` が SD カードであること（eMMC は約 7.3 GB です）と、そのパーティションがマウントされていないことを確認してください。

```bash
# パーティションを作成
sudo fdisk /dev/mmcblk1 << 'EOF'
n
p
1


w
EOF

# ext4 でフォーマット
sudo mkfs.ext4 -L home /dev/mmcblk1p1

# 現在の /home をコピー
sudo mkdir -p /mnt/sd
sudo mount /dev/mmcblk1p1 /mnt/sd
sudo rsync -aAX /home/ /mnt/sd/

# fstab に追加
echo '/dev/mmcblk1p1 /home ext4 noatime,nosuid,nodev,defaults 0 3' | sudo tee -a /etc/fstab

# マウント
sudo umount /mnt/sd
sudo mount /home
```

作業の前にバックアップしたデータがある場合は、ここで /home に復元します。復元した後に、所有者とパーミッションを確認してください（[/home のパーミッションが正しくない](#home-permissions)）。

マウントの結果を確認します。

```bash
df -h
```

期待される出力は、次のとおりです。

```
Filesystem      Size  Used Avail Use% Mounted on
/dev/root       7.1G  1.5G  5.3G  22% /
...
/dev/mmcblk0p1  124M   30M   88M  26% /boot
/dev/mmcblk1p1  234G   61M  222G   1% /home
```

## 動作確認

mdt での接続と、アプリのデプロイと実行を確認します。

```bash
# ホスト PC から実行
mdt devices
coral cmake --build build/<app> --target deploy
coral cmake --build build/<app> --target run
```

!!! note "ホスト名の変更"
    eMMC を再フラッシュすると、ボードのホスト名が変わります。
    `mdt devices` で新しいホスト名を確認してください。

## トラブルシューティング

### 起動時に "Waiting for root device PARTUUID=..." で停止する

カスタム GPT の rootfs パーティションの PARTUUID が、元のパーティションテーブルの値と一致していません。
「2. カスタムパーティションテーブルの作成」の手順を確認し、正しい PARTUUID を設定してください。

### 起動時に "A start job is running for /dev/mmcblk0p3" でタイムアウトする

fstab に、変更前のパーティション（/dev/mmcblk0p3）を参照する行が残っています。
「3. fstab の修正」の手順で、rootfs イメージ内の fstab を修正してください。

### デバイス名の mmcblk0 と mmcblk1 が入れ替わる

SD カードから起動した場合、デバイス番号が入れ替わることがあります。
`lsblk` でサイズを確認し、正しいデバイスを特定してください。

- eMMC: 約 7.3 GB
- SD カード: カードの容量に依存

### /home のパーミッションが正しくない { #home-permissions }

rsync でコピーするときは、`-aAX` オプションを指定してください。
所有者やパーミッションが正しくない場合は、次のコマンドで修正します。

```bash
sudo chown -R mendel:mendel /home/mendel
sudo chmod 755 /home/mendel
```
