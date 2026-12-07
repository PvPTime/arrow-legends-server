import json,secrets,asyncio
from fastapi import FastAPI,WebSocket,WebSocketDisconnect
app=FastAPI(); rooms={}; lock=asyncio.Lock()
@app.get('/')
async def health(): return {'status':'Arrow Legends server ready'}
@app.websocket('/ws')
async def socket(ws:WebSocket):
 await ws.accept(); code=None; host=False
 try:
  m=json.loads(await asyncio.wait_for(ws.receive_text(),30))
  async with lock:
   if m.get('type')=='create':
    while True:
     code=f'{secrets.randbelow(1000000):06d}'
     if code not in rooms: break
    rooms[code]=[ws];host=True
    await ws.send_json({'type':'room','code':code})
   elif m.get('type')=='join' and isinstance(m.get('code'),str) and m['code'] in rooms and len(rooms[m['code']])==1:
    code=m['code'];rooms[code].append(ws)
    for peer in rooms[code]: await peer.send_json({'type':'paired','code':code})
   else:
    await ws.send_json({'type':'error','message':'Room unavailable. Check code or create a new room.'});await ws.close();return
  while True:
   raw=await ws.receive_text()
   if len(raw)>2000000: await ws.close(code=1009);break
   m=json.loads(raw);t=m.get('type')
   if t not in {'start','go','ready','prepared','progress','finish'} or (t in {'start','go'} and not host) or (t in {'ready','prepared'} and host):continue
   for peer in list(rooms.get(code,[])):
    if peer is not ws: await peer.send_text(raw)
 except (WebSocketDisconnect,asyncio.TimeoutError,ValueError,RuntimeError):pass
 finally:
  async with lock:
   if code in rooms and ws in rooms[code]:
    peers=rooms.pop(code)
    for peer in peers:
     if peer is not ws:
      try: await peer.send_json({'type':'left'});await peer.close()
      except Exception:pass
