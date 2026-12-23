"""Twenty students ask for a seat in the same group at the same moment. Only its free seats may be given.

    uv run python -m labs.rush
"""
import asyncio
import random
from collections import Counter

import httpx

from labs.helpers import API, new_key

STUDENTS = 20
GROUP = "UX-1"  # a small group: 3 seats


async def main() -> None:
    async with httpx.AsyncClient(base_url=API, timeout=30) as client:
        groups = [g for c in (await client.get("/courses")).json()
                  for g in (await client.get(f"/courses/{c['id']}/groups")).json()]
        free = next(g["free_seats"] for g in groups if g["group"] == GROUP)
        prefix = f"010{random.randrange(1000000):06d}"
        codes = await asyncio.gather(*(
            client.post("/enrollments", headers={"Idempotency-Key": new_key()},
                        json={"group": GROUP, "student_name": f"Lab Student {n}", "phone": f"{prefix}{n:02d}"})
            for n in range(STUDENTS)))
    counts = Counter(r.status_code for r in codes)
    print(f"{GROUP}: {free} free seats, {STUDENTS} requests -> {dict(counts)}")
    print("PASS" if counts[201] == min(free, STUDENTS) and counts[409] == STUDENTS - counts[201] else "FAIL")


if __name__ == "__main__":
    asyncio.run(main())
