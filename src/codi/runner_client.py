"""Send only a privacy-filtered file snapshot to the separate runner."""

import asyncio
import base64
import time
import uuid

import httpx


def run_snapshot(directory, url, token, target=".", framework="pytest", control=None):
    if not url or not token:
        raise ValueError("Start Codi with ./scripts/start.sh to enable verification")
    payload = {
        "job_id": uuid.uuid4().hex,
        "target": target,
        "framework": framework,
        "files": {
            str(p.relative_to(directory)): base64.b64encode(p.read_bytes()).decode()
            for p in directory.rglob("*")
            if p.is_file()
        },
    }

    async def request():
        headers = {"Authorization": "Bearer " + token}
        async with httpx.AsyncClient(timeout=55, trust_env=False) as client:
            deadline = time.monotonic() + 30
            available = False
            while time.monotonic() < deadline:
                if control:
                    control.check()
                try:
                    ready = await client.get(url + "/health", timeout=1)
                    if ready.status_code == 200:
                        available = True
                        break
                except httpx.HTTPError:
                    pass
                await asyncio.sleep(0.2)
            if not available:
                raise RuntimeError("Test runner unavailable; check docker compose logs runner")
            task = asyncio.create_task(client.post(url + "/run", headers=headers, json=payload))
            try:
                while not task.done():
                    if control:
                        control.check()
                    await asyncio.wait({task}, timeout=0.1)
                response = await task
                response.raise_for_status()
                return response.json()
            finally:
                if not task.done():
                    try:
                        await client.post(url + "/cancel/" + payload["job_id"], headers=headers, timeout=3)
                    except httpx.HTTPError:
                        pass
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass

    return asyncio.run(request())
