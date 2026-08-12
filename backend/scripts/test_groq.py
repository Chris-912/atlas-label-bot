import asyncio

import httpx

from app.config import settings


async def main() -> None:
    print("provider:", settings.ai_provider)
    print("model:", settings.effective_ai_model)
    print("url:", settings.effective_ai_base_url)
    payload = {
        "model": settings.effective_ai_model,
        "messages": [{"role": "user", "content": 'Reply JSON only: {"ok": true}'}],
        "response_format": {"type": "json_object"},
        "max_tokens": 100,
    }
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(
            f"{settings.effective_ai_base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {settings.ai_api_key}"},
            json=payload,
        )
        print("status:", r.status_code)
        print(r.text[:500])


asyncio.run(main())
