"""Test API of the benchmark: the same rows for the same address, /KEY/DELAY_MS/ROWS/orders. Standard library only."""
import asyncio, json, os, time
from urllib.parse import urlsplit, parse_qs
KEY = os.environ["KEY"]
STATUS = ("paid", "open", "refunded", "cancelled")
SEEN = {}                                   # address -> [first request, last answer, requests, bytes], for /KEY-NAME/seen
NOTE = "Deliver to the side door and call the front desk before leaving the parcel with anyone else. "

def row(i):
    d, s = i % 28 + 1, i % 86400
    t = f"2026-{i % 12 + 1:02d}-{d:02d}T{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}Z"
    return (f'{{"id":{i},"customer_id":{i * 7919 % 100003},"status":"{STATUS[i % 4]}","total":{i * 37 % 100000 / 100},'
            f'"currency":"USD","quantity":{i % 9 + 1},"sku":"SKU-{i * 31 % 9973:05d}","city":"City {i % 500}",'
            f'"paid":{"true" if i % 4 == 0 else "false"},"created_at":"{t}","updated_at":"{t}","note":"{NOTE}{i}"}}')

def page(total, offset, limit):
    return ('{"data":[' + ",".join(map(row, range(offset + 1, min(offset + limit, total) + 1))) + "]}").encode()

async def serve(reader, writer):
    try:
        while True:
            head = (await reader.readuntil(b"\r\n\r\n")).decode("latin1")
            began = time.monotonic()
            url = urlsplit(head.split(" ", 2)[1])
            parts, query = url.path.strip("/").split("/"), parse_qs(url.query)
            code, body = "404 Not Found", b'{"error":"not found"}'
            if len(parts) == 2 and parts[0].split("~")[0] == KEY and parts[1] == "seen":
                code, body = "200 OK", json.dumps([time.time(), SEEN.pop(parts[0], None)]).encode()
            if len(parts) == 4 and parts[0].split("~")[0] == KEY and parts[1].isdigit() and parts[2].isdigit() and parts[3] == "orders":
                limit = min(int(query.get("limit", ["1000"])[0]), 1000)
                seen = SEEN.setdefault(parts[0], [time.time(), 0, 0, 0])
                code, body = "200 OK", page(int(parts[2]), int(query.get("offset", ["0"])[0]), limit)
                await asyncio.sleep(max(0, int(parts[1]) / 1000 - (time.monotonic() - began)))
                seen[1:] = time.time(), seen[2] + 1, seen[3] + len(body)
            writer.write(f"HTTP/1.1 {code}\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n".encode() + body)
            await writer.drain()
    except (asyncio.IncompleteReadError, ConnectionError):
        pass
    finally:
        writer.close()

async def main():
    server = await asyncio.start_server(serve, "0.0.0.0", int(os.environ.get("PORT", "8080")))
    async with server:
        await server.serve_forever()

if __name__ == "__main__":
    asyncio.run(main())
