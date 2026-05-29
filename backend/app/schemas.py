from datetime import datetime

from pydantic import BaseModel, EmailStr


class RegisterRequest(BaseModel):
    full_name: str
    username: str
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    id: int
    full_name: str
    username: str
    email: str
    role: str
    created_at: datetime

    class Config:
        from_attributes = True


class FolderCreateRequest(BaseModel):
    folder_name: str
    parent_path: str | None = None


class FolderResponse(BaseModel):
    folder_id: str
    folder_name: str
    folder_path: str
    parent_path: str | None
    owner_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class FileResponse(BaseModel):
    file_id: str
    original_name: str
    content_type: str | None
    folder_path: str
    sha256_hash: str
    size_bytes: int
    owner_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class FileUpdateRequest(BaseModel):
    new_name: str | None = None
    new_folder_path: str | None = None


class DriveResponse(BaseModel):
    folders: list[FolderResponse]
    files: list[FileResponse]


class ShareRequest(BaseModel):
    target_type: str
    target_id: str
    email: EmailStr
    permission: str


class ShareResponse(BaseModel):
    id: int
    target_type: str
    target_id: str
    owner_id: int
    shared_with_user_id: int
    permission: str
    created_at: datetime

    class Config:
        from_attributes = True


class AuditLogResponse(BaseModel):
    id: int
    user_id: int | None
    action: str
    target_type: str | None
    target_id: str | None
    status: str
    detail: str | None
    created_at: datetime

    class Config:
        from_attributes = True