from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass
from typing import Any


EMOTION_PRESETS = {
    "neutral": {
        "eyeOpenL": 0.95,
        "eyeOpenR": 0.95,
        "mouthForm": 0.1,
        "browLY": 0.0,
        "browRY": 0.0,
        "angleX": 0.0,
        "angleY": 0.0,
        "angleZ": 0.0,
        "bodyAngleX": 0.0,
    },
    "happy": {
        "eyeOpenL": 0.88,
        "eyeOpenR": 0.88,
        "eyeSmileL": 0.55,
        "eyeSmileR": 0.55,
        "mouthForm": 0.7,
        "browLY": 0.2,
        "browRY": 0.2,
        "angleX": 5,
        "angleY": -2,
        "bodyAngleX": 2,
    },
    "sad": {
        "eyeOpenL": 0.7,
        "eyeOpenR": 0.7,
        "mouthForm": -0.55,
        "browLY": -0.45,
        "browRY": -0.45,
        "angleY": 5,
        "angleZ": -3,
    },
    "angry": {
        "eyeOpenL": 0.82,
        "eyeOpenR": 0.82,
        "mouthForm": -0.35,
        "browLY": -0.7,
        "browRY": -0.7,
        "angleX": 8,
        "angleY": -3,
        "bodyAngleX": 3,
    },
    "shy": {
        "eyeOpenL": 0.76,
        "eyeOpenR": 0.76,
        "eyeSmileL": 0.18,
        "eyeSmileR": 0.18,
        "mouthForm": 0.28,
        "cheek": 0.55,
        "browLY": 0.12,
        "browRY": 0.12,
        "angleZ": -5,
    },
    "surprised": {
        "eyeOpenL": 1.0,
        "eyeOpenR": 1.0,
        "mouthForm": 0.05,
        "browLY": 0.72,
        "browRY": 0.72,
        "angleX": -2,
        "angleY": 2,
    },
    "thinking": {
        "eyeOpenL": 0.84,
        "eyeOpenR": 0.84,
        "eyeBallX": 0.35,
        "eyeBallY": 0.15,
        "mouthForm": -0.05,
        "browLY": 0.18,
        "browRY": -0.08,
        "angleZ": 4,
    },
}


@dataclass
class PlannedExpression:
    parameters: dict[str, float]
    duration: int
    emotion: str
    action: str


class ExpressionPlanner:
    def infer_emotion(self, text: str, state: str = "speaking") -> str:
        lowered = (text or "").lower()
        if not lowered.strip():
            return "neutral"

        keyword_groups = {
            "angry": ["生气", "愤怒", "讨厌", "气死", "angry", "annoy", "怒"],
            "sad": ["难过", "伤心", "遗憾", "抱歉", "sad", "sorry", "哭"],
            "happy": ["开心", "高兴", "喜欢", "太棒", "happy", "great", "love"],
            "shy": ["害羞", "脸红", "不好意思", "shy", "blush"],
            "surprised": ["惊讶", "居然", "真的吗", "surprise", "wow", "哇"],
            "thinking": ["让我想想", "我想想", "分析", "thinking", "consider", "先看看"],
        }
        for emotion, keywords in keyword_groups.items():
            if any(keyword in lowered for keyword in keywords):
                return emotion

        if state == "thinking":
            return "thinking"
        return "neutral"

    def _hash_variation(self, text: str) -> float:
        digest = hashlib.sha256((text or "").encode("utf-8")).hexdigest()
        return (int(digest[:8], 16) % 1000) / 1000

    def _resolve_param_id(self, alias: str, avatar_config: dict[str, Any]) -> str | None:
        live2d_config = avatar_config.get("live2d", {})
        supported_parameters = live2d_config.get("supported_parameters", {})
        aliases = live2d_config.get("parameter_aliases", {})
        candidate_ids = aliases.get(alias, [alias])
        for candidate in candidate_ids:
            if candidate in supported_parameters:
                return candidate
        return None

    def _clamp_parameter(self, param_id: str, value: float, avatar_config: dict[str, Any]) -> float | None:
        supported_parameters = avatar_config.get("live2d", {}).get("supported_parameters", {})
        definition = supported_parameters.get(param_id)
        if not definition:
            return None
        min_value = float(definition.get("min", -30))
        max_value = float(definition.get("max", 30))
        return max(min_value, min(max_value, value))

    def build_reset_frame(self, avatar_config: dict[str, Any]) -> PlannedExpression:
        parameters: dict[str, float] = {}
        live2d_config = avatar_config.get("live2d", {})
        supported_parameters = live2d_config.get("supported_parameters", {})
        excluded = set(avatar_config.get("expression_planner", {}).get("exclude_params", []))

        for param_id, definition in supported_parameters.items():
            if param_id in excluded:
                continue
            parameters[param_id] = float(definition.get("default", 0))

        neutral_map = live2d_config.get("emotion_map", {})
        return PlannedExpression(
            parameters=parameters,
            duration=700,
            emotion="neutral",
            action=neutral_map.get("neutral", "idle"),
        )

    def plan(
        self,
        text: str,
        avatar_config: dict[str, Any],
        previous_frame: dict[str, float] | None = None,
        state: str = "speaking",
    ) -> PlannedExpression:
        previous_frame = previous_frame or {}
        emotion = self.infer_emotion(text, state)
        preset = dict(EMOTION_PRESETS.get(emotion, EMOTION_PRESETS["neutral"]))

        punctuation_boost = min(1.0, (text.count("!") + text.count("！") + text.count("?") + text.count("？")) / 3)
        variation = self._hash_variation(text)

        preset["angleX"] = preset.get("angleX", 0) + (variation - 0.5) * 6
        preset["angleY"] = preset.get("angleY", 0) + punctuation_boost * -2
        preset["bodyAngleX"] = preset.get("bodyAngleX", 0) + math.sin(len(text) or 1) * 1.5
        preset["breath"] = 0.35 + (variation * 0.25)

        live2d_config = avatar_config.get("live2d", {})
        excluded = set(avatar_config.get("expression_planner", {}).get("exclude_params", []))
        parameters: dict[str, float] = {}

        for alias, value in preset.items():
            param_id = self._resolve_param_id(alias, avatar_config)
            if not param_id or param_id in excluded:
                continue
            clamped = self._clamp_parameter(param_id, value, avatar_config)
            if clamped is None:
                continue
            parameters[param_id] = clamped

        for param_id, definition in live2d_config.get("supported_parameters", {}).items():
            if param_id in excluded or param_id in parameters:
                continue
            if re.search(r"mouthopen|jawopen", param_id, flags=re.I):
                continue
            default_value = float(definition.get("default", 0))
            prior_value = previous_frame.get(param_id, default_value)
            if abs(prior_value - default_value) > 0.01:
                parameters[param_id] = default_value

        emotion_map = live2d_config.get("emotion_map", {})
        action_map = live2d_config.get("action_map", {})
        action = action_map.get(emotion, emotion_map.get(emotion, action_map.get("idle", "idle")))
        duration = 600 if state == "speaking" else 800

        return PlannedExpression(
            parameters=parameters,
            duration=duration,
            emotion=emotion,
            action=action,
        )
