import os
from aiohttp import web


async def home(request):
    return web.Response(text="RumRooms server is running")


async def ws_handler(request):
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    async for msg in ws:
        if msg.type == web.WSMsgType.TEXT:
            await ws.send_str("echo: " + msg.data)
    return ws


app = web.Application()
app.add_routes([web.get("/", home), web.get("/ws", ws_handler)])
web.run_app(app, host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
