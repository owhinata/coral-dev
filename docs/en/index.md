# Coral Dev Board Guide

This is a guide to embedded AI development with the Google Coral Dev Board.

## About This Project

This repository provides a development environment for the Coral Dev Board.

- **Cross-compilation**: Builds applications with CMake and the aarch64-linux-gnu toolchain.
- **Deploy and Run**: Deploys to the board and runs the application with one command over SSH and mdt.
- **AI Inference**: Runs inference with LiteRT (formerly TensorFlow Lite) and the Edge TPU.

## What is Coral Dev Board?

[Coral Dev Board](https://coral.ai/products/dev-board/) is a single-board computer from Google.

- **SoC**: NXP i.MX 8M (Quad-core Cortex-A53 + Cortex-M4F)
- **AI Accelerator**: Google Edge TPU (4 TOPS)
- **Memory**: 1 GB LPDDR4
- **OS**: Mendel Linux (Debian-based; the factory-installed OS). In this repository, the board has been migrated to Debian 13 and mainline Linux 7.3 ([Migrating the Coral Dev Board to Debian 13](technical/debian13_migration.md), [Porting Mainline Linux 7.3](technical/linux_mainline_port.md)).

## Quick Start

1. Set up the board by following the [Getting Started guide](setup/getting_started.md).
2. Cross-compile an application and deploy it to the board.

```bash
# Build (runs in a container; source once per shell)
source apps/coral.sh
coral cmake -G Ninja -S apps/<app> -B build/<app>
coral cmake --build build/<app>

# Deploy and run (run deploys first; only changed files are transferred)
coral cmake --build build/<app> --target deploy
coral cmake --build build/<app> --target run
```
