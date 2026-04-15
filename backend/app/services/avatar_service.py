import os
import queue
import threading
import time
import uuid
from datetime import datetime
from typing import Any, Dict, Optional, Tuple

from bson.objectid import ObjectId

from ..models.avatar_session import AvatarSession
from ..models.conversation import Conversation
from ..models.message import Message
from ..services.avatar_profiles import get_avatar_profile, list_avatar_profiles
from ..services.realtime_events import event_broker
from ..services.soullink_motion_planner import SoulLinkMotionPlanner
from ..services.volc_rtc import (
    build_start_voice_chat_body,
    generate_rtc_token,
    interrupt_voice_chat,
    is_volc_rtc_configured,
    start_voice_chat,
    stop_voice_chat,
)
from ..services.llm_service import llm_service
from ..utils.logger import log_info, log_warning, log_error


class AvatarService:
    def __init__(self):
        self.session_model = AvatarSession()
        self.conversation_model = Conversation()
        self.message_model = Message()
        self.motion_planner = SoulLinkMotionPlanner()

    def get_status(self) -> Dict[str, Any]:
        rtc_configured = is_volc_rtc_configured()
        llm_status = llm_service.get_status()
        text_llm_configured = bool(llm_status.get("configured"))
        available = rtc_configured and text_llm_configured

        if available:
            message = f"Realtime voice and the Volcano text LLM are configured. Current model: {llm_status.get('model')}"
        elif rtc_configured:
            message = "Realtime voice is configured, but the Volcano text LLM is missing. Add VOLC_ARK_API_KEY."
        elif text_llm_configured:
            message = "The Volcano text LLM is configured, but VolcRTC is missing. Text chat and knowledge retrieval remain available."
        else:
            message = "VolcRTC and the Volcano text LLM are missing. Realtime voice and standard chat replies are unavailable until the configuration is completed."

        return {
            "enabled": True,
            "configured": rtc_configured,
            "available": available,
            "rtc_configured": rtc_configured,
            "text_llm_configured": text_llm_configured,
            "llm_model": llm_status.get("model"),
            "profiles_count": len(list_avatar_profiles()),
            "message": message,
        }

    def get_profiles(self) -> list[dict[str, Any]]:
        profiles = []
        for item in list_avatar_profiles():
            profiles.append(
                {
                    "id": item["id"],
                    "name": item["name"],
                    "description": item["description"],
                    "cover_url": item["cover_url"],
                    "model_url": item["model_url"],
                    "texture_url": item["texture_url"],
                    "avatar_config": item["avatar_config"],
                }
            )
        return profiles

    def get_session(self, user_id: str, session_id: str) -> dict[str, Any]:
        session_doc = self.session_model.get_session_by_id(ObjectId(session_id))
        if not session_doc:
            raise ValueError("The realtime session could not be found")
        if str(session_doc["user_id"]) != user_id:
            raise PermissionError("You do not have permission to access this realtime session")
        return session_doc

    def _get_profile_or_raise(self, profile_id: str) -> dict[str, Any]:
        profile = get_avatar_profile(profile_id)
        if not profile:
            raise ValueError("The requested Live2D profile configuration is invalid")
        return profile

    def _get_conversation_or_raise(self, user_id: str, conversation_id: str) -> dict[str, Any]:
        conversation = self.conversation_model.get_conversation_by_id(ObjectId(conversation_id))
        if not conversation or not conversation.get("active", True):
            raise ValueError("The conversation could not be found")
        if str(conversation["user_id"]) != user_id:
            raise PermissionError("You do not have permission to access this conversation")
        return conversation

    def _serialize_message_payload(self, message: dict[str, Any], user_id: str) -> dict[str, Any]:
        payload = {
            "message_id": str(message["_id"]),
            "conversation_id": str(message["conversation_id"]),
            "user_id": user_id,
            "stored": True,
            "definite": True,
            "paragraph": True,
            "text": message["content"],
            "created_at": message["created_at"].isoformat() if hasattr(message.get("created_at"), "isoformat") else None,
        }
        return payload

    def _publish_expression_plan(self, session_id: str, avatar_config: dict[str, Any], text: str) -> None:
        previous_frame = event_broker.get_last_expression_frame(session_id)
        plan = self.motion_planner.plan_turn(
            text=text,
            avatar_config=avatar_config,
            previous_frame=previous_frame,
            state="speaking",
        )
        event_broker.set_last_expression_frame(session_id, plan.initial_frame.parameters)
        event_broker.publish(
            session_id,
            "expression_frame",
            {
                "parameters": plan.initial_frame.parameters,
                "duration": plan.initial_frame.duration,
                "emotion": plan.initial_frame.emotion,
                "action": plan.initial_frame.action,
                "source": "avatar_service_initial",
                "frame_index": plan.initial_frame.frame_index,
                "frame_count": max(1, len(plan.motion_frames)),
            },
        )
        if plan.motion_frames:
            event_broker.publish(
                session_id,
                "tts_motion_plan",
                {
                    "source": "avatar_service_motion",
                    "frame_interval_ms": 1800,
                    "frame_count": len(plan.motion_frames),
                    "frames": [
                        {
                            "frame_index": frame.frame_index,
                            "frame_count": frame.frame_count,
                            "start_ms": frame.start_ms,
                            "duration": frame.duration,
                            "emotion": frame.emotion,
                            "action": frame.action,
                            "parameters": frame.parameters,
                            "source": "avatar_service_motion",
                        }
                        for frame in plan.motion_frames
                    ],
                },
            )

    def _schedule_finish_and_reset(self, session_id: str, avatar_config: dict[str, Any], text: str) -> None:
        estimate_seconds = max(2.0, min(12.0, len(text.strip()) * 0.09))

        def publish_finished():
            event_broker.publish(session_id, "assistant_state", {"state": "finished"})

            def publish_reset():
                reset_frame = self.motion_planner.build_reset_frame(avatar_config)
                event_broker.set_last_expression_frame(session_id, reset_frame.parameters)
                event_broker.publish(
                    session_id,
                    "expression_frame",
                    {
                        "parameters": reset_frame.parameters,
                        "duration": reset_frame.duration,
                        "emotion": reset_frame.emotion,
                        "action": reset_frame.action,
                        "source": "avatar_service_reset",
                        "frame_index": 0,
                        "frame_count": 1,
                        "reset": True,
                    },
                )

            delay_ms = avatar_config.get("expression_planner", {}).get("reset_delay_ms", 1500)
            event_broker.schedule_reset(session_id, max(0.5, delay_ms / 1000), publish_reset)

        event_broker.schedule_state_finish(session_id, estimate_seconds, publish_finished)

    def _create_message(self, conversation_id: ObjectId, role: str, content: str) -> dict[str, Any]:
        message = self.message_model.create_message(conversation_id=conversation_id, role=role, content=content)
        self.conversation_model.add_message_to_conversation(conversation_id, message["_id"])
        return message

    def _generate_assistant_reply(
        self,
        *,
        user_id: str,
        conversation_id: ObjectId,
        profile: dict[str, Any],
        user_text: str,
    ) -> str:
        history = self.message_model.get_messages_by_conversation_id(conversation_id)
        formatted_history = llm_service.format_conversation_history(history)
        return llm_service.generate_response(
            user_message=user_text,
            conversation_history=formatted_history,
            user_id=user_id,
            use_rag=True,
            system_prompt=profile.get("system_prompt"),
        )

    def _handle_final_user_turn(
        self,
        *,
        session_doc: dict[str, Any],
        user_text: str,
        source: str,
    ) -> dict[str, Any]:
        user_id = str(session_doc["user_id"])
        session_id = str(session_doc["_id"])
        conversation_id = session_doc["conversation_id"]
        profile = self._get_profile_or_raise(session_doc["profile_id"])
        avatar_config = profile["avatar_config"]

        user_message = self._create_message(conversation_id, "user", user_text)
        event_broker.publish(
            session_id,
            "user_transcript",
            {
                **self._serialize_message_payload(user_message, session_doc["rtc_user_id"]),
                "source": source,
            },
        )
        event_broker.publish(session_id, "assistant_state", {"state": "thinking"})

        assistant_text = self._generate_assistant_reply(
            user_id=user_id,
            conversation_id=conversation_id,
            profile=profile,
            user_text=user_text,
        )
        assistant_message = self._create_message(conversation_id, "assistant", assistant_text)
        assistant_payload = {
            **self._serialize_message_payload(assistant_message, session_doc["agent_user_id"]),
            "source": "backend_llm",
        }
        event_broker.publish(session_id, "assistant_text", assistant_payload)
        self._publish_expression_plan(session_id, avatar_config, assistant_text)
        event_broker.publish(session_id, "assistant_state", {"state": "speaking"})
        self._schedule_finish_and_reset(session_id, avatar_config, assistant_text)
        return {
            "ok": True,
            "user_message_id": str(user_message["_id"]),
            "assistant_message_id": str(assistant_message["_id"]),
            "assistant_text": assistant_text,
        }

    def start_session(self, *, user_id: str, conversation_id: str, profile_id: str) -> dict[str, Any]:
        if not is_volc_rtc_configured():
            raise RuntimeError("VolcRTC is not configured")

        self._get_conversation_or_raise(user_id, conversation_id)
        profile = self._get_profile_or_raise(profile_id)

        for active_session in self.session_model.get_active_sessions_by_user(ObjectId(user_id)):
            try:
                self.stop_session(user_id=user_id, session_id=str(active_session["_id"]))
            except Exception:
                continue

        room_id = f"chat-{conversation_id[:8]}-{uuid.uuid4().hex[:8]}"
        task_id = f"task-{uuid.uuid4().hex}"
        rtc_user_id = f"user_{user_id}_{uuid.uuid4().hex[:6]}"
        agent_user_id = f"voiceChat_{profile_id}_{uuid.uuid4().hex[:6]}"

        session_doc = self.session_model.create_session(
            user_id=ObjectId(user_id),
            conversation_id=ObjectId(conversation_id),
            profile_id=profile_id,
            room_id=room_id,
            task_id=task_id,
            rtc_user_id=rtc_user_id,
            agent_user_id=agent_user_id,
        )

        try:
            rtc_token = generate_rtc_token(
                app_id=os.getenv("VOLC_RTC_APP_ID", "").strip(),
                app_key=os.getenv("VOLC_RTC_APP_KEY", "").strip(),
                room_id=room_id,
                user_id=rtc_user_id,
            )
            start_voice_chat(
                build_start_voice_chat_body(
                    room_id=room_id,
                    task_id=task_id,
                    user_id=rtc_user_id,
                    agent_user_id=agent_user_id,
                    tts_speaker=profile["avatar_config"]["rtc"].get("tts_speaker", "ICL_zh_female_qiuling_v1_tob"),
                )
            )
        except Exception as exc:
            self.session_model.update_session(
                session_doc["_id"],
                status=AvatarSession.STATUS_FAILED,
                status_detail=str(exc),
            )
            log_error(f"avatar_session_start_failed session={session_doc['_id']} error={exc}")
            raise RuntimeError(f"Failed to start the realtime session: {exc}") from exc

        event_broker.publish(str(session_doc["_id"]), "assistant_state", {"state": "idle"})
        log_info(f"avatar_session_started session={session_doc['_id']} profile={profile_id}")
        return {
            "session_id": str(session_doc["_id"]),
            "conversation_id": conversation_id,
            "profile": {
                "id": profile["id"],
                "name": profile["name"],
                "description": profile["description"],
                "cover_url": profile["cover_url"],
                "model_url": profile["model_url"],
                "texture_url": profile["texture_url"],
                "avatar_config": profile["avatar_config"],
            },
            "room_id": room_id,
            "rtc": {
                "app_id": os.getenv("VOLC_RTC_APP_ID", "").strip(),
                "user_id": rtc_user_id,
                "token": rtc_token,
            },
            "agent_user_id": agent_user_id,
            "events_url": f"/api/avatar/sessions/{session_doc['_id']}/events",
        }

    def send_text(self, *, user_id: str, session_id: str, text: str) -> dict[str, Any]:
        session_doc = self.get_session(user_id, session_id)
        if session_doc["status"] != AvatarSession.STATUS_ACTIVE:
            raise RuntimeError("The current realtime session is unavailable. Please start again.")
        if not text.strip():
            raise ValueError("text cannot be empty")
        return self._handle_final_user_turn(session_doc=session_doc, user_text=text.strip(), source="text_input")

    def ingest_event(self, *, user_id: str, session_id: str, event_type: str, payload: dict[str, Any], dedupe_key: Optional[str]) -> dict[str, Any]:
        session_doc = self.get_session(user_id, session_id)
        if dedupe_key and event_broker.remember_ingest_key(session_id, dedupe_key):
            return {"success": True, "sequence": event_broker.get_last_sequence(session_id), "deduped": True}

        if event_type == "error":
            event = event_broker.publish(session_id, "error", payload)
            return {"success": True, "sequence": event["sequence"], "deduped": False}

        if event_type != "user_transcript":
            raise ValueError("The realtime event type is not supported")

        text = str(payload.get("text", "")).strip()
        final = bool(payload.get("definite")) or bool(payload.get("paragraph"))
        event = event_broker.publish(
            session_id,
            "user_transcript",
            {
                "text": text,
                "definite": bool(payload.get("definite")),
                "paragraph": bool(payload.get("paragraph")),
                "stored": False,
                "source": payload.get("source", "rtc"),
                "user_id": payload.get("user_id", session_doc["rtc_user_id"]),
            },
        )
        if not text or not final:
            return {"success": True, "sequence": event["sequence"], "deduped": False}

        self._handle_final_user_turn(
            session_doc=session_doc,
            user_text=text,
            source=str(payload.get("source", "rtc")),
        )
        return {"success": True, "sequence": event["sequence"], "deduped": False}

    def stream_events(self, *, user_id: str, session_id: str, cursor: int) -> Tuple[dict[str, Any], queue.Queue]:
        session_doc = self.get_session(user_id, session_id)
        listener = event_broker.subscribe(session_id, after_sequence=cursor)
        return session_doc, listener

    def interrupt_session(self, *, user_id: str, session_id: str) -> dict[str, Any]:
        session_doc = self.get_session(user_id, session_id)
        event_broker.clear_timers(session_id)
        if is_volc_rtc_configured():
            try:
                interrupt_voice_chat(
                    os.getenv("VOLC_RTC_APP_ID", "").strip(),
                    session_doc["room_id"],
                    session_doc["rtc_user_id"],
                )
            except Exception as exc:
                log_warning(f"avatar_interrupt_provider_failed session={session_id} error={exc}")
        self.session_model.update_session(
            ObjectId(session_id),
            status=AvatarSession.STATUS_ACTIVE,
            status_detail="interrupted",
        )
        event_broker.publish(session_id, "assistant_state", {"state": "interrupted"})
        return {"success": True}

    def stop_session(self, *, user_id: str, session_id: str) -> dict[str, Any]:
        session_doc = self.get_session(user_id, session_id)
        event_broker.clear_timers(session_id)
        if is_volc_rtc_configured():
            try:
                stop_voice_chat(
                    os.getenv("VOLC_RTC_APP_ID", "").strip(),
                    session_doc["room_id"],
                    session_doc["task_id"],
                )
            except Exception as exc:
                log_warning(f"avatar_stop_provider_failed session={session_id} error={exc}")
        self.session_model.update_session(
            ObjectId(session_id),
            status=AvatarSession.STATUS_STOPPED,
            stopped_at=datetime.utcnow(),
        )
        event_broker.close_session(session_id)
        return {"success": True}


avatar_service = AvatarService()
