# Secure Cloud Drive Backend

Jalankan:
```bash
docker compose up -d
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Swagger: http://127.0.0.1:8000/docs
MinIO: http://localhost:9001 admin/password123

Aturan: owner bisa CRUD, user lain hanya read/download, guest tidak bisa akses, token 1 jam, semua transaksi masuk audit log.
