# 原始系統實測紀錄（2026-12-29，台灣時間）

下列結果由第 13 組原 Raspberry Pi 備份 monitor.log、逐次終端機輸出及 AWS／LINE 畫面整理，移除實際學號、裝置識別、帳戶資訊與私人聊天畫面。數值不變。公開版離線檢查見 validation.md。

| 項目 | 方法與預期 | 原始實測 | 限制 |
|---|---|---|---|
| T01 | 單次真實遙測，MQTT PubAck=0，查 DynamoDB 相同 time 與欄位 | 最終格式 15:44:59；46.85°C、CPU 1.75%、RAM 45.84%、磁碟 26.28%、0x0、雙組員字串；資料表 9→10 筆，DynamoDB 值相符 | 單筆；非長期可靠性 |
| T02 | 模擬 76°C 超過 75°C；推播且不寫雲端 | HTTP 200，接收端收到；遙測日誌到 API 回應 0.254 秒 | 非實際過熱、非完整手機接收延遲 |
| T03 | 同一程序 3 次模擬異常，300 秒內只送一則 | 首次 HTTP 200，之後抑制 2/2；3/3 週期完成 | 不跨重啟；未測 300 秒到期；不同程序各自會發首次通知 |
| T04 | 每 60 秒讀真實資料，5 次均成功入庫 | MQTT 5/5，DynamoDB 5/5，242.2 秒，10→15 筆；未觸發誤告警 | 短時間測試；非長期 SLA |
| T05-A | Lambda 直接測試舊溫濕度事件，唯一 TEST time | 200 Data stored successfully；242.68 ms；資料表 15→16 | 模擬資料、非真實 DHT11 量測 |
| T05-B | 同一 test event 再送一次，禁止覆寫 | 200 Duplicate ignored；49.04 ms；資料表維持 16 筆 | 相同 time 防重複測試，非完整多裝置驗證 |

T04 數值位於 t04_measurements.csv。第五次 RAM 下降原因未確認，仍保留實測。首次 SSH 中斷於重連後未發現 T04 執行日誌；成功重新執行的五輪為統計範圍。原始五筆課堂資料及後續開發測試資料均保留。

## 工程問題與改善
| 問題 | 觀察 | 診斷 | 解決方法 | 驗證 | 收穫 |
|---|---|---|---|---|---|
| 雲端新舊格式不符 | MQTT 成功，但舊 Lambda 需要 student_id、temperature、humidity | 比對實際 Lambda 與新 JSON，推定舊程式缺欄位；未取得當時錯誤日誌 | 依 cpu_temperature 分流，保留舊格式與一致主鍵 | 新資料確實入庫；T05 舊格式測試成功 | PubAck 不等於資料庫寫入 |
| MQTT 主程式等待逾時 | 原基準程式成功，正式版兩次 TimeoutError | 先更換 Client ID 未解決；比較程式發現錯誤 on_lifecycle_event_* 參數 | 改為 on_lifecycle_connection_success、on_lifecycle_stopped 並加入 failure callback | 修正後連線、PubAck=0；T04 5/5 | 驗證 SDK 回呼名稱，逐項縮小變因 |

未對外接硬體失敗原因做完整確認，因此不將 DHT11、MQ-2、OLED、SSR 列入完成成果。報告應保留測試模式與量測範圍的說明。
