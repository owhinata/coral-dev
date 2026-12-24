# Hello World

Coral Dev Board で実行する最小限のアプリケーションです。
このページの手順で、クロスコンパイル、デプロイ、実行の一連の流れを確認できます。
前提として、[セットアップガイド](../setup/getting_started.md) の手順が完了していて、ホスト PC に Docker、CMake 3.16 以上、Ninja がインストールされている必要があります。

## ソースコード

### main.c

[`apps/hello_world/src/main.c`](https://github.com/owhinata/coral-dev/blob/8fd917a95bfcf00101f0c7ddb712c1dc2a49f485/apps/hello_world/src/main.c)

```c
#include <stdio.h>

int main(void) {
  printf("Hello from Coral Dev Board!\n");
  return 0;
}
```

### CMakeLists.txt

[`apps/hello_world/CMakeLists.txt`](https://github.com/owhinata/coral-dev/blob/50423880db86633992f88bc05697fc655503a119/apps/hello_world/CMakeLists.txt)

```cmake
cmake_minimum_required(VERSION 3.16)
project(hello_world C)

add_executable(hello_world src/main.c)

# Deploy / Run
include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/coral-deploy.cmake)

coral_add_deploy_target(
    DEPLOY_DIR /home/mendel/work/hello_world
    DEPENDS hello_world
    FILES "$<TARGET_FILE:hello_world>:hello_world"
)

coral_add_run_target(
    COMMAND /home/mendel/work/hello_world/hello_world
)
```

`coral-deploy.cmake` をインクルードし、CMake のヘルパー関数 `coral_add_deploy_target()` と `coral_add_run_target()` を呼び出すと、`deploy` / `run` ターゲットが追加されます。引数の意味は、次のとおりです。

- **`DEPLOY_DIR`**: ボード上の転送先ディレクトリ
- **`DEPENDS`**: デプロイの前にビルドするターゲット
- **`FILES`**: 転送するファイル（`ローカルパス:リモートファイル名` の形式）
- **`COMMAND`**: ボード上で実行するコマンド

## ビルド

次のコマンドを、リポジトリのルートで実行します。

```bash
cmake -G Ninja -B build/hello_world -S apps/hello_world \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/hello_world
```

## デプロイ

ビルドしたバイナリを Coral Dev Board に転送します。

```bash
cmake --build build/hello_world --target deploy
```

`deploy` は、ボード上のファイルと内容（SHA-256）が異なるファイルだけを転送します。変更がなければ、何も転送しません。すべてのファイルを転送し直すときは、`--target deploy-force` を指定します（[scripts/deploy.sh](https://github.com/owhinata/coral-dev/blob/62a8a2a89d6ca6187b0bd5611b0c1d7a2a26cfc8/scripts/deploy.sh) を直接実行する場合は `--force`）。

## 実行

`run` ターゲットは、ビルドしたプログラムをボード上で実行します。`run` は先に `deploy` を実行するため、ビルドと転送の後にプログラムを実行します。

```bash
cmake --build build/hello_world --target run
```

Ctrl-C を押すと、ボード上のプログラムも終了します。

正常に実行されると、次のように出力されます。

```
Hello from Coral Dev Board!
```
