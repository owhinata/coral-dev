# Mainline Linux 7.3 への移植

Coral Dev Board（初代、i.MX 8MQ / Phanbell）で Mainline Linux 7.3 を起動し、内蔵 Edge TPU と Wi-Fi を動作させた記録です。
Mendel Linux 5.3 (Eagle) の rootfs と U-Boot はそのまま使い、カーネル・DTB・モジュールだけを差し替えています。

## 結果

| 項目 | Mendel (4.14.98-imx) | Mainline 7.3.0-imx-coral+ |
|---|---|---|
| 起動（eMMC rootfs、systemd、ログイン） | OK | OK |
| Edge TPU (PCIe 1ac1:089a) | Gen2 x1、apex/gasket | Gen2 x1、apex/gasket（外部モジュール） |
| PyCoral classify_image.py (parrot.jpg) | Scarlet Macaw 0.75781、2nd 3.37 ms | Scarlet Macaw 0.75781、2nd 2.85 ms |
| mobilenet_v2 1000 回連続推論 | - | 3.15 ms/回、出力不一致 0、2 回の再起動後も同一 |
| Wi-Fi (QCA6174) | Qualcomm 独自ドライバ | ath10k、AP 接続、mdt/SSH 到達 |
| USB OTG ガジェット (mdt) | OK | OK（super-speed、mdt 検出。要パッチ） |
| USB-A ホスト | OK | OK（マウス、USB Accelerator を SuperSpeed で確認。要パッチ） |
| CSI カメラ (OV5645) | 未確認 | OK（1280x960 / 1920x1080 は 30 fps、2592x1944 は 15 fps。要パッチ） |
| eMMC | HS400 | HS200（HS400 チューニングが不安定なため固定） |
| 再起動 (`reboot`) | OK | OK（WDOG 経由。要パッチ） |
| GPU (GC7000) | OK | OK（etnaviv + Mesa、OpenGL ES 2.0。`kmscube` 1920x1080 で 60 fps。要パッチ） |
| HDMI 出力 | OK | OK（1920x1080 / 1280x720。720x480 はちらつく。要パッチ） |
| VPU | OK | 未対応 |

## 作業ディレクトリ

リポジトリの `kernel/` に一式があります。ソースツリー（`kernel/linux`、`kernel/gasket-driver`）とビルド出力は `.gitignore` 対象です。

| ファイル | 役割 |
|---|---|
| `kernel/docker/Dockerfile` | クロスビルド環境（Ubuntu 24.04 + gcc-aarch64-linux-gnu）。Mendel 向け ARM GNU 8.3 は Linux 7.x をビルドできない |
| `kernel/coral.config` | arm64 defconfig にマージする Kconfig フラグメント |
| `kernel/build.sh` | `config` / `kernel` / `gasket` / `install` をコンテナ内で実行 |
| `kernel/deploy.sh` | Image・DTB・モジュールをボードへ配置（既存ファイルは変更しない） |
| `kernel/uboot-boot.py` | シリアル経由で U-Boot を操作し、新カーネルを 1 回だけ起動して起動ログを記録 |
| `kernel/boot/boot.cmd`、`kernel/install-bootscr.sh` | 既定起動を Mainline にする U-Boot スクリプト（Mendel フォールバック付き）とその導入 |
| `kernel/patches/` | Mainline と gasket-driver への差分 |

## 手順

### 1. ビルド

```bash
git clone --depth 1 --branch v7.3 \
  https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git kernel/linux
git clone --depth 1 https://github.com/google/gasket-driver.git kernel/gasket-driver
(cd kernel/linux && git am ../patches/00*.patch)
(cd kernel/gasket-driver && git apply ../patches/gasket-driver-linux-7.3.patch)

kernel/build.sh image     # Docker イメージ作成
kernel/build.sh all       # config + Image/modules/dtbs + gasket + モジュールステージング
```

`CONFIG_LOCALVERSION="-imx-coral"` にしているのは、Mendel の `/usr/bin/usb-gadget-start.sh` が `uname -r` に `imx` を含むかで機種判定しているためです。

### 2. デプロイ

```bash
kernel/deploy.sh
```

`/boot/Image-<ver>`、`/boot/imx8mq-phanbell-<ver>.dtb`、`/lib/modules/<ver>/` に配置します。
ボードの sudo のパスワードは端末から入力します（環境変数 `CORAL_SUDO_PASSWORD` でも指定できます）。`/boot` は空きが少ないため、古いカーネルイメージを消してから新しいものを書き込みます。
`/boot/Image` のシンボリックリンク（Mendel カーネル）と Mendel の DTB はそのまま残します。

### 3. 既定のカーネルを 7.3 にする

```bash
kernel/install-bootscr.sh
```

`kernel/boot/boot.cmd` を `mkimage` で `boot.scr` にして `/boot/boot.scr` を置き換えます（元の boot.scr は `/boot/boot.scr.mendel-orig` に保存）。
新しいスクリプトは `Image-7.3.0-imx-coral+` と対応する DTB を読み込めれば Mainline を、読み込めなければ従来の Mendel の起動手順（baseboardid による DTB 選択、overlays.txt、M4）にフォールバックします。
Mendel に戻すには `/boot/boot.scr.mendel-orig` を `/boot/boot.scr` にコピーするか、`Image-7.3.0-imx-coral+` をリネームします。

ボードは eMMC ブート（`/` = mmcblk0p2、`/boot` = mmcblk0p1）で、SD カード（mmcblk1）は `/home` にのみ使われています。

### 4. 手動での 1 回限りの起動（検証用）

```bash
kernel/uboot-boot.py --version 7.3.0-imx-coral+ --port /dev/ttyUSB0 --reboot --linger 60
```

U-Boot の autoboot を中断し、以下を実行します。Mendel の U-Boot 環境は CRC エラーでデフォルト値になっており `fdt_addr` が未定義なため、アドレスは明示します。
Mainline の Image は約 51 MB あり、Mendel が使う DTB アドレス 0x43000000 と重なるので DTB は 0x48000000 に置きます。

```
ext2load mmc 0:1 0x40480000 Image-7.3.0-imx-coral+
ext2load mmc 0:1 0x48000000 imx8mq-phanbell-7.3.0-imx-coral+.dtb
setenv bootargs console=ttymxc0,115200 earlycon=ec_imx6q,0x30860000,115200 root=PARTUUID=<rootfs> rootfstype=ext4 rw rootwait net.ifnames=0 sysrq_always_enabled panic=10
booti 0x40480000 - 0x48000000
```

## 調査結果

### Device Tree: PCIe が存在しない

Mainline の `arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts` には PCIe ノードが一切なく、Edge TPU も Wi-Fi も有効になりません。
Google 版 DT（`fsl-imx8mq-som.dtsi`）との差分から以下を追加しました（`patches/0001`、`0002`、`0003`）。

| 項目 | Google 版 | Mainline 向け実装 |
|---|---|---|
| Edge TPU (PCIe1 @33c00000) | `ext_osc = <1>`、`reset-gpio` gpio3 18、`vph-supply` LDO7 | `pcie_bus` クロックを 100 MHz `fixed-clock` に、`reset-gpio`/`vph-supply` は同じ |
| Edge TPU 電源 | `reg_apex` (gpio3 15、always-on、500 ms) | `regulator-fixed` として同内容を移植 |
| Wi-Fi (PCIe0 @33800000) | `ext_osc = <0>`、`disable-gpio` gpio3 11 (WL_REG_ON)、`reset-gpio` gpio3 10 | 下記「内部 refclk」参照。WL_REG_ON は `regulator-fixed` + `vpcie-supply` |

### Wi-Fi PCIe の内部リファレンスクロック

Google 版ドライバは `ext_osc = 0` のとき、PHY を CCM 内部の 100 MHz で駆動し（GPR14 `REF_USE_PAD = 0`）、Wi-Fi モジュール向けの REFCLK を ANAMIX PLLOUT（SYS_PLL1 800 MHz ÷ 8）から GPIO1_IO00 ピンに出力します。
Mainline の `imx8mq_pcie_init_phy()` は外部オシレータ前提で `REF_USE_PAD` を無条件に立てるため、PHY が無クロックになり、レジスタアクセスで AXI バスが停止してシステム全体がハングしました（起動ログは iATU 検出直後で停止）。

対策（`patches/0003`）:

- `pci-imx6.c`: i.MX8MM/8MP の PHY バインディングと同じ `fsl,refclk-pad-mode` を読み、`IMX8_PCIE_REFCLK_PAD_UNUSED` なら `REF_USE_PAD` を 0 にする。未指定時は従来動作。
- DTS: `pcie_bus` に Mainline 既存のクロック `IMX8MQ_CLK_MON_CLK2_OUT` を指定し、`assigned-clocks` で `IMX8MQ_CLK_MON_SEL` → `IMX8MQ_CLK_MON_SYS_PLL1_DIV` (100 MHz) を設定。ピンマルチプレクサに `MX8MQ_IOMUXC_GPIO1_IO00_ANAMIX_REF_CLK_32K` を追加。

### ath10k のボードデータと MAC アドレス

- linux-firmware の `board-2.bin` には本機のサブシステム ID (0000:0000) のエントリが無く、汎用 `board.bin` にフォールバックすると初期化直後から `wmi command timeout` が連続します。
  Mendel 同梱の Qualcomm 用ボードデータ `/lib/firmware/bdwlan30.bin` を `/lib/firmware/ath10k/QCA6174/hw3.0/board.bin` にコピーすると解消しました（元ファイルは `board.bin.mendel-orig` として保存。Mendel 自身は使用しません）。
- ath10k は OTP の MAC (`e8:e8:b7:…`) を使いますが、Mendel の NetworkManager プロファイルは Google 割当の MAC (`7c:d9:5c:…`) に紐づいています。
  DTS の PCIe0 ルートポート配下に `wifi@0,0` ノードを置き `local-mac-address` で渡すことで自動接続するようになりました（`patches/0005`、ボード固有値）。

### gasket / apex ドライバ

google/gasket-driver（2024-04 時点）を Linux 7.3 向け外部モジュールとしてビルドするには 3 点の修正が必要です（`patches/gasket-driver-linux-7.3.patch`）。

| 変更 | カーネル |
|---|---|
| `.llseek = no_llseek` の削除 | 6.12 で `no_llseek` 廃止 |
| `MODULE_IMPORT_NS("DMA_BUF")` （文字列化） | 6.13 |
| `zap_vma_ptes()` → `zap_special_vma_range()` | 7.1 で改名（同じ引数） |

### USB OTG ポート（mdt 用ガジェット）

3 つの問題が重なっていました（`patches/0004`、`0005`、`0007`）。

1. **Mendel のガジェットスクリプトの機種判定**: `usb-gadget-start.sh` は `uname -r` に `imx` を含むかで判定するため、`CONFIG_LOCALVERSION="-imx-coral"` にしました。
2. **Type-C のロール**: PTN5150（CC ロジック）はストラップで DFP（ホスト）になっており、Mainline ドライバは CONTROL レジスタを書き換えないため、PC 側がデバイスになって VBUS も供給されませんでした。Google ドライバは起動時に DRP → UFP を設定しています。
   Mainline の `extcon-ptn5150.c` に、`connector` 子ノードの `power-role`（`sink` → UFP、`source` → DFP、`dual` → DRP）からポートモードを設定する処理を追加し、DTS に `connector { power-role = "sink"; data-role = "device"; }` を置きました。dwc3 は `dr_mode = "peripheral"` に固定しています。
3. **dwc3 の USB3 PHY サスペンド**: 上記を直しても dwc3 がイベントを一切受け取らず（GEVNTCOUNT = 0、リンク状態 SS.Disabled）、ホストはプルアップを検出しませんでした。Mendel と dwc3/PHY のレジスタを比較しても差は僅かでしたが、`snps,dis_u3_susphy_quirk`（GUSB3PIPECTL.SUSPHY を立てない）で接続するようになりました。`snps,dis_u2_susphy_quirk` 単独では接続しません。

### USB-A ホストポート

Mainline では USB-A ポートに挿した機器が使えませんでした（`patches/0008`）。

- USB 2.0 の機器（ロースピードのマウス）は接続こそ検出されますが、ポートリセットが毎回失敗して `usb usb1-port1: unable to enumerate USB device` になります。
- USB 3.0 の機器（Coral USB Accelerator）は SuperSpeed のリンクが確立せず、USB 2.0 に落ちたあとも同じ失敗になります。

OTG ポートと同じく、dwc3 が USB3 PHY をサスペンドさせる設定（GUSB3PIPECTL.SUSPHY）が原因でした。DTS の `&usb_dwc3_1` に `snps,dis_u3_susphy_quirk` を追加すると、マウスも USB Accelerator（SuperSpeed）も認識されます。候補を 1 つずつ入れた DTB で再起動して確認しており、`snps,dis_enblslpm_quirk` と `snps,dis_u2_susphy_quirk` は単独では効きませんでした。前者を入れると GUSB2PHYCFG が Mendel と同じ値になりますが、それでも動きません。Mendel カーネルは SUSPHY を立てたままで動くので、dwc3 ドライバの挙動が新旧で違うことになります。

Mendel カーネルの PHY ドライバは SSC range を 4003 ppm に設定し、Mainline の i.MX8MQ 向け初期化は設定しません（既定の 4980 ppm）。この設定を足したカーネルも試しましたが、なくても USB Accelerator は SuperSpeed で動いたので、パッチには含めていません。

調査中、USB Accelerator がどちらのカーネルでも認識されない時間がありました。原因は USB-C プラグの向きで、手元のケーブルと USB Accelerator の組み合わせでは片方の向きでしか SuperSpeed の信号が通りません。Mendel カーネルでも再現するので、カーネルとは無関係です。

### CSI カメラ（Coral Camera、OV5645）

Mainline の DTS にはカメラの記述がなく、`/dev/video*` には VPU のデコーダしか出ていませんでした（`patches/0009`）。

- **DTS**: `i2c2` と、`mipi_csi1`（MIPI CSI-2 レシーバ）、`csi1`（CSI ブリッジ）を有効にし、`i2c2` の 0x3c に `ovti,ov5645` を追加しました。ピンと GPIO は Google 版 DT から取りました。
- **カーネル設定**: `CONFIG_VIDEO_IMX8MQ_MIPI_CSI2` が無効でした。`coral.config` で `CONFIG_VIDEO_OV5645`、`CONFIG_VIDEO_IMX7_CSI` とともにモジュールとして有効にしています。
- **電源制御ピンの極性**: Google 版 DT が `pwn-gpios` と呼ぶ GPIO3_IO8 は、High でセンサーが動きます。Low のままだとセンサーが I2C に応答せず、ドライバは `ov5645_write_reg: write reg error -6` で失敗します。GPIO を手で 4 通りに動かし、GPIO3_IO8 と RESET（GPIO1_IO12）がともに High のときだけ 0x3c が応答してチップ ID 0x5645 が読めることを確かめました。DTS では `enable-gpios` を `GPIO_ACTIVE_HIGH`、`reset-gpios` を `GPIO_ACTIVE_LOW` にしています。
- **クロック**: カメラモジュール上の発振器を 24 MHz の `fixed-clock` として記述しました。SoC からクロックは出していません。実測のフレームレートがドライバの想定どおり（30.0 fps）なので、24 MHz で合っています。
- **画素クロック**: `imx8mq.dtsi` の既定では、MIPI CSI-2 レシーバの画素出力側のクロック（`ui`、`CSI1_PHY_REF`）が 333 MHz です。このままだと、およそ 3 回に 1 回の起動でフレームが 1 枚も届きません。ボードの DTS で、Google 版カーネルと同じ 100 MHz に下げています（`patches/0021`）。詳細は下の「起動によってフレームが届かない」を参照してください。
- **CMA**: 既定の 32 MiB では、2592x1944（1 フレーム約 10 MiB）のバッファを確保できず `dma alloc of size 10080256 failed` になります。DTS の `reserved-memory` で 128 MiB にしました。

Mainline のドライバはメディアコントローラ方式なので、撮影前に各段のフォーマットを揃えます。`v4l-utils` が必要で、ユーザーは `video` グループに入っている必要があります（どちらも `prepare-rootfs.sh` が設定します）。

```bash
M=/dev/media0
F='UYVY8_1X16/1280x960'
media-ctl -d $M -V "'ov5645 1-003c':0 [fmt:$F field:none]"
media-ctl -d $M -V "'imx8mq-mipi-csi2 30a70000.csi':0 [fmt:$F field:none]"
media-ctl -d $M -V "'csi':0 [fmt:$F field:none]"
v4l2-ctl -d /dev/video0 --set-fmt-video=width=1280,height=960,pixelformat=UYVY
v4l2-ctl -d /dev/video0 --stream-mmap --stream-count=30 --stream-to=/tmp/cam.raw
```

| 解像度 | 結果 |
|---|---|
| 1280x960 | 30.0 fps |
| 1920x1080 | 30.0 fps |
| 2592x1944 | 15.0 fps |

ドライバが持つモードはこの 3 つだけで、640x480 などは指定できません（`pipeline start failed with -32`）。出力は UYVY です。OpenCV（`cv2.VideoCapture('/dev/video0', cv2.CAP_V4L2)`）で 1280x960 を取り込み、内蔵 Edge TPU で分類するループは 25.7 fps でした（推論 3.2 ms/フレーム）。

**キャプチャバッファの読み出し速度**: Mainline のドライバのままだと、キャプチャバッファを CPU で読むのが通常のメモリの約 15 倍遅く、`kernel/patches/0020` でこれを直しています。以下はパッチを入れる前の挙動です。

`v4l2-ctl --stream-to=<file>` でファイルに書き出すと、30 fps のモードでフレームが欠けます（60 フレーム中 13〜14）。ドライバやセンサーが落としているのではなく、キャプチャバッファからの読み出しが遅いためです。

- ファイルに書かない場合と `/dev/null` に書く場合は、600 フレーム連続で連番が欠けません。
- 書き出し先が tmpfs でも SD カードでも同じように欠けるので、ストレージの速度は原因ではありません。
- 欠け始めるのはバッファを使い切ってからです。既定の 4 枚では 10 フレーム目あたりから約 4.5 フレームに 1 枚、8 枚では 27 フレーム目から欠け、16 枚（`--stream-mmap=16`）では 60 フレームでは欠けません。
- 1280x960 の 1 フレーム（2.46 MB）をキャプチャバッファからコピーするのに 18.8 ms かかります（131 MB/s）。通常のメモリなら同じサイズが 1.2 ms（1980 MB/s）です。

キャプチャバッファは DMA 用のメモリで、arm64 ではキャッシュを使わない属性（`MT_NORMAL_NC`）でユーザー空間にマップされます。そこからの読み出しが遅く、コピーと書き込みを合わせると 1 フレームの周期（33 ms）を超えるため、ドライバ側で空きバッファがなくなってフレームが飛びます。フレームを 1 回コピーするだけなら 30 fps に間に合いますが（OpenCV で raw のまま取り出すループは 30.0 fps）、バッファ上のデータを何度も読む処理は避け、先に通常のメモリへコピーしてから処理する必要がありました。

`0020` は、このバッファをキャッシュ付きのメモリに変えます。videobuf2 にはその仕組み（non-coherent メモリ）がすでにあり、バッファをドライバに渡すとき（`QBUF`）と受け取るとき（`DQBUF`）に CPU キャッシュを同期します。ただしユーザー空間が `REQBUFS` で `V4L2_MEMORY_FLAG_NON_COHERENT` を指定したときしか使われず、GStreamer も OpenCV も指定しません。そこでキューごとに既定にできるフラグ（`prefer_non_coherent_mem`）を videobuf2 に足し、CSI ブリッジ（`imx7-media-csi`）で有効にしました。

| 1280x960 の 1 フレーム | パッチなし | パッチあり |
|---|---|---|
| バッファからのコピー | 18.8 ms（131 MB/s） | 2.9 ms（860 MB/s） |
| GStreamer `videoconvert`（UYVY → I420） | 41 ms | 3.9 ms |
| `v4l2-ctl --stream-to` で 60 フレーム | 13〜14 フレーム欠ける | 欠けなし |

キャッシュを使うと、同期が抜けたときに古いデータを読む危険があります。次の方法で、同期が働いていることを確かめました。

- `mmap` したバッファの先頭 8 行だけを毎フレーム読み、同じ行が過去のフレームとバイト単位で一致しないかを 120 フレーム（4 枚のバッファを各 30 回）調べました。センサーのノイズがあるので、新しいデータなら一致しません。一致は 0 行でした。
- 対照として、`QBUF` に `V4L2_BUF_FLAG_NO_CACHE_INVALIDATE` と `V4L2_BUF_FLAG_NO_CACHE_CLEAN` を付けて同期を止めると、960 行中 250〜391 行が過去のフレームと一致しました。この検査で古いデータを検出できること、既定では同期が行われていることが分かります。
- 読む範囲を先頭 8 行に絞っているのは、フレーム全体（2.46 MB）を読むと L2 キャッシュ（1 MB）から押し出されてしまい、同期を止めても古いデータが見えないためです。

GPU がバッファを直接取り込む経路（`io-mode=dmabuf` と `glupload`）は CPU キャッシュを通らないので、この変更の影響を受けません。

`imx7-media-csi` と `videobuf2-v4l2` はモジュールなので、この 2 つを差し替えて再起動すれば反映されます。

#### 起動によってフレームが届かない

`patches/0021` を入れる前は、起動によってカメラからフレームが 1 枚も届かないことがありました。失敗する起動では、ストリームを止めるたびにカーネルが `csi: wait last EOF timeout` を出します。同じ起動の中では何度撮り直しても失敗し、再起動すると直ることがあります。

- **症状**: CSI ブリッジは、フレームの転送が終わる前に次のフレームが始まったことを示すエラー（`BIT_ADDR_CH_ERR_INT`）を毎回検出し、復帰処理を繰り返していました。ドライバはこのエラーをログに出さないので、表面上は無音です。
- **届いているデータ**: 失敗中のキャプチャバッファを読むと、画素の値は正常でしたが、1 行が 1280 画素ではなく約 690 画素または約 970 画素しかありませんでした。行の途中で画素が失われるため、ブリッジは 1 フレーム分のデータを数え終えられません。
- **原因でないもの**: センサーのレジスタ、MIPI レシーバのエラーレジスタ、ブリッジの設定レジスタは、成功時と失敗時で同じでした。`hs_settle` を 4〜22 の範囲で変えても、失敗する起動は直りません。
- **原因**: 失敗している起動のまま `ui` クロックだけを切り替えると、100 MHz では必ずフレームが届き、333 MHz に戻すと成否が毎回変わりました。合計で、333 MHz は 26 回中 10 回失敗、100 MHz は 24 回中 24 回成功です。成否はクロックの分周器を設定した時点で決まり、設定し直すまで変わりません。起動ごとに結果が違い、同じ起動の中では変わらないのはこのためです。

333 MHz でなぜ画素が失われるのか（分周器の状態がどう効くのか）までは突き止めていません。OV5645 の画素レートは最大でも 84 M 画素/秒（2592x1944）なので、100 MHz で足ります。`patches/0021` を入れたあとは、15 回続けて再起動してすべての起動でフレームが届き、3 つの解像度とも表のフレームレートで撮れています。

### GPU と HDMI 出力

**HDMI**: i.MX 8M Quad の HDMI は、表示コントローラ DCSS → Cadence MHDP8501 ブリッジ → HDMI コネクタという構成です。v7.3 には DCSS のドライバはありますが、MHDP8501 と HDMI PHY のドライバがありません。NXP が上流に投稿中の [v23 シリーズ](https://lore.kernel.org/all/20260519-dcss-hdmi-upstreaming-v23-0-5615524a9c63@oss.nxp.com/)（2026 年 5 月）を取り込みました（`patches/0010`〜`0016`。8 本のうち別ボード用の 1 本は除外）。

- デバイスツリーのパッチ（`0016`）は v7.3 にそのままは当たらないため、既存の `dcss` ノードに `port` を足す形で当て直しています。
- v7.3 ではブリッジの `atomic_reset` が `atomic_create_state` に置き換わっているため、ドライバを 1 か所直しています（`0017`）。
- ボード側は `dcss` と `mhdp` を有効にし、`hdmi-connector` を追加しました（`0019`）。
- MHDP8501 のファームウェアはブートイメージ（`u-boot.imx`）に含まれていて、ブート ROM が起動します。カーネルからの読み込みは不要です（`/sys/kernel/debug/32c00000.bridge/firmware_version` で確認できます）。

**GPU の電源**: etnaviv は以前から GPU を認識していましたが、最初の描画でボードが無応答になりました（カーネルのメッセージなし、シリアルも無反応）。GPU の電源である BUCK3 に消費者が登録されておらず、regulator core が起動 30 秒後に「未使用」として切っていたためです（`buck3: disabling`）。GPU の電源ドメイン `pgc_gpu` の `power-supply` に BUCK3 を指定しました（`0019`）。GPU を使う間だけ電源が入ります。

**モニターの電源が切れているとき**: 電源の切れたモニターは接続（HPD）は示しますが、EDID に応答しません。そのままだと予備の解像度（720x480）でテキストコンソールが作られます。fbdev のコンソールはあとから画面サイズを広げられないので、モニターの電源を入れても 720x480 のままになり、しかもこのボードでは 720x480（ピクセルクロック 27 MHz）の出力がちらつきます。そこで、EDID が読めるまでは接続済みとして通知せず、2 秒ごとに読み直すようにしました（`0018`）。副作用として、EDID を返さない表示機器には出力しません。

**ユーザー空間**: Mesa が必要です。`prepare-rootfs.sh` は `libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube` を入れ、`mendel` を `render` グループに加えます。既存のボードでは次を実行します。

```bash
sudo apt-get install -y --no-install-recommends libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube
sudo usermod -aG render mendel
```

確認には `kmscube` を使います。HDMI は `card1`（`imx-dcss`）、GPU は `card0`（`etnaviv`）です。

```bash
kmscube -D /dev/dri/card1              # 回転する立方体。Ctrl-C で終了
kmscube -D /dev/dri/card1 -v 1280x720  # 解像度を指定
```

`kmscube` は標準入力が読めると終了するので、SSH 越しにコマンドとして実行する場合は `tail -f /dev/null | kmscube ...` のように入力を開いたままにします。

確認した内容:

- 1920x1080 60 Hz でコンソール表示、`kmscube` が 60.0 fps（レンダラ `Vivante GC7000 rev 6214`、OpenGL ES 2.0）
- 1280x720 は正常、720x480 はちらつく（EDID が読めている状態でも同じ）
- ケーブルの抜き挿し、モニターなしで起動してからの接続、モニターの電源を切った状態で起動してからの電源投入で、いずれも 1920x1080 で表示

**Weston**: Wayland コンポジタの Weston（Debian 13 の 14.0.2）が動きます。レンダラは GPU（`Vivante GC7000`）で、`weston-simple-egl` が 1920x1080 で 60 fps です。`prepare-rootfs.sh` は `weston` と `seatd` を入れ、起動時に Weston を自動起動します。

| ファイル | 内容 |
|---|---|
| `/etc/systemd/system/weston.service` | `mendel` で `weston --backend=drm` を起動。画面と入力機器は seatd 経由で取得（`LIBSEAT_BACKEND=seatd`）。DRM のカード番号は固定でないため、`/dev/dri/by-path/platform-32e00000.display-controller-card` から求める |
| `/etc/xdg/weston/weston.ini` | `require-outputs=none`: モニターがなくても起動したままにし、接続されたら出力を有効にする。`idle-time=0`: 画面を消さない。既定では無操作が 300 秒続くと出力を止め、信号がなくなったモニターが数秒おきにホットプラグを繰り返して、キーかマウスを操作するまで何も映らなくなる |
| `/etc/profile.d/weston.sh` | ログインシェルで `XDG_RUNTIME_DIR=/run/weston` と `WAYLAND_DISPLAY` を設定 |

この環境では SSH ログイン時に `XDG_RUNTIME_DIR` が作られないため、サービスが `/run/weston` を用意します。SSH から Wayland のアプリを起動する例:

```bash
weston-terminal &          # ログインシェル（ssh でログインした状態）ならそのまま
# 非ログインシェルやスクリプトからは明示する
XDG_RUNTIME_DIR=/run/weston WAYLAND_DISPLAY=wayland-1 weston-simple-egl
```

USB マウスとキーボードでの操作、モニターの電源を切った状態で起動してからの電源投入も確認済みです。

既存のボードでは、`apt-get install weston seatd` のあと上の 3 ファイルを `prepare-rootfs.sh` と同じ内容で置き、`systemctl enable --now seatd weston` を実行します。自動起動をやめるには `sudo systemctl disable --now weston` です（テキストコンソールに戻ります）。Weston が動いている間は画面を Weston が占有するので、`kmscube` を直接は実行できません。

**720x480 のちらつき（未解決）**: 720x480（27 MHz）だけがちらつきます。次の点は調べて、原因ではないと確認しました。

| 調べたこと | 結果 |
|---|---|
| ピクセルクロックの作り方。27 MHz は基準クロックと同じ周波数なので、SSCG PLL が迂回（bypass）されてロックしない | PLL で 27 MHz を作ってロックさせても、ちらつく |
| AVI InfoFrame の映像形式コード。モニターの EDID は VIC 3（16:9）だけを申告し、送っていたのは VIC 2（4:3） | VIC 3 で送っても、ちらつく |
| 同期信号の極性。試したモードで負極性なのは 720x480 だけ | DCSS とブリッジの両方を正極性にしても、ちらつく（DCSS だけ正極性にすると映らない） |
| HDMI PHY の 27 MHz 用の設定値 | NXP のベンダーカーネル（lf-6.6.y）の表と同じ |
| DCSS のタイミング設定、ブリッジのモード設定 | ベンダーカーネルと同じ |

残る候補は、低い TMDS レートでの HDMI PHY のアナログ設定か、使用したモニター側の 720x480 の扱いです。別の表示機器での確認はしていません。なお、ドライバは色深度を 8 ビットに固定しているため、同じモードを別の TMDS レート（10 / 12 ビット）で試すことはできません。

未確認: Weston での一般の GUI アプリ、HDMI 音声、CEC、1920x1080 を超える解像度、DisplayPort。

### 再起動が固まる

Mainline では `reboot: Restarting system` の直後で停止します。PSCI SYSTEM_RESET が戻ってこないためです。
Mendel カーネルでも PSCI を使いますが、シャットダウン時に imx2-wdt が稼働中（`Device shutdown: Expect reboot!`）で 1 秒後に WDOG がリセットするため問題が見えません。
imx2-wdt の restart ハンドラ優先度を PSCI (129) より高い 192 にして WDOG で再起動するようにしました（`patches/0006`）。

### eMMC HS400

HS400 のチューニングが起動ごとに成功・失敗（`mmc_select_hs400 failed, error -84`）し、失敗時は rootfs が見つからず `rootwait` で止まります。`usdhc1` に `no-mmc-hs400` を付けて HS200 に固定しています。

## 未解決の課題

- VPU、HDMI 音声
- HDMI の 720x480（27 MHz）出力がちらつく
- MHDP8501 / HDMI PHY ドライバは上流でレビュー中のパッチ（v23）。マージされたら置き換える
- snvs RTC の probe 失敗 (-110)
- eMMC HS400
- `fsl,refclk-pad-mode`、PTN5150 のポートモード設定、WDOG 優先度変更の upstream 向け整理

## 参考

- Google 版カーネル: [coral/linux-imx](https://coral.googlesource.com/linux-imx/)（`arch/arm64/boot/dts/freescale/fsl-imx8mq-som.dtsi`、`drivers/pci/dwc/pci-imx6.c`）
- Mainline: [imx8mq-phanbell.dts (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts?h=v7.3)、[pci-imx6.c (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/drivers/pci/controller/dwc/pci-imx6.c?h=v7.3)
- [google/gasket-driver](https://github.com/google/gasket-driver)
