# Edge TPU のソフトウェア構成

Coral Dev Board（Debian 13、Linux 7.3）で、アプリから Edge TPU までの経路を libedgetpu と gasket の内部モジュールの粒度で描いたものです。推論の要求は `/dev/apex_0` への mmap と ioctl でカーネルに入りますが、キューを進めるレジスタ書き込みはユーザー空間から直接行います。完了は MSI-X 割り込みが eventfd になって戻ってきます。

![Edge TPU のソフトウェアスタック](images/edgetpu_software_stack.svg)

太い青の矢印が推論要求の経路、点線が完了通知（割り込み）の経路です。`/dev/apex_0` の線をまたぐ矢印は、libedgetpu が使うシステムコール（mmap と ioctl）です。ioctl は gasket の 0xDC 番台と apex の 0x7F 番台に分かれます。gasket は Google の PCIe アクセラレータ向けの共通の枠組みで、apex が Edge TPU 固有の部分です。gasket_sysfs など、図から省いたモジュールもあります。

## 1 回の推論で起きること

1. **モデルを読み込む**: LiteRT がモデルを開き、`edgetpu-custom-op` ノードを libedgetpu の `tflite/` に渡します。Edge TPU 用にコンパイル済みの命令列とパラメータは、このノードのデータとして入っています。
2. **デバイスを開く**: `api/` の EdgeTpuManager が `/dev/apex_0` を開きます。KernelRegisters が BAR2 を mmap し、KernelEventHandler が割り込みごとに eventfd を登録し（`SET_EVENTFD`）、KernelMmuMapper がページテーブルを分割します。
3. **実行形式を登録する**: PackageRegistry が実行形式（`executable.fbs`）を解析します。パラメータは DRAM に置いて Edge TPU のページテーブルに載せ、Edge TPU の SRAM（8 MiB）にキャッシュします。
4. **入出力を載せる**: `invoke()` が custom op の Invoke を経て Request になります。入出力のバッファは `MAP_BUFFER` で Edge TPU のページテーブルに載ります。gasket がページを固定し（`get_user_pages_fast`）、`dma_map_page` で DMA アドレスにします。
5. **起動する**: InstructionBuffers が命令列を用意し、DmaScheduler がキューに積みます。キューを進めるのは、mmap した BAR2 のレジスタへの書き込みです。システムコールは使わず、ユーザー空間から直接書きます。
6. **実行する**: Edge TPU は自分の MMU でページテーブルを引き、DRAM から命令・入力と、キャッシュにないパラメータを DMA で読み、結果を DMA で書き戻します。
7. **完了を知らせる**: Edge TPU が MSI-X 割り込みを上げ、gasket_interrupt が eventfd に通知します。KernelEventHandler の待ちが解け、RunController が Request を完了させて `invoke()` が戻ります。

!!! note
    5 の「レジスタへの直接書き込み」は、libedgetpu が BAR2 を mmap していることと HostQueue のコードから読み取ったもので、実際の動作は追っていません。Edge TPU 内部の分け方（スカラーコア、タイル、DMA キューなど）は、apex ドライバのレジスタ名と公開情報からの概略です。

## このリポジトリでの各層

| 層 | 版 | 入手とビルド |
|---|---|---|
| アプリ・Python | PyCoral 2.0.3（feranick 版にパッチ）、ai-edge-litert 2.4.1 | `edgetpu/build.sh` で wheel を作り、`install-board.sh` でボードの `~/.litert` に入れる |
| LiteRT | LiteRT 2.4.2 の `tflite/` | PyPI の ai-edge-litert。PyCoral の C++ 部分は同じ版のソースに対してビルド |
| libedgetpu | feranick 版 [c38ac3f](https://github.com/feranick/libedgetpu/tree/c38ac3f6d67dcb726e5a9339ac54527868c38598)（16.0） | `.deb`（`/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`）と、wheel に同梱したものの 2 つ。PyCoral は同梱の方を使う |
| gasket / apex | google/gasket-driver [5815ee3](https://github.com/google/gasket-driver/tree/5815ee3908a46a415aac616ac7b9aedcb98a504c/src) + Linux 7.3 向けパッチ | `kernel/build.sh gasket` で外部モジュールとしてビルド（[パッチ](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/kernel/patches/gasket-driver-linux-7.3.patch)） |
| PCIe ホスト | Mainline 7.3 の pci-imx6 | Device Tree に PCIe ノードを追加（[0001](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/kernel/patches/0001-arm64-dts-imx8mq-phanbell-add-PCIe-root-ports-for-Ed.patch)） |

詳しい手順は [LiteRT + Python 3.13 で PyCoral を使う](litert_pycoral.md)と [Mainline Linux 7.3 への移植](linux_mainline_port.md)にあります。

## 各層の API

図の上の層から順に、その層が上に見せている API と、使っている側を並べました。「公開」は外部から使える API、「内部」は libedgetpu やカーネルの中だけで使われる API です。内部 API は主なものだけを挙げています。

| 層・境界 | 主な API | 使う側 |
|---|---|---|
| PyCoral（Python・公開） | `pycoral.utils.edgetpu`: `make_interpreter()` · `list_edge_tpus()` · `load_edgetpu_delegate()` · `run_inference()` · `set_verbosity()` · `get_runtime_version()`<br>`pycoral.adapters.common`: `input_size()` · `input_tensor()` · `set_input()` · `set_resized_input()` · `output_tensor()`<br>`pycoral.adapters.classify`: `get_classes()` · `get_scores()` / `detect`: `get_objects()` · `Object` · `BBox` / `segment`: `get_output()`<br>`pycoral.pipeline.PipelinedModelRunner`: `push()` · `pop()` | edgetpuvision、PyCoral のサンプル、`yolo26.py`（`make_interpreter` のみ） |
| ai-edge-litert（Python・公開） | `Interpreter(model_path, experimental_delegates, num_threads)` · `allocate_tensors()` · `get_input_details()` · `get_output_details()` · `set_tensor()` · `invoke()` · `get_tensor()` · `load_delegate(library, options)` | PyCoral（内部で使用）、CPU 実行時の `yolo26.py` |
| LiteRT（C/C++・公開） | `tflite::FlatBufferModel::BuildFromFile()` · `tflite::InterpreterBuilder` · `Interpreter::ModifyGraphWithDelegate()` · `AllocateTensors()` · `Invoke()`<br>デリゲートの口: `TfLiteDelegate`（`Prepare` → `ReplaceNodeSubsetsWithDelegateKernels()`）、カスタム演算の口: `TfLiteRegistration`（init / prepare / invoke / free） | C++ アプリ、ai-edge-litert の内部 |
| libedgetpu（公開） | C++ `edgetpu.h`: `EdgeTpuManager::GetSingleton()` · `EnumerateEdgeTpu()` · `OpenDevice()` · `GetOpenedDevices()` · `SetVerbosity()` · `Version()`、`EdgeTpuContext`（`GetDeviceEnumRecord()` · `GetDeviceOptions()` · `IsReady()`）、`RegisterCustomOp()` · `kCustomOp`（`"edgetpu-custom-op"`）<br>C `edgetpu_c.h`: `edgetpu_list_devices()` · `edgetpu_free_devices()` · `edgetpu_create_delegate()` · `edgetpu_free_delegate()` · `edgetpu_verbosity()` · `edgetpu_version()`<br>外部デリゲートの入口: `tflite_plugin_create_delegate()` · `tflite_plugin_destroy_delegate()` | `load_delegate("libedgetpu.so.1")` 経由で PyCoral、C++ アプリ |
| libedgetpu `api/`（内部） | `api::DriverFactory`: `Enumerate()` · `CreateDriver()`<br>`api::Driver`: `Open()` · `RegisterExecutableSerialized()` · `RegisterExecutableFile()` · `UnregisterExecutable()` · `CreateRequest()` · `Submit()` · `Execute()` · `Cancel()` · `Close()` · `SetRealtimeMode()` · `SetFatalErrorCallback()` · `SetThermalWarningCallback()`<br>`api::Request`: `AddInput()` · `AddOutput()` · `SetPriority()` · `GetTiming()` | `tflite/` のカスタム演算（モデル登録と推論要求） |
| libedgetpu `driver/`（内部） | レジスタ: `KernelRegisters` の `MapRegion()` · `Read()` · `Write()` · `Read32()` · `Write32()` · `Poll()`<br>キュー: `HostQueue` の `Open()` · `Enqueue()` · `EnableInterrupts()`<br>メモリ: `KernelMmuMapper` の `Open()` · `DoMap()` · `DoUnmap()`、`KernelCoherentAllocator` の `Map()` · `Unmap()`<br>割り込み: `KernelEventHandler` の `SetEventFd()` · `ReleaseEventFd()`<br>電源とクロック: `BeagleKernelTopLevelHandler`（`TopLevelHandler` の `EnableSoftwareClockGate()` · `DisableSoftwareClockGate()` など） | `RunController` · `DmaScheduler` · `InstructionBuffers` など `driver/` の上位部分 |
| `/dev/apex_0`（システムコール） | `open()` · `close()` · `mmap()`（BAR2 のレジスタ、コヒーレントバッファ） · `read()`（eventfd で完了待ち）<br>gasket の ioctl（`0xDC`）: `RESET` · `SET_EVENTFD` · `CLEAR_EVENTFD` · `LOOPBACK_INTERRUPT` · `NUMBER_PAGE_TABLES` · `PAGE_TABLE_SIZE` · `SIMPLE_PAGE_TABLE_SIZE` · `PARTITION_PAGE_TABLE` · `MAP_BUFFER` · `UNMAP_BUFFER` · `MAP_BUFFER_FLAGS` · `MAP_DMABUF` · `CLEAR_INTERRUPT_COUNTS` · `CONFIG_COHERENT_ALLOCATOR`（いずれも `GASKET_IOCTL_` が付く）<br>apex の ioctl（`0x7F`）: `APEX_IOCTL_GATE_CLOCK` · `APEX_IOCTL_PERFORMANCE_EXPECTATION` | libedgetpu の `driver/kernel` と `driver/beagle` |
| sysfs（公開） | `/sys/class/apex/apex_0/`: `temp` · `trip_point0_temp`〜`trip_point2_temp` · `hw_temp_warn1` · `hw_temp_warn2`（と `_en`） · `temp_poll_interval` · `unique_id` · `node_0_page_table_entries` · `node_0_simple_page_table_entries` · `node_0_num_mapped_pages` | 人や監視ツール（温度確認など） |
| gasket.ko → apex.ko（カーネル内） | エクスポート関数: `gasket_register_device()` · `gasket_pci_add_device()` · `gasket_enable_device()` · `gasket_disable_device()` · `gasket_reset()` · `gasket_page_table_map()` · `gasket_page_table_unmap()` · `gasket_page_table_partition()` · `gasket_page_table_map_dmabuf()` · `gasket_interrupt_init()` · `gasket_sysfs_create_entries()` など<br>apex が渡すコールバック（`struct gasket_driver_desc`）: `device_open_cb` · `device_close_cb` · `ioctl_handler_cb` · `device_status_cb` · `device_reset_cb` | apex.ko（PCI ドライバの `apex_pci_probe()` · `apex_pci_remove()` から呼ぶ） |
| Linux カーネル API | PCI: `pci_register_driver()` · `pci_enable_device()` · `pci_set_master()` · `pci_resource_start()` · `ioremap()` · `pci_enable_msix_exact()` · `request_irq()`<br>DMA: `dma_set_mask()` · `dma_map_page()` · `dma_unmap_page()` · `dma_alloc_coherent()` · `dma_mmap_coherent()` · `dma_sync_single_for_device()` · `dma_buf_get()` · `dma_buf_attach()` · `dma_buf_map_attachment()`<br>メモリとイベント: `get_user_pages_fast()` · `io_remap_pfn_range()` · `eventfd_ctx_fdget()` · `eventfd_signal()`<br>キャラクタデバイス: `register_chrdev_region()` · `cdev_init()` · `cdev_add()` · `class_create()` · `device_create()` | gasket.ko（と apex.ko） |
| ハードウェア | BAR2（1 MiB）の 64 ビットレジスタを `writeq()` / `readq_relaxed()`（カーネル内）または mmap 経由の直接読み書き（libedgetpu）で操作。割り込みは MSI-X（13 本）、データは Edge TPU 側 MMU のページテーブルを通した DMA | gasket.ko、libedgetpu |

## 図の根拠にしたソース

- libedgetpu（feranick 版 `c38ac3f`）
    - [tflite/public/edgetpu.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/tflite/public/edgetpu.h)、[tflite/public/edgetpu_c.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/tflite/public/edgetpu_c.h)
    - [tflite/edgetpu_delegate_for_custom_op.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/tflite/edgetpu_delegate_for_custom_op.cc)
    - [api/driver.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/api/driver.h)、[api/request.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/api/request.h)
    - [driver/driver.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc)
    - [driver/kernel/kernel_mmu_mapper.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/kernel/kernel_mmu_mapper.cc)、[driver/kernel/kernel_registers.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/kernel/kernel_registers.h)
    - [driver/kernel/linux/kernel_event_handler_linux.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/kernel/linux/kernel_event_handler_linux.cc)
    - [driver/beagle/beagle_kernel_top_level_handler.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/beagle/beagle_kernel_top_level_handler.cc)
- gasket-driver（`5815ee3`）
    - [gasket.h](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/gasket.h)（ioctl の定義）
    - [gasket_page_table.c](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/gasket_page_table.c)
    - [gasket_interrupt.c](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/gasket_interrupt.c)
    - [apex_driver.c](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/apex_driver.c)
- このリポジトリ: [edgetpu/versions.env](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/edgetpu/versions.env)（固定しているコミット）
