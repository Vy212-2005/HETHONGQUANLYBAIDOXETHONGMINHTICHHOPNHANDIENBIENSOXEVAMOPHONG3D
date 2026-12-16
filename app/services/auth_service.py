"""
app/services/auth_service.py
------------------------------------------------------------------------------
HỆ THỐNG XÁC THỰC JWT (RFC 7519 HS256) & PHÂN QUYỀN RBAC 2 VAI TRÒ ĐỘC LẬP:
    1. OPERATOR (Bảo vệ / Thu ngân): Trực cổng ALPR, xử lý Check-in/Check-out, đối chiếu an ninh,
                                     giám sát 3D Digital Twin, CCTV 16 kênh & Camera trần AI.
    2. CUSTOMER (Khách gửi xe):      Tra cứu vị trí xe (Find My Car), dẫn đường đi bộ & thanh toán VietQR.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Optional

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db
from app.database.models import User

bearer_scheme = HTTPBearer(auto_error=False)

VALID_ROLES = ("OPERATOR", "CUSTOMER")

ROLE_METADATA: Dict[str, Dict[str, Any]] = {
    "OPERATOR": {
        "label": "Bảo vệ / Thu ngân",
        "permissions": [
            "operate_gate",
            "view_cctv",
            "scan_ceiling_ai",
            "manage_slots",
            "upload_3d_model",
            "find_my_car",
            "pay_vietqr",
        ],
    },
    "CUSTOMER": {
        "label": "Khách gửi xe",
        "permissions": [
            "find_my_car",
            "pay_vietqr",
        ],
    },
}


def hash_password(raw_password: str) -> str:
    """Băm mật khẩu an toàn bằng PBKDF2-HMAC-SHA256 kèm salt ngẫu nhiên 16 byte."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(raw_password: str, stored_hash: str) -> bool:
    """Xác minh mật khẩu (hỗ trợ cả chuẩn PBKDF2 mới và SHA-256 của dữ liệu seed cũ)."""
    if not raw_password or not stored_hash:
        return False
    if stored_hash.startswith("pbkdf2_sha256$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        _, salt, expected_hex = parts
        dk = hashlib.pbkdf2_hmac("sha256", raw_password.encode("utf-8"), salt.encode("utf-8"), 120_000)
        return hmac.compare_digest(dk.hex(), expected_hex)
    legacy_hex = hashlib.sha256(raw_password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy_hex, stored_hash)


def user_to_public_dict(user: User) -> Dict[str, Any]:
    role = (user.role or "CUSTOMER").upper()
    meta = ROLE_METADATA.get(role, ROLE_METADATA["CUSTOMER"])
    return {
        "id": user.id,
        "username": user.username,
        "full_name": user.full_name,
        "role": role,
        "role_label": meta["label"],
        "permissions": meta["permissions"],
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }


def create_access_token(user: User, expires_minutes: Optional[int] = None) -> str:
    """Ký phát JWT Access Token (HS256) chứa định danh & vai trò RBAC."""
    now = datetime.now(timezone.utc)
    exp = now + timedelta(minutes=expires_minutes or settings.JWT_EXPIRE_MINUTES)
    payload = {
        "sub": user.username,
        "uid": user.id,
        "role": (user.role or "CUSTOMER").upper(),
        "full_name": user.full_name,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    """Giải mã và kiểm tra chữ ký + thời hạn của JWT Token."""
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as exc:
        raise HTTPException(
            status_code=401,
            detail={"code": "INVALID_TOKEN", "message": f"Phiên đăng nhập JWT không hợp lệ hoặc đã hết hạn ({exc})."},
        )


def authenticate_user(db: Session, username: str, password: str) -> User:
    """Kiểm tra thông tin đăng nhập và trạng thái kích hoạt tài khoản."""
    user = db.query(User).filter(User.username == username.strip()).first()
    if not user or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=401,
            detail={"code": "INVALID_CREDENTIALS", "message": "Sai tên đăng nhập hoặc mật khẩu."},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=403,
            detail={"code": "ACCOUNT_DISABLED", "message": "Tài khoản này đã bị quản trị viên khóa."},
        )
    return user


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """FastAPI Dependency bắt buộc có JWT Bearer hợp lệ."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=401,
            detail={"code": "AUTH_REQUIRED", "message": "Vui lòng đăng nhập để thực hiện thao tác này."},
        )
    payload = decode_access_token(credentials.credentials)
    username = payload.get("sub")
    if not username:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Token thiếu thông tin người dùng."})

    user = db.query(User).filter(User.username == username).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail={"code": "USER_INACTIVE", "message": "Tài khoản không tồn tại hoặc đã bị khóa."})
    return user


def require_roles(*allowed_roles: str) -> Callable:
    """
    FastAPI Dependency kiểm tra phân quyền RBAC chặt chẽ theo vai trò.
    Trả về HTTP 403 Forbidden kèm thông báo rõ vai trò bị thiếu nếu không đủ quyền.
    """
    allowed_set = {r.upper() for r in allowed_roles}

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = (current_user.role or "").upper()
        if user_role not in allowed_set:
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "FORBIDDEN_ROLE",
                    "message": (
                        f"Truy cập bị từ chối (403): Vai trò hiện tại '{user_role}' không có quyền thực hiện chức năng này. "
                        f"Yêu cầu vai trò: {', '.join(sorted(allowed_set))}."
                    ),
                },
            )
        return current_user

    return _checker
