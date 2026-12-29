# Raspberry Pi 5 智慧系統健康監測與 LINE 異常告警

元智大學 EEB611A 智慧物聯網高階實務｜第 13 組期末專題公開重現版。

## 專題簡介
針對遠端運行的邊緣設備，定期收集真實 CPU 溫度、CPU 使用率、記憶體使用率、根檔案系統使用率及供電／降頻旗標，經 MQTT 安全傳輸至 AWS，並依門檻主動發送 LINE 告警。無須外接感測器或新增電路。這是設備健康監測，不是室內環境或煙霧偵測系統。

整合五類課程技術：邊緣運算（Python）、網路通訊（MQTT 5.0 QoS 1 / mTLS、HTTPS）、雲端運算（AWS IoT Core、IoT Rule、Lambda）、資料管理（DynamoDB）、人機互動與資訊呈現（LINE 推播）。未將內建溫度感測計入獨立的感測與致動類別；不含外接致動器、雙向 LINE 查詢或即時圖表儀表板。

## 架構

```mermaid
flowchart TD
    A[Raspberry Pi 5 / Linux 系統資料] --> B[Python 遙測與異常判斷]
    B -->|MQTT 5 / QoS 1 / mTLS| C[AWS IoT Core]
    C --> D[IoT Rule]
    D --> E[Lambda 格式相容與條件式寫入]
    E --> F[(DynamoDB)]
    B -->|異常 / 冷卻判斷 / HTTPS| G[LINE Messaging API]
    G --> H[使用者手機或電腦]
    B --> I[本機執行日誌]
```

AWS 寫入與 LINE 推播為邊緣程式的兩條路徑，LINE 不由 Lambda 發送。

## 硬體及軟體需求
- Raspberry Pi 5、正常電源、microSD、網路。
- Raspberry Pi OS（具備 Linux procfs、thermal_zone0 與 vcgencmd）；原實測 Python 3.13.5。
- AWS 可用帳戶、IoT Core 裝置憑證及政策、Lambda、DynamoDB（同區域）。
- LINE 官方帳號／Messaging API channel、有效 access token，以及已可接收推播的使用者 ID。
- AWS SDK 安裝版本見 requirements.txt；LINE 使用 Python 標準函式庫。

## 安裝與設定
在 Raspberry Pi 終端機，進入解壓縮或 clone 下來的專案根目錄：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n config.example.json config.json
cp -n .env.example .env
chmod 600 .env
mkdir -p certs
chmod 700 certs
```

套件安裝約數十秒至數分鐘，視網路而定。將自己的裝置憑證、金鑰及 Amazon Root CA 放在 certs/（檔名須與 .env 一致）；私鑰權限建議 chmod 600。使用文字編輯器填寫 .env 和 config.json。不要把實際 Token、私鑰、EndPoint 或個人學號放在公開儲存庫。環境變數優先於 .env；憑證相對路徑以專案根目錄為基準。

雲端建立流程見 [AWS 部署教學](docs/aws-deployment.md)。所有範例中的 AWS 資源名稱、主題、區域及 Client ID 應一致，政策中的 REGION、ACCOUNT_ID 必須換成自己的資料。

## 操作方式
先完成 AWS 部署且確認 LINE 接收設定，再執行：

| 模式 | 指令 | 行為 |
|---|---|---|
| 單次 | `.venv/bin/python -u main.py --once` | 讀取真實資料並送至 AWS；異常時推播 |
| 持續 | `.venv/bin/python -u main.py --loop` | 預設每 60 秒一輪，Ctrl+C 結束 |
| 安全模擬 | `.venv/bin/python -u main.py --test-alert` | 模擬 CPU 溫度超標、LINE 推播；不寫入 AWS |

單次正常網路約數秒，連線及發布各設 15 秒等待上限，停止等待 5 秒；LINE HTTPS timeout 10 秒。持續模式沒有固定完成時間。模擬模式真的會發推播，請事先確認接收者及訊息配額。

設定檔預設：CPU 溫度 ≥75°C、CPU 使用率 ≥90%、RAM ≥85%、磁碟 ≥90%，或目前供電／降頻旗標非零（遮罩 0xF）時判定異常。相同異常類型在同一程序內 300 秒內抑制重複告警。這些為專題示範門檻，不是廠商故障判定標準。

遙測欄位為 time（含時區時間字串）、group_id、student_id（空格分隔字串）、device_id、cpu_temperature（°C）、cpu_usage／ram_usage／disk_usage（%）、throttled（十六進位字串）。RAM 使用率使用 MemAvailable 計算；磁碟以 shutil.disk_usage 的 used/total 計算，不一定等同 df 的顯示值。Lambda 兼容舊版 temperature、humidity、student_id 事件。

## 測試與成果
原始實測（2026-12-29）：
- T01 真實遙測與 DynamoDB 欄位寫入成功。
- T02 模擬 76°C（門檻 75°C），LINE HTTP 200 且接收端看到訊息。
- T03 同一程序三次異常：1 次成功通知、2 次抑制。
- T04 每 60 秒，共五輪，242.2 秒，MQTT 與資料庫寫入 5/5 成功。
- T05 舊格式首次寫入成功，相同時間戳重複寫入被忽略，資料表維持 16 筆（含原有資料及明確標記的模擬資料）。

詳細數據、限制、重現程序見 [測試紀錄](docs/test-results.md) 與 [測試說明](tests/README.md)。[T04 實測 CSV](docs/t04_measurements.csv) 為去識別化數值摘錄，並非重新測量。

**重要：**此公開版從原實測備份改為通用設定、移除個資及完整事件日誌，並未在真實 Raspberry Pi / AWS / LINE 上重新執行。原版實測成果與公開版離線檢查分開記錄。公開版不包含原始歷史日誌及私人截圖。

## 專案檔案
- main.py：邊緣端主程式。
- config.example.json、.env.example：公開範例。
- aws/：Lambda 與政策／規則範例（須替換佔位值）。
- tests/：離線測試以及手動重現說明。
- docs/：部署教學、去識別化實測資料及驗證紀錄。

## 已知限制
目前為單裝置教學原型：未驗證長時間穩定性、斷網補傳、重啟後冷卻持久化、300 秒到期後再發送、跨裝置同時間戳碰撞或所有門檻的實際異常情境。每輪重新建立 MQTT 連線；QoS 1 本身不能證明資料已入庫，須另查 DynamoDB。Lambda 對相同 time 的任何事件保留先寫入者。AWS Academy 資源存在期限與預算限制；本專題未實作 Webhook、排程服務或儀表板。
