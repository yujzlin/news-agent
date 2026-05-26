# AI 趨勢週報 — news-agent

每週一 09:00（台灣時間）自動產製並寄送的 AI 趨勢電子報。

- **需求書**：[`request-description.md`](./request-description.md)
- **視覺草稿**：[`draft.html`](./draft.html)
- **架構**：Python + [Claude Agent SDK](https://github.com/anthropics/claude-agent-sdk-python) + GitHub Actions cron
- **流程**：搜集（RSS + WebSearch）→ 篩選 → 產製 HTML → Gmail SMTP 寄送 → Notion 存檔

## 目錄結構

```
src/
  main.py                       # CLI 進入點
  agent.py                      # Claude Agent SDK 設定與工具註冊
  tools/
    rss.py                      # 並行拉取 RSS（7 天內）
    render.py                   # Jinja2 渲染 HTML
    mailer.py                   # Gmail SMTP 寄送
    notion.py                   # Notion 存檔
  prompts/system.md             # 系統提示（四大分類 + 六大原則）
  templates/newsletter.html.j2  # 電子報 HTML 模板
config/
  sources.yaml                  # RSS feed 與關鍵字
  recipients.yaml               # 收件人名單
archive/                        # 每期 HTML 自動存檔
.github/workflows/weekly-newsletter.yml
```

## 首次設定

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

| Secret | 值 |
|---|---|
| `ANTHROPIC_API_KEY` | `sk-ant-...` |
| `GMAIL_USER` | `linyujungwork@gmail.com` |
| `GMAIL_APP_PASSWORD` | 步驟 1 產生的 App Password |
| `NOTION_TOKEN` | 步驟 2 的 integration token |
| `NOTION_DATABASE_ID` | 步驟 2 的 database ID |

### 4. 修改 `config/recipients.yaml`

把 `to` 改為實際 AI 組同事的 email 名單。

## 本地測試

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 各工具 smoke test
python -m src.tools.rss                       # 印出 RSS 抓回的前 5 則
python -m src.tools.render                    # 渲染示範 payload 至 archive/_render_test.html
python -m src.tools.mailer --test             # 寄一封 SMTP 測試信
python -m src.tools.notion --test             # 寫一筆測試 page 到 Notion DB

# Dry-run：只跑 Agent + 產 HTML，不寄信、不寫 Notion
python -m src.main --dry-run

# 完整跑一次
python -m src.main
```

## 手動觸發 CI

GitHub Actions → `Weekly AI Newsletter` → **Run workflow**（可勾 `dry_run`）

## 升級為全體同仁

連續 4 週 AI 組無修改意見後，把 `config/recipients.yaml` 的 `to` 換成 `graduate_to` 的內容、commit、推回 main 即可。
