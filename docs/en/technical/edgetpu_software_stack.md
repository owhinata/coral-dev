# Edge TPU Software Stack

The path from the apps to the Edge TPU on the Coral Dev Board (Debian 13, Linux 7.3), drawn at the level of the internal modules of libedgetpu and gasket. An inference request enters the kernel through mmap and ioctl on `/dev/apex_0`, but the register writes that advance the queues are made directly from user space. Completion comes back as an MSI-X interrupt turned into an eventfd.

![Edge TPU software stack](images/edgetpu_software_stack.svg)

The thick blue arrows are the path of an inference request, and the dashed ones the completion (interrupt) path. The arrows that cross the `/dev/apex_0` line are the system calls libedgetpu uses (mmap and ioctl). The ioctls are split into gasket's 0xDC range and apex's 0x7F range. gasket is Google's common framework for PCIe accelerators, and apex is the Edge TPU specific part. Some modules, such as gasket_sysfs, are left out of the diagram.

## What happens in one inference

1. **Load the model**: LiteRT opens the model and hands the `edgetpu-custom-op` node to libedgetpu's `tflite/`. The instruction streams and parameters compiled for the Edge TPU are stored as the data of this node.
2. **Open the device**: EdgeTpuManager in `api/` opens `/dev/apex_0`. KernelRegisters mmaps BAR2, KernelEventHandler registers an eventfd for each interrupt (`SET_EVENTFD`), and KernelMmuMapper partitions the page table.
3. **Register the executable**: PackageRegistry parses the executable (`executable.fbs`). The parameters are placed in DRAM, mapped into the Edge TPU page table, and cached in the Edge TPU's SRAM (8 MiB).
4. **Map the inputs and outputs**: `invoke()` becomes a Request through the custom op's Invoke. The input and output buffers are mapped into the Edge TPU page table with `MAP_BUFFER`. gasket pins the pages (`get_user_pages_fast`) and turns them into DMA addresses with `dma_map_page`.
5. **Start**: InstructionBuffers prepares the instruction stream and DmaScheduler puts it on a queue. The queue is advanced by writing a register in the mmapped BAR2, directly from user space, without a system call.
6. **Run**: The Edge TPU walks the page table with its own MMU, reads the instructions, the inputs and any parameters not in its cache from DRAM by DMA, and writes the results back by DMA.
7. **Signal completion**: The Edge TPU raises an MSI-X interrupt and gasket_interrupt signals the eventfd. KernelEventHandler wakes up, RunController completes the Request, and `invoke()` returns.

!!! note
    The direct register writes in step 5 are read from the fact that libedgetpu mmaps BAR2 and from the HostQueue code; the actual behaviour was not traced. The breakdown of the Edge TPU itself (scalar core, tiles, DMA queues and so on) is an outline based on the register names in the apex driver and public information.

## The layers in this repository

| Layer | Version | Source and build |
|---|---|---|
| Apps, Python | PyCoral 2.0.3 (feranick's, patched), ai-edge-litert 2.4.1 | `edgetpu/` (CMake) builds the wheel and `install-board.sh` installs it into `~/.litert` on the board |
| LiteRT | `tflite/` of LiteRT 2.4.2 | ai-edge-litert from PyPI. The C++ part of PyCoral is built against the source of the same version |
| libedgetpu | feranick's [c38ac3f](https://github.com/feranick/libedgetpu/tree/c38ac3f6d67dcb726e5a9339ac54527868c38598) (16.0) | Two copies: the `.deb` (`/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`) and the one bundled in the wheel. PyCoral uses the bundled one |
| gasket / apex | google/gasket-driver [5815ee3](https://github.com/google/gasket-driver/tree/5815ee3908a46a415aac616ac7b9aedcb98a504c/src) + a patch for Linux 7.3 | Built as external modules with `kernel/build.sh gasket` ([patch](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/kernel/patches/gasket-driver-linux-7.3.patch)) |
| PCIe host | pci-imx6 of mainline 7.3 | PCIe nodes added to the Device Tree ([0001](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/kernel/patches/0001-arm64-dts-imx8mq-phanbell-add-PCIe-root-ports-for-Ed.patch)) |

The steps are described in [PyCoral on LiteRT and Python 3.13](litert_pycoral.md) and [Porting Mainline Linux 7.3](linux_mainline_port.md).

## APIs of each layer

From the top of the diagram down, the API each layer offers to the one above it, and who uses it. "Public" APIs can be used from outside; "internal" ones are used only inside libedgetpu or the kernel. Only the main internal APIs are listed.

| Layer or boundary | Main APIs | Used by |
|---|---|---|
| PyCoral (Python, public) | `pycoral.utils.edgetpu`: `make_interpreter()` · `list_edge_tpus()` · `load_edgetpu_delegate()` · `run_inference()` · `set_verbosity()` · `get_runtime_version()`<br>`pycoral.adapters.common`: `input_size()` · `input_tensor()` · `set_input()` · `set_resized_input()` · `output_tensor()`<br>`pycoral.adapters.classify`: `get_classes()` · `get_scores()` / `detect`: `get_objects()` · `Object` · `BBox` / `segment`: `get_output()`<br>`pycoral.pipeline.PipelinedModelRunner`: `push()` · `pop()` | edgetpuvision, the PyCoral examples, `yolo26.py` (`make_interpreter` only) |
| ai-edge-litert (Python, public) | `Interpreter(model_path, experimental_delegates, num_threads)` · `allocate_tensors()` · `get_input_details()` · `get_output_details()` · `set_tensor()` · `invoke()` · `get_tensor()` · `load_delegate(library, options)` | PyCoral (internally), `yolo26.py` when running on the CPU |
| LiteRT (C/C++, public) | `tflite::FlatBufferModel::BuildFromFile()` · `tflite::InterpreterBuilder` · `Interpreter::ModifyGraphWithDelegate()` · `AllocateTensors()` · `Invoke()`<br>Delegate interface: `TfLiteDelegate` (`Prepare` → `ReplaceNodeSubsetsWithDelegateKernels()`); custom op interface: `TfLiteRegistration` (init / prepare / invoke / free) | C++ apps, ai-edge-litert internally |
| libedgetpu (public) | C++ `edgetpu.h`: `EdgeTpuManager::GetSingleton()` · `EnumerateEdgeTpu()` · `OpenDevice()` · `GetOpenedDevices()` · `SetVerbosity()` · `Version()`, `EdgeTpuContext` (`GetDeviceEnumRecord()` · `GetDeviceOptions()` · `IsReady()`), `RegisterCustomOp()` · `kCustomOp` (`"edgetpu-custom-op"`)<br>C `edgetpu_c.h`: `edgetpu_list_devices()` · `edgetpu_free_devices()` · `edgetpu_create_delegate()` · `edgetpu_free_delegate()` · `edgetpu_verbosity()` · `edgetpu_version()`<br>External delegate entry points: `tflite_plugin_create_delegate()` · `tflite_plugin_destroy_delegate()` | PyCoral through `load_delegate("libedgetpu.so.1")`, C++ apps |
| libedgetpu `api/` (internal) | `api::DriverFactory`: `Enumerate()` · `CreateDriver()`<br>`api::Driver`: `Open()` · `RegisterExecutableSerialized()` · `RegisterExecutableFile()` · `UnregisterExecutable()` · `CreateRequest()` · `Submit()` · `Execute()` · `Cancel()` · `Close()` · `SetRealtimeMode()` · `SetFatalErrorCallback()` · `SetThermalWarningCallback()`<br>`api::Request`: `AddInput()` · `AddOutput()` · `SetPriority()` · `GetTiming()` | The custom op in `tflite/` (registering models, inference requests) |
| libedgetpu `driver/` (internal) | Registers: `KernelRegisters` `MapRegion()` · `Read()` · `Write()` · `Read32()` · `Write32()` · `Poll()`<br>Queues: `HostQueue` `Open()` · `Enqueue()` · `EnableInterrupts()`<br>Memory: `KernelMmuMapper` `Open()` · `DoMap()` · `DoUnmap()`, `KernelCoherentAllocator` `Map()` · `Unmap()`<br>Interrupts: `KernelEventHandler` `SetEventFd()` · `ReleaseEventFd()`<br>Power and clocks: `BeagleKernelTopLevelHandler` (`TopLevelHandler` `EnableSoftwareClockGate()` · `DisableSoftwareClockGate()` and others) | The upper part of `driver/`: `RunController` · `DmaScheduler` · `InstructionBuffers` and others |
| `/dev/apex_0` (system calls) | `open()` · `close()` · `mmap()` (BAR2 registers, coherent buffers) · `read()` (waiting for completion on an eventfd)<br>gasket ioctls (`0xDC`): `RESET` · `SET_EVENTFD` · `CLEAR_EVENTFD` · `LOOPBACK_INTERRUPT` · `NUMBER_PAGE_TABLES` · `PAGE_TABLE_SIZE` · `SIMPLE_PAGE_TABLE_SIZE` · `PARTITION_PAGE_TABLE` · `MAP_BUFFER` · `UNMAP_BUFFER` · `MAP_BUFFER_FLAGS` · `MAP_DMABUF` · `CLEAR_INTERRUPT_COUNTS` · `CONFIG_COHERENT_ALLOCATOR` (all prefixed with `GASKET_IOCTL_`)<br>apex ioctls (`0x7F`): `APEX_IOCTL_GATE_CLOCK` · `APEX_IOCTL_PERFORMANCE_EXPECTATION` | `driver/kernel` and `driver/beagle` of libedgetpu |
| sysfs (public) | `/sys/class/apex/apex_0/`: `temp` · `trip_point0_temp` to `trip_point2_temp` · `hw_temp_warn1` · `hw_temp_warn2` (and `_en`) · `temp_poll_interval` · `unique_id` · `node_0_page_table_entries` · `node_0_simple_page_table_entries` · `node_0_num_mapped_pages` | People and monitoring tools (checking the temperature and so on) |
| gasket.ko → apex.ko (in the kernel) | Exported functions: `gasket_register_device()` · `gasket_pci_add_device()` · `gasket_enable_device()` · `gasket_disable_device()` · `gasket_reset()` · `gasket_page_table_map()` · `gasket_page_table_unmap()` · `gasket_page_table_partition()` · `gasket_page_table_map_dmabuf()` · `gasket_interrupt_init()` · `gasket_sysfs_create_entries()` and others<br>Callbacks apex passes in (`struct gasket_driver_desc`): `device_open_cb` · `device_close_cb` · `ioctl_handler_cb` · `device_status_cb` · `device_reset_cb` | apex.ko (called from its PCI driver, `apex_pci_probe()` · `apex_pci_remove()`) |
| Linux kernel APIs | PCI: `pci_register_driver()` · `pci_enable_device()` · `pci_set_master()` · `pci_resource_start()` · `ioremap()` · `pci_enable_msix_exact()` · `request_irq()`<br>DMA: `dma_set_mask()` · `dma_map_page()` · `dma_unmap_page()` · `dma_alloc_coherent()` · `dma_mmap_coherent()` · `dma_sync_single_for_device()` · `dma_buf_get()` · `dma_buf_attach()` · `dma_buf_map_attachment()`<br>Memory and events: `get_user_pages_fast()` · `io_remap_pfn_range()` · `eventfd_ctx_fdget()` · `eventfd_signal()`<br>Character devices: `register_chrdev_region()` · `cdev_init()` · `cdev_add()` · `class_create()` · `device_create()` | gasket.ko (and apex.ko) |
| Hardware | The 64-bit registers in BAR2 (1 MiB) are accessed with `writeq()` / `readq_relaxed()` in the kernel, or directly through the mmap in libedgetpu. Interrupts are MSI-X (13 vectors); data moves by DMA through the page table of the Edge TPU's MMU | gasket.ko, libedgetpu |

## Sources for the diagram

- libedgetpu (feranick's `c38ac3f`)
    - [tflite/public/edgetpu.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/tflite/public/edgetpu.h), [tflite/public/edgetpu_c.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/tflite/public/edgetpu_c.h)
    - [tflite/edgetpu_delegate_for_custom_op.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/tflite/edgetpu_delegate_for_custom_op.cc)
    - [api/driver.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/api/driver.h), [api/request.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/api/request.h)
    - [driver/driver.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/driver.cc)
    - [driver/kernel/kernel_mmu_mapper.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/kernel/kernel_mmu_mapper.cc), [driver/kernel/kernel_registers.h](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/kernel/kernel_registers.h)
    - [driver/kernel/linux/kernel_event_handler_linux.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/kernel/linux/kernel_event_handler_linux.cc)
    - [driver/beagle/beagle_kernel_top_level_handler.cc](https://github.com/feranick/libedgetpu/blob/c38ac3f6d67dcb726e5a9339ac54527868c38598/driver/beagle/beagle_kernel_top_level_handler.cc)
- gasket-driver (`5815ee3`)
    - [gasket.h](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/gasket.h) (ioctl definitions)
    - [gasket_page_table.c](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/gasket_page_table.c)
    - [gasket_interrupt.c](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/gasket_interrupt.c)
    - [apex_driver.c](https://github.com/google/gasket-driver/blob/5815ee3908a46a415aac616ac7b9aedcb98a504c/src/apex_driver.c)
- This repository: [edgetpu/versions.env](https://github.com/owhinata/coral-dev/blob/b9feab9f1442a48e22703443e4c28d774986aa67/edgetpu/versions.env) (pinned commits)
