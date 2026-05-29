from io import BytesIO
from minio import Minio
from app.config import settings
client = Minio(settings.MINIO_ENDPOINT, access_key=settings.MINIO_ACCESS_KEY, secret_key=settings.MINIO_SECRET_KEY, secure=settings.MINIO_SECURE)
def ensure_bucket_exists():
    if not client.bucket_exists(settings.MINIO_BUCKET): client.make_bucket(settings.MINIO_BUCKET)
def upload_object(object_name: str, data: bytes, content_type: str = "application/octet-stream"):
    ensure_bucket_exists(); client.put_object(settings.MINIO_BUCKET, object_name, BytesIO(data), len(data), content_type=content_type)
def download_object(object_name: str) -> bytes:
    ensure_bucket_exists(); response=client.get_object(settings.MINIO_BUCKET, object_name)
    try: return response.read()
    finally: response.close(); response.release_conn()
def delete_object(object_name: str): ensure_bucket_exists(); client.remove_object(settings.MINIO_BUCKET, object_name)
