import os

import boto3

shim = f"http://localhost:{os.environ['SHIM_PORT']}"

sqs = boto3.client("sqs")
queue_url = sqs.create_queue(
    QueueName="async-process.fifo",
    Attributes={"FifoQueue": "true", "ContentBasedDeduplication": "true"},
)["QueueUrl"]

s3 = boto3.client("s3")
for bucket in ("offline-import-bucket", "offline-files-bucket"):
    if bucket not in [b["Name"] for b in s3.list_buckets()["Buckets"]]:
        s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "eu-central-1"})
    s3.put_bucket_cors(
        Bucket=bucket,
        CORSConfiguration={
            "CORSRules": [
                {
                    "AllowedOrigins": ["*"],
                    "AllowedMethods": ["GET", "PUT", "POST", "HEAD"],
                    "AllowedHeaders": ["*"],
                }
            ]
        },
    )

parameters = {
    "test_psql_host": "localhost",
    "test_psql_port": "5432",
    "test_psql_dbname": os.environ["LEGACY_DB"],
    "test_psql_username": "postgres",
    "test_psql_password": "postgres",
    "test_entry_storage_type": "2",
    "test_rpc_type": "2",
    "/common/async_process_fifo": queue_url,
    "/common/import_bucket": "offline-import-bucket",
    "test_files_bucket": "offline-files-bucket",
    "/stats_service/export_bucket_name": "offline-files-bucket",
    "test_project_service_name": "project-service",
    "test_user_service_name": "user-service",
    "test_lambda_name_createdataentry": "cde-async",
    "test_form_dist_service_name": "form-dist-service",
    "test_notification_service_name": "notification-service",
    "/insert_entry_notification_process/name": "insert-entry-notification-process",
    "/file_service/name": "file-service",
    "/cde/invoke_url": f"http://localhost:{os.environ['CDE_PORT']}/sync_async",
    "test_cognito_region": "eu-central-1",
    "test_cognito_userpool_id": "offline-pool",
    "test_cognito_keys_url": shim + "/cognito/{}/{}/.well-known/jwks.json",
    "test_cognito_app_client_id": os.environ["OFFLINE_CLIENT_ID"],
    "test_cognito_app_client_id_ext": "offlineclient-ext",
    "test_cognito_issuer_id": os.environ["OFFLINE_ISSUER"],
    "test_token_issuers": "[]",
    "codelist_service_url": os.environ["CODELIST_GRPC"],
}

ssm = boto3.client("ssm")
for name, value in parameters.items():
    ssm.put_parameter(Name=name, Value=value, Type="String", Overwrite=True)

print("queue", queue_url)
print("seeded", len(parameters), "parameters")
