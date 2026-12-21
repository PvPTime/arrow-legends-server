"""Server-owned series rules. A draw replays the same scored round."""
from ranked_play import ranked_board
from team import parse_puzzle

def board_for(pool, round_number):
    puzzle, blockers = ranked_board(pool)
    if round_number != 1:
        return puzzle, blockers
    # Derive a 50-arrow board from the established 5,000 verified layouts.
    # Removing paths cannot introduce new blockers; keep the Ultra arrow.
    paths = puzzle['paths']
    ultra = next((i for i,p in enumerate(paths) if p.get('ultra')), 0)
    others=[i for i in range(len(paths)) if i != ultra]
    selected=sorted({ultra,*[others[i*(len(others)-1)//48] for i in range(49)]})
    compact, blocks = parse_puzzle(dict(puzzle, paths=[paths[i] for i in selected]), 50)
    compact.update({k:v for k,v in puzzle.items() if k not in ('paths','w','h','boardId','catalog')})
    return compact, blocks

def released(board):
    return int(board.escapes)

def outcome(counts):
    best=max(counts.values())
    winners=[k for k,v in counts.items() if v==best]
    return winners[0] if len(winners)==1 else None

def combine(rows):
    if not rows:return {}
    # Preserve combo streaks within rounds, not across intermissions.
    attempts=sum(x.get('attempts',0) for x in rows)
    correct=sum(x.get('correct',0) for x in rows)
    return dict(highest=max(x['highest'] for x in rows),
                accuracy=100*correct/attempts if attempts else None,
                mistakes=sum(x['mistakes'] for x in rows),
                released=sum(x['released'] for x in rows),
                combos25=sum(x['combos25'] for x in rows))

def combo(board):
    s=board.combo234.summary()
    correct=int(board.stats.get('correct',0))
    return dict(s,correct=correct,attempts=correct+s['mistakes'])
