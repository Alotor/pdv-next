import asyncio, json, urllib.request, websockets, sys
async def check(url, ignore):
    t = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:9333/json/new?about:blank", method="PUT")))
    async with websockets.connect(t["webSocketDebuggerUrl"], max_size=2**26) as ws:
        n = 0
        async def call(m, **p):
            nonlocal n; n += 1; i = n
            await ws.send(json.dumps({"id": i, "method": m, "params": p}))
            while True:
                r = json.loads(await ws.recv())
                if r.get("id") == i: return r.get("result", r.get("error"))
        if ignore: await call("Security.setIgnoreCertificateErrors", ignore=True)
        await call("Page.enable"); await call("Page.navigate", url=url); await asyncio.sleep(8)
        r = await call("Runtime.evaluate", awaitPromise=True, returnByValue=True, expression="""(async () => {
          const regs = (await navigator.serviceWorker.getRegistrations()).map(r => r.scope);
          let err = null;
          if (!regs.length) { try { await navigator.serviceWorker.register('sw.bundle.js'); } catch (e) { err = String(e).slice(0, 160); } }
          return { href: location.href.slice(0, 70), secure: isSecureContext, regs, err, text: document.body.innerText.replace(/\\s+/g,' ').slice(0, 90) };
        })()""")
        print("ignore-cert" if ignore else "plain      ", json.dumps(r["result"].get("value", r)))
    urllib.request.urlopen(f"http://127.0.0.1:9333/json/close/{t['id']}").read()
TRACE = "/playwright-report/trace/index.html?trace=data/7a2f140a7cb6842bdf895b8ff877001bcf183f48.zip"
async def main():
    await check("http://localhost:53450" + TRACE.replace("trace=data", "trace=http://localhost:53450/playwright-report/data"), False)
    await check("https://localhost:53449" + TRACE.replace("trace=data", "trace=https://localhost:53449/playwright-report/data"), True)
asyncio.run(main())
