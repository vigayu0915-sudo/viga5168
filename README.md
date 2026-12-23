# VIGA5168 台股樂園：每日自動更新

## 安裝（只做一次，約 15 分鐘）
1. 登入 GitHub，建立新的 **Public** repository，例如 `viga-park`，預設分支維持 `main`。
2. 到 **Settings → Pages**，把 **Source** 設為 **GitHub Actions**。
3. 把解壓縮後的 `update.py`、`template.html`、`data.json`、`market.json`、`README.md` 上傳到 repository（Add file → Upload files）。
4. 選 **Add file → Create new file**，檔名輸入 `.github/workflows/update.yml`，把 `workflow-update.yml` 的內容全部貼上並存檔。
5. 到 **Actions → 每日更新台股樂園 → Run workflow** 執行一次。成功後網址是 `https://你的帳號.github.io/viga-park/`。
6. 在 Wix 編輯器加入 **Embed a Site**，按 **Enter Website Address**，貼上該網址後按 **Apply**。
   桌機建議拉到整頁寬（1,000 px 以上）、高 2,800 px；手機版另外調整，高約 6,200 px。高度不夠時，框內可以捲動。

## 每天會更新什麼
| 內容 | 方式 |
|---|---|
| 加權指數、個股、漲跌家數、三大法人、成交金額、融資融券 | 自動（臺灣證券交易所） |
| 外資台指期未平倉、美元兌台幣 | 自動（臺灣期貨交易所） |
| 美股十巨頭、黃金、白銀、原油、美元指數、比特幣 | 手動改 `market.json`，或設定 API 金鑰 |

執行時間是台北 21:37（週一到週五）和 08:17（週二到週六）。GitHub 的排程有時會延後。

## 手動更新美股與商品
在 GitHub 打開 `market.json`，按鉛筆圖示修改後存檔，網頁會自動重做。
- 美股：`us.date` 是日期，`us.list` 每列依序為代號、名稱、收盤價、漲跌幅(%)。
- 商品：`c` 是最新價，`p` 是前一日價格，`t` 是畫面上的日期文字。
- `source` 是頁尾顯示的來源，換來源時請一起改。

## 選用：美股、金、銀、比特幣自動更新
到 **Settings → Secrets and variables → Actions** 新增 `TWELVE_DATA_KEY`。公開網站需要允許對外展示的商業方案，免費和個人方案不行。
原油和美元指數沒有預設代號；若方案有提供，在 `market.json` 該商品加上 `"sym":"代號"`。啟用後請把 `source` 改成新的來源。

## 出問題時
- 抓不到的項目會保留前一次數據和日期，執行結果會顯示紅色叉號，GitHub 會寄信通知。
- 第一次就全部失敗，可能是官方網站擋了 GitHub 的主機，把執行紀錄貼給 Claude 處理。
- `data.json` 的 `off` 是休市日，目前到 2027 年底，之後每年要補。
