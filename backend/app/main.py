import uuid

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.audit import write_audit_log
from app.config import settings
from app.crypto_utils import decrypt_bytes, encrypt_bytes, sha256_bytes
from app.database import Base, engine, get_db
from app.minio_client import (
    delete_object,
    download_object,
    ensure_bucket_exists,
    upload_object,
)
from app.models import AuditLog, Folder, SharePermission, StoredFile, User
from app.schemas import (
    AuditLogResponse,
    DriveResponse,
    FileResponse,
    FileUpdateRequest,
    FolderCreateRequest,
    FolderResponse,
    RegisterRequest,
    ShareRequest,
    ShareResponse,
    TokenResponse,
    UserResponse,
)
from app.security import (
    create_access_token,
    get_current_user,
    hash_password,
    require_admin,
    verify_password,
)


Base.metadata.create_all(bind=engine)

app = FastAPI(title=settings.APP_NAME)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup_event():
    ensure_bucket_exists()


def normalize_folder_path(path: str | None, username: str) -> str:
    if not path or path.strip() == "":
        return username

    clean = path.strip().replace("\\", "/").strip("/")

    if "/" in clean:
        return clean

    if clean == username:
        return clean

    return f"{username}/{clean}"


def get_folder_by_path(db: Session, folder_path: str) -> Folder:
    folder = db.query(Folder).filter(Folder.folder_path == folder_path).first()

    if not folder:
        raise HTTPException(status_code=404, detail="Folder tidak ditemukan")

    return folder


def get_file_by_id(db: Session, file_id: str) -> StoredFile:
    stored_file = db.query(StoredFile).filter(StoredFile.file_id == file_id).first()

    if not stored_file:
        raise HTTPException(status_code=404, detail="File tidak ditemukan")

    return stored_file


def get_share_permission(
    db: Session,
    target_type: str,
    target_id: str,
    user: User,
) -> str | None:
    share = (
        db.query(SharePermission)
        .filter(
            SharePermission.target_type == target_type,
            SharePermission.target_id == target_id,
            SharePermission.shared_with_user_id == user.id,
        )
        .first()
    )

    if share:
        return share.permission

    return None


def inherited_folder_permission(
    db: Session,
    folder_path: str,
    user: User,
) -> str | None:
    parts = folder_path.split("/")

    for i in range(len(parts), 0, -1):
        candidate_path = "/".join(parts[:i])

        folder = (
            db.query(Folder)
            .filter(Folder.folder_path == candidate_path)
            .first()
        )

        if not folder:
            continue

        permission = get_share_permission(
            db=db,
            target_type="folder",
            target_id=folder.folder_id,
            user=user,
        )

        if permission:
            return permission

    return None


def get_folder_permission(db: Session, folder: Folder, user: User) -> str | None:
    if folder.owner_id == user.id:
        return "owner"

    direct_permission = get_share_permission(
        db=db,
        target_type="folder",
        target_id=folder.folder_id,
        user=user,
    )

    if direct_permission:
        return direct_permission

    inherited_permission = inherited_folder_permission(
        db=db,
        folder_path=folder.folder_path,
        user=user,
    )

    return inherited_permission


def get_file_permission(db: Session, stored_file: StoredFile, user: User) -> str | None:
    if stored_file.owner_id == user.id:
        return "owner"

    direct_permission = get_share_permission(
        db=db,
        target_type="file",
        target_id=stored_file.file_id,
        user=user,
    )

    if direct_permission:
        return direct_permission

    folder = (
        db.query(Folder)
        .filter(Folder.folder_path == stored_file.folder_path)
        .first()
    )

    if folder:
        return get_folder_permission(db, folder, user)

    return None

def assert_can_view_file(db: Session, stored_file: StoredFile, user: User) -> str:
    permission = get_file_permission(db, stored_file, user)

    if permission not in ["owner", "viewer", "editor"]:
        raise HTTPException(
            status_code=403,
            detail="File ini tidak dibagikan ke akunmu",
        )

    return permission


def assert_can_edit_file(db: Session, stored_file: StoredFile, user: User) -> str:
    permission = get_file_permission(db, stored_file, user)

    if permission not in ["owner", "editor"]:
        raise HTTPException(
            status_code=403,
            detail="Kamu tidak punya izin edit file ini",
        )

    return permission


def assert_can_upload_to_folder(db: Session, folder: Folder, user: User) -> str:
    permission = get_folder_permission(db, folder, user)

    if permission not in ["owner", "editor"]:
        raise HTTPException(
            status_code=403,
            detail="Kamu tidak punya izin upload ke folder ini",
        )

    return permission


@app.get("/")
def root():
    return {
        "message": "Secure Cloud Drive API aktif",
        "docs": "/docs",
    }


@app.post("/auth/register", response_model=UserResponse)
def register(
    data: RegisterRequest,
    db: Session = Depends(get_db),
):
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status_code=400, detail="Username sudah digunakan")

    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(status_code=400, detail="Email sudah digunakan")

    if "/" in data.username or "\\" in data.username or " " in data.username:
        raise HTTPException(
            status_code=400,
            detail="Username tidak boleh mengandung spasi, /, atau \\",
        )

    user = User(
        full_name=data.full_name,
        username=data.username,
        email=data.email,
        password_hash=hash_password(data.password),
        role="user",
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    root_folder = Folder(
        folder_id=str(uuid.uuid4()),
        folder_name=data.username,
        folder_path=data.username,
        parent_path=None,
        owner_id=user.id,
    )

    db.add(root_folder)
    db.commit()

    upload_object(
        object_name=f"{data.username}/.keep",
        data=b"root-folder-marker",
        content_type="application/octet-stream",
    )

    write_audit_log(
        db=db,
        user=user,
        action="REGISTER",
        status="SUCCESS",
        target_type="USER",
        target_id=str(user.id),
        detail=f"User {user.username} register dan root folder dibuat",
    )

    return user


@app.post("/auth/login", response_model=TokenResponse)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    user = db.query(User).filter(User.username == form_data.username).first()

    if not user or not verify_password(form_data.password, user.password_hash):
        write_audit_log(
            db=db,
            user=user if user else None,
            action="LOGIN",
            status="FAILED",
            target_type="USER",
            target_id=None,
            detail=f"Login gagal untuk {form_data.username}",
        )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Username atau password salah",
        )

    token = create_access_token(
        {
            "user_id": user.id,
            "username": user.username,
            "role": user.role,
        }
    )

    write_audit_log(
        db=db,
        user=user,
        action="LOGIN",
        status="SUCCESS",
        target_type="USER",
        target_id=str(user.id),
        detail=f"User {user.username} berhasil login",
    )

    return TokenResponse(access_token=token)


@app.get("/auth/me", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return current_user


@app.post("/folders", response_model=FolderResponse)
def create_folder(
    data: FolderCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if (
        "/" in data.folder_name
        or "\\" in data.folder_name
        or data.folder_name.strip() == ""
    ):
        raise HTTPException(status_code=400, detail="Nama folder tidak valid")

    parent_path = normalize_folder_path(data.parent_path, current_user.username)
    parent_folder = get_folder_by_path(db, parent_path)

    assert_can_upload_to_folder(db, parent_folder, current_user)

    folder_path = f"{parent_path}/{data.folder_name}"

    if db.query(Folder).filter(Folder.folder_path == folder_path).first():
        raise HTTPException(status_code=400, detail="Folder sudah ada")

    folder = Folder(
        folder_id=str(uuid.uuid4()),
        folder_name=data.folder_name,
        folder_path=folder_path,
        parent_path=parent_path,
        owner_id=current_user.id,
    )

    db.add(folder)
    db.commit()
    db.refresh(folder)

    upload_object(
        object_name=f"{folder_path}/.keep",
        data=b"folder-marker",
        content_type="application/octet-stream",
    )

    write_audit_log(
        db=db,
        user=current_user,
        action="CREATE_FOLDER",
        status="SUCCESS",
        target_type="FOLDER",
        target_id=folder.folder_id,
        detail=f"Folder dibuat: {folder_path}",
    )

    return folder


@app.get("/drive", response_model=DriveResponse)
def list_drive(
    folder_path: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    current_path = normalize_folder_path(folder_path, current_user.username)
    folder = get_folder_by_path(db, current_path)

    folder_permission = get_folder_permission(db, folder, current_user)

    if folder_permission not in ["owner", "viewer", "editor"]:
        raise HTTPException(
            status_code=403,
            detail="Kamu tidak punya akses ke folder ini",
        )

    child_folders = (
        db.query(Folder)
        .filter(Folder.parent_path == current_path)
        .order_by(Folder.folder_name.asc())
        .all()
    )

    visible_folders = []

    for child in child_folders:
        child_permission = get_folder_permission(db, child, current_user)

        if child_permission in ["owner", "viewer", "editor"]:
            visible_folders.append(child)

    files = (
        db.query(StoredFile)
        .filter(StoredFile.folder_path == current_path)
        .order_by(StoredFile.original_name.asc())
        .all()
    )

    visible_files = []

    for file in files:
        file_permission = get_file_permission(db, file, current_user)

        if file_permission in ["owner", "viewer", "editor"]:
            visible_files.append(file)

    write_audit_log(
        db=db,
        user=current_user,
        action="READ_DRIVE_FOLDER",
        status="SUCCESS",
        target_type="FOLDER",
        target_id=current_path,
        detail=f"User membuka folder {current_path}",
    )

    return {
        "folders": visible_folders,
        "files": visible_files,
    }


@app.get("/files", response_model=list[FileResponse])
def list_my_files(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    files = (
        db.query(StoredFile)
        .filter(StoredFile.owner_id == current_user.id)
        .order_by(StoredFile.created_at.desc())
        .all()
    )

    write_audit_log(
        db=db,
        user=current_user,
        action="READ_MY_FILES",
        status="SUCCESS",
        target_type="FILE",
        target_id=None,
        detail="User melihat daftar file miliknya sendiri",
    )

    return files


@app.post("/files/upload", response_model=FileResponse)
async def upload_file(
    folder_path: str = Form(None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    target_path = normalize_folder_path(folder_path, current_user.username)
    target_folder = get_folder_by_path(db, target_path)

    assert_can_upload_to_folder(db, target_folder, current_user)

    plain_data = await file.read()

    if len(plain_data) == 0:
        raise HTTPException(status_code=400, detail="File kosong tidak boleh diupload")

    file_id = str(uuid.uuid4())
    sha256_hash = sha256_bytes(plain_data)
    encrypted_data = encrypt_bytes(plain_data)

    object_name = f"{target_path}/{file_id}_{file.filename}.enc"

    upload_object(
        object_name=object_name,
        data=encrypted_data,
        content_type="application/octet-stream",
    )

    stored_file = StoredFile(
        file_id=file_id,
        original_name=file.filename,
        content_type=file.content_type,
        minio_object_name=object_name,
        folder_path=target_path,
        sha256_hash=sha256_hash,
        size_bytes=len(plain_data),
        owner_id=current_user.id,
    )

    db.add(stored_file)
    db.commit()
    db.refresh(stored_file)

    write_audit_log(
        db=db,
        user=current_user,
        action="UPLOAD_FILE",
        status="SUCCESS",
        target_type="FILE",
        target_id=file_id,
        detail=f"File {file.filename} diupload ke {target_path}",
    )

    return stored_file


@app.get("/files/download/{file_id}")
def download_file(
    file_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stored_file = get_file_by_id(db, file_id)
    permission = assert_can_view_file(db, stored_file, current_user)

    encrypted_data = download_object(stored_file.minio_object_name)
    plain_data = decrypt_bytes(encrypted_data)

    if sha256_bytes(plain_data) != stored_file.sha256_hash:
        write_audit_log(
            db=db,
            user=current_user,
            action="DOWNLOAD_FILE",
            status="FAILED",
            target_type="FILE",
            target_id=file_id,
            detail="SHA-256 tidak cocok",
        )

        raise HTTPException(status_code=400, detail="Integritas file gagal")

    write_audit_log(
        db=db,
        user=current_user,
        action="DOWNLOAD_FILE",
        status="SUCCESS",
        target_type="FILE",
        target_id=file_id,
        detail=f"{permission}: {stored_file.original_name}",
    )

    return Response(
        content=plain_data,
        media_type=stored_file.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{stored_file.original_name}"'
        },
    )


@app.patch("/files/{file_id}", response_model=FileResponse)
def update_file(
    file_id: str,
    data: FileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stored_file = get_file_by_id(db, file_id)
    permission = assert_can_edit_file(db, stored_file, current_user)

    if data.new_name:
        stored_file.original_name = data.new_name

    if data.new_folder_path:
        new_folder_path = normalize_folder_path(
            data.new_folder_path,
            current_user.username,
        )

        new_folder = get_folder_by_path(db, new_folder_path)
        assert_can_upload_to_folder(db, new_folder, current_user)

        encrypted_data = download_object(stored_file.minio_object_name)

        new_object_name = (
            f"{new_folder_path}/{stored_file.file_id}_{stored_file.original_name}.enc"
        )

        upload_object(
            object_name=new_object_name,
            data=encrypted_data,
            content_type="application/octet-stream",
        )

        delete_object(stored_file.minio_object_name)

        stored_file.folder_path = new_folder_path
        stored_file.minio_object_name = new_object_name

    db.commit()
    db.refresh(stored_file)

    write_audit_log(
        db=db,
        user=current_user,
        action="UPDATE_FILE",
        status="SUCCESS",
        target_type="FILE",
        target_id=file_id,
        detail=f"{permission}: update nama/lokasi file",
    )

    return stored_file


@app.delete("/files/{file_id}")
def delete_file(
    file_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    stored_file = get_file_by_id(db, file_id)

    if stored_file.owner_id != current_user.id:
        write_audit_log(
            db=db,
            user=current_user,
            action="DELETE_FILE",
            status="DENIED",
            target_type="FILE",
            target_id=file_id,
            detail="User mencoba delete file milik orang lain",
        )

        raise HTTPException(status_code=403, detail="Hanya owner yang boleh delete file")

    delete_object(stored_file.minio_object_name)

    db.delete(stored_file)
    db.commit()

    write_audit_log(
        db=db,
        user=current_user,
        action="DELETE_FILE",
        status="SUCCESS",
        target_type="FILE",
        target_id=file_id,
        detail="Owner menghapus file",
    )

    return {"message": "File berhasil dihapus"}


@app.post("/share", response_model=ShareResponse)
def add_member(
    data: ShareRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if data.target_type not in ["file", "folder"]:
        raise HTTPException(
            status_code=400,
            detail="target_type hanya boleh file atau folder",
        )

    if data.permission not in ["viewer", "editor"]:
        raise HTTPException(
            status_code=400,
            detail="permission hanya boleh viewer atau editor",
        )

    target_user = db.query(User).filter(User.email == data.email).first()

    if not target_user:
        raise HTTPException(status_code=404, detail="Email user tujuan tidak ditemukan")

    if target_user.id == current_user.id:
        raise HTTPException(status_code=400, detail="Tidak perlu share ke diri sendiri")

    if data.target_type == "file":
        target = get_file_by_id(db, data.target_id)

        if target.owner_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Hanya owner file yang boleh add member",
            )

    else:
        target = db.query(Folder).filter(Folder.folder_id == data.target_id).first()

        if not target:
            raise HTTPException(status_code=404, detail="Folder tidak ditemukan")

        if target.owner_id != current_user.id:
            raise HTTPException(
                status_code=403,
                detail="Hanya owner folder yang boleh add member",
            )

    existing_share = (
        db.query(SharePermission)
        .filter(
            SharePermission.target_type == data.target_type,
            SharePermission.target_id == data.target_id,
            SharePermission.shared_with_user_id == target_user.id,
        )
        .first()
    )

    if existing_share:
        existing_share.permission = data.permission
        db.commit()
        db.refresh(existing_share)

        write_audit_log(
            db=db,
            user=current_user,
            action="UPDATE_MEMBER_PERMISSION",
            status="SUCCESS",
            target_type=data.target_type.upper(),
            target_id=data.target_id,
            detail=f"Permission {target_user.email} diperbarui menjadi {data.permission}",
        )

        return existing_share

    share = SharePermission(
        target_type=data.target_type,
        target_id=data.target_id,
        owner_id=current_user.id,
        shared_with_user_id=target_user.id,
        permission=data.permission,
    )

    db.add(share)
    db.commit()
    db.refresh(share)

    write_audit_log(
        db=db,
        user=current_user,
        action="ADD_MEMBER",
        status="SUCCESS",
        target_type=data.target_type.upper(),
        target_id=data.target_id,
        detail=f"Member {target_user.email} ditambahkan sebagai {data.permission}",
    )

    return share


@app.get("/shared-with-me")
def shared_with_me(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    shares = (
        db.query(SharePermission)
        .filter(SharePermission.shared_with_user_id == current_user.id)
        .all()
    )

    result = []

    for share in shares:
        if share.target_type == "file":
            file = db.query(StoredFile).filter(
                StoredFile.file_id == share.target_id
            ).first()

            if file:
                result.append(
                    {
                        "type": "file",
                        "permission": share.permission,
                        "data": {
                            "file_id": file.file_id,
                            "original_name": file.original_name,
                            "folder_path": file.folder_path,
                            "sha256_hash": file.sha256_hash,
                            "size_bytes": file.size_bytes,
                            "owner_id": file.owner_id,
                            "created_at": file.created_at,
                        },
                    }
                )

        if share.target_type == "folder":
            folder = db.query(Folder).filter(
                Folder.folder_id == share.target_id
            ).first()

            if folder:
                result.append(
                    {
                        "type": "folder",
                        "permission": share.permission,
                        "data": {
                            "folder_id": folder.folder_id,
                            "folder_name": folder.folder_name,
                            "folder_path": folder.folder_path,
                            "owner_id": folder.owner_id,
                            "created_at": folder.created_at,
                        },
                    }
                )

    write_audit_log(
        db=db,
        user=current_user,
        action="READ_SHARED_WITH_ME",
        status="SUCCESS",
        target_type="SHARE",
        target_id=None,
        detail="User melihat daftar file/folder yang dibagikan",
    )

    return result


@app.get("/audit", response_model=list[AuditLogResponse])
def get_audit_logs(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    return db.query(AuditLog).order_by(AuditLog.created_at.desc()).all()