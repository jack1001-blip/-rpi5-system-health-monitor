# AWS 與 LINE 部署教學（公開版）

本文件是重現指南，依原實測架構整理。公開範例未實際部署至新的 AWS 帳戶；AWS Academy 的服務權限可能不同，不應擴大所有資源權限來排除錯誤。

## 1. DynamoDB
在同一 AWS Region（原實測 us-east-1）建立 SystemHealthData。分割區索引鍵 time，類型 String，無排序鍵；容量模式隨需。既有實測表使用 RPi4Data_v2，重現時可以另建新表，不影響舊資料。避免任意重設 Lab 或刪除資源。

## 2. Lambda
建立 SystemHealthIngest，Python 3.10（原實測）或目前帳戶支援的 Python 執行環境。將 aws/lambda_function.py 貼入 lambda_function.py，handler 設 lambda_function.lambda_handler，環境變數 DYNAMODB_TABLE 設為實際表名。使用可執行 Lambda 的 IAM role（信任 lambda.amazonaws.com），授予該表 dynamodb:PutItem 及 CloudWatch Logs 所需權限；aws/lambda-dynamodb-policy.example.json 是資料表寫入權限範例，不是完整角色。部署後可用測試事件確認；測試會真實入庫，使用 TEST 時戳區分。

## 3. IoT Core
建立／使用裝置 Thing；建立或匯入 X.509 裝置憑證，確定憑證 active，下載私鑰、裝置憑證與 Amazon Root CA 至本機私有 certs/。於 IoT Core 設定取得該帳戶 data-ATS endpoint；在 .env 填入端點（hostname，不含 https://）、Client ID、主題及憑證路徑。憑證應附加限制範圍的 IoT policy（aws/iot-policy.example.json），允許自身 Client ID 的 Connect、指定主題的 Publish。範例以 demo-rpi5-monitor、demo/system-health 為準，若修改須同步政策與規則；程式不需要訂閱權限。

## 4. 訊息路由
AWS IoT Core → Message routing → Rules：建立 SystemHealthRule，SQL 版本 2016-03-23，SQL：
```sql
SELECT * FROM 'demo/system-health'
```
啟用規則，動作選 Lambda，指定同區域 SystemHealthIngest。aws/iot-rule.example.json 是規則內容範例；將 ARN 佔位符替換後再使用。若控制台未自動授予呼叫權限，請在 Lambda resource policy 授予 iot.amazonaws.com 的 lambda:InvokeFunction，限制來源 rule ARN 及自身帳戶（勿用全域 wildcard）。在 Lambda Configuration / Triggers 確認 AWS IoT 規則已連結。原實測名稱：RPi5Rule2 → RPi5Data，主題 topic_1（僅作歷史對照）。

## 5. LINE Messaging API
使用自己的 LINE 官方帳號，啟用 Messaging API；取得該 channel 的 access token（私密）及可接收訊息者的 user ID，確認對方已加入好友且未封鎖該帳號。將兩者填入本機 .env。不得將 Token 貼入 GitHub 或截圖。本程式只發送 push message，不需 channel secret、Webhook 或公網轉發。

## 6. 驗證
執行 main.py --once，查閱 PubAck 及正常狀態；在 DynamoDB 探索項目，以日誌中完整 time 查詢對應欄位，非僅依賴 PubAck。若 AWS API 呼叫成功但未入庫，檢查規則主題、Lambda trigger、CloudWatch 日誌、DynamoDB 主鍵與 IAM。若連線逾時，比對憑證、端點、Policy、Client ID 及 SDK 回呼名稱。使用 --test-alert 驗證 LINE，確認 HTTP 200 並查閱接收端。模擬模式不上傳 AWS。

## 官方文件
- AWS IoT 規則的 Lambda 動作：https://docs.aws.amazon.com/iot/latest/developerguide/lambda-rule-action.html
- AWS IoT 規則：https://docs.aws.amazon.com/iot/latest/developerguide/iot-rules.html
- AWS IoT 專用 SDK：https://github.com/aws/aws-iot-device-sdk-python-v2
- LINE Messaging API：https://developers.line.biz/en/reference/messaging-api/#send-push-message

使用 Learner Lab 時應注意剩餘預算、課程有效期限及非同步 Lambda 執行；展示完成後停止監測，不要刪除既有課堂資源。
