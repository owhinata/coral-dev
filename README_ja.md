# coral-dev

Google Coral Dev Board 向けの組み込み AI 開発環境です。

[English version](README.md)

## 概要

- CMake ベースのクロスコンパイル環境（aarch64-linux-gnu）
- SSH と mdt による、1 つのコマンドでのデプロイと実行
- LiteRT（旧称 TensorFlow Lite）+ Edge TPU による AI 推論
- MkDocs による日本語と英語のドキュメント

## ドキュメント

詳細は [Coral Dev Board Guide](https://owhinata.github.io/coral-dev/) を参照してください。

## クイックスタート

### 前提条件

- CMake 3.16 以上（モデルを変換するアプリは 3.19 以上、`edgetpu/` のビルドは 3.25 以上）
- Ninja（下のコマンド例の `-G Ninja` と、`edgetpu/` のビルドで使用）
- Python 3（venv 用）
- Docker（クロスコンパイラーは Docker イメージの中で実行されます。イメージは、初回の `cmake` の実行時に自動で作成されます）

### セットアップ

```bash
# 仮想環境を作成し、ツール（mdt、mkdocs など）をインストール
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### ビルドとデプロイ

```bash
# ビルド
cmake -G Ninja -B build/<app> -S apps/<app> \
    -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/<app>

# デプロイ（ボードに転送）
cmake --build build/<app> --target deploy

# リモート実行
cmake --build build/<app> --target run
```

### ドキュメントのローカルビルド

```bash
.venv/bin/mkdocs serve
```

## ライセンス

[MIT](LICENSE)
