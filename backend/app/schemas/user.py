from pydantic import BaseModel, EmailStr, Field, validator
from typing import Optional
import re

class UserRegister(BaseModel):
    """Request model for user registration."""
    username: str = Field(..., min_length=3, max_length=50, description="Username")
    email: EmailStr = Field(..., description="Email address")
    password: str = Field(..., min_length=6, description="Password")
    
    @validator('username')
    def username_alphanumeric(cls, v):
        if not re.match(r'^[a-zA-Z0-9_]+$', v):
            raise ValueError('Username can only contain letters, numbers, and underscores')
        return v
    
    @validator('password')
    def password_strength(cls, v):
        # Basic password-strength validation
        if not any(char.isdigit() for char in v):
            raise ValueError('Password must include at least one number')
        if not any(char.isalpha() for char in v):
            raise ValueError('Password must include at least one letter')
        return v

class UserLogin(BaseModel):
    """Request model for user sign-in."""
    email: EmailStr = Field(..., description="Email address")
    password: str = Field(..., description="Password")

class UserResponse(BaseModel):
    """Response model for a user profile."""
    id: str
    username: str
    email: str
    created_at: str
    last_login: Optional[str]
    
    class Config:
        from_attributes = True

class TokenResponse(BaseModel):
    """JWT token response model."""
    access_token: str
    token_type: str = "bearer"
    user: UserResponse
