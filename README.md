# AI 新聞 agent — news-agent

兩條獨立的自動產製管線：

| 管線 | 頻率 | 出口 | 進入點 |
|---|---|---|---|
| **每日快訊** | 每天 09:00（台灣時間） | LINE 純文字推播 | `python -m src.main --mode daily` |
| **趨勢週報** | 每週一 09:00 | Gmail HTML 電子報 + Notion 存檔 | `python -m src.main --mode weekly` |

- **需求書**：[`request-description.md`](./request-description.md)
- **視覺草稿**：[`draft.html`](./draft.html)
- **架構**：Python + [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) + GitHub Actions cron

每日快訊流程：載入記憶 → 搜集（RSS 2 天 + WebSearch 補金融）→ 去重篩選 → **驗證連結** → 渲染純文字 → LINE 推播 → 寫回記憶。

### 每日快訊如何做到「不重複」與「連結不會壞」

- **記憶**：每則發出的新聞都 append 到 `data/history.jsonl`，由 CI commit 回 repo，所以記憶跨執行保存。
- **去重（三層）**：① `fetch_rss_feeds` 在回傳前就用正規化 URL（去 utm/fbclid、統一 www 與 http/https、去尾斜線）剔除近 14 天發過的；② 近 14 天已發清單餵進 prompt，讓模型排除「同事件不同媒體」；③ 發送後立刻 `record_history` 寫回。
- **連結驗證**：發送前每個 URL 都真的連連看，並分成三種結果 —— `ok` 照常刊出、`bot_blocked`（401/403/405/429，如 Reuters/Bloomberg 只擋機器人但人點得開）照常刊出、`broken`（404/連不上）才換源或剔除。模型被禁止自行拼湊 URL，只能逐字複製工具回傳的 `publish_url`。

## 目錄結構

```
src/
  main.py                       # CLI 進入點（--mode daily|weekly）
  agent.py                      # Claude Agent SDK 設定與工具註冊
  tools/
    rss.py                      # 並行拉取 RSS（lookback_days 可調）
    history.py                  # 已發送記憶 + URL 正規化去重
    linkcheck.py                # 發送前連結實測與分類
    line.py                     # LINE Messaging API 推播
    render.py                   # Jinja2 渲染（HTML 週報 / 純文字日報）
    mailer.py                   # Gmail SMTP 寄送
    notion.py                   # Notion 存檔
  prompts/
    daily.md                    # 每日快訊提示（三大鐵則）
    system.md                   # 週報提示（四大分類 + 六大原則）
  templates/
    daily_line.txt.j2           # LINE 純文字模板
    newsletter.html.j2          # 電子報 HTML 模板
config/
  sources.yaml                  # RSS feed 與關鍵字（兩條管線共用）
  recipients.yaml               # email 收件人 + LINE 推播模式
data/history.jsonl              # 已發送記憶（CI 自動 commit）
archive/                        # 週報 HTML
archive/daily/                  # 每日純文字存檔
.github/workflows/daily-line-news.yml
.github/workflows/weekly-newsletter.yml
```

## 首次設定

### 0. LINE Messaging API（每日快訊必要）

> ⚠️ LINE Notify 已於 2025-03-31 終止服務，無法使用；iPhone 捷徑也無法全自動發送 LINE 訊息。
> 全自動推播的唯一可行途徑是 Messaging API，以下步驟做一次即可，之後不需手機。

1. 到 [LINE Developers](https://developers.line.biz/console/) 用 LINE 帳號登入，建立 **Provider**
2. 在該 Provider 底下建立 **Messaging API channel**（會自動附一個 LINE 官方帳號）
3. channel → **Messaging API** 分頁 → 最下方發行 **Channel access token (long-lived)**，複製備用
4. 同一頁有官方帳號的 QR code，用手機 LINE 掃描並**加為好友**（沒加好友推播會失敗）
5. 取得你自己的 **userId**：channel → **Basic settings** 分頁最下方的 `Your user ID`（`U` 開頭 33 字元）
6. 把步驟 3 的 token 與步驟 5 的 userId 存成 GitHub Secrets（見步驟 3 的表）

日後想改成推給所有好友（分享給同事）時，把 `config/recipients.yaml` 的 `line.mode` 改成 `broadcast` 即可，不需要 `LINE_TARGET_ID`。

### 1. Gmail App Password

1. Google 帳號 → 安全性 → 開啟 **兩步驟驗證**
2. 安全性 → **應用程式密碼** → 產生一組 16 字元密碼
3. 把密碼存到 GitHub Secret `GMAIL_APP_PASSWORD`

### 2. Notion database

在 Notion 建一個 database，包含以下欄位：

| 欄位 | 型態 |
|---|---|
| Title | title |
| Issue No | number |
| Date Range | rich_text（文字）|
| Total | number |
| Status | select（選項：`已寄送`、`待審閱`）|

接著：
1. [建立 Notion integration](https://www.notion.so/my-integrations)，拿到 `secret_xxx` token
2. 在剛建的 database 頁面右上「⋯」→ Connections → 加入剛建的 integration
3. Database URL 中間那段 32 字元就是 `NOTION_DATABASE_ID`

### 3. 設定 GitHub Secrets

repo Settings → Secrets and variables → Actions → New repository secret：

| Secret | 值 | 用於 |
|---|---|---|
| `ANTHROPIC_API_KEY` | `sk-ant-...` | 兩者 |
| `LINE_CHANNEL_ACCESS_TOKEN` | 步驟 0 的 channel access token | 每日快訊 |
| `LINE_TARGET_ID` | 步驟 0 的 userId（`U` 開頭）| 每日快訊 |
| `GMAIL_USER` | `linyujungwork@gmail.com` | 週報 |
| `GMAIL_APP_PASSWORD` | 步驟 1 產生的 App Password | 週報 |
| `NOTION_TOKEN` | 步驟 2 的 integration token | 週報 |
| `NOTION_DATABASE_ID` | 步驟 2 的 database ID | 週報 |

### 4. 修改 `config/recipients.yaml`

把 `to` 改為實際 AI 組同事的 email 名單。

## 本地測試

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 各工具 smoke test
python -m src.tools.rss                       # 印出 RSS 抓回的前 5 則
python -m src.tools.render                    # 渲染示範 payload 至 archive/_render_test.html
python -m src.tools.history --recent 14       # 印出近 14 天已發送記憶
python -m src.tools.linkcheck <url> [<url>]   # 驗證連結，印出 verdict / publish_url
python -m src.tools.line --test               # 推一則 LINE 測試訊息
python -m src.tools.mailer --test             # 寄一封 SMTP 測試信
python -m src.tools.notion --test             # 寫一筆測試 page 到 Notion DB

# 每日快訊 dry-run：只產文字檔，不推 LINE、不寫記憶
python -m src.main --mode daily --dry-run
python -m src.main --mode daily               # 完整跑一次

# 週報
python -m src.main --mode weekly --dry-run
python -m src.main --mode weekly
```

## 手動觸發 CI

- GitHub Actions → `Daily AI News (LINE)` → **Run workflow**（可勾 `dry_run`）
- GitHub Actions → `Weekly AI Newsletter` → **Run workflow**（可勾 `dry_run`）

### （選配）用 iPhone 捷徑隨時手動觸發

捷徑無法直接發 LINE，但可以呼叫 GitHub API 觸發上面的 workflow：

1. 建一個有 `repo` 權限的 GitHub Personal Access Token
2. 捷徑 App → 新增捷徑 → **取得 URL 內容**，設定：
   - URL：`https://api.github.com/repos/yujzlin/news-agent/actions/workflows/daily-line-news.yml/dispatches`
   - 方法：`POST`
   - 標頭：`Authorization: Bearer <PAT>`、`Accept: application/vnd.github+json`
   - 請求內容：JSON — `{"ref": "main"}`
3. 執行捷徑 → Actions 跑起來 → 幾分鐘後 LINE 收到快訊

## 升級為全體同仁

連續 4 週 AI 組無修改意見後，把 `config/recipients.yaml` 的 `to` 換成 `graduate_to` 的內容、commit、推回 main 即可。
