"""Run with PYTHONPATH=. from server root."""
import hashlib,json
from pathlib import Path
from ranked_play import legends_board
hashes = Path('legends197.sha256').read_text().splitlines()
assert len(set(hashes)) == len(hashes) == 5000
for i, expected in enumerate(hashes):
    puzzle, blockers = legends_board(i)
    paths = puzzle['paths']
    assert len(paths)==230 and sum(p['ultra'] for p in paths)==1
    data=[38,44,[[p['dir'],p['cells'],p['ultra']] for p in paths]]
    assert hashlib.sha256(json.dumps(data,separators=(',',':')).encode()).hexdigest()==expected
    pending=set(range(230))
    while pending:
        safe={j for j in pending if pending.isdisjoint(blockers[j])}
        assert safe, i
        pending-=safe
print('PASS all 5000 server layouts, signatures, Ultra counts and natural clears')
