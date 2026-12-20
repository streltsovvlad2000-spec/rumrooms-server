import json
import os
import random
from aiohttp import web

MAX_PLAYERS = 4

lobbies = {}
next_id = 1


async def home(request):
    return web.Response(text="RumRooms server is running. Lobbies: " + str(len(lobbies)))


def clean_name(name):
    name = str(name).strip()[:16]
    return name if name else "Player"


def clean_code(code):
    return str(code).strip().upper()[:8]


def free_skin(lobby):
    used = [p["skin"] for p in lobby["players"].values()]
    free = [s for s in range(MAX_PLAYERS) if s not in used]
    return random.choice(free)


def lobby_info(code):
    lobby = lobbies[code]
    players = []
    for pid, p in lobby["players"].items():
        players.append({"id": pid, "name": p["name"], "host": pid == lobby["host"], "skin": p["skin"]})
    return {"t": "lobby", "code": code, "players": players}


async def send(ws, data):
    try:
        await ws.send_str(json.dumps(data))
    except Exception:
        pass


async def broadcast(code, data, skip=None):
    lobby = lobbies.get(code)
    if lobby is None:
        return
    for pid, p in list(lobby["players"].items()):
        if pid != skip:
            await send(p["ws"], data)


async def leave(state):
    code = state.get("code")
    state["code"] = None
    if code is None or code not in lobbies:
        return
    lobby = lobbies[code]
    lobby["players"].pop(state["id"], None)
    if state["id"] == lobby["host"] or not lobby["players"]:
        await broadcast(code, {"t": "closed"})
        lobbies.pop(code, None)
    else:
        await broadcast(code, lobby_info(code))


async def do_create(state, msg):
    code = clean_code(msg.get("code", ""))
    if len(code) < 4 or code in lobbies:
        await send(state["ws"], {"t": "error", "msg": "That lobby ID is not available"})
        return
    await leave(state)
    state["name"] = clean_name(msg.get("name", ""))
    state["skin"] = random.randrange(MAX_PLAYERS)
    lobbies[code] = {"host": state["id"], "started": False, "players": {state["id"]: state}}
    state["code"] = code
    await send(state["ws"], lobby_info(code))


async def do_join(state, msg):
    code = clean_code(msg.get("code", ""))
    lobby = lobbies.get(code)
    if lobby is None:
        await send(state["ws"], {"t": "error", "msg": "Lobby not found"})
        return
    if lobby["started"]:
        await send(state["ws"], {"t": "error", "msg": "The game has already started"})
        return
    if len(lobby["players"]) >= MAX_PLAYERS:
        await send(state["ws"], {"t": "error", "msg": "The lobby is full"})
        return
    await leave(state)
    if code not in lobbies:
        await send(state["ws"], {"t": "error", "msg": "Lobby not found"})
        return
    state["name"] = clean_name(msg.get("name", ""))
    state["skin"] = free_skin(lobby)
    lobby["players"][state["id"]] = state
    state["code"] = code
    await broadcast(code, lobby_info(code))


async def do_start(state, msg):
    lobby = lobbies.get(state.get("code"))
    if lobby is None or lobby["host"] != state["id"] or lobby["started"]:
        return
    lobby["started"] = True
    await broadcast(state["code"], {"t": "start", "diff": msg.get("diff", 1), "admin": msg.get("admin", 0)})


async def do_relay(state, msg):
    code = state.get("code")
    if code is None:
        return
    await broadcast(code, {"t": "relay", "from": state["id"], "data": msg.get("data")}, skip=state["id"])


async def do_leave(state, msg):
    await leave(state)


HANDLERS = {"create": do_create, "join": do_join, "start": do_start, "relay": do_relay, "leave": do_leave}


async def handle(state, text):
    try:
        msg = json.loads(text)
    except ValueError:
        return
    if not isinstance(msg, dict):
        return
    fn = HANDLERS.get(msg.get("t"))
    if fn is not None:
        await fn(state, msg)


async def ws_handler(request):
    global next_id
    ws = web.WebSocketResponse(heartbeat=20)
    await ws.prepare(request)
    state = {"ws": ws, "id": next_id, "name": "Player", "code": None, "skin": 0}
    next_id += 1
    await send(ws, {"t": "hello", "id": state["id"]})
    try:
        async for raw in ws:
            if raw.type == web.WSMsgType.TEXT:
                await handle(state, raw.data)
    finally:
        await leave(state)
    return ws


app = web.Application()
app.add_routes([web.get("/", home), web.get("/ws", ws_handler)])
web.run_app(app, host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
