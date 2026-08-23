#!/usr/bin/env python3
"""Mock auth server for testing the load tester."""
from aiohttp import web
import random
import asyncio

async def handle_register(request):
    """شبیه‌سازی endpoint ثبت‌نام با تاخیر تصادفی."""
    data = await request.json()

    # شبیه‌سازی processing time
    await asyncio.sleep(random.uniform(0.01, 0.1))

    # ۵٪ شانس خطا (شبیه‌سازی duplicate username و غیره)
    if random.random() < 0.05:
        return web.json_response(
            {"error": "username_taken", "message": "Username already exists"},
            status=409
        )

    return web.json_response(
        {"status": "created", "user_id": random.randint(1000, 99999)},
        status=201
    )

app = web.Application()
app.router.add_post("/api/register", handle_register)

if __name__ == "__main__":
    print("Mock auth server running on http://localhost:8080")
    web.run_app(app, host="0.0.0.0", port=8080, print=None)
    print("Server started on :8080")
