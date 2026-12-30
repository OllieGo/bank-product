"""登录用户表：内网私用的本地账号。

密码只存哈希（scrypt），不存明文；会话仍放在签名 Cookie 中，不落库。
"""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AppUser(Base):
    __tablename__ = "app_user"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, comment="登录名"
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False, comment="scrypt 哈希")
    display_name: Mapped[str | None] = mapped_column(String(64), comment="展示名")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, comment="停用后不可登录"
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
