import os
from copy import deepcopy
from typing import Any, Dict, List, Optional


SERVICE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(SERVICE_DIR, "..", "..", ".."))
FRONTEND_STATIC_DIR = os.path.join(PROJECT_ROOT, "frontend", "static")

LIVE2D_CORE_DIR = os.path.join(FRONTEND_STATIC_DIR, "live2d-core")
LIVE2D_MODEL_DIR = os.path.join(FRONTEND_STATIC_DIR, "live2d-model")


def _param(description: str, min_value: float, max_value: float, default: float = 0) -> Dict[str, Any]:
    return {
        "description": description,
        "min": min_value,
        "max": max_value,
        "default": default,
    }


COMMON_PARAMETER_ALIASES = {
    "eyeOpenL": ["ParamEyeLOpen"],
    "eyeOpenR": ["ParamEyeROpen"],
    "eyeSmileL": ["ParamEyeLSmile"],
    "eyeSmileR": ["ParamEyeRSmile"],
    "eyeBallX": ["ParamEyeBallX"],
    "eyeBallY": ["ParamEyeBallY"],
    "browLY": ["ParamBrowLY"],
    "browRY": ["ParamBrowRY"],
    "browLForm": ["ParamBrowLForm"],
    "browRForm": ["ParamBrowRForm"],
    "mouthOpen": ["ParamMouthOpenY"],
    "mouthForm": ["ParamMouthForm"],
    "cheek": ["ParamCheek"],
    "angleX": ["ParamAngleX"],
    "angleY": ["ParamAngleY"],
    "angleZ": ["ParamAngleZ"],
    "bodyAngleX": ["ParamBodyAngleX"],
    "bodyAngleY": ["ParamBodyAngleY"],
    "bodyAngleZ": ["ParamBodyAngleZ"],
    "breath": ["ParamBreath"],
}


def _common_supported_parameters() -> Dict[str, Dict[str, Any]]:
    return {
        "ParamEyeLOpen": _param("Left eye openness", 0, 1, 1),
        "ParamEyeROpen": _param("Right eye openness", 0, 1, 1),
        "ParamEyeBallX": _param("Eyeball X", -1, 1, 0),
        "ParamEyeBallY": _param("Eyeball Y", -1, 1, 0),
        "ParamBrowLY": _param("Left brow height", -1, 1, 0),
        "ParamBrowRY": _param("Right brow height", -1, 1, 0),
        "ParamMouthForm": _param("Mouth shape", -1, 1, 0),
        "ParamMouthOpenY": _param("Mouth openness", 0, 1, 0),
        "ParamAngleX": _param("Head angle X", -30, 30, 0),
        "ParamAngleY": _param("Head angle Y", -30, 30, 0),
        "ParamAngleZ": _param("Head angle Z", -30, 30, 0),
        "ParamBodyAngleX": _param("Body angle X", -10, 10, 0),
        "ParamBodyAngleY": _param("Body angle Y", -10, 10, 0),
        "ParamBodyAngleZ": _param("Body angle Z", -10, 10, 0),
        "ParamBreath": _param("Breathing", 0, 1, 0),
    }


PROFILE_ORDER = ("hiyori",)

PROFILE_PRESETS: Dict[str, Dict[str, Any]] = {
    "hiyori": {
        "id": "hiyori",
        "name": "Hiyori",
        "description": "A lively and polite default demonstration character.",
        "cover_url": "/live2d-model/hiyori_free_t08/icon.jpg",
        "model_url": "/live2d-model/hiyori_free_t08/hiyori_free_t08.model3.json",
        "texture_url": "/live2d-model/hiyori_free_t08/hiyori_free_t08.2048/texture_00.png",
        "system_prompt": (
            "You are Hiyori. Respond naturally, politely, and concisely. "
            "Keep every reply suitable for spoken playback."
        ),
        "avatar_config": {
            "live2d": {
                "emotion_map": {
                    "neutral": "neutral",
                    "happy": "happy",
                    "joy": "happy",
                    "sad": "sad",
                    "angry": "angry",
                    "shy": "shy",
                    "surprised": "surprised",
                    "thinking": "neutral",
                },
                "action_map": {
                    "idle": "Idle",
                    "tapbody": "TapBody",
                    "shake": "Shake",
                    "m05": "m05",
                    "m06": "m06",
                    "m07": "m07",
                },
                "lip_sync": {
                    "mode": "webaudio",
                    "mouth_open_param": "ParamMouthOpenY",
                    "gain": 1.6,
                    "smoothing": 0.72,
                },
                "supported_parameters": {
                    **_common_supported_parameters(),
                    "ParamCheek": _param("Cheek blush", 0, 1, 0),
                },
                "parameter_aliases": COMMON_PARAMETER_ALIASES,
            },
            "expression_planner": {
                "tick_ms": 1800,
                "exclude_params": ["ParamMouthOpenY"],
                "reset_delay_ms": 1400,
            },
            "rtc": {
                "enabled": True,
                "tts_speaker": "ICL_zh_female_qiuling_v1_tob",
            },
        },
    },
}


def get_avatar_profile(profile_id: str) -> Optional[Dict[str, Any]]:
    profile = PROFILE_PRESETS.get(profile_id)
    return deepcopy(profile) if profile else None


def list_avatar_profiles() -> List[Dict[str, Any]]:
    return [deepcopy(PROFILE_PRESETS[profile_id]) for profile_id in PROFILE_ORDER if profile_id in PROFILE_PRESETS]
