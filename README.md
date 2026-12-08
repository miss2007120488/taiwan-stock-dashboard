# 台股看盤

每個交易日收盤後，GitHub Actions 自動從 FinMind 抓股價、本益比、殖利率和外資買賣超，存成 `docs/data.json`。網站放在 GitHub Pages，打開就能看 K 線、技術指標、選股條件和自己的損益。

## 檔案

| 檔案 | 用途 |
| --- | --- |
| `config.json` | 自選股（watchlist）和選股要掃描的股票（pool），要增減股票改這裡 |
| `scripts/update_data.py` | 抓資料的程式 |
| `.github/workflows/update.yml` | 每個交易日台北時間 18:07 自動執行 |
| `docs/index.html` | 網站本體 |
| `docs/data.json` | 抓下來的資料（自動產生） |

## 第一次設定（約 15 分鐘）

1. **拿 FinMind token**：登入 FinMind 官網 → 個人頁面找到 API token，複製起來。**token 不要貼給任何人**，下面第 4 步只貼在 GitHub 的 Secrets 裡。
2. **建 repository**：GitHub 右上角「+」→ New repository，名稱填 `taiwan-stock-dashboard`，選 **Public**（免費帳號的 GitHub Pages 需要公開），按 Create。
3. **上傳檔案**：在新 repository 按「uploading an existing file」，把 `config.json`、`README.md`、`scripts`、`docs` 拖進去 → Commit。
   - `.github` 資料夾在 Mac / Windows 常被隱藏、拖不上去。改用「Add file → Create new file」，檔名輸入 `.github/workflows/update.yml`，把同名檔案的內容整段貼上 → Commit。
4. **放 token**：Settings → Secrets and variables → Actions → New repository secret。Name 填 `FINMIND_TOKEN`，Secret 貼第 1 步的 token → Add secret。
5. **打開網站功能**：Settings → Pages → Source 選「Deploy from a branch」，Branch 選 `main`、資料夾選 `/docs` → Save。
6. **第一次抓資料**：Actions 分頁 → 左邊「更新股價資料」→ Run workflow。大約 3–5 分鐘跑完，綠色勾勾代表成功。
7. **打開網站**：`https://miss2007120488.github.io/taiwan-stock-dashboard/`（Pages 第一次啟用要等幾分鐘）。

## 庫存

網站右邊「編輯庫存」輸入「代號,股數,均價」，一行一檔。庫存只存在那台裝置的瀏覽器裡，**不會上傳到 GitHub**，所以手機和電腦要各輸入一次。損益沒扣手續費和證交稅，跟券商 App 會有小差距。

## 常見問題

- **Actions 紅色叉叉**：點進去看紀錄。出現 402 / 429 是 FinMind 當小時次數用完，隔一小時再按 Run workflow。
- **想加股票**：改 `config.json`（網頁上點檔案 → 鉛筆圖示編輯），下次自動更新或手動 Run workflow 後就會出現。pool 加太多（超過約 150 檔）可能超過 FinMind 免費次數。
- **公開 repository 會看到什麼**：別人看得到你的自選股清單和股價資料，看不到你的庫存和 token。
