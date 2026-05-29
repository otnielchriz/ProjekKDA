import hashlib, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from app.config import settings
def get_or_create_aes_key() -> bytes:
    if not os.path.exists(settings.AES_KEY_FILE):
        key=AESGCM.generate_key(bit_length=256)
        with open(settings.AES_KEY_FILE,"wb") as f: f.write(key)
    with open(settings.AES_KEY_FILE,"rb") as f: return f.read()
def sha256_bytes(data: bytes) -> str: return hashlib.sha256(data).hexdigest()
def encrypt_bytes(plain_data: bytes) -> bytes:
    key=get_or_create_aes_key(); aesgcm=AESGCM(key); nonce=os.urandom(12); return nonce+aesgcm.encrypt(nonce, plain_data, None)
def decrypt_bytes(encrypted_file: bytes) -> bytes:
    key=get_or_create_aes_key(); aesgcm=AESGCM(key); nonce=encrypted_file[:12]; encrypted_data=encrypted_file[12:]; return aesgcm.decrypt(nonce, encrypted_data, None)
