# 測試操作
## 離線檢查（不連網）
在專案根目錄執行：
```bash
python3 -m py_compile main.py aws/lambda_function.py tests/test_offline.py
python3 -m unittest discover -s tests -v
```
測試以 mock 代替 AWS、LINE、遙測輸入，驗證邏輯，不是實際服務連線。

## 實機重現（會使用自己的雲端及 LINE 配額）
T01: 依 README 設定後執行 --once，確認 PubAck=0 並比對 DynamoDB time/各欄位。
T02: 執行 --test-alert，檢查 LINE 實際收到測試訊息且 AWS 未新增模擬紀錄。
T03: 在同一程序執行下列程式，會向 LINE 發送一則預期通知（正常、只有同一類異常時），再抑制兩則：
```bash
.venv/bin/python -u - <<'PY'
import main, time
for i in range(3):
    print("Cycle", i + 1)
    if not main.run_cycle(test=True):
        raise SystemExit(1)
    if i < 2:
        time.sleep(2)
PY
```
T04: 執行下列程式，每輪 60 秒，預計約 242 秒；每輪真實上傳。
```bash
.venv/bin/python -u - <<'PY'
import main, time
ok = []
for i in range(5):
    start = time.monotonic()
    ok.append(main.run_cycle())
    if i < 4:
        time.sleep(max(0, 60 - (time.monotonic() - start)))
print("Cycles passed:", sum(ok), "/ 5")
raise SystemExit(0 if all(ok) else 1)
PY
```
依 time 核對五筆 DynamoDB 資料，記錄 MQTT 與入庫成功率。
T05: Lambda Console 使用下列 JSON 作為首次測試事件，成功後不修改 JSON，再執行一次預期 Duplicate ignored；確認資料庫只增加一筆。重跑整組測試時使用新的 TEST time。
```json
{"time":"TEST-LEGACY-EXAMPLE-001","student_id":"TEST-T05","temperature":25.5,"humidity":65}
```
