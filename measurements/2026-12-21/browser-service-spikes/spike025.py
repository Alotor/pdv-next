import asyncio, json, base64, urllib.request, websockets, time
BASE = "http://127.0.0.1:59222"
async def main():
    t = json.load(urllib.request.urlopen(urllib.request.Request(f"{BASE}/json/new?https://localhost:53449/", method="PUT")))
    print("target", t["id"], t["webSocketDebuggerUrl"])
    async with websockets.connect(t["webSocketDebuggerUrl"], max_size=2**26) as ws:
        n = 0; frames = 0; pending = {}
        async def call(method, **params):
            nonlocal n; n += 1; i = n
            await ws.send(json.dumps({"id": i, "method": method, "params": params}))
            while True:
                m = json.loads(await ws.recv())
                if m.get("id") == i: return m.get("result", m.get("error"))
                await event(m)
        async def event(m):
            nonlocal frames
            if m.get("method") == "Page.screencastFrame":
                frames += 1
                await ws.send(json.dumps({"id": 0, "method": "Page.screencastFrameAck", "params": {"sessionId": m["params"]["sessionId"]}}))
        await call("Page.enable"); await call("Runtime.enable")
        await call("Emulation.setDeviceMetricsOverride", width=1440, height=900, deviceScaleFactor=1, mobile=False)
        await call("Page.startScreencast", format="jpeg", quality=60, everyNthFrame=1)
        end = time.time() + 12
        while time.time() < end:
            try: await event(json.loads(await asyncio.wait_for(ws.recv(), 1)))
            except asyncio.TimeoutError: pass
        ev = lambda e: call("Runtime.evaluate", expression=e, returnByValue=True)
        print("url", (await ev("location.href"))["result"]["value"], "| frames so far", frames)
        # Open the newest draft by double-clicking its card, as a person would.
        r = await ev("""(() => { const c = [...document.querySelectorAll('[data-testid="file-card"], .grid-item, li')].find(e => /spike 0.24 public/.test(e.innerText)); if (!c) return null; const b = c.getBoundingClientRect(); return [b.x + b.width/2, b.y + b.height/3]; })()""")
        xy = r["result"].get("value"); print("card at", xy)
        if xy:
            for typ, cc in (("mousePressed", 1), ("mouseReleased", 1), ("mousePressed", 2), ("mouseReleased", 2)):
                await call("Input.dispatchMouseEvent", type=typ, x=xy[0], y=xy[1], button="left", clickCount=cc)
        end = time.time() + 15
        while time.time() < end:
            try: await event(json.loads(await asyncio.wait_for(ws.recv(), 1)))
            except asyncio.TimeoutError: pass
        print("after the double click:", (await ev("location.hash.slice(0,40) + ' | ' + document.title"))["result"]["value"], "| frames", frames)
        shot = await call("Page.captureScreenshot", format="png")
        open("spike025.png", "wb").write(base64.b64decode(shot["data"]))
        await call("Page.stopScreencast")
    urllib.request.urlopen(f"{BASE}/json/close/{t['id']}").read()
asyncio.run(main())
