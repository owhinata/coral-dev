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

- Docker（`sudo` なしで `docker` を実行できること）。アプリは、クロスコンパイラー、CMake、Ninja を含むコンテナの中でビルドします。イメージは、初回の `coral` コマンドの実行時に自動で作成されます
- Python 3（mdt と mkdocs の venv 用）
- モデルを変換するアプリ（`mobilenetv4`、`yolo26`）では、PC に CMake 3.19 以上と Python 3.12。この 2 つは、`coral` を付けずに、PC の `cmake` で設定します

### セットアップ

```bash
# 仮想環境を作成し、ツール（mdt、mkdocs など）をインストール
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### ビルドとデプロイ

```bash
# ビルド（コンテナの中で実行する。source は、シェルごとに 1 回）
source apps/coral.sh
coral cmake -G Ninja -S apps/<app> -B build/<app>
coral cmake --build build/<app>

# デプロイ（ボードに転送）
coral cmake --build build/<app> --target deploy

# リモート実行
coral cmake --build build/<app> --target run
```

ボードの Debian 13 のルートファイルシステムも、同じイメージを使って PC で作成します（[rootfs/README.md](rootfs/README.md)）。

### ドキュメントのローカルビルド

```bash
.venv/bin/mkdocs serve
```

## ライセンス

[MIT](LICENSE)
