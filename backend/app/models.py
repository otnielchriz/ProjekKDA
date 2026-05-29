from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.sql import func
from app.database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=False)
    email = Column(String(150), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(50), default="user", nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class Folder(Base):
    __tablename__ = "folders"
    id = Column(Integer, primary_key=True, index=True)
    folder_id = Column(String(100), unique=True, index=True, nullable=False)
    folder_name = Column(String(150), nullable=False)
    folder_path = Column(String(500), nullable=False)
    parent_path = Column(String(500), nullable=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class StoredFile(Base):
    __tablename__ = "stored_files"
    id = Column(Integer, primary_key=True, index=True)
    file_id = Column(String(100), unique=True, index=True, nullable=False)
    original_name = Column(String(255), nullable=False)
    content_type = Column(String(150), nullable=True)
    minio_object_name = Column(String(500), nullable=False)
    folder_path = Column(String(500), nullable=False)
    sha256_hash = Column(String(64), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    action = Column(String(100), nullable=False)
    target_type = Column(String(50), nullable=True)
    target_id = Column(String(100), nullable=True)
    status = Column(String(50), nullable=False)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())



class SharePermission(Base):
    __tablename__ = "share_permissions"

    id = Column(Integer, primary_key=True, index=True)

    target_type = Column(String(50), nullable=False)
    # "file" atau "folder"

    target_id = Column(String(100), nullable=False)
    # file_id atau folder_id

    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    shared_with_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    permission = Column(String(50), nullable=False)
    # "viewer" atau "editor"

    created_at = Column(DateTime(timezone=True), server_default=func.now())