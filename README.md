# Market Platform - 株式・FXトレーディング＆分析プラットフォーム

ペーパートレーディング、テクニカル分析、バックテスト機能を備えたDjangoベースの市場分析プラットフォーム。

## 機能

- **市場データ**: 株式・FXのリアルタイム価格、OHLCチャート（Plotlyインタラクティブ）
- **テクニカル分析**: SMA, EMA, RSI, MACD, ボリンジャーバンド, ATR, VWAP
- **ペーパートレーディング**: 成行注文、ストップロス、テイクプロフィット
- **ポートフォリオ管理**: 資産配分、損益追跡、エクイティカーブ
- **バックテスト**: SMAクロス、RSI、MACDクロス戦略
- **リスク管理**: ポジションサイズ計算、リスク/リワード比率

## セットアップ

### 1. リポジトリのクローンと仮想環境

```bash
cd market_platform
python -m venv venv

# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate
```

### 2. 依存パッケージのインストール

```bash
pip install -r requirements.txt
```

### 3. 環境変数の設定

```bash
cp .env.example .env
# .envファイルを編集して必要な値を設定
```

**SQLiteを使用する場合**: `DB_ENGINE=sqlite`（デフォルト）
**PostgreSQLを使用する場合**: `DB_ENGINE=postgresql` + DB接続情報を設定

### 4. データベースの初期化

```bash
python manage.py migrate
python manage.py createsuperuser
```

### 5. 開発サーバーの起動

```bash
python manage.py runserver
```

http://localhost:8000 でアクセス可能。

### 6. Celery（オプション：非同期タスク）

Redisが起動している状態で：

```bash
# ワーカー起動
celery -A market_platform worker -l info

# Beat起動（定期タスク）
celery -A market_platform beat -l info
```

## 管理画面

http://localhost:8000/admin/ でモデルの管理が可能。

## アーキテクチャ

```
Views (表示層) → Services (ビジネスロジック) → Models (データ層)
```

- ビジネスロジックは全て `services/` に集約
- ビューはリクエスト処理とテンプレート描画のみ
- 金融計算には `Decimal` を使用
- 全コメント・ドキュメントは日本語

## 主要ライブラリ

| 用途 | ライブラリ |
|------|-----------|
| 金融データ | yfinance |
| テクニカル分析 | pandas-ta, ta |
| チャート | plotly, mplfinance |
| バックテスト | backtesting.py |
| 非同期タスク | celery + redis |