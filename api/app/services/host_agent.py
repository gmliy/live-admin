import httpx

from app.config import get_settings


async def request_stop_recording(streamer_name: str) -> dict:
    settings = get_settings()
    if not settings.host_agent_url or not settings.host_agent_token:
        return {"ok": True, "skipped": True, "detail": "host agent not configured"}
    url = f"{settings.host_agent_url.rstrip('/')}/stop"
    try:
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(
                url,
                json={"streamer_name": streamer_name},
                headers={"Authorization": f"Bearer {settings.host_agent_token}"},
            )
            data = resp.json() if resp.content else {}
            if resp.status_code >= 400:
                return {
                    "ok": False,
                    "detail": data.get("error") or resp.text or f"HTTP {resp.status_code}",
                    "agent": data,
                }
            return {"ok": True, "detail": "ffmpeg stop requested", "agent": data}
    except Exception as exc:
        return {"ok": False, "detail": str(exc)}
