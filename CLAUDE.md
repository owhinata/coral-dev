# CLAUDE.md — coral-dev

## Git / PR ワークフロー

タスク完了時、指示があればPR作成・更新まで一気通貫で実行する。

- **ブランチ**: `feat/`, `docs/`, `style/`, `fix/`, `build/`, `refactor/`, `chore/` prefix。ベースは常に `main`
- **コミット**: conventional commits 形式 `type: short description`
- **言語**: コミットメッセージと PR タイトルは英語。PR 本文と PR コメントは日本語（`## Summary` / `## Test plan` などの見出しはそのまま）

### PR作成

```bash
gh pr create --title "type: short description" --body "$(cat <<'EOF'
## Summary
- 変更点を箇条書き

## Test plan
- [x] テスト項目

🤖 Generated with [Claude Code](https://claude.com/claude-code)
EOF
)"
```

### PR更新

追加コミット & push 後、**必ずPRにコメントを残す**:

```
## type: short description (commit-hash)

変更内容の説明。
```

ドキュメントプレビューのリンクは PR Preview Action が自動コメントするため、各コメントでのリンク記載は不要。

### PRマージ

```bash
gh pr merge <PR番号> --merge --delete-branch
git remote prune origin
```

## ドキュメント

MkDocs + Material + mkdocs-static-i18n。設定は `mkdocs.yml` 参照。

### 作成手順

1. `docs/ja/` と `docs/en/` に同名 `.md` を作成（日英必須）
2. `mkdocs.yml` の `nav` にエントリ追加（新セクション時は `nav_translations` も）
3. `mkdocs build` で確認

### カテゴリ

- `setup/` — 初期設定、環境構築
- `development/` — サンプルアプリのビルド・実行ガイド
- `technical/` — アーキテクチャ、調査結果

### ソースコード参照

GitHub パーマリンク（コミットハッシュ + 行番号）を使用。ソース変更時はリンクを更新する。

## apps ディレクトリ

各アプリは `apps/<app_name>/` に `CMakeLists.txt` + `src/` で構成。CMake out-of-tree ビルド。

- C: `.c`/`.h`、C++: `.cc`/`.h`
- 新規作成時は既存アプリの `CMakeLists.txt` をテンプレートにする
- コーディングスタイル: Google Style (`clang-format -style=google`)
- cpplint でチェック。フィルタ:
  ```
  cpplint --filter=-legal/copyright,-build/include_subdir,-build/namespaces,-build/c++11,-runtime/references,-build/include_order <files>
  ```
  - 上記フィルタ適用後のエラーは **0 件** にすること
  - ヘッダーガードは `APPS_<APP>_SRC_<FILE>_H_` 形式
  - 単一引数コンストラクタには `explicit` を付ける
- `build/` は `.gitignore` で除外済み

### ツールチェーン (`cmake/`)

| ファイル | ターゲット |
|---------|-----------|
| `toolchain-coral-aarch64.cmake` | Coral Dev Board (Debian 13, aarch64)。コンパイラは `edgetpu/docker` のイメージ内で実行（初回にイメージを自動作成）。ソース・ビルドディレクトリはリポジトリ内に置く |

### ビルド

```bash
cmake -G Ninja -B build/<app> -S apps/<app> -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake
cmake --build build/<app>
```

### デプロイ・実行

mdt (Mendel Development Tool) 経由でデプロイ・実行する。SSH 鍵の設定は不要。

```bash
# デプロイ（mdt でボードへ転送。ボード上と内容が違うファイルだけ送る。全部送るなら deploy-force）
cmake --build build/<app> --target deploy

# リモート実行（先に deploy も行う。Ctrl-C でボード上のプロセスも止まる）
cmake --build build/<app> --target run
```

## ボードへのアクセス (`scripts/`)

ボード上でのコマンド実行やファイル転送には `scripts/` のスクリプトを使用する。
`mdt exec` や生の `ssh` / `scp` は使わない。

```bash
# ボード上でコマンド実行
scripts/run.sh '<command>'

# ファイル転送（CMake deploy ターゲット経由）
cmake --build build/<app> --target deploy
```

## Coral Dev Board 固有の注意点

### Edge TPU ランタイム

Coral Dev Board は Edge TPU を搭載。ボードは Debian 13 + Python 3.13 で、LiteRT (`ai-edge-litert`) + Edge TPU Delegate で推論を実行する。

- libedgetpu と PyCoral は feranick 版を LiteRT のソースに対して `edgetpu/` でクロスビルドしたもの。固定バージョンは `edgetpu/versions.env`
- ビルド: `cmake -G Ninja -B build/edgetpu -S edgetpu -DCMAKE_TOOLCHAIN_FILE=$(pwd)/cmake/toolchain-coral-aarch64.cmake && cmake --build build/edgetpu`（成果物は `build/edgetpu/dist/`）、ボードへのインストール: `edgetpu/install-board.sh`（sudo パスワードが必要。`--venv-only` なら不要）
- パッケージ: `libedgetpu1-std` + `libedgetpu-dev`（`.deb` でシステムにインストール。std / max の違いは USB 接続時のみ）
- C/C++ アプリ用に LiteRT の C API も `.deb`（`libtensorflowlite-c2` + `libtensorflowlite-c-dev`、`libtensorflowlite_c.so.2`）でシステムに入れる。アプリは `cmake/coral-edgetpu.cmake` を include して `coral::edgetpu` をリンクする（`build/edgetpu/sysroot` を参照。設定時に `build/edgetpu` をビルドして作成・更新）。例は `apps/edgetpu-classify`
- max 版への切り替え: `edgetpu/install-board.sh --variant max --accept-max-warning`（`.deb` と wheel を同じ版に入れ替える。USB Accelerator が高温になる警告への同意が必要。引数なしで std に戻る）
- ヘッダー: `/usr/include/edgetpu.h`
- ライブラリ: `/usr/lib/aarch64-linux-gnu/libedgetpu.so.1`
- Python: `~/.litert`（`ai-edge-litert` + PyCoral）。システムの `python3` には入っていないので、ボード上では `~/.litert/bin/python` を使う
- PyCoral のネイティブ拡張は `ai-edge-litert` と同じ LiteRT バージョンでビルドする必要がある。`ai-edge-litert` を更新するときは `versions.env` も合わせて再ビルドする
- 詳細は `docs/ja/technical/litert_pycoral.md`

### mdt (Mendel Development Tool)

`mdt` は Coral Dev Board の管理ツール。USB OTG 経由でボードに接続する。

```bash
# ボード検出
mdt devices

# シェルアクセス
mdt shell

# ファイル転送
mdt push <local_file> <remote_path>
```

### SSH 接続

mdt 経由または IP 直接指定で SSH 接続可能。

```bash
# IP 確認
mdt devices

# SSH 接続
ssh mendel@<ip>
```

デフォルトユーザー: `mendel`
