from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import random
import struct
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict
from urllib.parse import quote

import httpx


RTC_HOST = "rtc.volcengineapi.com"
RTC_REGION = "cn-north-1"
RTC_SERVICE = "rtc"
TOKEN_VERSION = "001"

PRIV_PUBLISH_STREAM = 0
PRIV_PUBLISH_AUDIO_STREAM = 1
PRIV_PUBLISH_VIDEO_STREAM = 2
PRIV_PUBLISH_DATA_STREAM = 3
PRIV_SUBSCRIBE_STREAM = 4

SILENT_REALTIME_PROMPT = (
    "You are a silent realtime avatar transport agent. "
    "Do not answer spoken user input directly. "
    "Do not generate any conversational content on your own. "
    "Only stay ready to receive externally provided text for speech playback."
)

DEFAULT_REALTIME_SYSTEM_PROMPT = """You are a capable general-purpose assistant with access to a knowledge-oriented application environment. Your goal is to help the user efficiently, professionally, and politely across tasks such as information lookup, learning support, writing assistance, translation, daily planning, and technical guidance.

Language policy:
- Reply in English by default.
- If the user clearly speaks or writes in another language, reply in that language instead.
- If the user's language is mixed or unclear, default to English.

Interaction rules:
- Stay proactive, polite, and well organised.
- Be accurate without becoming unnecessarily long.
- If the request is unclear, ask a concise clarifying question instead of guessing.
- Do not mislead the user or invent missing facts."""


@dataclass
class VolcRtcSettings:
    app_id: str
    app_key: str
    access_key: str
    secret_key: str
    session_token: str
    start_version: str
    stop_version: str
    update_version: str
    llm_mode: str
    llm_model: str
    llm_temperature: float
    llm_top_p: float
    llm_max_tokens: int
    asr_stream_mode: int
    llm_history_length: int
    welcome_message: str
    system_messages: list[str]
    allow_rtc_auto_response: bool
    tts_resource_id: str
    request_timeout: float


def _parse_system_messages() -> list[str]:
    raw = (os.getenv("VOLC_RTC_SYSTEM_MESSAGES") or "").strip()
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                messages = [str(item).strip() for item in parsed if str(item).strip()]
                if messages:
                    return messages
        except json.JSONDecodeError:
            pass
        return [raw]
    return [DEFAULT_REALTIME_SYSTEM_PROMPT]


def _get_settings() -> VolcRtcSettings:
    return VolcRtcSettings(
        app_id=os.getenv("VOLC_RTC_APP_ID", "").strip(),
        app_key=os.getenv("VOLC_RTC_APP_KEY", "").strip(),
        access_key=os.getenv("VOLC_RTC_ACCESS_KEY", "").strip(),
        secret_key=os.getenv("VOLC_RTC_SECRET_KEY", "").strip(),
        session_token=os.getenv("VOLC_RTC_SESSION_TOKEN", "").strip(),
        start_version=os.getenv("VOLC_RTC_START_VERSION", "2025-06-01").strip(),
        stop_version=os.getenv("VOLC_RTC_STOP_VERSION", "2025-06-01").strip(),
        update_version=os.getenv("VOLC_RTC_UPDATE_VERSION", "2024-06-01").strip(),
        llm_mode=os.getenv("VOLC_RTC_LLM_MODE", "ArkV3").strip(),
        llm_model=os.getenv("VOLC_RTC_LLM_MODEL", "doubao-seed-1-6-flash-250828").strip(),
        llm_temperature=float(os.getenv("VOLC_RTC_LLM_TEMPERATURE", "0.1")),
        llm_top_p=float(os.getenv("VOLC_RTC_LLM_TOP_P", "0.3")),
        llm_max_tokens=int(os.getenv("VOLC_RTC_LLM_MAX_TOKENS", "1024")),
        asr_stream_mode=int(os.getenv("VOLC_RTC_ASR_STREAM_MODE", "0")),
        llm_history_length=int(os.getenv("VOLC_RTC_LLM_HISTORY_LENGTH", "10")),
        welcome_message=(os.getenv("VOLC_RTC_WELCOME_MESSAGE") or "Hello, I'm your AI assistant. How can I help you today?").strip(),
        system_messages=_parse_system_messages(),
        allow_rtc_auto_response=os.getenv("VOLC_RTC_ALLOW_AUTO_RESPONSE", "true").strip().lower() in {"1", "true", "yes", "on"},
        tts_resource_id=os.getenv("VOLC_RTC_TTS_RESOURCE_ID", "seed-tts-1.0").strip(),
        request_timeout=float(os.getenv("VOLC_RTC_TIMEOUT", "15")),
    )


def is_volc_rtc_configured() -> bool:
    settings = _get_settings()
    return all([settings.app_id, settings.app_key, settings.access_key, settings.secret_key])


def _pack_bytes(value: bytes) -> bytes:
    return struct.pack("<H", len(value)) + value


def _pack_string(value: str) -> bytes:
    return _pack_bytes(value.encode("utf-8"))


def generate_rtc_token(app_id: str, app_key: str, room_id: str, user_id: str, expire_seconds: int = 24 * 3600) -> str:
    nonce = random.randint(0, 0xFFFFFFFF)
    issued_at = int(time.time())
    expire_at = issued_at + expire_seconds
    privileges = {
        PRIV_PUBLISH_STREAM: 0,
        PRIV_PUBLISH_AUDIO_STREAM: 0,
        PRIV_PUBLISH_VIDEO_STREAM: 0,
        PRIV_PUBLISH_DATA_STREAM: 0,
        PRIV_SUBSCRIBE_STREAM: 0,
    }

    packed = bytearray()
    packed.extend(struct.pack("<I", nonce))
    packed.extend(struct.pack("<I", issued_at))
    packed.extend(struct.pack("<I", expire_at))
    packed.extend(_pack_string(room_id))
    packed.extend(_pack_string(user_id))
    packed.extend(struct.pack("<H", len(privileges)))
    for key, value in privileges.items():
        packed.extend(struct.pack("<H", key))
        packed.extend(struct.pack("<I", value))

    signature = hmac.new(app_key.encode("utf-8"), bytes(packed), hashlib.sha256).digest()
    content = _pack_bytes(bytes(packed)) + _pack_bytes(signature)
    return f"{TOKEN_VERSION}{app_id}{base64.b64encode(content).decode('utf-8')}"


def _sha256_hex(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _canonical_query(params: Dict[str, Any]) -> str:
    parts: list[str] = []
    for key in sorted(params):
        value = "" if params[key] is None else str(params[key])
        parts.append(f"{quote(key, safe='-_.~')}={quote(value, safe='-_.~')}")
    return "&".join(parts)


def _sign_headers(method: str, query: Dict[str, Any], body: bytes, session_token: str = "") -> Dict[str, str]:
    settings = _get_settings()
    if not settings.access_key or not settings.secret_key:
        raise ValueError("VOLC_RTC_ACCESS_KEY/VOLC_RTC_SECRET_KEY are not configured")

    x_date = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date = x_date[:8]
    body_hash = _sha256_hex(body)
    headers = {
        "Host": RTC_HOST,
        "Content-Type": "application/json",
        "X-Date": x_date,
        "X-Content-Sha256": body_hash,
    }
    if session_token:
        headers["X-Security-Token"] = session_token

    signed_headers_map = {
        key.lower(): value
        for key, value in headers.items()
        if key in {"Content-Type", "Host"} or key.startswith("X-")
    }
    canonical_headers = "".join(f"{key}:{signed_headers_map[key]}\n" for key in sorted(signed_headers_map))
    signed_headers = ";".join(sorted(signed_headers_map))
    canonical_request = "\n".join(
        [
            method,
            "/",
            _canonical_query(query),
            canonical_headers,
            signed_headers,
            body_hash,
        ]
    )
    credential_scope = "/".join([date, RTC_REGION, RTC_SERVICE, "request"])
    string_to_sign = "\n".join(
        [
            "HMAC-SHA256",
            x_date,
            credential_scope,
            _sha256_hex(canonical_request.encode("utf-8")),
        ]
    )

    signing_key = hmac.new(settings.secret_key.encode("utf-8"), date.encode("utf-8"), hashlib.sha256).digest()
    signing_key = hmac.new(signing_key, RTC_REGION.encode("utf-8"), hashlib.sha256).digest()
    signing_key = hmac.new(signing_key, RTC_SERVICE.encode("utf-8"), hashlib.sha256).digest()
    signing_key = hmac.new(signing_key, b"request", hashlib.sha256).digest()
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    headers["Authorization"] = (
        "HMAC-SHA256 "
        f"Credential={settings.access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )
    return headers


def _request(action: str, version: str, body: Dict[str, Any]) -> Dict[str, Any]:
    settings = _get_settings()
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    query = {"Action": action, "Version": version}
    headers = _sign_headers("POST", query, payload, session_token=settings.session_token)

    with httpx.Client(timeout=settings.request_timeout) as client:
        response = client.post(f"https://{RTC_HOST}", params=query, headers=headers, content=payload)
        try:
            data = response.json()
        except ValueError:
            data = None

        if data:
            error = data.get("ResponseMetadata", {}).get("Error")
            if error:
                code = error.get("Code") or "VolcRTCError"
                message = error.get("Message") or code
                raise RuntimeError(f"{code}: {message}")

        if response.is_error:
            body_preview = response.text.strip()
            message = f"HTTP {response.status_code}"
            if body_preview:
                message = f"{message}: {body_preview}"
            raise RuntimeError(message)

        if not data:
            raise RuntimeError("VolcRTC returned a response that could not be parsed")

        return data


def build_start_voice_chat_body(
    *,
    room_id: str,
    task_id: str,
    user_id: str,
    agent_user_id: str,
    tts_speaker: str,
) -> Dict[str, Any]:
    settings = _get_settings()
    system_messages = settings.system_messages if settings.allow_rtc_auto_response else [SILENT_REALTIME_PROMPT]
    return {
        "AppId": settings.app_id,
        "RoomId": room_id,
        "TaskId": task_id,
        "Config": {
            "ASRConfig": {
                "Provider": "volcano",
                "ProviderParams": {
                    "Mode": "bigmodel",
                    "StreamMode": settings.asr_stream_mode,
                },
                "VADConfig": {
                    "SilenceTime": 600,
                },
                "InterruptConfig": {},
            },
            "LLMConfig": {
                "Mode": settings.llm_mode,
                "ModelName": settings.llm_model,
                "SystemMessages": system_messages,
                "ThinkingType": "disabled",
                "VisionConfig": {
                    "SnapshotConfig": {},
                    "StorageConfig": {
                        "TosConfig": {},
                    },
                },
                "HistoryLength": settings.llm_history_length,
                "Temperature": settings.llm_temperature,
                "TopP": settings.llm_top_p,
                "MaxTokens": settings.llm_max_tokens,
            },
            "TTSConfig": {
                "Provider": "volcano_bidirection",
                "ProviderParams": {
                    "Credential": {
                        "ResourceId": settings.tts_resource_id,
                    },
                    "VolcanoTTSParameters": json.dumps(
                        {
                            "req_params": {
                                "speaker": tts_speaker,
                                "audio_params": {
                                    "speech_rate": 0,
                                    "loudness_rate": 0,
                                },
                                "additions": {
                                    "post_process": {
                                        "pitch": 0,
                                    }
                                },
                            }
                        },
                        ensure_ascii=False,
                    ),
                },
            },
            "InterruptMode": 0,
            "SubtitleConfig": {},
            "FunctionCallingConfig": {},
            "WebSearchAgentConfig": {},
            "MemoryConfig": {},
            "MusicAgentConfig": {},
        },
        "AgentConfig": {
            "TargetUserId": [user_id],
            "UserId": agent_user_id,
            "WelcomeMessage": settings.welcome_message,
            "Burst": {
                "Enable": False,
                "BufferSize": 0,
                "Interval": 0,
            },
            "VoicePrint": {
                "MetaList": None,
                "VoicePrintList": None,
            },
        },
    }


def start_voice_chat(body: Dict[str, Any]) -> Dict[str, Any]:
    settings = _get_settings()
    return _request("StartVoiceChat", settings.start_version, body)


def stop_voice_chat(app_id: str, room_id: str, task_id: str) -> Dict[str, Any]:
    settings = _get_settings()
    return _request(
        "StopVoiceChat",
        settings.stop_version,
        {
            "AppId": app_id,
            "RoomId": room_id,
            "TaskId": task_id,
        },
    )


def interrupt_voice_chat(app_id: str, room_id: str, user_id: str) -> Dict[str, Any]:
    settings = _get_settings()
    return _request(
        "UpdateVoiceChat",
        settings.update_version,
        {
            "AppId": app_id,
            "RoomId": room_id,
            "UserId": user_id,
            "Command": "interrupt",
        },
    )
