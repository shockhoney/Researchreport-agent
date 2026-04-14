from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from app.config import Settings

try:
    import redis
    from redis.exceptions import RedisError
except ModuleNotFoundError:  # pragma: no cover - optional dependency path
    redis = None

    class RedisError(Exception):
        pass

Redis = redis.Redis if redis is not None else None


class StatusCacheService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        self._disabled = redis is None

    def read_snapshot(self, job_id: str) -> dict[str, Any] | None:
        client = self._get_client()
        if client is None:
            return None

        try:
            raw = client.get(self._state_key(job_id))
        except RedisError:
            self._disable_client()
            return None

        if not raw:
            return None
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return None
        return payload if isinstance(payload, dict) else None

    def write_snapshot(self, job_id: str, snapshot: dict[str, Any]) -> None:
        client = self._get_client()
        if client is None:
            return

        try:
            client.set(
                self._state_key(job_id),
                json.dumps(snapshot, ensure_ascii=False),
                ex=self.settings.redis_status_ttl_seconds,
            )
        except RedisError:
            self._disable_client()

    def load(self, job_id: str) -> dict[str, Any] | None:
        return self.read_snapshot(job_id)

    def store(self, job_id: str, snapshot: dict[str, Any]) -> None:
        self.write_snapshot(job_id, snapshot)

    def clear(self, job_id: str) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            client.delete(self._state_key(job_id))
            client.delete(self._events_key(job_id))
            client.delete(self._lock_key(job_id))
        except RedisError:
            self._disable_client()

    def append_event(self, job_id: str, *, event_name: str, payload: dict[str, Any]) -> None:
        client = self._get_client()
        if client is None:
            return

        record = json.dumps(
            {
                "id": str(uuid4()),
                "event": event_name,
                "payload": payload,
            },
            ensure_ascii=False,
        )
        try:
            client.rpush(self._events_key(job_id), record)
            client.ltrim(self._events_key(job_id), -self.settings.redis_event_buffer_size, -1)
            client.expire(self._events_key(job_id), self.settings.redis_status_ttl_seconds)
        except RedisError:
            self._disable_client()

    def read_events(self, job_id: str, *, after_event_id: str | None = None) -> list[dict[str, Any]]:
        client = self._get_client()
        if client is None:
            return []

        try:
            raw_items = client.lrange(self._events_key(job_id), 0, -1)
        except RedisError:
            self._disable_client()
            return []

        events: list[dict[str, Any]] = []
        started = after_event_id is None
        for raw_item in raw_items:
            try:
                item = json.loads(raw_item)
            except json.JSONDecodeError:
                continue
            if not isinstance(item, dict):
                continue
            event_id = str(item.get("id") or "").strip()
            if not started:
                if event_id == after_event_id:
                    started = True
                continue
            elif after_event_id is not None and event_id == after_event_id:
                continue
            events.append(item)
        return events

    def acquire_run_lock(self, job_id: str, owner_token: str) -> bool:
        client = self._get_client()
        if client is None:
            return True

        try:
            existing = client.get(self._lock_key(job_id))
            if existing == owner_token:
                return True
            acquired = client.set(
                self._lock_key(job_id),
                owner_token,
                nx=True,
                ex=self.settings.redis_run_lock_ttl_seconds,
            )
            return bool(acquired)
        except RedisError:
            self._disable_client()
            return True

    def release_run_lock(self, job_id: str, owner_token: str) -> None:
        client = self._get_client()
        if client is None:
            return
        try:
            existing = client.get(self._lock_key(job_id))
            if existing == owner_token:
                client.delete(self._lock_key(job_id))
        except RedisError:
            self._disable_client()

    def _get_client(self):
        if self._disabled:
            return None
        if self._client is not None:
            return self._client

        try:
            client = redis.Redis.from_url(
                self.settings.redis_url,
                decode_responses=True,
            )
            if hasattr(client, "ping"):
                client.ping()
        except Exception:
            self._disable_client()
            return None

        self._client = client
        return self._client

    def _disable_client(self) -> None:
        self._disabled = True
        self._client = None

    @staticmethod
    def _state_key(job_id: str) -> str:
        return f"research-worker:job:{job_id}:state"

    @staticmethod
    def _events_key(job_id: str) -> str:
        return f"research-worker:job:{job_id}:events"

    @staticmethod
    def _lock_key(job_id: str) -> str:
        return f"research-worker:job:{job_id}:lock"
