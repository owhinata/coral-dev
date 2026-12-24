# Edge TPU のソフトウェア構成

このページは、Coral Dev Board（Debian 13、Linux 7.3）で、アプリから Edge TPU までの経路を、libedgetpu と gasket の内部モジュールの粒度で示します。libedgetpu は、`/dev/apex_0` に対する mmap と ioctl で、推論の要求をカーネルに渡します。ただし、キューを進めるレジスターへの書き込みは、ユーザー空間から直接行います。推論の完了は、Edge TPU の MSI-X 割り込みを gasket が eventfd に通知することで、libedgetpu に伝わります。

![Edge TPU のソフトウェアスタック](images/edgetpu_software_stack.svg)

図の太い青の矢印は推論要求の経路で、点線は完了通知（割り込み）の経路です。`/dev/apex_0` の線をまたぐ矢印は、libedgetpu が使うシステムコール（mmap と ioctl）を表します。ioctl は、gasket の 0xDC 番台と apex の 0x7F 番台に分かれます。gasket は Google の PCIe アクセラレーター向けの共通のフレームワークで、apex は Edge TPU 固有の部分です。gasket_sysfs など、一部のモジュールは図から省いています。

## 1 回の推論の処理の流れ { #inference-flow }

1. **モデルを読み込む**: LiteRT がモデルを開き、`edgetpu-custom-op` ノードを libedgetpu の `tflite/` に渡します。このノードのデータには、Edge TPU 用にコンパイルされた命令列とパラメーターが格納されています。
2. **デバイスを開く**: `api/` の EdgeTpuManager が `/dev/apex_0` を開きます。KernelRegisters は、BAR2 を mmap でマップします。KernelEventHandler は、割り込みごとに eventfd を登録します（`SET_EVENTFD`）。KernelMmuMapper は、ページテーブルを分割します。
3. **実行形式を登録する**: PackageRegistry が実行形式（`executable.fbs`）を解析します。libedgetpu は、パラメーターを DRAM に配置し、そのバッファーを Edge TPU のページテーブルに登録します。さらに、パラメーターを Edge TPU の SRAM（8 MiB）のキャッシュに格納します。
4. **入出力のバッファーをマップする**: `invoke()` の呼び出しは、カスタム演算（custom op）の Invoke を経て Request になります。libedgetpu は、`MAP_BUFFER` で入出力のバッファーを Edge TPU のページテーブルに登録します。このとき、gasket はページを固定し（`get_user_pages_fast`）、`dma_map_page` で DMA アドレスに変換します。
5. **実行を開始する**: InstructionBuffers が命令列を用意し、DmaScheduler がその命令列をキューに追加します。キューを進める処理は、mmap でマップした BAR2 のレジスターへの書き込みです。libedgetpu は、システムコールを使わず、ユーザー空間からレジスターに直接書き込みます。
6. **実行する**: Edge TPU は、内蔵の MMU でページテーブルを参照します。命令列、入力、キャッシュにないパラメーターを、DMA で DRAM から読み出します。結果は、DMA で DRAM に書き戻します。
7. **完了を通知する**: Edge TPU が MSI-X 割り込みを発生させ、gasket_interrupt が eventfd に通知します。eventfd を待っていた KernelEventHandler が、処理を再開します。RunController が Request を完了させ、`invoke()` が戻ります。

!!! note
    手順 5 の「レジスターへの直接の書き込み」は、libedgetpu が BAR2 を mmap でマップしていることと、HostQueue のコードから判断したものです。実行時の動作は未確認です。Edge TPU 内部の構成（スカラーコア、タイル、DMA キューなど）は、apex ドライバーのレジスター名と公開情報に基づく概略です。

## このリポジトリでの各層

| 層 | バージョン | 入手とビルド |
|---|---|---|
| アプリ・Python | PyCoral 2.0.3（feranick 版にパッチを適用）、ai-edge-litert 2.4.1 | `edgetpu/`（CMake）で wheel をビルドし、`install-board.sh` でボードの `~/.litert` にインストールする |
| LiteRT | LiteRT 2.4.2 の `tflite/` | PyPI の ai-edge-litert を使う。PyCoral の C++ 部分は、同じバージョンのソースに対してビルドする |
| libedgetpu | feranick 版 [c38ac3f](https://github.com/feranick/libedgetpu/tree/c38ac3f6d67dcb726e5a9339ac54527868c38598)（16.0） | `.deb`（`/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`）と、wheel に同梱したものの 2 つがある。PyCoral は、wheel に同梱したものを使う |
| gasket / apex | google/gasket-driver [5815ee3](https://github.com/google/gasket-driver/tree/5815ee3908a46a415aac616ac7b9aedcb98a504c/src) + Linux 7.3 向けパッチ | `kernel/build.sh gasket` で外部モジュールとしてビルドする（[パッチ](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/kernel/patches/gasket-driver-linux-7.3.patch)） |
| PCIe ホスト | Mainline 7.3 の pci-imx6 | デバイスツリーに PCIe ノードを追加する（[0001](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/kernel/patches/0001-arm64-dts-imx8mq-phanbell-add-PCIe-root-ports-for-Ed.patch)） |

詳しい手順は、[LiteRT + Python 3.13 で PyCoral を使う](litert_pycoral.md) と [Mainline Linux 7.3 への移植](linux_mainline_port.md) を参照してください。

## 各層の API

次の表は、図の上の層から順に、各層が上位の層に提供する API と、その API を使う側を示します。「公開」は外部から使える API で、「内部」は libedgetpu またはカーネルの中だけで使われる API です。内部 API は、主なものだけを記載しています。

| 層・境界 | 主な API | 使う側 |
|---|---|---|
| PyCoral（Python・公開） | `pycoral.utils.edgetpu`: `make_interpreter()` · `list_edge_tpus()` · `load_edgetpu_delegate()` · `run_inference()` · `set_verbosity()` · `get_runtime_version()`<br>`pycoral.adapters.common`: `input_size()` · `input_tensor()` · `set_input()` · `set_resized_input()` · `output_tensor()`<br>`pycoral.adapters.classify`: `get_classes()` · `get_scores()` / `detect`: `get_objects()` · `Object` · `BBox` / `segment`: `get_output()`<br>`pycoral.pipeline.PipelinedModelRunner`: `push()` · `pop()` | edgetpuvision、PyCoral のサンプル、`yolo26.py`（`make_interpreter` のみ） |
| ai-edge-litert（Python・公開） | `Interpreter(model_path, experimental_delegates, num_threads)` · `allocate_tensors()` · `get_input_details()` · `get_output_details()` · `set_tensor()` · `invoke()` · `get_tensor()` · `load_delegate(library, options)` | PyCoral（内部で使用）、CPU 実行時の `yolo26.py` |
| LiteRT（C/C++・公開） | `tflite::FlatBufferModel::BuildFromFile()` · `tflite::InterpreterBuilder` · `Interpreter::ModifyGraphWithDelegate()` · `AllocateTensors()` · `Invoke()`<br>デリゲートのインターフェース: `TfLiteDelegate`（`Prepare` → `ReplaceNodeSubsetsWithDelegateKernels()`）、カスタム演算のインターフェース: `TfLiteRegistration`（init / prepare / invoke / free） | C++ アプリ、ai-edge-litert の内部 |
| libedgetpu（公開） | C++ `edgetpu.h`: `EdgeTpuManager::GetSingleton()` · `EnumerateEdgeTpu()` · `OpenDevice()` · `GetOpenedDevices()` · `SetVerbosity()` · `Version()`、`EdgeTpuContext`（`GetDeviceEnumRecord()` · `GetDeviceOptions()` · `IsReady()`）、`RegisterCustomOp()` · `kCustomOp`（`"edgetpu-custom-op"`）<br>C `edgetpu_c.h`: `edgetpu_list_devices()` · `edgetpu_free_devices()` · `edgetpu_create_delegate()` · `edgetpu_free_delegate()` · `edgetpu_verbosity()` · `edgetpu_version()`<br>外部デリゲートのエントリポイント: `tflite_plugin_create_delegate()` · `tflite_plugin_destroy_delegate()` | PyCoral（`load_delegate("libedgetpu.so.1")` 経由）、C++ アプリ |
| libedgetpu `api/`（内部） | `api::DriverFactory`: `Enumerate()` · `CreateDriver()`<br>`api::Driver`: `Open()` · `RegisterExecutableSerialized()` · `RegisterExecutableFile()` · `UnregisterExecutable()` · `CreateRequest()` · `Submit()` · `Execute()` · `Cancel()` · `Close()` · `SetRealtimeMode()` · `SetFatalErrorCallback()` · `SetThermalWarningCallback()`<br>`api::Request`: `AddInput()` · `AddOutput()` · `SetPriority()` · `GetTiming()` | `tflite/` のカスタム演算（モデルの登録と推論の要求） |
| libedgetpu `driver/`（内部） | レジスター: `KernelRegisters` の `MapRegion()` · `Read()` · `Write()` · `Read32()` · `Write32()` · `Poll()`<br>キュー: `HostQueue` の `Open()` · `Enqueue()` · `EnableInterrupts()`<br>メモリー: `KernelMmuMapper` の `Open()` · `DoMap()` · `DoUnmap()`、`KernelCoherentAllocator` の `Map()` · `Unmap()`<br>割り込み: `KernelEventHandler` の `SetEventFd()` · `ReleaseEventFd()`<br>電源とクロック: `BeagleKernelTopLevelHandler`（`TopLevelHandler` の `EnableSoftwareClockGate()` · `DisableSoftwareClockGate()` など） | `RunController` · `DmaScheduler` · `InstructionBuffers` など、`driver/` の上位の部分 |
| `/dev/apex_0`（システムコール） | `open()` · `close()` · `mmap()`（BAR2 のレジスター、コヒーレントバッファー） · `read()`（eventfd で完了を待つ）<br>gasket の ioctl（`0xDC`）: `RESET` · `SET_EVENTFD` · `CLEAR_EVENTFD` · `LOOPBACK_INTERRUPT` · `NUMBER_PAGE_TABLES` · `PAGE_TABLE_SIZE` · `SIMPLE_PAGE_TABLE_SIZE` · `PARTITION_PAGE_TABLE` · `MAP_BUFFER` · `UNMAP_BUFFER` · `MAP_BUFFER_FLAGS` · `MAP_DMABUF` · `CLEAR_INTERRUPT_COUNTS` · `CONFIG_COHERENT_ALLOCATOR`（いずれも、先頭に `GASKET_IOCTL_` が付く）<br>apex の ioctl（`0x7F`）: `APEX_IOCTL_GATE_CLOCK` · `APEX_IOCTL_PERFORMANCE_EXPECTATION` | libedgetpu の `driver/kernel` と `driver/beagle` |
| sysfs（公開） | `/sys/class/apex/apex_0/`: `temp` · `trip_point0_temp`〜`trip_point2_temp` · `hw_temp_warn1` · `hw_temp_warn2`（と `_en`） · `temp_poll_interval` · `unique_id` · `node_0_page_table_entries` · `node_0_simple_page_table_entries` · `node_0_num_mapped_pages` | ユーザーや監視ツール（温度の確認など） |
| gasket.ko → apex.ko（カーネル内） | エクスポート関数: `gasket_register_device()` · `gasket_pci_add_device()` · `gasket_enable_device()` · `gasket_disable_device()` · `gasket_reset()` · `gasket_page_table_map()` · `gasket_page_table_unmap()` · `gasket_page_table_partition()` · `gasket_page_table_map_dmabuf()` · `gasket_interrupt_init()` · `gasket_sysfs_create_entries()` など<br>apex が渡すコールバック（`struct gasket_driver_desc`）: `device_open_cb` · `device_close_cb` · `ioctl_handler_cb` · `device_status_cb` · `device_reset_cb` | apex.ko（PCI ドライバーの `apex_pci_probe()` · `apex_pci_remove()` から呼び出す） |
| Linux カーネル API | PCI: `pci_register_driver()` · `pci_enable_device()` · `pci_set_master()` · `pci_resource_start()` · `ioremap()` · `pci_enable_msix_exact()` · `request_irq()`<br>DMA: `dma_set_mask()` · `dma_map_page()` · `dma_unmap_page()` · `dma_alloc_coherent()` · `dma_mmap_coherent()` · `dma_sync_single_for_device()` · `dma_buf_get()` · `dma_buf_attach()` · `dma_buf_map_attachment()`<br>メモリーとイベント: `get_user_pages_fast()` · `io_remap_pfn_range()` · `eventfd_ctx_fdget()` · `eventfd_signal()`<br>キャラクターデバイス: `register_chrdev_region()` · `cdev_init()` · `cdev_add()` · `class_create()` · `device_create()` | gasket.ko（と apex.ko） |
| ハードウェア | BAR2（1 MiB）の 64 ビットレジスターを、`writeq()` / `readq_relaxed()`（カーネル内）または mmap 経由の直接の読み書き（libedgetpu）で操作する。割り込みは MSI-X（13 本）。データは、Edge TPU 側の MMU のページテーブルを通した DMA で転送する | gasket.ko、libedgetpu |

## 図の根拠としたソース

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
