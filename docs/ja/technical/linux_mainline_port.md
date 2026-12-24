# Mainline Linux 7.3 への移植

Coral Dev Board（初代、i.MX 8MQ / Phanbell）で Mainline Linux 7.3 を起動し、内蔵 Edge TPU と Wi-Fi を動作させた記録です。
移植した時点では、Mendel Linux 5.3 (Eagle) の rootfs と U-Boot をそのまま使い、カーネル、DTB、モジュールだけを置き換えました。その後、rootfs は Debian 13 に移行しています（[Coral Dev Board を Debian 13 に移行する](debian13_migration.md)）。

## 結果

| 項目 | Mendel (4.14.98-imx) | Mainline 7.3.0-imx-coral+ |
|---|---|---|
| 起動（eMMC の rootfs、systemd、ログイン） | OK | OK |
| Edge TPU (PCIe 1ac1:089a) | Gen2 x1、apex/gasket | Gen2 x1、apex/gasket（ツリー外のモジュール） |
| PyCoral classify_image.py (parrot.jpg) | Scarlet Macaw 0.75781、Edge TPU の推論時間（2 回目）3.37 ms | Scarlet Macaw 0.75781、Edge TPU の推論時間（2 回目）2.85 ms |
| mobilenet_v2 の連続推論（1000 回） | 未測定 | 3.15 ms/回、出力の不一致 0、2 回の再起動の後も同一 |
| Wi-Fi (QCA6174) | Qualcomm 独自のドライバー | ath10k、AP に接続、mdt と SSH で到達 |
| USB OTG ガジェット (mdt) | OK | OK（super-speed、mdt で検出。パッチが必要） |
| USB-A ホスト | OK | OK（マウスと、SuperSpeed の USB Accelerator を確認。パッチが必要） |
| CSI カメラ (OV5645) | 未確認 | OK（1280 × 960 と 1920 × 1080 は 30 fps、2592 × 1944 は 15 fps。パッチが必要） |
| eMMC | HS400 | HS200（HS400 のチューニングが不安定なため固定） |
| 再起動 (`reboot`) | OK | OK（WDOG 経由。パッチが必要） |
| GPU (GC7000) | OK | OK（etnaviv + Mesa、OpenGL ES 2.0。`kmscube` は 1920 × 1080 で 60 fps。パッチが必要） |
| HDMI 出力 | OK | OK（1920 × 1080 と 1280 × 720。720 × 480 はちらつく。パッチが必要） |
| VPU | OK | 未対応 |

## 作業ディレクトリ

移植に使うファイルは、リポジトリの `kernel/` にあります。ソースツリー（`kernel/linux`、`kernel/gasket-driver`）とビルドの出力は、`.gitignore` で Git の管理対象から除外しています。

| ファイル | 役割 |
|---|---|
| `kernel/docker/Dockerfile` | クロスビルド環境（Ubuntu 24.04 + gcc-aarch64-linux-gnu）。Mendel 向けの ARM GNU 8.3 では、Linux 7.x をビルドできない |
| `kernel/coral.config` | arm64 の defconfig にマージする Kconfig フラグメント |
| `kernel/build.sh` | `config` / `kernel` / `gasket` / `install` をコンテナ内で実行する |
| `kernel/deploy.sh` | Image、DTB、モジュールをボードに転送してインストールする（バージョン付きのファイル名を使うので、Mendel のカーネルのファイルは変更しない） |
| `kernel/uboot-boot.py` | シリアルコンソール経由で U-Boot を操作し、新しいカーネルを 1 回だけ起動して、起動ログを記録する |
| `kernel/boot/boot.cmd`、`kernel/install-bootscr.sh` | 既定で Mainline を起動する U-Boot スクリプト（Mendel へのフォールバック付き）と、それをボードにインストールするスクリプト |
| `kernel/patches/` | Mainline と gasket-driver に適用するパッチ |

## 手順

### 1. ビルド

```bash
git clone --depth 1 --branch v7.3 \
  https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git kernel/linux
git clone --depth 1 https://github.com/google/gasket-driver.git kernel/gasket-driver
(cd kernel/linux && git am ../patches/00*.patch)
(cd kernel/gasket-driver && git apply ../patches/gasket-driver-linux-7.3.patch)

kernel/build.sh image     # Docker イメージを作成
kernel/build.sh all       # config + Image/modules/dtbs + gasket + モジュールのステージング
```

`CONFIG_LOCALVERSION="-imx-coral"` を設定しているのは、Mendel の `/usr/bin/usb-gadget-start.sh` が、`uname -r` の出力に `imx` が含まれるかどうかで機種を判定するためです。

### 2. デプロイ

```bash
kernel/deploy.sh
```

このスクリプトは、ビルド成果物を `/boot/Image-<ver>`、`/boot/imx8mq-phanbell-<ver>.dtb`、`/lib/modules/<ver>/` にインストールします。
ボードの sudo のパスワードは、端末から入力します（環境変数 `CORAL_SUDO_PASSWORD` でも指定できます）。`/boot` は空き容量が少ないため、古いカーネルイメージを削除してから、新しいカーネルイメージを書き込みます。
`/boot/Image` のシンボリックリンク（Mendel カーネル）と Mendel の DTB は、変更しません。

### 3. 既定のカーネルを 7.3 にする

```bash
kernel/install-bootscr.sh
```

このスクリプトは、`kernel/boot/boot.cmd` を `mkimage` で `boot.scr` に変換し、ボードの `/boot/boot.scr` を置き換えます（元の boot.scr は `/boot/boot.scr.mendel-orig` に保存します）。
新しいブートスクリプトは、`Image-7.3.0-imx-coral+` と対応する DTB を読み込めたときは、Mainline を起動します。読み込めなかったときは、従来の Mendel の起動手順（baseboardid による DTB の選択、overlays.txt、M4）にフォールバックします。
Mendel の起動に戻すには、`/boot/boot.scr.mendel-orig` を `/boot/boot.scr` にコピーするか、`Image-7.3.0-imx-coral+` の名前を変更します。

ボードは eMMC から起動します（`/` = mmcblk0p2、`/boot` = mmcblk0p1）。SD カード（mmcblk1）は、`/home` だけに使っています。

### 4. 手動での 1 回限りの起動（検証用）

```bash
kernel/uboot-boot.py --version 7.3.0-imx-coral+ --port /dev/ttyUSB0 --reboot --linger 60
```

このスクリプトは、U-Boot の autoboot を中断し、次のコマンドを実行します。Mendel の U-Boot の環境変数は、CRC エラーのため既定値になっていて、`fdt_addr` が定義されていません。そのため、アドレスを明示的に指定します。
Mainline の Image は約 51 MB で、Mendel が使う DTB のアドレス 0x43000000 と重なるため、DTB は 0x48000000 に配置します。

```
ext2load mmc 0:1 0x40480000 Image-7.3.0-imx-coral+
ext2load mmc 0:1 0x48000000 imx8mq-phanbell-7.3.0-imx-coral+.dtb
setenv bootargs console=ttymxc0,115200 earlycon=ec_imx6q,0x30860000,115200 root=PARTUUID=<rootfs> rootfstype=ext4 rw rootwait net.ifnames=0 sysrq_always_enabled panic=10
booti 0x40480000 - 0x48000000
```

## 調査結果

### Device Tree: PCIe が存在しない

Mainline の `arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts` には PCIe のノードがなく、そのままでは Edge TPU も Wi-Fi も有効になりません。
Google 版 DT（`fsl-imx8mq-som.dtsi`）との差分をもとに、次の内容を追加しました（`patches/0001`、`0002`、`0003`）。

| 項目 | Google 版 | Mainline 向けの実装 |
|---|---|---|
| Edge TPU (PCIe1 @33c00000) | `ext_osc = <1>`、`reset-gpio` gpio3 18、`vph-supply` LDO7 | `pcie_bus` クロックを 100 MHz の `fixed-clock` として記述。`reset-gpio` と `vph-supply` は同じ |
| Edge TPU の電源 | `reg_apex` (gpio3 15、always-on、500 ms) | 同じ内容を `regulator-fixed` として移植 |
| Wi-Fi (PCIe0 @33800000) | `ext_osc = <0>`、`disable-gpio` gpio3 11 (WL_REG_ON)、`reset-gpio` gpio3 10 | 下の「Wi-Fi PCIe の内部リファレンスクロック」を参照。WL_REG_ON は `regulator-fixed` と `vpcie-supply` で記述 |

### Wi-Fi PCIe の内部リファレンスクロック

Google 版のドライバーは、`ext_osc = 0` のとき、PHY を CCM 内部の 100 MHz のクロックで駆動します（GPR14 `REF_USE_PAD = 0`）。Wi-Fi モジュール向けの REFCLK は、ANAMIX PLLOUT（SYS_PLL1 800 MHz ÷ 8）から GPIO1_IO00 ピンに出力します。
Mainline の `imx8mq_pcie_init_phy()` は、外部オシレーターを前提としていて、`REF_USE_PAD` を無条件にセットします。そのため、PHY にクロックが供給されず、レジスターへのアクセスで AXI バスが停止して、システム全体がハングしました（起動ログの出力は、iATU の検出の直後で停止しました）。

対策は次のとおりです（`patches/0003`）。

- `pci-imx6.c`: i.MX8MM/8MP の PHY バインディングと同じ `fsl,refclk-pad-mode` プロパティを読み取り、値が `IMX8_PCIE_REFCLK_PAD_UNUSED` のときは `REF_USE_PAD` を 0 にします。プロパティを指定しないときは、従来と同じ動作です。
- DTS: `pcie_bus` に、Mainline に既存のクロック `IMX8MQ_CLK_MON_CLK2_OUT` を指定しています。`assigned-clocks` で `IMX8MQ_CLK_MON_SEL` → `IMX8MQ_CLK_MON_SYS_PLL1_DIV` (100 MHz) を設定し、ピンマルチプレクサーの設定に `MX8MQ_IOMUXC_GPIO1_IO00_ANAMIX_REF_CLK_32K` を追加しています。

### ath10k のボードデータと MAC アドレス

- linux-firmware の `board-2.bin` には、このボードの Wi-Fi モジュールのサブシステム ID (0000:0000) のエントリがありません。汎用の `board.bin` にフォールバックすると、初期化の直後から `wmi command timeout` が連続して発生しました。
  Mendel に含まれる Qualcomm のドライバー用のボードデータ `/lib/firmware/bdwlan30.bin` を `/lib/firmware/ath10k/QCA6174/hw3.0/board.bin` にコピーすると、このエラーは解消しました（元のファイルは `board.bin.mendel-orig` として保存しています。Mendel はこのファイルを使いません）。
- ath10k は OTP の MAC アドレス (`e8:e8:b7:…`) を使います。一方、Mendel の NetworkManager の接続プロファイルは、Google が割り当てた MAC アドレス (`7c:d9:5c:…`) に結び付けられています。
  DTS の PCIe0 のルートポートの下に `wifi@0,0` ノードを追加し、`local-mac-address` で MAC アドレスを渡すと、自動で接続するようになりました（`patches/0005`。値はボード固有です）。

### gasket / apex ドライバー

google/gasket-driver（2024-04 時点）を Linux 7.3 向けのツリー外のモジュールとしてビルドするには、次の 3 つの修正が必要です（`patches/gasket-driver-linux-7.3.patch`）。

| 変更 | カーネル |
|---|---|
| `.llseek = no_llseek` の削除 | 6.12 で `no_llseek` が廃止 |
| `MODULE_IMPORT_NS("DMA_BUF")`（引数を文字列に変更） | 6.13 |
| `zap_vma_ptes()` → `zap_special_vma_range()` | 7.1 で名前が変更（引数は同じ） |

### USB OTG ポート（mdt 用ガジェット）

3 つの問題が重なっていました（`patches/0004`、`0005`、`0007`）。

1. **Mendel のガジェットスクリプトの機種判定**: `usb-gadget-start.sh` は、`uname -r` の出力に `imx` が含まれるかどうかで機種を判定します。そのため、`CONFIG_LOCALVERSION="-imx-coral"` を設定しました。
2. **Type-C のロール**: PTN5150（CC ロジック）は、ストラップの設定で DFP（ホスト）になっています。Mainline のドライバーは CONTROL レジスターを書き換えないため、PC 側がデバイスになり、VBUS も供給されませんでした。Google 版のドライバーは、起動時に DRP、UFP の順に設定します。
   Mainline の `extcon-ptn5150.c` に、`connector` 子ノードの `power-role`（`sink` → UFP、`source` → DFP、`dual` → DRP）に従ってポートモードを設定する処理を追加しました。DTS には `connector { power-role = "sink"; data-role = "device"; }` を記述し、dwc3 は `dr_mode = "peripheral"` に固定しています。
3. **dwc3 の USB3 PHY のサスペンド**: 上記を修正しても、dwc3 はイベントを受け取らず（GEVNTCOUNT = 0、リンク状態 SS.Disabled）、ホストはプルアップを検出しませんでした。dwc3 と PHY のレジスターを Mendel と比較しても、差はわずかでした。`snps,dis_u3_susphy_quirk`（GUSB3PIPECTL.SUSPHY をセットしない）を指定すると、接続するようになりました。`snps,dis_u2_susphy_quirk` だけでは、接続しませんでした。

### USB-A ホストポート

Mainline のままでは、USB-A ポートに接続したデバイスが使えませんでした（`patches/0008`）。

- USB 2.0 のデバイス（ロースピードのマウス）は、接続は検出されましたが、ポートリセットが毎回失敗し、`usb usb1-port1: unable to enumerate USB device` のエラーになりました。
- USB 3.0 のデバイス（Coral USB Accelerator）は、SuperSpeed のリンクが確立せず、USB 2.0 にフォールバックした後も同じエラーになりました。

原因は、OTG ポートと同じく、dwc3 が USB3 PHY をサスペンドさせる設定（GUSB3PIPECTL.SUSPHY）でした。DTS の `&usb_dwc3_1` に `snps,dis_u3_susphy_quirk` を追加すると、マウスも USB Accelerator（SuperSpeed）も認識されました。確認には、候補のプロパティを 1 つずつ指定した DTB でボードを再起動する方法を使いました。`snps,dis_enblslpm_quirk` と `snps,dis_u2_susphy_quirk` は、どちらも単独では効果がありませんでした。前者を指定すると GUSB2PHYCFG が Mendel と同じ値になりましたが、それでも USB-A ポートは動作しませんでした。Mendel カーネルでは、SUSPHY をセットしたままで USB-A ポートが動作するので、dwc3 ドライバーの動作が 2 つのカーネルで異なることになります。

Mendel カーネルの PHY ドライバーは、SSC range を 4003 ppm に設定します。Mainline の i.MX8MQ 向けの初期化処理は、この設定をしません（既定の 4980 ppm のままです）。この設定を追加したカーネルも試しました。しかし、この設定がなくても USB Accelerator は SuperSpeed で動作したので、パッチには含めていません。

調査中に、USB Accelerator がどちらのカーネルでも認識されない期間がありました。原因は USB-C プラグの向きでした。調査に使ったケーブルと USB Accelerator の組み合わせでは、片方の向きでしか SuperSpeed の信号が伝わりません。Mendel カーネルでも再現したので、カーネルとは関係ありません。

### CSI カメラ（Coral Camera、OV5645）

Mainline の DTS にはカメラの記述がなく、`/dev/video*` には VPU のデコーダーだけがありました（`patches/0009`）。

- **DTS**: `i2c2`、`mipi_csi1`（MIPI CSI-2 レシーバー）、`csi1`（CSI ブリッジ）を有効にし、`i2c2` のアドレス 0x3c に `ovti,ov5645` を追加しました。ピンと GPIO の設定は、Google 版 DT に合わせました。
- **カーネルの設定**: `CONFIG_VIDEO_IMX8MQ_MIPI_CSI2` が無効でした。`coral.config` で、`CONFIG_VIDEO_OV5645`、`CONFIG_VIDEO_IMX7_CSI` とともに、モジュールとして有効にしています。
- **電源制御ピンの極性**: Google 版 DT が `pwn-gpios` と呼ぶ GPIO3_IO8 は、High のときにセンサーが動作します。Low のままでは、センサーが I2C に応答せず、ドライバーは `ov5645_write_reg: write reg error -6` で失敗しました。GPIO を手動で 4 通りの組み合わせに設定して確認したところ、GPIO3_IO8 と RESET（GPIO1_IO12）の両方が High のときだけ、0x3c が応答し、チップ ID 0x5645 を読み出せました。DTS では、`enable-gpios` を `GPIO_ACTIVE_HIGH`、`reset-gpios` を `GPIO_ACTIVE_LOW` にしています。
- **クロック**: カメラモジュール上の発振器を、24 MHz の `fixed-clock` として記述しました。SoC からはクロックを供給していません。測定したフレームレートがドライバーの想定どおり（30.0 fps）だったので、24 MHz という値は正しいと判断しました。
- **画素クロック**: `imx8mq.dtsi` の既定では、MIPI CSI-2 レシーバーの画素出力側のクロック（`ui`、`CSI1_PHY_REF`）が 333 MHz です。この設定では、およそ 3 回に 1 回の起動で、カメラから 1 フレームも届きませんでした。ボードの DTS で、Google 版カーネルと同じ 100 MHz に下げています（`patches/0021`）。詳細は、下の「起動によってフレームが届かない」を参照してください。
- **CMA**: 既定の 32 MiB では、2592 × 1944（1 フレーム約 10 MiB）のバッファーを確保できず、`dma alloc of size 10080256 failed` のエラーになりました。DTS の `reserved-memory` で 128 MiB に増やしています。

Mainline のドライバーはメディアコントローラー方式なので、キャプチャの前に、センサー、MIPI CSI-2 レシーバー、CSI ブリッジのそれぞれに、同じフォーマットを設定します。この手順には `v4l-utils` が必要で、ユーザーは `video` グループに属している必要があります（どちらも `rootfs/build.sh` が設定します）。

```bash
M=/dev/media0
F='UYVY8_1X16/1280x960'
media-ctl -d $M -V "'ov5645 1-003c':0 [fmt:$F field:none]"
media-ctl -d $M -V "'imx8mq-mipi-csi2 30a70000.csi':0 [fmt:$F field:none]"
media-ctl -d $M -V "'csi':0 [fmt:$F field:none]"
v4l2-ctl -d /dev/video0 --set-fmt-video=width=1280,height=960,pixelformat=UYVY
v4l2-ctl -d /dev/video0 --stream-mmap --stream-count=30 --stream-to=/tmp/cam.raw
```

`v4l2-ctl` で測定したフレームレートは、次のとおりでした。

| 解像度 | フレームレート |
|---|---|
| 1280 × 960 | 30.0 fps |
| 1920 × 1080 | 30.0 fps |
| 2592 × 1944 | 15.0 fps |

ドライバーが対応するモードはこの 3 つだけで、640 × 480 などは指定できません（`pipeline start failed with -32`）。出力のフォーマットは UYVY です。OpenCV（`cv2.VideoCapture('/dev/video0', cv2.CAP_V4L2)`）で 1280 × 960 のフレームをキャプチャし、内蔵 Edge TPU で分類するループは、測定では 25.7 fps でした（推論は 1 フレームあたり 3.2 ms）。

**キャプチャバッファーの読み出し速度**: Mainline のドライバーをそのまま使うと、CPU によるキャプチャバッファーの読み出しは、通常のメモリーの約 15 倍遅くなります。`kernel/patches/0020` は、この問題を修正します。以下は、パッチを適用する前の挙動です。

`v4l2-ctl --stream-to=<file>` でファイルに書き込むと、30 fps のモードでフレームドロップが発生しました（60 フレーム中 13〜14 フレーム）。原因は、ドライバーやセンサーではなく、キャプチャバッファーからの読み出しが遅いことでした。

- ファイルに書き込まない場合と、`/dev/null` に書き込む場合は、600 フレーム連続で、フレーム番号に抜けがありませんでした。
- 書き込み先が tmpfs でも SD カードでも、同じようにフレームドロップが発生したので、ストレージの速度は原因ではありません。
- フレームドロップは、空きバッファーがなくなってから始まりました。バッファーが既定の 4 個のときは、10 フレーム目あたりから、約 4.5 フレームに 1 フレームの割合でドロップしました。8 個のときは、27 フレーム目からドロップしました。16 個（`--stream-mmap=16`）のときは、60 フレームの間にフレームドロップはありませんでした。
- 1280 × 960 の 1 フレーム（2.46 MB）をキャプチャバッファーからコピーするのに、18.8 ms かかりました（131 MB/s）。通常のメモリーでは、同じサイズのコピーが 1.2 ms（1980 MB/s）でした。

キャプチャバッファーは DMA 用のメモリーで、arm64 では、キャッシュを使わない属性（`MT_NORMAL_NC`）でユーザー空間にマップされます。このメモリーからの読み出しは遅く、コピーと書き込みを合わせた時間が 1 フレームの周期（33 ms）を超えます。そのため、ドライバーの空きバッファーがなくなり、フレームドロップが発生します。フレームのコピーが 1 回だけなら、30 fps を維持できました（OpenCV で raw のフレームを取得するだけのループは 30.0 fps でした）。バッファー上のデータを繰り返し読み出す処理は避け、先に通常のメモリーへコピーしてから処理する必要がありました。

`0020` は、このバッファーをキャッシュ付きのメモリーに変更します。videobuf2 には、そのための機構（non-coherent メモリー）がすでにあります。この機構は、バッファーをドライバーに渡すとき（`QBUF`）と、ドライバーから受け取るとき（`DQBUF`）に、CPU キャッシュを同期します。ただし、この機構が使われるのは、ユーザー空間が `REQBUFS` で `V4L2_MEMORY_FLAG_NON_COHERENT` を指定したときだけです。GStreamer も OpenCV も、このフラグを指定しません。そこで、この機構をキューごとに既定にできるフラグ（`prefer_non_coherent_mem`）を videobuf2 に追加し、CSI ブリッジ（`imx7-media-csi`）で有効にしました。

| 1280 × 960 の 1 フレーム | パッチなし | パッチあり |
|---|---|---|
| バッファーからのコピー | 18.8 ms（131 MB/s） | 2.9 ms（860 MB/s） |
| GStreamer の `videoconvert`（UYVY → I420） | 41 ms | 3.9 ms |
| `v4l2-ctl --stream-to` で 60 フレーム | 13〜14 フレームがドロップ | フレームドロップなし |

キャッシュを使うと、同期が行われなかったときに、古いデータを読み出すおそれがあります。次の方法で、同期が行われていることを確認しました。

- `mmap` でマップしたバッファーの先頭 8 行だけをフレームごとに読み出し、同じ行が過去のフレームとバイト単位で一致しないかを、120 フレーム（4 個のバッファーを各 30 回）にわたって調べました。センサーのノイズがあるので、新しいデータであれば一致しません。一致した行は 0 行でした。
- 対照として、`QBUF` に `V4L2_BUF_FLAG_NO_CACHE_INVALIDATE` と `V4L2_BUF_FLAG_NO_CACHE_CLEAN` を指定して同期を無効にすると、960 行中 250〜391 行が過去のフレームと一致しました。この結果から、この検査で古いデータを検出できることと、既定では同期が行われていることが分かります。
- 読み出す範囲を先頭の 8 行に限定したのは、フレーム全体（2.46 MB）を読み出すと、データが L2 キャッシュ（1 MB）から追い出され、同期を無効にしても古いデータが検出されないためです。

GPU がバッファーを直接インポートする経路（`io-mode=dmabuf` と `glupload`）は、CPU キャッシュを経由しないので、この変更の影響を受けません。

`imx7-media-csi` と `videobuf2-v4l2` はモジュールなので、この 2 つのモジュールを置き換えて再起動すると、変更が反映されます。

#### 起動によってフレームが届かない

`patches/0021` を適用する前は、起動によって、カメラから 1 フレームも届かないことがありました。失敗する起動では、ストリームを停止するたびに、カーネルが `csi: wait last EOF timeout` を出力しました。同じ起動の中では、キャプチャを何度やり直しても失敗し、再起動すると成功することがありました。

- **症状**: CSI ブリッジは、フレームの転送が終わる前に次のフレームが始まったことを示すエラー（`BIT_ADDR_CH_ERR_INT`）をフレームごとに検出し、復帰処理を繰り返していました。ドライバーはこのエラーをログに出力しないので、ログからは異常が分かりません。
- **届いているデータ**: 失敗しているときのキャプチャバッファーを読み出すと、画素の値は正常でした。しかし、1 行の長さが 1280 画素ではなく、約 690 画素または約 970 画素でした。行の途中で画素が失われるため、ブリッジは 1 フレーム分のデータの受信を完了できません。
- **原因ではなかったもの**: センサーのレジスター、MIPI レシーバーのエラーレジスター、ブリッジの設定レジスターの値は、成功する起動と失敗する起動で同じでした。`hs_settle` を 4〜22 の範囲で変更しても、失敗する起動では失敗したままでした。
- **原因**: 失敗している起動のままで `ui` クロックの周波数だけを切り替えると、100 MHz では毎回フレームが届きました。333 MHz に戻すと、切り替えるたびに成功と失敗が変わりました。合計では、333 MHz は 26 回中 10 回失敗し、100 MHz は 24 回中 24 回成功しました。成功するか失敗するかは、クロックの分周器を設定した時点で決まり、設定し直すまで変わりません。起動ごとに結果が異なり、同じ起動の中では結果が変わらないのは、このためです。

333 MHz で画素が失われる理由（分周器の状態がどのように影響するか）は、特定できていません。OV5645 の画素レートは最大でも 84 M 画素/秒（2592 × 1944）なので、100 MHz で十分です。`patches/0021` を適用した後は、15 回連続で再起動し、すべての起動でフレームが届きました。3 つの解像度のすべてで、上の表のフレームレートでキャプチャできました。

### GPU と HDMI 出力

**HDMI**: i.MX 8M Quad の HDMI 出力は、表示コントローラー DCSS → Cadence MHDP8501 ブリッジ → HDMI コネクターという構成です。v7.3 には DCSS のドライバーはありますが、MHDP8501 と HDMI PHY のドライバーがありません。そのため、NXP が上流に投稿している [v23 シリーズ](https://lore.kernel.org/all/20260519-dcss-hdmi-upstreaming-v23-0-5615524a9c63@oss.nxp.com/)（2026 年 5 月）を適用しました（`patches/0010`〜`0016`。シリーズの 8 本のうち、別のボード用の 1 本は除外しました）。

- デバイスツリーのパッチ（`0016`）は、v7.3 にはそのまま適用できません。既存の `dcss` ノードに `port` を追加する形に変更して適用しています。
- v7.3 では、ブリッジの `atomic_reset` が `atomic_create_state` に置き換えられています。これに合わせて、ドライバーを 1 か所修正しています（`0017`）。
- ボードの DTS では、`dcss` と `mhdp` を有効にし、`hdmi-connector` を追加しました（`0019`）。
- MHDP8501 のファームウェアは、ブートイメージ（`u-boot.imx`）に含まれていて、ブート ROM が起動します。カーネルからファームウェアを読み込む必要はありません（ファームウェアのバージョンは `/sys/kernel/debug/32c00000.bridge/firmware_version` で確認できます）。

**GPU の電源**: etnaviv は、この変更の前から GPU を認識していました。しかし、最初の描画でボードが応答しなくなりました（カーネルのメッセージはなく、シリアルコンソールも応答しませんでした）。原因は、GPU の電源である BUCK3 にコンシューマーが登録されていなかったことです。regulator core が、起動の 30 秒後に、BUCK3 を未使用のレギュレーターとしてオフにしていました（`buck3: disabling`）。対策として、GPU の電源ドメイン `pgc_gpu` の `power-supply` に BUCK3 を指定しました（`0019`）。BUCK3 は、GPU の使用中だけオンになります。

**モニターの電源が切れているとき**: 電源が切れているモニターは、接続（HPD）を示しますが、EDID の読み出しに応答しません。対策をしないと、フォールバックの解像度（720 × 480）でテキストコンソールが作成されます。fbdev のコンソールは、作成した後に画面サイズを拡大できません。そのため、モニターの電源を入れた後も 720 × 480 のままになります。さらに、このボードでは 720 × 480（ピクセルクロック 27 MHz）の出力がちらつきます。そこで、EDID を読み出せるまでは接続済みとして通知せず、2 秒ごとに読み出しを再試行するようにしました（`0018`）。この変更の副作用として、EDID を返さない表示デバイスには出力しません。

**ユーザー空間**: Mesa が必要です。`rootfs/build.sh` は、`libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube` をインストールし、`mendel` を `render` グループに追加します。既存のボードでは、次のコマンドを実行します。

```bash
sudo apt-get install -y --no-install-recommends libegl1 libgles2 libgl1-mesa-dri libgbm1 kmscube
sudo usermod -aG render mendel
```

動作の確認には `kmscube` を使います。確認したときは、HDMI が `card1`（`imx-dcss`）、GPU が `card0`（`etnaviv`）でした。

```bash
kmscube -D /dev/dri/card1              # 回転する立方体を表示。Ctrl-C で終了
kmscube -D /dev/dri/card1 -v 1280x720  # 解像度を指定
```

`kmscube` は、標準入力から読み出せる状態になると終了します。SSH 経由でコマンドとして実行するときは、`tail -f /dev/null | kmscube ...` のようにして、標準入力を開いたままにします。

確認した内容は次のとおりです。

- 1920 × 1080、60 Hz でコンソールが表示され、`kmscube` は 60.0 fps でした（レンダラー `Vivante GC7000 rev 6214`、OpenGL ES 2.0）。
- 1280 × 720 は正常に表示され、720 × 480 はちらつきました（EDID を読み出せている状態でも同じでした）。
- ケーブルの抜き挿し、モニターを接続せずに起動した後の接続、モニターの電源を切った状態で起動した後の電源投入の、どの場合も 1920 × 1080 で表示されました。

**Weston**: Wayland コンポジターの Weston（Debian 13 の 14.0.2）が動作します。レンダラーは GPU（`Vivante GC7000`）で、`weston-simple-egl` は 1920 × 1080 で 60 fps でした。`rootfs/build.sh` は、`weston` と `seatd` をインストールし、ボードの起動時に Weston が自動で起動するように設定します。

| ファイル | 内容 |
|---|---|
| `/etc/systemd/system/weston.service` | ユーザー `mendel` で `weston --backend=drm` を起動する。ディスプレイと入力デバイスは、seatd 経由で取得する（`LIBSEAT_BACKEND=seatd`）。DRM のカード番号は固定ではないため、`/dev/dri/by-path/platform-32e00000.display-controller-card` から求める |
| `/etc/xdg/weston/weston.ini` | `require-outputs=none`: モニターがなくても Weston を実行したままにし、モニターが接続されたら出力を有効にする。`idle-time=0`: 画面を消さない。既定では、操作のない状態が 300 秒続くと、Weston が出力をオフにする。信号がなくなったモニターは数秒おきにホットプラグを繰り返し、キーかマウスを操作するまで何も表示されなくなる |
| `/etc/profile.d/weston.sh` | ログインシェルで、Weston のソケットがあり、`/run/weston` の所有者がそのユーザーの場合に、未設定または空の `XDG_RUNTIME_DIR` に `/run/weston` を、`WAYLAND_DISPLAY` に `/run/weston/wayland-1`（絶対パス）を設定する |

Weston は、ログインのセッションではなく、システムのサービスとして起動します。そのため、サービスが `/run/weston` を作成し（`RuntimeDirectory=weston`）、ソケットは `/run/weston/wayland-1` になります。2026-12-24 にボードで確認したところ、SSH のセッションの `XDG_RUNTIME_DIR` は `/run/user/1000` で、ログインシェルの `WAYLAND_DISPLAY` は `/run/weston/wayland-1` でした。非ログインシェルでは、`WAYLAND_DISPLAY` は設定されていませんでした。ボードの `/etc/profile.d/weston.sh` は、`rootfs/files/etc/profile.d/weston.sh` と同じ内容でした。SSH から Wayland のアプリを起動する例です。

```bash
weston-terminal &          # ログインシェル（ssh でログインした状態）では、そのまま実行できる
# 非ログインシェルとスクリプトでは、環境変数を明示的に指定する
XDG_RUNTIME_DIR=/run/weston WAYLAND_DISPLAY=wayland-1 weston-simple-egl
```

USB マウスとキーボードでの操作と、モニターの電源を切った状態で起動した後の電源投入も、確認済みです。

既存のボードでは、`apt-get install weston seatd` を実行した後、上の 3 つのファイルを `rootfs/files/etc/` と同じ内容で作成し、`systemctl enable --now seatd weston` を実行します。自動起動を無効にするには、`sudo systemctl disable --now weston` を実行します（テキストコンソールに戻ります）。Weston の実行中は、Weston がディスプレイを占有するので、`kmscube` を直接実行できません。

**720 × 480 のちらつき（未解決）**: 試したモードのうち、720 × 480（27 MHz）だけがちらつきました。次の項目を調べ、どれも原因ではないことを確認しました。

| 調べた項目 | 結果 |
|---|---|
| ピクセルクロックの生成方法。27 MHz は基準クロックと同じ周波数なので、SSCG PLL がバイパスされ、ロックしない | PLL で 27 MHz を生成してロックさせても、ちらつく |
| AVI InfoFrame の映像フォーマットコード。モニターの EDID に記載されているのは VIC 3（16:9）だけで、送信していたのは VIC 2（4:3）だった | VIC 3 を送信しても、ちらつく |
| 同期信号の極性。試したモードのうち、負極性なのは 720 × 480 だけ | DCSS とブリッジの両方を正極性にしても、ちらつく（DCSS だけを正極性にすると、表示されない） |
| HDMI PHY の 27 MHz 用の設定値 | NXP のベンダーカーネル（lf-6.6.y）のテーブルと同じ |
| DCSS のタイミング設定、ブリッジのモード設定 | ベンダーカーネルと同じ |

残る候補は、低い TMDS レートでの HDMI PHY のアナログ設定か、使用したモニターでの 720 × 480 の扱いです。別の表示デバイスでは確認していません。また、ドライバーが色深度を 8 ビットに固定しているため、同じモードを別の TMDS レート（10 / 12 ビット）で試すことはできません。

未確認事項は、Weston での一般の GUI アプリ、HDMI 音声、CEC、1920 × 1080 を超える解像度、DisplayPort です。

### 再起動がハングする

Mainline のままでは、`reboot: Restarting system` を出力した直後にハングします。PSCI の SYSTEM_RESET の呼び出しから戻らないためです。
Mendel カーネルも PSCI を使います。しかし、シャットダウンの時点で imx2-wdt が動作していて（`Device shutdown: Expect reboot!`）、1 秒後に WDOG がボードをリセットするため、この問題が表面化しません。
対策として、imx2-wdt の restart ハンドラーの優先度を、PSCI (129) より高い 192 に変更し、WDOG で再起動するようにしました（`patches/0006`）。

### eMMC HS400

HS400 のチューニングは、起動によって、成功することと失敗することがありました（失敗時は `mmc_select_hs400 failed, error -84`）。失敗した起動では、rootfs が見つからず、起動が `rootwait` の待機から先に進みませんでした。そのため、`usdhc1` に `no-mmc-hs400` を指定して、HS200 に固定しています。

## 未解決の課題

- VPU は未対応で、HDMI 音声は未確認です。
- HDMI の 720 × 480（27 MHz）の出力がちらつきます。
- MHDP8501 と HDMI PHY のドライバーは、上流でレビュー中のパッチ（v23）です。上流にマージされたら、置き換えます。
- snvs RTC の probe が失敗します (-110)。
- eMMC の HS400 は、チューニングが不安定なため使っていません（HS200 に固定しています）。
- `fsl,refclk-pad-mode`、PTN5150 のポートモードの設定、WDOG の優先度の変更は、上流に投稿できる形に整理していません。

## 参考

- Google 版カーネル: [coral/linux-imx](https://coral.googlesource.com/linux-imx/)（`arch/arm64/boot/dts/freescale/fsl-imx8mq-som.dtsi`、`drivers/pci/dwc/pci-imx6.c`）
- Mainline: [imx8mq-phanbell.dts (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/arch/arm64/boot/dts/freescale/imx8mq-phanbell.dts?h=v7.3)、[pci-imx6.c (v7.3)](https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/tree/drivers/pci/controller/dwc/pci-imx6.c?h=v7.3)
- [google/gasket-driver](https://github.com/google/gasket-driver)
