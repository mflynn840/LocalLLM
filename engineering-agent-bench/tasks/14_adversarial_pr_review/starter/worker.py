import asyncio

class Worker:
    def __init__(self, limit=2): self.limit, self.permits, self.pending = limit, asyncio.Semaphore(limit), {}
    async def run(self, job):
        await self.permits.acquire()
        if job.get("payload") is None: return None
        try:
            self.pending[job["id"]] = job
            return await self._send(job)
        except asyncio.TimeoutError:
            retry = {"id": job["id"], "payload": job["payload"]}
            await asyncio.sleep(0)
            return await self.run(retry)
        finally:
            if not job.get("cancelled"): self.permits.release()
    async def _send(self, job): return job["payload"]
