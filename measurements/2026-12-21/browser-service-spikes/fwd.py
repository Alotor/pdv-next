import asyncio, sys
LISTEN, TARGET = int(sys.argv[1]), int(sys.argv[2])
async def pipe(r, w):
    try:
        while (data := await r.read(65536)):
            w.write(data); await w.drain()
    except Exception: pass
    finally: w.close()
async def handle(r, w):
    tr, tw = await asyncio.open_connection("127.0.0.1", TARGET)
    await asyncio.gather(pipe(r, tw), pipe(tr, w))
async def main():
    srv = await asyncio.start_server(handle, "0.0.0.0", LISTEN)
    async with srv: await srv.serve_forever()
asyncio.run(main())
