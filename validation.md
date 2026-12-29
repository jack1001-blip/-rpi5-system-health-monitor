# 公開版交付驗證
日期：2026-12-29。

- 原備份 SHA-256 比對一致，原始 tar.gz 未修改。
- Python 3.12.16 本機語法檢查：main.py、aws/lambda_function.py、tests/test_offline.py 通過。
- 離線 unittest：8/8 通過。涵蓋正常狀態、門檻與旗標、冷卻抑制、模擬模式不上傳、正常模式不推播、Lambda 現行格式／List 轉換／舊格式及重複寫入。
- 離線測試採 mock，不驗證 SDK 實際連線、真實硬體資料、IAM 或 LINE API。
- 公開變更：以通用環境設定取代私有路徑及端點；設定檔以示範學號、組別與裝置值取代個資；Lambda 表名可配置、避免記錄完整事件；私有備份及歷史日誌不收錄。
- 已掃描交付文件中的原帳戶 ID、真實學號、端點、帳號及私鑰格式；未發現已知敏感內容。未加入原圖、原始日誌、憑證或 .env。
- AWS／LINE 端到端實測僅屬原始版本（詳 test-results.md）。公開版尚需使用者自行設定憑證並重現 T01～T05。沒有上傳 GitHub、修改 AWS 或 Raspberry Pi。
