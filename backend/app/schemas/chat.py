from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime

class MessageCreate(BaseModel):
    """Request model for creating a message."""
    content: str = Field(..., description="Message content")
    
class MessageResponse(BaseModel):
    """Response model for a single message."""
    id: str
    conversation_id: str
    role: str
    content: str
    created_at: str
    status: str
    
    class Config:
        from_attributes = True

class ConversationCreate(BaseModel):
    """Request model for creating a conversation."""
    title: Optional[str] = Field(None, description="Conversation title")
    
class ConversationUpdate(BaseModel):
    """Request model for updating a conversation."""
    title: str = Field(..., description="New conversation title")
    
class ConversationResponse(BaseModel):
    """Response model for a conversation."""
    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: Optional[int] = 0
    
    class Config:
        from_attributes = True

class ConversationDetailResponse(BaseModel):
    """Detailed conversation response with message history."""
    id: str
    title: str
    created_at: str
    updated_at: str
    messages: List[MessageResponse]
    
    class Config:
        from_attributes = True

class ChatRequest(BaseModel):
    """Request model for sending a chat message."""
    conversation_id: Optional[str] = None  # Optional; create a new conversation when omitted.
    message: str = Field(..., description="User message")
    
class ChatResponse(BaseModel):
    """Response model for chat generation."""
    conversation_id: str
    message: MessageResponse
    new_conversation: bool = False  # Indicates whether a new conversation was created.
