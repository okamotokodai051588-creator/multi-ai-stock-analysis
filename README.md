# Multi-AI US Stock Analysis

複数のAIに同じ米国株銘柄を独立分析させ、反論ラウンドで相互検証してから、
中央値で統合した総合レポートを作るシステム。司令塔はこのコード
（オーケストレーター）で、数値はAIではなく決定論的な定量エンジンが計算する。

## 設計の要点

- **データは無料ソースだけ**: 財務は SEC EDGAR（公式・キー不要）、株価は Stooq（無料CSV）
- **数値はAIに推測させない**: PER・PSR・EV/EBITDA、成長率、シナリオ目標株価は
  `quant.py` が計算し、全ロールに同一のデータパックを渡す
- **4つの役割**: 総合（ChatGPT役）／財務リスク（Claude役）／業界・成長（Gemini役）／定量（DeepSeek役）
- **テクニカル分析**（`technicals.py`）: SMA 5/25/75/200、RSI(14)、MACD、ボリンジャーバンド、ATR、52週レンジ位置、ゴールデン／デッドクロス、複合トレンド判定。日足OHLCVから計算
- **需給分析**（`supply.py`）: 出来高トレンド、上昇日／下落日出来高比、OBV、価格帯別出来高（直近6ヶ月）、空売り残高と回転日数（Nasdaq、決済日ベース）
- テクニカルと需給の結果もデータパックに入り、全AIロールが参照する。価格履歴と空売りはNasdaqの無料エンドポイント（非公式）から取得
- **反論ラウンド**: 第1ラウンドは独立、第2ラウンドで他ロールの結論を見て修正できる
- **統合**: 目標株価は平均ではなく中央値。乖離は隠さずレポートに残す

## 無料モード（モードA）

| 役割 | 実モデルを使う場合 | キーなしの場合 |
| --- | --- | --- |
| Gemini役 | Gemini API 無料枠（Google AI Studio） | 内蔵テンプレート |
| 他の3役 | OpenRouter 無料モデル | 内蔵テンプレート |

キーが未設定のロールは内蔵テンプレートにフォールバックし、レポートに
「built-in」と明記される。本物のモデルだと偽ることはない。
有料契約は一切不要で、OpenRouterの課金もしない前提。

## セットアップ

```sh
cp .env.example .env   # 値を入れる。キーはファイルに書かず環境変数で渡す運用でもよい
export EDGAR_USER_AGENT="my-stock-research you@example.com"  # SEC必須。メール形式がないと403
export GEMINI_API_KEY=...        # 任意（Google AI Studio、クレカ不要）
export OPENROUTER_API_KEY=...    # 任意（openrouter.ai、無料モデル用）
PYTHONPATH=src python -m stockai.main AAPL
```

依存ライブラリはなし（Python標準ライブラリのみ）。レポートは
`reports/<TICKER>/<日付>.md` に保存される。

## テスト

```sh
PYTHONPATH=src python -m pytest tests/ -q
# pytest がない環境では
python3 - << 'PY'
import sys; sys.path.insert(0, "tests")
import test_quant
for name in dir(test_quant):
    if name.startswith("test_"):
        getattr(test_quant, name)(); print("ok", name)
PY
```

## 注意

- これは投資助言ではなく分析支援。最終判断は利用者自身が行うこと
- 無料枠の入力は各社の製品改善に使われ得る（特に Gemini 無料枠）
- EDGARの財務は10-K年次値を期間末日でマージしている。四半期や速報値とは異なる
- シナリオ目標株価は簡易モデル（売上マルチプル法＋10%割引）で、前提はレポートに併記される
