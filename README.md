# MIRU2026 wakate

CVPR Accepted Papers scraper の実行環境です。

このプロジェクトは `uv` で Python 環境と依存パッケージを管理できます。

## 1. uv をインストールする

macOS で Homebrew が使える場合:

```bash
brew install uv
```

Homebrew を使わない場合:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

インストール後、ターミナルを開き直して確認します。

```bash
uv --version
```

## 2. 環境を作る

このディレクトリで以下を実行します。

```bash
uv sync
```

これで `.venv/` が作られ、[pyproject.toml](pyproject.toml) に書かれた依存関係がインストールされます。

## 3. スクリプトを実行する

一覧だけ取得する場合:

```bash
uv run python cvpr_project_scarapper.py --year 2025
```

CSV はデフォルトで `output/cvpr2025_papers.csv` に保存されます。

少数だけ試す場合:

```bash
uv run python cvpr_project_scarapper.py --year 2025 --limit 20
```

出力ファイル名を指定する場合:

```bash
uv run python cvpr_project_scarapper.py --year 2025 --out cvpr2025_papers.csv
```

この場合もファイル名だけを指定すると `output/cvpr2025_papers.csv` に保存されます。別の場所に出したい場合は `--out output/custom.csv` のようにパスを指定します。

CSV の列は `title,paper_url` の2列です。リンクがない論文は `paper_url` が空欄になります。

## よく使うオプション

```bash
--year 2024
```

取得対象の年度を指定します。

```bash
--limit 20
```

処理する論文数を制限します。動作確認に便利です。

## 4. 引用数を追加する

Semantic Scholar API を使って、出力済みCSVに引用数を追加できます。

まず API key を環境変数に設定します。

```bash
export SEMANTIC_SCHOLAR_API_KEY="発行済みのAPIキー"
```

例: CVPR 2025 のCSVに引用数を追加する場合:

```bash
uv run python add_semantic_scholar_citations.py output/cvpr2025_papers.csv --year 2025
```

出力先を指定しない場合、`output/cvpr2025_papers_with_citations.csv` に保存されます。

少数だけ試す場合:

```bash
uv run python add_semantic_scholar_citations.py output/cvpr2025_papers.csv --year 2025 --limit 20
```

出力CSVには元の列に加えて、以下の列が追加されます。

```csv
citation_count,citation_lookup_status,semantic_scholar_paper_id,semantic_scholar_title
```

`citation_count` が空欄の場合は、`citation_lookup_status` を確認してください。

- `not_found`: Semantic Scholarで候補が見つからなかった
- `low_confidence_match:...`: タイトル照合の類似度が低く、別論文の可能性があるため採用しなかった
- `matched_without_citation_count`: 論文は見つかったが引用数フィールドが返らなかった
- `rate_limited_retry_later`: API制限に達したため、時間を置いて再実行する
- `unauthorized_check_api_key` / `forbidden_check_api_key`: API key を確認する
- `request_error:...` / `api_error:...`: ネットワークまたはAPI側のエラー

取得できなかった場合の対処:

- まず `--limit 20` で少数実行し、API key と出力形式を確認する
- `rate_limited_retry_later` が多い場合は `--sleep 2.0` などでAPI呼び出し間隔を長くして再実行する
- `low_confidence_match` が多い場合は `--min-similarity 0.80` のように閾値を下げる。ただし誤マッチが増える可能性があります
- 新しい年度の論文は Semantic Scholar に未登録の場合があります。その場合は時間を置いて再実行するか、該当行を手動確認してください

## pip で実行する場合

`uv` を使わずに実行したい場合は、標準の仮想環境でも動きます。

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python cvpr_project_scarapper.py --year 2025
```

## 参考

`uv` のインストール方法は公式ドキュメントにもまとまっています。

https://docs.astral.sh/uv/getting-started/installation/
