import os
import boto3

client = boto3.client('dynamodb')
TABLE_NAME = os.environ.get('DYNAMODB_TABLE', 'SystemHealthData')


def lambda_handler(event, context):
    # 不在雲端日誌列出個人識別及完整事件。
    item = {'time': {'S': str(event['time'])}}

    if 'cpu_temperature' in event:
        item.update({
            'data_type': {'S': 'system_health'},
            'group_id': {'S': str(event['group_id'])},
            'device_id': {'S': str(event['device_id'])},
            'cpu_temperature': {'N': str(event['cpu_temperature'])},
            'cpu_usage': {'N': str(event['cpu_usage'])},
            'ram_usage': {'N': str(event['ram_usage'])},
            'disk_usage': {'N': str(event['disk_usage'])},
            'throttled': {'S': str(event['throttled'])}
        })
        if 'student_id' in event:
            item['student_id'] = {'S': str(event['student_id'])}
        elif 'student_ids' in event:
            item['student_id'] = {
                'S': ' '.join(str(sid) for sid in event['student_ids'])
            }
    elif all(k in event for k in ('student_id', 'temperature', 'humidity')):
        item.update({
            'student_id': {'S': str(event['student_id'])},
            'temperature': {'N': str(event['temperature'])},
            'humidity': {'N': str(event['humidity'])}
        })
    else:
        raise ValueError("Unsupported telemetry format")

    try:
        client.put_item(
            TableName=TABLE_NAME,
            Item=item,
            ConditionExpression="attribute_not_exists(#t)",
            ExpressionAttributeNames={"#t": "time"}
        )
    except client.exceptions.ConditionalCheckFailedException:
        print("Duplicate telemetry ignored")
        return {'statusCode': 200, 'message': 'Duplicate ignored'}

    print("DynamoDB write successful")
    return {'statusCode': 200, 'message': 'Data stored successfully'}
