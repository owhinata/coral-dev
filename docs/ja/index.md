# Coral Dev Board Guide

Google Coral Dev Board を使った組み込み AI 開発のガイドです。

## このプロジェクトについて

このリポジトリは、Coral Dev Board 向けの開発環境を提供します。

- **クロスコンパイル**: CMake と aarch64-linux-gnu のツールチェーンで、アプリをビルドします。
- **デプロイと実行**: SSH と mdt を使い、1 つのコマンドでボードへのデプロイと実行を行います。
- **AI 推論**: LiteRT（旧称 TensorFlow Lite）と Edge TPU で推論を実行します。

## Coral Dev Board とは

[Coral Dev Board](https://coral.ai/products/dev-board/) は、Google が提供するシングルボードコンピューターです。

- **SoC**: NXP i.MX 8M (Quad-core Cortex-A53 + Cortex-M4F)
- **AI アクセラレーター**: Google Edge TPU (4 TOPS)
- **メモリー**: 1 GB LPDDR4
- **OS**: Mendel Linux（Debian ベース、出荷時の OS）。このリポジトリでは、ボードを Debian 13 と Mainline Linux 7.3 に移行して使っています（[Coral Dev Board を Debian 13 に移行する](technical/debian13_migration.md)、[Mainline Linux 7.3 への移植](technical/linux_mainline_port.md)）。

## クイックスタート

1. [セットアップガイド](setup/getting_started.md) に従って、ボードをセットアップします。
2. アプリをクロスコンパイルし、ボードにデプロイします。

```bash
# ビルド（コンテナの中で実行する。source は、シェルごとに 1 回）
source apps/coral.sh
coral cmake -G Ninja -S apps/<app> -B build/<app>
coral cmake --build build/<app>

# デプロイと実行（run は先に deploy を実行する。転送するのは、内容が変わったファイルだけ）
coral cmake --build build/<app> --target deploy
coral cmake --build build/<app> --target run
```
