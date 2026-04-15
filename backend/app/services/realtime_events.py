import queue
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Optional


MAX_STORED_EVENTS = 200


@dataclass
class SessionRuntimeState:
    last_sequence: int = 0
    listeners: set[queue.Queue] = field(default_factory=set)
    history: list[dict[str, Any]] = field(default_factory=list)
    last_expression_frame: dict[str, float] = field(default_factory=dict)
    ingest_dedupe: dict[str, float] = field(default_factory=dict)
    reset_timer: Optional[threading.Timer] = None
    state_timer: Optional[threading.Timer] = None


class RealtimeEventBroker:
    def __init__(self) -> None:
        self._states: Dict[str, SessionRuntimeState] = {}
        self._lock = threading.RLock()

    def _ensure_state(self, session_id: str) -> SessionRuntimeState:
        if session_id not in self._states:
            self._states[session_id] = SessionRuntimeState()
        return self._states[session_id]

    def publish(self, session_id: str, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            state = self._ensure_state(session_id)
            state.last_sequence += 1
            event = {
                "sequence": state.last_sequence,
                "timestamp": time.time(),
                "type": event_type,
                "payload": payload,
            }
            state.history.append(event)
            if len(state.history) > MAX_STORED_EVENTS:
                state.history = state.history[-MAX_STORED_EVENTS:]
            listeners = list(state.listeners)

        for listener in listeners:
            try:
                listener.put_nowait(event)
            except queue.Full:
                continue
        return event

    def subscribe(self, session_id: str, after_sequence: int = 0) -> queue.Queue:
        listener: queue.Queue = queue.Queue()
        with self._lock:
            state = self._ensure_state(session_id)
            for event in state.history:
                if event["sequence"] > after_sequence:
                    listener.put_nowait(event)
            state.listeners.add(listener)
        return listener

    def unsubscribe(self, session_id: str, listener: queue.Queue) -> None:
        with self._lock:
            state = self._states.get(session_id)
            if not state:
                return
            state.listeners.discard(listener)

    def close_session(self, session_id: str) -> None:
        with self._lock:
            state = self._states.pop(session_id, None)
        if not state:
            return
        if state.reset_timer:
            state.reset_timer.cancel()
        if state.state_timer:
            state.state_timer.cancel()
        close_event = {
            "type": "close",
            "sequence": state.last_sequence,
            "timestamp": time.time(),
            "payload": {},
        }
        for listener in list(state.listeners):
            try:
                listener.put_nowait(close_event)
            except queue.Full:
                continue

    def remember_ingest_key(self, session_id: str, dedupe_key: str, ttl_seconds: float = 5.0) -> bool:
        now = time.monotonic()
        with self._lock:
            state = self._ensure_state(session_id)
            expired = [key for key, expires_at in state.ingest_dedupe.items() if expires_at <= now]
            for key in expired:
                state.ingest_dedupe.pop(key, None)
            if dedupe_key in state.ingest_dedupe:
                return True
            state.ingest_dedupe[dedupe_key] = now + ttl_seconds
            return False

    def get_last_sequence(self, session_id: str) -> int:
        with self._lock:
            return self._ensure_state(session_id).last_sequence

    def set_last_expression_frame(self, session_id: str, frame: dict[str, float]) -> None:
        with self._lock:
            self._ensure_state(session_id).last_expression_frame = dict(frame)

    def get_last_expression_frame(self, session_id: str) -> dict[str, float]:
        with self._lock:
            return dict(self._ensure_state(session_id).last_expression_frame)

    def schedule_reset(self, session_id: str, delay_seconds: float, callback) -> None:
        with self._lock:
            state = self._ensure_state(session_id)
            if state.reset_timer:
                state.reset_timer.cancel()
            state.reset_timer = threading.Timer(delay_seconds, callback)
            state.reset_timer.daemon = True
            state.reset_timer.start()

    def schedule_state_finish(self, session_id: str, delay_seconds: float, callback) -> None:
        with self._lock:
            state = self._ensure_state(session_id)
            if state.state_timer:
                state.state_timer.cancel()
            state.state_timer = threading.Timer(delay_seconds, callback)
            state.state_timer.daemon = True
            state.state_timer.start()

    def clear_timers(self, session_id: str) -> None:
        with self._lock:
            state = self._ensure_state(session_id)
            if state.reset_timer:
                state.reset_timer.cancel()
                state.reset_timer = None
            if state.state_timer:
                state.state_timer.cancel()
                state.state_timer = None


event_broker = RealtimeEventBroker()

