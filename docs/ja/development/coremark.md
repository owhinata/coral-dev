# CoreMark

[CoreMark](https://github.com/eembc/coremark) は、EEMBC が提供する CPU ベンチマークです。`apps/coremark/` は、CMake の FetchContent で upstream のソースを自動で取得します。**カスタムソースファイルはなく**、CMakeLists.txt だけでビルドできます。

## 前提条件

- Docker を使えること（クロスコンパイラーは、Docker イメージの中で実行されます。[クロスコンパイラー](../setup/getting_started.md#cross-compiler) を参照）
- ホスト OS: x86_64 Linux
- ホスト PC に、CMake 3.16 以上、git（CoreMark のソースの取得に使用）、Ninja（このページのコマンド例で使用）がインストールされていること
- インターネット接続（初回に、FetchContent がソースを取得するときと、Docker イメージを作成するときに使います）

## 設計

### posix/ ポートを選択した理由

CoreMark の upstream の `posix/` ポートは、次の設定で動作します。

- `USE_CLOCK=0`、`HAS_TIME_H=1`: 時間の測定に `clock_gettime(CLOCK_REALTIME)` を使います。
- `SEED_METHOD=SEED_ARG`: シードをコマンドライン引数で指定します（引数がないときは、自動で選択します）。
- `MEM_METHOD=MEM_MALLOC`: メモリーを標準のヒープから割り当てます。

Coral Dev Board の Debian 13（glibc）では、この設定のまま動作します。

### カスタムソースファイルが不要な理由

- `CORETIMETYPE` は、`core_portme.c` の中だけで使われます（`core_main.c` は `CORE_TICKS`=`clock_t` を使います）。
- posix ポートの `core_portme.c` を、そのまま使えます。
- 設定の違い（ITERATIONS など）は、実行時の引数か、CMake の `-D` で指定できます。
- CMake から定義するのは `FLAGS_STR` だけです（upstream の Makefile も、`-D` で渡す設計です）。

### -O2 最適化

ベンチマークとして意味のある結果を得るために、`-O2` を明示的に指定しています。同じ値を `FLAGS_STR` にも定義しているので、CoreMark のレポートには、コンパイラーのフラグとして `-O2` が表示されます。

## CMakeLists.txt

**`apps/coremark/CMakeLists.txt`**:

```cmake
cmake_minimum_required(VERSION 3.16)
project(coremark C)

# --- Fetch upstream CoreMark source ---
include(FetchContent)
FetchContent_Declare(
    coremark_src
    GIT_REPOSITORY https://github.com/eembc/coremark.git
    GIT_TAG        main
    GIT_SHALLOW    TRUE
)
FetchContent_GetProperties(coremark_src)
if(NOT coremark_src_POPULATED)
    FetchContent_Populate(coremark_src)
endif()

# --- Build the CoreMark benchmark ---
add_executable(coremark
    ${coremark_src_SOURCE_DIR}/core_list_join.c
    ${coremark_src_SOURCE_DIR}/core_main.c
    ${coremark_src_SOURCE_DIR}/core_matrix.c
    ${coremark_src_SOURCE_DIR}/core_state.c
    ${coremark_src_SOURCE_DIR}/core_util.c
    ${coremark_src_SOURCE_DIR}/posix/core_portme.c
)

target_include_directories(coremark PRIVATE
    ${coremark_src_SOURCE_DIR}
    ${coremark_src_SOURCE_DIR}/posix
)

# Benchmark-meaningful optimization
target_compile_options(coremark PRIVATE -O2)

# Suppress -Werror from toolchain for upstream code
target_compile_options(coremark PRIVATE -Wno-error)

# FLAGS_STR: required by posix/core_portme.h for benchmark report output
target_compile_definitions(coremark PRIVATE "FLAGS_STR=\"-O2\"")

# Deploy / Run
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

coral_add_deploy_target(
    DEPLOY_DIR /home/mendel/work/coremark
    DEPENDS coremark
    FILES "$<TARGET_FILE:coremark>:coremark"
)

coral_add_run_target(
    COMMAND /home/mendel/work/coremark/coremark
)
```

FetchContent が、CMake の設定時に CoreMark のソースを自動で取得します。そのため、ソースを手動で配置する必要はありません。`coremark_src_SOURCE_DIR` に展開されたソースのうち、コアファイル 5 つと `posix/core_portme.c` をビルドします。

## ビルド

次のコマンドを、リポジトリのルートディレクトリで実行します。

```bash
cmake -G Ninja -B build/coremark -S apps/coremark \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/coremark
```

### 生成された ELF の確認

```bash
file build/coremark/coremark
```

次のように出力されます。

```
coremark: ELF 64-bit LSB pie executable, ARM aarch64, version 1 (SYSV), dynamically linked, ...
```

## デプロイと実行

ボードへの転送と実行は、CMake の `deploy` ターゲットと `run` ターゲットで行えます。

```bash
cmake --build build/coremark --target deploy
cmake --build build/coremark --target run
```

ボードでの実行結果の例です。

```
2K performance run parameters for coremark.
CoreMark Size    : 666
Total ticks      : 12017
Total time (secs): 12.017000
Iterations/Sec   : 4992.926687
Iterations       : 60000
Compiler version : GCC14.2.0
Compiler flags   : -O2
Memory location  : Please put data memory location here
		(e.g. code in flash, data on heap etc)
seedcrc          : 0xe9f5
[0]crclist       : 0xe714
[0]crcmatrix     : 0x1fd7
[0]crcstate      : 0x8e3a
[0]crcfinal      : 0xbd59
Correct operation validated. See README.md for run and reporting rules.
CoreMark 1.0 : 4992.926687 / GCC14.2.0 -O2 / Heap
```

## 実行オプション

CoreMark を引数なしで実行すると、既定の設定（ITERATIONS は自動で決定、SEED は自動で選択）で動作します。

```
coremark <seed1> <seed2> <seed3> <iterations>
```

| 引数 | 説明 | 既定値 |
|------|------|-----------|
| seed1, seed2, seed3 | ベンチマークの入力シード | 自動で選択（validation/performance/profile） |
| iterations | 実行回数 | 自動で決定（実行時間が 10 秒以上になる値） |

次の例は、実行回数を 50000 回に指定して実行します。

```bash
scripts/run.sh '/home/mendel/work/coremark/coremark 0 0 0x66 50000'
```

---

## CMake ターゲット { #cmake-targets }

### 設定

```bash
cmake -G Ninja -B build/coremark -S apps/coremark \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
```

### ターゲット一覧

| ターゲット | コマンド | 説明 |
|-----------|---------|------|
| （既定のターゲット） | `cmake --build build/coremark` | C のバイナリをビルド |
| `deploy` | `cmake --build build/coremark --target deploy` | ビルドして、ボードへ転送（ボード上と内容が違うファイルだけ） |
| `deploy-force` | `cmake --build build/coremark --target deploy-force` | ビルドして、すべてのファイルを転送 |
| `run` | `cmake --build build/coremark --target run` | `deploy` を実行した後に、ボード上でバイナリを実行 |

### 接続設定

接続先は、CMake のキャッシュ変数で変更できます。

| 変数 | 既定値 | 説明 |
|------|-----------|------|
| `CORAL_IP` | 空（mdt で自動検出） | Coral Dev Board の IP アドレス |

## 将来の拡張

### マルチスレッド対応

CoreMark をマルチスレッドで実行するには、次のように変更します。

1. upstream の `posix/core_portme.c` を、`apps/coremark/src/core_portme.c` にコピーします。
2. CMakeLists.txt のソースのパスを、`src/core_portme.c` に変更します。
3. CMake で `-DMULTITHREAD=4 -DUSE_PTHREAD=1` を追加し、`target_link_libraries` に `pthread` を追加します。
