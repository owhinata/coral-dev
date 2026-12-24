# pycoral ベンチマーク

[pycoral](https://github.com/google-coral/pycoral) の推論ベンチマークを実行する、自己完結型のアプリです。pycoral リポジトリのクローンと `PYTHONPATH` の設定は不要です。ベンチマークは、Edge TPU、ボードの CPU、開発 PC の CPU の 3 つの環境で実行できます。

## 前提条件

- PC で Docker を使えること。CMake と Ninja は、コンテナに含まれています（[アプリのビルド環境](../setup/getting_started.md#cross-compiler) を参照）
- インターネット接続（初回に、モデルをダウンロードするときと、Docker イメージを作成するときに使います）
- ボードで実行する場合: ボードの venv `~/.litert` に、`ai-edge-litert` と PyCoral がインストールされていること（[LiteRT + PyCoral](../technical/litert_pycoral.md) を参照）
- 開発 PC でスクリプトを直接実行する場合: Python 3 の venv に、`ai-edge-litert` と `numpy` がインストールされていること。テスト `inference-cpu-local` は、コンテナの venv（`/opt/litert`）を使うので、PC の venv は不要です

## 設計

### 自己完結型にした理由

pycoral リポジトリのベンチマークを実行するには、リポジトリのクローンと `PYTHONPATH` の設定が必要です。この方法には、システムの pycoral パッケージと競合する問題もあります。このアプリは、ベンチマークスクリプトと、モデルファイルをダウンロードする処理を `apps/pycoral-benchmark/` にまとめ、これらの問題を解消しています。

### 条件付き import

推論ベンチマークのスクリプトは、Edge TPU モード（`--device edgetpu`）のときだけ `pycoral` を import します。CPU モード（`--device cpu`）では、`ai_edge_litert` だけを使います。`ai_edge_litert` がない環境では、`tflite_runtime` を使います。そのため、pycoral がインストールされていない開発 PC でも、CPU のベンチマークを実行できます。

### ctest によるベンチマークの管理

ベンチマークは、ctest のテストとして登録し、ラベルで分類しています。ボードで実行するベンチマークは `coral_add_board_test()`（`cmake/coral-board.cmake`）で、開発 PC で実行するベンチマークは `add_test()` で登録します。`ctest` のフィルター機能を使うと、Edge TPU のベンチマークと CPU のベンチマークを選択して実行できます。ボードで実行するテストは、コマンドの終了ステータスが 0 のときに成功です。その前に、テスト `deploy` がファイルを転送します。

## CMakeLists.txt

**`apps/pycoral-benchmark/CMakeLists.txt`**（推論ベンチマークに関係する部分の抜粋）:

```cmake
cmake_minimum_required(VERSION 3.16)
project(pycoral-benchmark NONE)

# --- Download test models from google-coral/test_data ---
set(MODEL_DIR "${CMAKE_CURRENT_BINARY_DIR}/models")
set(MODEL_BASE_URL "https://github.com/google-coral/test_data/raw/master")

set(MODELS
    inception_v1_224_quant
    inception_v4_299_quant
    mobilenet_v1_1.0_224_quant
    mobilenet_v2_1.0_224_quant
    ssd_mobilenet_v1_coco_quant_postprocess
    ssd_mobilenet_v2_face_quant_postprocess
)

file(MAKE_DIRECTORY ${MODEL_DIR})

foreach(model ${MODELS})
    # CPU version
    if(NOT EXISTS "${MODEL_DIR}/${model}.tflite")
        message(STATUS "Downloading ${model}.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}.tflite"
            "${MODEL_DIR}/${model}.tflite"
            SHOW_PROGRESS
        )
    endif()

    # Edge TPU version
    if(NOT EXISTS "${MODEL_DIR}/${model}_edgetpu.tflite")
        message(STATUS "Downloading ${model}_edgetpu.tflite ...")
        file(DOWNLOAD
            "${MODEL_BASE_URL}/${model}_edgetpu.tflite"
            "${MODEL_DIR}/${model}_edgetpu.tflite"
            SHOW_PROGRESS
        )
    endif()
endforeach()

# What the target deploy copies to the board
install(FILES src/inference_benchmark.py DESTINATION .)
foreach(model ${MODELS})
    install(FILES "${MODEL_DIR}/${model}.tflite" "${MODEL_DIR}/${model}_edgetpu.tflite"
            DESTINATION .)
endforeach()

# --- Deploy ---
include(${CMAKE_CURRENT_SOURCE_DIR}/../../cmake/coral-board.cmake)
coral_add_board_targets()

# --- Tests (ctest) ---
coral_add_board_test(inference-edgetpu
    "${BOARD_PYTHON} inference_benchmark.py --device edgetpu" ""
    LABELS edgetpu inference)
coral_add_board_test(inference-cpu
    "${BOARD_PYTHON} inference_benchmark.py --device cpu" ""
    LABELS cpu inference)
```

`project(pycoral-benchmark NONE)` は、コンパイラーの検出をスキップします（このアプリは、Python のスクリプトだけで構成されています）。`coral_add_board_test()` の 3 番目の引数は、出力と照合するパターンです。空の文字列を指定すると、終了ステータスだけを確認します。`BOARD_PYTHON` は、ボードの venv の Python（`/home/mendel/.litert/bin/python`）で、`coral-board.cmake` がキャッシュ変数として定義します。`file(DOWNLOAD ...)` は、google-coral/test_data から 12 個のモデルファイル（6 モデルの CPU 版と Edge TPU 版）を自動でダウンロードします。実際の `CMakeLists.txt` は、このほかに、imprinting 用のモデル（Edge TPU 版のみ）のダウンロードと、[ctest 一覧](#ctest-list) にあるほかのテストも定義しています。

## モデルのダウンロード

次のコマンドを、リポジトリのルートディレクトリで実行します（`coral` コマンドは、[アプリのビルド環境](../setup/getting_started.md#cross-compiler) を参照）。

```bash
source apps/coral.sh    # シェルごとに 1 回
coral cmake -G Ninja -S apps/pycoral-benchmark -B build/pycoral-benchmark
```

ダウンロードしたモデルは、`build/pycoral-benchmark/models/` に保存されます。

### 対象モデル

| ベース名 | CPU 版 | Edge TPU 版 |
|---------|--------|--------|
| inception_v1_224_quant | `.tflite` | `_edgetpu.tflite` |
| inception_v4_299_quant | `.tflite` | `_edgetpu.tflite` |
| mobilenet_v1_1.0_224_quant | `.tflite` | `_edgetpu.tflite` |
| mobilenet_v2_1.0_224_quant | `.tflite` | `_edgetpu.tflite` |
| ssd_mobilenet_v1_coco_quant_postprocess | `.tflite` | `_edgetpu.tflite` |
| ssd_mobilenet_v2_face_quant_postprocess | `.tflite` | `_edgetpu.tflite` |

## デプロイと実行

### ボードへのデプロイ

```bash
coral cmake --build build/pycoral-benchmark --target deploy
```

`deploy` ターゲットは、スクリプトとモデルファイルを、ボードの `/home/mendel/work/pycoral-benchmark/` に転送します。

### ベンチマークの実行（ctest）

```bash
# すべてのベンチマークを実行
coral ctest --test-dir build/pycoral-benchmark -V

# Edge TPU のみ
coral ctest --test-dir build/pycoral-benchmark -V -L edgetpu

# CPU のみ
coral ctest --test-dir build/pycoral-benchmark -V -L cpu

# inference のみ（名前でフィルター）
coral ctest --test-dir build/pycoral-benchmark -V -R inference
```

## 開発 PC での実行

テスト `inference-cpu-local` は、開発 PC の CPU で推論ベンチマークを実行します。Python は、コンテナに含まれる venv（`/opt/litert`）のものです。この venv には、ボードの venv と同じバージョンの `ai-edge-litert`（2.4.1）がインストールされています。このテストは、ボードを使いません。

```bash
coral ctest --test-dir build/pycoral-benchmark -V -L local
```

スクリプトを直接実行することもできます。次の例は、リポジトリの venv（`.venv`）を使います。

```bash
source .venv/bin/activate
pip install -r requirements.txt
python3 apps/pycoral-benchmark/src/inference_benchmark.py \
    --device cpu --model-dir build/pycoral-benchmark/models
```

---

## CMake ターゲット / ctest 一覧 { #cmake-targets }

### 設定

```bash
coral cmake -G Ninja -S apps/pycoral-benchmark -B build/pycoral-benchmark
```

### ターゲット一覧

| ターゲット | コマンド | 説明 |
|-----------|---------|------|
| `deploy` | `coral cmake --build build/pycoral-benchmark --target deploy` | スクリプトとモデルをボードへ転送 |

### ctest 一覧 { #ctest-list }

| テスト名 | ラベル | 説明 |
|---------|--------|------|
| `deploy` | `board` | スクリプトとモデルをボードへ転送（ボードを使うテストの前に、自動で実行される） |
| `inference-edgetpu` | `edgetpu`, `inference` | Edge TPU の推論ベンチマーク |
| `inference-cpu` | `cpu`, `inference` | ボードの CPU の推論ベンチマーク |
| `inference-cpu-local` | `cpu`, `inference`, `local` | 開発 PC の CPU の推論ベンチマーク |
| `softmax-regression` | `cpu`, `softmax-regression` | Softmax 回帰の学習ベンチマーク |
| `imprinting` | `edgetpu`, `imprinting` | Weight imprinting の学習ベンチマーク |
| `online-imprinting` | `edgetpu`, `imprinting` | オンライン imprinting の推論ベンチマーク |

`inference-cpu-local` 以外のテストには、ラベル `board` も付きます。`-LE board` を指定すると、ボードを使わないテストだけを実行します。

### 接続設定

接続先は、CMake のキャッシュ変数で変更できます。

| 変数 | 既定値 | 説明 |
|------|-----------|------|
| `CORAL_IP` | 空（環境変数、なければ mdt で自動検出） | Coral Dev Board の IP アドレス |

## 測定結果

ボードの値の測定条件は、Debian 13、カーネル 7.3、LiteRT 2.4.2（`ai-edge-litert` 2.4.1）、libedgetpu の max 版です。ボードの CPU の推論は、スクリプトがスレッド数を指定していないため、1 スレッドで実行されます。複数スレッドでの値は、[LiteRT ベンチマーク](litert_benchmark.md) を参照してください。

=== "Inference"

    表の値は、`interpreter.invoke()` の 1 回の実行時間を、見出しに書いた回数だけ測定したときの統計です。入力はランダムなデータで、入力の設定と出力の取得の時間は含みません。モデルの読み込みと、測定の前に 1 回実行する `invoke()`（ウォームアップ）の時間も含みません。

    ### Edge TPU の推論時間（ボード、200 回） { #edge-tpu-board-200-iterations }

    | モデル | 平均（ms） | 標準偏差（ms） | 最小（ms） | 最大（ms） |
    |--------|-----------|----------|----------|----------|
    | inception_v1_224_quant_edgetpu | 4.41 | 0.01 | 4.41 | 4.51 |
    | inception_v4_299_quant_edgetpu | 100.00 | 0.04 | 99.94 | 100.39 |
    | mobilenet_v1_1.0_224_quant_edgetpu | 2.66 | 0.00 | 2.65 | 2.70 |
    | mobilenet_v2_1.0_224_quant_edgetpu | 2.90 | 0.01 | 2.90 | 2.94 |
    | ssd_mobilenet_v1_coco_quant_postprocess_edgetpu | 7.71 | 0.03 | 7.66 | 7.82 |
    | ssd_mobilenet_v2_face_quant_postprocess_edgetpu | 6.17 | 0.01 | 6.16 | 6.20 |

    ### CPU の推論時間（ボード、20 回） { #cpu-board-20-iterations }

    | モデル | 平均（ms） | 標準偏差（ms） | 最小（ms） | 最大（ms） |
    |--------|-----------|----------|----------|----------|
    | inception_v1_224_quant | 340.23 | 0.08 | 340.09 | 340.42 |
    | inception_v4_299_quant | 2684.94 | 1.20 | 2683.60 | 2687.91 |
    | mobilenet_v1_1.0_224_quant | 135.69 | 0.04 | 135.62 | 135.79 |
    | mobilenet_v2_1.0_224_quant | 85.25 | 0.05 | 85.16 | 85.35 |
    | ssd_mobilenet_v1_coco_quant_postprocess | 293.57 | 0.25 | 293.36 | 294.60 |
    | ssd_mobilenet_v2_face_quant_postprocess | 216.54 | 0.14 | 216.38 | 217.03 |

    ### CPU の推論時間（開発 PC、20 回） { #cpu-dev-pc-20-iterations }

    測定した開発 PC の仕様は、AMD Ryzen 7 8840U（16 スレッド）、メモリー 16 GB です。

    | モデル | 平均（ms） | 標準偏差（ms） | 最小（ms） | 最大（ms） |
    |--------|-----------|----------|----------|----------|
    | inception_v1_224_quant | 21.81 | 0.41 | 21.52 | 23.36 |
    | inception_v4_299_quant | 159.80 | 0.54 | 159.01 | 160.62 |
    | mobilenet_v1_1.0_224_quant | 8.26 | 0.14 | 8.14 | 8.57 |
    | mobilenet_v2_1.0_224_quant | 5.49 | 0.06 | 5.45 | 5.70 |
    | ssd_mobilenet_v1_coco_quant_postprocess | 17.84 | 0.12 | 17.73 | 18.24 |
    | ssd_mobilenet_v2_face_quant_postprocess | 13.94 | 0.02 | 13.88 | 14.00 |

=== "Softmax Regression"

    ### Softmax 回帰の学習（ボードの CPU、SGD 500 回）

    | クラス数 | 特徴量の次元数 | 学習時間（ms） | 検証データでの精度 |
    |---------|----------|-----------|----------|
    | 4 | 256 | 1002.58 | 24.22 % |
    | 16 | 256 | 1424.94 | 7.81 % |
    | 4 | 1024 | 4929.34 | 26.17 % |
    | 16 | 1024 | 6082.57 | 5.08 % |

    精度が低いのは、学習データと検証データがランダムなためです。これは想定どおりの結果です。

=== "Imprinting"

    ### Weight imprinting の学習（ボードの Edge TPU、10 カテゴリ × 20 枚）

    学習時間は、すべての画像に対する入力の設定、特徴抽出モデルの推論（Edge TPU）、重みの更新（`ImprintingEngine.train()`）と、学習後のモデルのシリアライズ（`serialize_model()`）の合計です。

    | モデル | 学習時間（ms） |
    |--------|--------------------|
    | mobilenet_v1_1.0_224_l2norm_quant_edgetpu | 722.59 |

    ### オンライン imprinting の推論（ボードの Edge TPU、10 カテゴリ × 20 枚）

    各カテゴリの学習の後に、更新したモデルからインタープリターを作成し、推論を 1 回実行します。表の値は、この処理（モデルのシリアライズ、インタープリターの作成、入力の設定、推論、分類結果の取得）の時間を、10 カテゴリ分合計したものです。

    | モデル | インタープリターの作成と推論の合計時間（ms） |
    |--------|---------------------|
    | mobilenet_v1_1.0_224_l2norm_quant_edgetpu | 241.52 |
