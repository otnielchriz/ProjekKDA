from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import jwt, JWTError
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from app.config import settings
from app.database import get_db
from app.models import User
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")
def hash_password(password: str) -> str: return pwd_context.hash(password)
def verify_password(plain_password: str, password_hash: str) -> bool: return pwd_context.verify(plain_password, password_hash)
def create_access_token(data: dict) -> str:
    payload=data.copy(); expire=datetime.now(timezone.utc)+timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES); payload.update({"exp": expire})
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    error=HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token tidak valid atau expired. Login ulang.", headers={"WWW-Authenticate":"Bearer"})
    try:
        payload=jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]); user_id=payload.get("user_id")
        if user_id is None: raise error
    except JWTError: raise error
    user=db.query(User).filter(User.id==int(user_id)).first()
    if user is None: raise error
    return user
def require_admin(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "admin": raise HTTPException(status_code=403, detail="Fitur ini hanya untuk admin")
    return current_user
