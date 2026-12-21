import asyncio
import json
import logging
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from . import auth, db, linking, worker
from .check import check, show
from .examples import add_examples
from .limits import limit, take, visitor
from .settings import GROQ_API_KEY, KAFKA_SERVERS, WORKER_INSIDE

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(db.create)
    await asyncio.to_thread(add_examples)
    job = None
    if not KAFKA_SERVERS:
        await asyncio.to_thread(worker.without_kafka)  # finish anything a crash left behind
    elif WORKER_INSIDE:
        job = asyncio.create_task(worker.run(60))
    yield
    if job:
        job.cancel()


app = FastAPI(title="Is This Job Real?", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")


class Message(BaseModel):
    text: str = Field(min_length=1, max_length=8000)
    sender: str = Field("", max_length=200)


class Account(BaseModel):
    name: str = Field(max_length=40)
    password: str = Field(max_length=200)


@app.get("/api/health")
def health():
    return {"ok": True, "ai": bool(GROQ_API_KEY), "kafka": bool(KAFKA_SERVERS)}


@app.post("/api/check")
async def run_check(message: Message, request: Request):
    await asyncio.to_thread(limit, f"check:{visitor(request)}", 12, 120)
    await asyncio.to_thread(limit, "check:all", 300, 60, "A lot of people are checking messages right now. Please try again in a minute.")
    # Groq's free plan has a daily limit. When it's used up, the rules and lookups still answer.
    ai = bool(GROQ_API_KEY) and await asyncio.to_thread(take, f"ai:{visitor(request)}", 8, 3600) and await asyncio.to_thread(take, "ai:all", 90, 86400)
    result = await check(message.text, message.sender, use_ai=ai)
    if not ai:
        result.missing.insert(0, "The AI reader is off right now, so only the fixed rules read the wording.")
    return show(result)


@app.post("/api/reports")
async def report(message: Message, background: BackgroundTasks, user=Depends(auth.user)):
    await asyncio.to_thread(limit, f"report:{user.id}", 10, 3600, "You can report 10 messages an hour. Thanks for helping!")
    result = await check(message.text, message.sender, use_ai=False, look=False)
    if len(result.found.text.split()) < 8:
        raise HTTPException(422, "Paste the whole message, so we can recognise it when it reaches someone else.")
    report_id, new = await asyncio.to_thread(linking.save_report, message.text, message.sender, result.kind, user.id)
    if KAFKA_SERVERS:
        worker.nudge.set()
    else:
        background.add_task(worker.without_kafka)
    return {"id": report_id, "new": new}


@app.get("/api/web")
def web():
    return linking.web()


_watchers: set[asyncio.Queue] = set()
_looking: asyncio.Task | None = None


def _state() -> str:
    r = db.reports.c
    with db.transaction() as c:
        return json.dumps(list(c.execute(select(func.count(r.campaign), func.count(r.campaign.distinct()), func.max(r.created))).one()))


async def _look_for_changes():
    """One small question to the database every 2 seconds, and only while somebody has the map open."""
    last = None
    while _watchers:
        try:
            now = await asyncio.to_thread(_state)
            if last and now != last:
                news = json.dumps(await asyncio.to_thread(linking.web))
                for q in _watchers:
                    if not q.full():
                        q.put_nowait(news)
            last = now
        except Exception:
            logging.exception("Couldn't look for new reports")
        await asyncio.sleep(2)


@app.get("/api/web/live")
async def live(request: Request):
    global _looking
    if len(_watchers) >= 300:
        raise HTTPException(503, "Too many people are watching.")
    q: asyncio.Queue = asyncio.Queue(maxsize=3)

    async def events():
        global _looking
        _watchers.add(q)
        if not _looking or _looking.done():
            _looking = asyncio.create_task(_look_for_changes())
        try:
            yield ": hello\n\n"
            while not await request.is_disconnected():
                try:
                    yield f"data: {await asyncio.wait_for(q.get(), 15)}\n\n"
                except TimeoutError:
                    yield ": still here\n\n"
        finally:
            _watchers.discard(q)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"})


@app.post("/api/join")
def join(account: Account, request: Request, response: Response):
    limit(f"join:{visitor(request)}", 5, 3600, "Too many new accounts from here. Please try again later.")
    auth.sign_in(auth.join(account.name, account.password), response)
    return {"name": account.name.lower()}


@app.post("/api/login")
def login(account: Account, request: Request, response: Response):
    slow = "Too many tries. Please wait a few minutes."
    limit(f"login:{visitor(request)}", 10, 600, slow)
    limit(f"login:name:{linking._key('name', account.name.lower())[:32]}", 10, 600, slow)
    auth.sign_in(auth.check_password(account.name, account.password), response)
    return {"name": account.name.lower()}


@app.post("/api/logout")
def logout(response: Response, session: str | None = Cookie(None)):
    auth.sign_out(session, response)
    return {"ok": True}


@app.get("/api/me")
def me(user=Depends(auth.maybe_user)):
    if not user:
        return {"name": None, "reports": 0}
    with db.transaction() as c:
        return {"name": user.name, "reports": c.execute(select(func.count()).select_from(db.reports).where(db.reports.c.user_id == user.id)).scalar()}


@app.delete("/api/me")
def delete_me(response: Response, user=Depends(auth.user)):
    with db.transaction() as c:
        mine = list(c.execute(select(db.reports.c.id).where(db.reports.c.user_id == user.id)).scalars())
    if mine:
        linking.forget(mine)
    with db.transaction() as c:
        c.execute(delete(db.users).where(db.users.c.id == user.id))
    response.delete_cookie(auth.COOKIE, path="/api")
    return {"ok": True}
