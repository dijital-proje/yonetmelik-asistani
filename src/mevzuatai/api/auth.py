"""Minimal admin auth: one admin role, bcrypt password hash, signed session cookie."""

from __future__ import annotations

import bcrypt
from fastapi import Depends, HTTPException, Request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from mevzuatai.api.services import Services, get_services
from mevzuatai.db import AdminUser

COOKIE = "mevzuatai_admin"
MAX_AGE = 8 * 3600


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def check_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:
        return False


def _serializer(svc: Services) -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(svc.settings.session_secret, salt="admin-session")


def authenticate(svc: Services, username: str, password: str) -> bool:
    # 1) users created with `mevzuatai create-admin` (DB), 2) single admin from .env
    try:
        with svc.db() as s:
            u = s.query(AdminUser).filter_by(username=username).first()
            if u is not None:
                return check_password(password, u.password_hash)
    except Exception:
        pass
    st = svc.settings
    return bool(
        st.admin_password_hash
        and username == st.admin_username
        and check_password(password, st.admin_password_hash)
    )


def make_token(svc: Services, username: str) -> str:
    return _serializer(svc).dumps({"u": username})


def require_admin(request: Request, svc: Services = Depends(get_services)) -> str:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "Giriş gerekli")
    try:
        data = _serializer(svc).loads(token, max_age=MAX_AGE)
    except (BadSignature, SignatureExpired) as e:
        raise HTTPException(401, "Oturum geçersiz") from e
    return str(data["u"])
