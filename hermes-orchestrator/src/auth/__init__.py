"""
Authentication module for Hermes Orchestrator
JWT-based authentication with access/refresh tokens
"""
import os
from datetime import datetime, timedelta, timezone
from typing import Optional, List
from uuid import UUID, uuid4

from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, EmailStr, Field
from passlib.context import CryptContext
from jose import jwt, JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.database import get_session_factory
from src.api.deps import get_db_session
from src.models.database import Base, User
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, DateTime, Enum as SQLEnum, Boolean
import enum


# ==========================================
# Password Hashing
# ==========================================
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


# ==========================================
# JWT Configuration
# ==========================================
class JWTConfig:
    # These should come from environment variables in production
    SECRET_KEY: str = getattr(settings, 'JWT_SECRET_KEY', 'dev-secret-change-in-production')
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    @classmethod
    def create_access_token(cls, subject: str, scopes: List[str] = None, expires_delta: Optional[timedelta] = None) -> str:
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(minutes=cls.ACCESS_TOKEN_EXPIRE_MINUTES)
        
        to_encode = {
            "sub": subject,
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "type": "access",
            "scopes": scopes or []
        }
        return jwt.encode(to_encode, cls.SECRET_KEY, algorithm=cls.ALGORITHM)

    @classmethod
    def create_refresh_token(cls, subject: str, expires_delta: Optional[timedelta] = None) -> str:
        if expires_delta:
            expire = datetime.now(timezone.utc) + expires_delta
        else:
            expire = datetime.now(timezone.utc) + timedelta(days=cls.REFRESH_TOKEN_EXPIRE_DAYS)
        
        to_encode = {
            "sub": subject,
            "exp": expire,
            "iat": datetime.now(timezone.utc),
            "type": "refresh"
        }
        return jwt.encode(to_encode, cls.SECRET_KEY, algorithm=cls.ALGORITHM)

    @classmethod
    def decode_token(cls, token: str) -> dict:
        try:
            payload = jwt.decode(token, cls.SECRET_KEY, algorithms=[cls.ALGORITHM])
            return payload
        except JWTError as e:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token inválido: {str(e)}",
                headers={"WWW-Authenticate": "Bearer"},
            )


# ==========================================
# User Role Enum
# ==========================================
class UserRole(str, enum.Enum):
    ADMIN = "admin"
    OPERATOR = "operator"
    VIEWER = "viewer"
    SERVICE = "service"  # For service-to-service communication


# ==========================================
# Pydantic Schemas
# ==========================================
class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds


class TokenPayload(BaseModel):
    sub: str
    exp: datetime
    iat: datetime
    type: str
    scopes: List[str] = []


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    full_name: Optional[str] = None
    role: UserRole = UserRole.VIEWER


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None


class UserResponse(BaseModel):
    id: UUID
    email: str
    full_name: Optional[str]
    role: UserRole
    is_active: bool
    is_superuser: bool
    last_login: Optional[datetime]
    created_at: datetime

    class Config:
        from_attributes = True


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class MessageResponse(BaseModel):
    message: str


# ==========================================
# Authentication Service
# ==========================================
class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def authenticate_user(self, email: str, password: str) -> Optional[User]:
        result = await self.db.execute(select(User).where(User.email == email))
        user = result.scalar_one_or_none()
        if not user:
            return None
        if not user.verify_password(password):
            return None
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Usuário inativo"
            )
        return user

    async def create_user(self, user_data: UserCreate) -> User:
        # Check if email already exists
        existing = await self.db.execute(select(User).where(User.email == user_data.email))
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email já cadastrado"
            )

        user = User(
            email=user_data.email,
            full_name=user_data.full_name,
            role=user_data.role,
        )
        user.set_password(user_data.password)
        
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def get_user_by_id(self, user_id: UUID) -> Optional[User]:
        result = await self.db.execute(select(User).where(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_user_by_email(self, email: str) -> Optional[User]:
        result = await self.db.execute(select(User).where(User.email == email))
        return result.scalar_one_or_none()

    async def update_user(self, user_id: UUID, user_data: UserUpdate) -> Optional[User]:
        user = await self.get_user_by_id(user_id)
        if not user:
            return None

        update_data = user_data.model_dump(exclude_unset=True)
        if "password" in update_data:
            user.set_password(update_data.pop("password"))

        for field, value in update_data.items():
            setattr(user, field, value)

        user.updated_at = datetime.now(timezone.utc)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def update_last_login(self, user_id: UUID):
        user = await self.get_user_by_id(user_id)
        if user:
            user.last_login = datetime.now(timezone.utc)
            await self.db.commit()

    async def create_tokens(self, user: User) -> Token:
        scopes = [user.role.value]
        if user.is_superuser:
            scopes.append("admin")

        access_token = JWTConfig.create_access_token(
            subject=str(user.id),
            scopes=scopes
        )
        refresh_token = JWTConfig.create_refresh_token(subject=str(user.id))

        return Token(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=JWTConfig.ACCESS_TOKEN_EXPIRE_MINUTES * 60
        )

    async def refresh_access_token(self, refresh_token: str) -> Token:
        try:
            payload = JWTConfig.decode_token(refresh_token)
            if payload.get("type") != "refresh":
                raise HTTPException(401, "Token de refresh inválido")

            user_id = UUID(payload["sub"])
            user = await self.get_user_by_id(user_id)
            if not user or not user.is_active:
                raise HTTPException(401, "Usuário não encontrado ou inativo")

            return await self.create_tokens(user)
        except JWTError:
            raise HTTPException(401, "Token de refresh inválido ou expirado")


# ==========================================
# Dependencies
# ==========================================
security = HTTPBearer(auto_error=False)

async def get_auth_service(db: AsyncSession = Depends(get_db_session)) -> AuthService:
    return AuthService(db)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    auth_service: AuthService = Depends(get_auth_service)
) -> User:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticação não fornecido",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = JWTConfig.decode_token(credentials.credentials)
        if payload.get("type") != "access":
            raise HTTPException(401, "Token de acesso inválido")

        user_id = UUID(payload["sub"])
        user = await auth_service.get_user_by_id(UUID(payload["sub"]))

        if not user:
            raise HTTPException(401, "Usuário não encontrado")
        if not user.is_active:
            raise HTTPException(403, "Usuário inativo")

        return user
    except JWTError:
        raise HTTPException(401, "Token inválido ou expirado")


async def get_current_active_user(
    current_user: User = Depends(get_current_user)
) -> User:
    if not current_user.is_active:
        raise HTTPException(403, "Usuário inativo")
    return current_user


async def get_current_superuser(
    current_user: User = Depends(get_current_active_user)
) -> User:
    if not current_user.is_superuser:
        raise HTTPException(403, "Permissão insuficiente")
    return current_user


# Role-based access control
def require_roles(*allowed_roles: UserRole):
    async def role_checker(current_user: User = Depends(get_current_active_user)) -> User:
        if current_user.role not in allowed_roles and not current_user.is_superuser:
            raise HTTPException(
                status_code=403,
                detail=f"Permissão insuficiente. Requer: {[r.value for r in allowed_roles]}"
            )
        return current_user
    return role_checker


# Convenience dependencies
require_admin = require_roles(UserRole.ADMIN)
require_operator = require_roles(UserRole.ADMIN, UserRole.OPERATOR)
require_viewer = require_roles(UserRole.ADMIN, UserRole.OPERATOR, UserRole.VIEWER)


# ==========================================
# Auth Router (to be mounted in main.py)
# ==========================================
from fastapi import APIRouter

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


@auth_router.post("/login", response_model=Token)
async def login(
    login_data: LoginRequest,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Login com email e senha, retorna access + refresh token"""
    user = await auth_service.authenticate_user(login_data.email, login_data.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciais inválidas",
            headers={"WWW-Authenticate": "Bearer"},
        )

    await auth_service.update_last_login(user.id)
    return await auth_service.create_tokens(user)


@auth_router.post("/refresh", response_model=Token)
async def refresh_token(
    refresh_data: RefreshTokenRequest,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Renovar access token usando refresh token"""
    return await auth_service.refresh_access_token(refresh_data.refresh_token)


@auth_router.post("/logout", response_model=MessageResponse)
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db_session)
):
    """Logout - adiciona token à blacklist"""
    if credentials:
        await blacklist_token(db, credentials.credentials)
    return MessageResponse(message="Logout realizado com sucesso")


@auth_router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    user_data: UserCreate,
    auth_service: AuthService = Depends(get_auth_service)
):
    """Registrar novo usuário (apenas admin pode criar)"""
    user = await auth_service.create_user(user_data)
    return user


@auth_router.get("/me", response_model=UserResponse)
async def get_current_user_info(current_user: User = Depends(get_current_active_user)):
    """Obter informações do usuário logado"""
    return current_user


@auth_router.patch("/me", response_model=UserResponse)
async def update_me(
    user_data: UserUpdate,
    current_user: User = Depends(get_current_active_user),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Atualizar próprio perfil"""
    updated = await auth_service.update_user(current_user.id, user_data)
    return updated


# Admin only endpoints
@auth_router.get("/users", response_model=List[UserResponse])
async def list_users(
    skip: int = 0,
    limit: int = 100,
    current_user: User = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service),
    db: AsyncSession = Depends(get_db_session),
):
    """Listar usuários (apenas admin)"""
    result = await db.execute(
        select(User).offset(skip).limit(limit)
    )
    return result.scalars().all()


@auth_router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Obter usuário por ID (apenas admin)"""
    user = await auth_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(404, "Usuário não encontrado")
    return user


@auth_router.patch("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    user_data: UserUpdate,
    current_user: User = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Atualizar usuário (apenas admin)"""
    user = await auth_service.update_user(user_id, user_data)
    if not user:
        raise HTTPException(404, "Usuário não encontrado")
    return user


@auth_router.delete("/users/{user_id}", response_model=MessageResponse)
async def delete_user(
    user_id: UUID,
    current_user: User = Depends(require_admin),
    auth_service: AuthService = Depends(get_auth_service)
):
    """Deletar usuário (apenas admin)"""
    user = await auth_service.get_user_by_id(user_id)
    if not user:
        raise HTTPException(404, "Usuário não encontrado")
    
    if user.id == current_user.id:
        raise HTTPException(400, "Não pode deletar a si mesmo")
    
    await auth_service.db.delete(user)
    await auth_service.db.commit()
    return MessageResponse(message="Usuário deletado com sucesso")