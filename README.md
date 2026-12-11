# hermes_advisor

Hermes 外掛形式的**主動式顧問**（proactive advisor）：主模型照常執行，
由一個獨立的**唯讀、零工具**審閱模型定期檢查整段對話，只在發現偏航時注入建議。
概念對應 MiniMax Code 的顧問模式，但完全走 Hermes 外掛機制，不改 core。

## 安裝

複製到 Hermes 的外掛目錄即可，不需要額外依賴：

```bash
git clone ssh://git@100.74.211.61:30009/yhw0213/hermes_advisor.git \
  ~/.hermes/plugins/advisor
```

重新載入外掛清單：`hermes plugins list`。設定頁由 `plugin.yaml` 的
`config_schema` 自動產生（Desktop 的 Settings → Plugins）。

## 組件

| 檔案 | 說明 |
|---|---|
| `__init__.py` | 全部邏輯：步驟帳本、途中巡檢、交付前終審、路由解析、fallback 守衛、`/advisor` 指令 |
| `plugin.yaml` | manifest 與設定頁欄位（六個 hook、七個設定項） |
| `tests/check_routes.py` | 路由清單有效性檢查（見下） |

使用的 hook：`pre_api_request`、`post_api_request`、`transform_tool_result`、
`pre_verify`、`on_session_start`、`on_session_end`。
逐輪步驟帳本寫在 `~/.hermes/plugin-data/advisor/<session>.jsonl`，
只有「assistant 發出工具呼叫」的輪次計步；`turn_id` 變更即重置。

## 設定優先序

1. 外掛設定頁的 `reviewer_route`（格式 `provider/model`）
2. 空白或畸形時，整組回退 `auxiliary.advisor`（`provider` + `model` 必須同時存在）

**含斜線的模型 id 用雙斜線編碼**，例如本機 llama.cpp：
`534//models/qwen4-abliterated/Qwen4-35B-A3B-abliterated-Mix-33G.gguf`。
解析時以 `partition("/")` 只切第一刀，所以 provider 之後的斜線會完整保留。

`reviewer_route` 留空時**必須維持空白**：若填了字串但 resolver 解析不出路由，
輔助模型可能退回主模型代答，顧問就變成自己審自己。

## 兩道 fail-closed

- **設定層**：`auxiliary.advisor` 沒有同時給 provider 與 model → 停用審閱並記一次 warning。
- **執行層**：`call_llm` 在 429 時可能 fallback 到主模型。外掛以 `route_info`
  回報的實際路由為準，**provider 必須完全相等**、model 容忍供應商的版本後綴
  （例如 `MiniMax-M4-20260101`）；不符就丟棄該次建議。寧可靜默，不要自己審自己。

## 指令

`/advisor`（無參數＝狀態）、`/advisor on|off`、`/advisor every N`（1–200）、
`/advisor route provider/model`、`/advisor route clear`。
設定值寫進與 Desktop 設定頁同一個 subtree，改完下一個工具輪即生效；
但**指令本身在 dashboard 啟動時註冊**，新增或改名後需要重啟 dashboard。

## 測試

```bash
python3 tests/check_routes.py
```

逐項檢查 `plugin.yaml` 下拉清單裡的每個路由：provider 存在、且模型 id
**不會被 `hermes_cli.model_normalize` 改名**。已退役的 id（例如
`deepseek-reasoner`，2026-07-24 起折疊成 `deepseek-flash`）是靜默陷阱——
呼叫會成功但換成別的模型，守衛看到「實際 ≠ 設定」就把每一次審閱都丟掉，
外掛看起來開著、實際什麼都不做。本機 provider（模型 id 是檔案路徑）會跳過。

## Git remote 注意事項

`code.http404.icu:30009` 從本機連不到（對外網未開放該埠；DNS 指向
`162.4.84.247`），實際要用 Tailscale 位址：

```
ssh://git@100.74.211.61:30009/yhw0213/hermes_advisor.git
```

金鑰 `~/.ssh/github_zero`（Gitea 上的名稱 `openclaw-zero`）。
倉是私有的，未登入時網頁與 API 一律回 404，那是預期行為。
