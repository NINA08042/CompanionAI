from datetime import datetime
from typing import Any, Dict, Optional, List

from bson.objectid import ObjectId
from pymongo.collection import Collection

from ..database import get_collection


class AvatarSession:
    """Realtime Live2D avatar session persistence."""

    STATUS_ACTIVE = "active"
    STATUS_FAILED = "failed"
    STATUS_STOPPED = "stopped"
    STATUS_INTERRUPTED = "interrupted"

    def __init__(self):
        self.collection: Collection = get_collection("avatar_sessions")

    def create_session(
        self,
        *,
        user_id: ObjectId,
        conversation_id: ObjectId,
        profile_id: str,
        room_id: str,
        task_id: str,
        rtc_user_id: str,
        agent_user_id: str,
        provider: str = "volc_rtc",
        status: str = STATUS_ACTIVE,
        status_detail: Optional[str] = None,
    ) -> Dict[str, Any]:
        now = datetime.utcnow()
        payload = {
            "user_id": user_id,
            "conversation_id": conversation_id,
            "profile_id": profile_id,
            "room_id": room_id,
            "task_id": task_id,
            "rtc_user_id": rtc_user_id,
            "agent_user_id": agent_user_id,
            "provider": provider,
            "status": status,
            "status_detail": status_detail,
            "created_at": now,
            "updated_at": now,
            "stopped_at": None,
        }
        result = self.collection.insert_one(payload)
        return self.get_session_by_id(result.inserted_id)

    def get_session_by_id(self, session_id: ObjectId) -> Optional[Dict[str, Any]]:
        return self.collection.find_one({"_id": session_id})

    def get_active_session_by_user(self, user_id: ObjectId) -> Optional[Dict[str, Any]]:
        return self.collection.find_one(
            {"user_id": user_id, "status": self.STATUS_ACTIVE},
            sort=[("updated_at", -1)],
        )

    def get_active_sessions_by_user(self, user_id: ObjectId) -> List[Dict[str, Any]]:
        return list(
            self.collection.find({"user_id": user_id, "status": self.STATUS_ACTIVE}).sort("updated_at", -1)
        )

    def update_session(
        self,
        session_id: ObjectId,
        *,
        status: Optional[str] = None,
        status_detail: Optional[str] = None,
        stopped_at: Optional[datetime] = None,
    ) -> bool:
        update_data: Dict[str, Any] = {"updated_at": datetime.utcnow()}
        if status is not None:
            update_data["status"] = status
        if status_detail is not None:
            update_data["status_detail"] = status_detail
        if stopped_at is not None:
            update_data["stopped_at"] = stopped_at

        result = self.collection.update_one({"_id": session_id}, {"$set": update_data})
        return result.modified_count > 0

