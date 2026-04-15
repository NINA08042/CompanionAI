from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .expression_planner import ExpressionPlanner


FRAME_INTERVAL_MS = 1800
MAX_PLAN_FRAMES = 6


@dataclass
class SoulLinkFrame:
    frame_index: int
    frame_count: int
    start_ms: int
    duration: int
    emotion: str
    action: str
    parameters: dict[str, float]


@dataclass
class SoulLinkTurnPlan:
    initial_frame: SoulLinkFrame
    motion_frames: list[SoulLinkFrame]


class SoulLinkMotionPlanner:
    def __init__(self) -> None:
        self._fallback = ExpressionPlanner()

    def plan_turn(
        self,
        *,
        text: str,
        avatar_config: dict[str, Any],
        previous_frame: dict[str, float] | None = None,
        state: str = "speaking",
    ) -> SoulLinkTurnPlan:
        previous_frame = previous_frame or {}
        initial = self._fallback.plan(text, avatar_config, previous_frame=previous_frame, state=state)
        initial_frame = SoulLinkFrame(
            frame_index=0,
            frame_count=1,
            start_ms=0,
            duration=initial.duration,
            emotion=initial.emotion,
            action=initial.action,
            parameters=initial.parameters,
        )
        motion_frames = self._build_motion_frames(
            text=text,
            avatar_config=avatar_config,
            previous_frame=initial.parameters,
        )
        return SoulLinkTurnPlan(initial_frame=initial_frame, motion_frames=motion_frames)

    def build_reset_frame(self, avatar_config: dict[str, Any]) -> SoulLinkFrame:
        reset = self._fallback.build_reset_frame(avatar_config)
        return SoulLinkFrame(
            frame_index=0,
            frame_count=1,
            start_ms=0,
            duration=reset.duration,
            emotion=reset.emotion,
            action=reset.action,
            parameters=reset.parameters,
        )

    def _build_motion_frames(
        self,
        *,
        text: str,
        avatar_config: dict[str, Any],
        previous_frame: dict[str, float],
    ) -> list[SoulLinkFrame]:
        frame_count = max(1, min(MAX_PLAN_FRAMES, max(1, len((text or "").strip()) // 18)))
        frames: list[SoulLinkFrame] = []
        next_previous = dict(previous_frame)
        for index in range(frame_count):
            seed_text = f"{text}#{index}"
            planned = self._fallback.plan(seed_text, avatar_config, previous_frame=next_previous, state="speaking")
            frames.append(
                SoulLinkFrame(
                    frame_index=index,
                    frame_count=frame_count,
                    start_ms=index * FRAME_INTERVAL_MS,
                    duration=1400,
                    emotion=planned.emotion,
                    action=planned.action,
                    parameters=planned.parameters,
                )
            )
            next_previous = planned.parameters
        return frames
