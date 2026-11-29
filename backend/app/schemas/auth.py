
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    tenant_id: str | None = Field(default=None, description="Optional tenant override for multi-tenant accounts")
    mfa_code: str | None = Field(default=None, description="Optional MFA challenge code when MFA is enabled")


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "Bearer"
    expires_in: int
    tenant_id: str
    role: str
    email: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    tenant_id: str
    email: str
    full_name: str
    role: str
    is_active: bool


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6)
    full_name: str
    role: str = Field(default="employee", description="customer | employee | risk_officer | admin")


class UserUpdateRole(BaseModel):
    role: str = Field(description="customer | employee | risk_officer | admin")
