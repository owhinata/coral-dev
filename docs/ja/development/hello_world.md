# Hello World

Coral Dev Board で実行する最小限のアプリケーションです。
このページの手順で、クロスコンパイル、デプロイ、実行の一連の流れを確認できます。
前提として、[セットアップガイド](../setup/getting_started.md) の手順が完了していて、ホスト PC で Docker を使える必要があります。コンパイラー、CMake、Ninja はコンテナに含まれています（[アプリのビルド環境](../setup/getting_started.md#cross-compiler)）。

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

[`apps/hello_world/CMakeLists.txt`](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/apps/hello_world/CMakeLists.txt)

```cmake
cmake_minimum_required(VERSION 3.16)
project(hello_world C)

add_executable(hello_world src/main.c)

# What the target deploy copies to the board
install(TARGETS hello_world DESTINATION .)

include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets(RUN "./hello_world")

# On the computer, in QEMU
add_test(NAME hello COMMAND hello_world)
set_tests_properties(hello PROPERTIES PASS_REGULAR_EXPRESSION "Hello")
coral_add_board_test(hello-board "./hello_world" "Hello")
```

`install()` で、ボードへ転送するファイルを指定します。[`cmake/coral-board.cmake`](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/cmake/coral-board.cmake) をインクルードして `coral_add_board_targets()` を呼び出すと、`deploy`、`deploy-force`、`run` の各ターゲットと、テスト `deploy` が追加されます。

- **`install(... DESTINATION .)`**: `deploy` が転送するファイル。転送先は、ボードの `/home/mendel/work/<プロジェクト名>/` です
- **`RUN`**: `run` ターゲットが、転送先のディレクトリで実行するコマンド。設定時に `-DRUN_COMMAND='コマンド'` を指定すると、別のコマンドを実行します。指定した値はビルドディレクトリのキャッシュに残り、`-URUN_COMMAND` を指定して設定し直すと、アプリのコマンドに戻ります
- **`coral_add_board_test(名前 "コマンド" "パターン")`**: 転送先のディレクトリでコマンドを実行するテスト。終了ステータスが 0 で、出力がパターン（`grep -E` の正規表現）に一致すると、成功です。ラベル `board` が付きます
- **`add_test()`**: ホスト PC で実行するテスト。arm64 のプログラムは、コンテナの QEMU（ユーザーモードエミュレーション）で実行されます

## ビルド

次のコマンドを、リポジトリのルートで実行します。

```bash
source apps/coral.sh    # シェルごとに 1 回
coral cmake -G Ninja -S apps/hello_world -B build/hello_world
coral cmake --build build/hello_world
```

## デプロイ

ビルドしたバイナリを Coral Dev Board に転送します。

```bash
coral cmake --build build/hello_world --target deploy
```

`deploy` は、ボード上のファイルと内容（SHA-256）が異なるファイルだけを転送します。変更がなければ、何も転送しません。すべてのファイルを転送し直すときは、`--target deploy-force` を指定します（[scripts/deploy.sh](https://github.com/owhinata/coral-dev/blob/f2d5780e97d7a6d7abb2e51d1cfdb856cda01356/scripts/deploy.sh) を直接実行する場合は `--force`）。

## 実行

`run` ターゲットは、ビルドしたプログラムをボード上で実行します。`run` は先に `deploy` を実行するため、ビルドと転送の後にプログラムを実行します。

```bash
coral cmake --build build/hello_world --target run
```

Ctrl-C を押すと、ボード上のプログラムも終了します。

正常に実行されると、次のように出力されます。

```
Hello from Coral Dev Board!
```

## テスト

```bash
coral ctest --test-dir build/hello_world             # すべてのテスト
coral ctest --test-dir build/hello_world -LE board   # ボードを使わないテストだけ
```

テストは 3 つです。`hello` は、ホスト PC の QEMU でプログラムを実行します。`hello-board` は、ボードでプログラムを実行します。`deploy` は、ボードを使うテストの前に実行され、ファイルを転送します。
