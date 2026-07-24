# Phase 0: kvillage Firebase Storage 調査手順

設計書（`docs/design.md` 1章・7章-0）に基づく、実装着手前の調査ステップです。
このスクリプトはWindows PC側（Firebaseサービスアカウントキーがある環境）で実行してください。
このリポジトリのクラウド開発環境にはキーを置かないでください。

## やること

1. Firebase Storageバケットに接続し、zipファイルの命名規則・フォルダ構成を確認する
2. サンプルzipを1つ（必要なら複数）ダウンロードし、中身のPDFファイル名を確認する
3. 出力されたJSONレポートを見て、「単元・大学・年度とzip/PDFをどう紐付けるか」を判断する材料にする

このスクリプト自体は紐付け方法を自動で決定しません。事実（ファイル名・メタデータ・フォルダ構造）を集めるだけです。判断は結果を見てから、この後のセッションで一緒に行います。

## 事前準備

1. Python 3.9以上がインストールされていること
2. このフォルダ（`phase0/`）で依存パッケージをインストール:

   ```powershell
   cd phase0
   pip install -r requirements.txt
   ```

3. Firebaseサービスアカウントキー（JSON）を、**このgitリポジトリの外**の安全な場所に置く
   （例: `C:\secrets\kvillage-firebase-key.json`）
   - `.gitignore` で `*.serviceAccountKey.json` 等のパターンは除外していますが、
     念のため常にリポジトリのフォルダ外に置くことを推奨します。

## 実行方法

```powershell
python investigate_firebase.py --credentials "C:\secrets\kvillage-firebase-key.json"
```

バケット名が分かっている場合は明示的に指定してください（省略時はキーの`project_id`から
`<project_id>.appspot.com`を推測しますが、プロジェクトによっては
`<project_id>.firebasestorage.app`など異なる場合があります。Firebaseコンソールの
Storageタブで実際のバケット名を確認できます）:

```powershell
python investigate_firebase.py --credentials "C:\secrets\kvillage-firebase-key.json" --bucket your-project-id.appspot.com
```

主なオプション:

| オプション | 説明 | デフォルト |
|---|---|---|
| `--credentials` | サービスアカウントキーのパス | 環境変数`GOOGLE_APPLICATION_CREDENTIALS` |
| `--bucket` | バケット名 | キーの`project_id`から推測 |
| `--prefix` | 特定フォルダ配下だけ調べたい場合 | なし（バケット全体） |
| `--list-limit` | 一覧取得件数の上限（安全装置） | 5000 |
| `--sample-count` | ダウンロードして中身を見るzipの数 | 1 |
| `--output-dir` | レポート/サンプルの出力先 | `phase0/output`（git管理外） |

## 出力

`phase0/output/`（git管理外）に以下が生成されます：

- `bucket_listing.json` … バケット内の全オブジェクト一覧（名前・サイズ・作成日時・カスタムメタデータ等）と、フォルダ構成/拡張子の集計サマリー
- `zip_samples.json` … サンプルとしてダウンロードしたzipの、中に入っているPDFファイル名一覧
- `samples/` … 実際にダウンロードしたzip実体（**著作権のある入試問題PDFを含み得るため、確認が終わったら削除推奨**）

## 確認後、報告してほしいこと

以下を確認し、次のステップ（設計書 7章の未確定事項の確定）で使うので、分かったことを教えてください：

1. **zipファイル名に規則性はあるか**（例: `明治大学_2024_数学.zip` のように大学名・年度が読み取れるか、それともUUIDやタイムスタンプなど無関係な名前か）
2. **フォルダ構成**（`bucket_listing.json`の`structure_summary.top_level_folder_counts`を参照。単元別/大学別/フラットのどれに近いか）
3. **カスタムメタデータの有無**（`structure_summary.objects_with_custom_metadata`が0でなければ、`objects`配列の`custom_metadata`に単元/大学タグが入っている可能性あり）
4. **zip内部のPDFファイル名に手がかりがあるか**（`zip_samples.json`の`internal_file_names`。科目コード・大学略称などが含まれるか）
5. **別途Firestoreインデックスが存在するか**（`pdf_ingestion.py`を書いた人に確認するか、Firebaseコンソールの Firestore タブを見て、それらしいコレクション名がないか確認）

これらが分かれば、単元・大学・年度でzip/PDFを検索する具体的な方法（ファイル名パース／カスタムメタデータ参照／新規インデックス作成、のどれにするか）を確定し、設計書7章の残りの項目（単元粒度、理系対象校の絞り込みなど）とあわせて次のステップに進めます。
