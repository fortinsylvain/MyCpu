"""Full games in the simulated MyCPU against a simple capture-greedy player.
Usage: check_games.py <python-chess folder> [games] [seed]"""
import random, sys, time
sys.path.insert(0, sys.argv[1])
import chess
from link import Engine, Simulator, Position
games, seed = int(sys.argv[2]), int(sys.argv[3])
rnd = random.Random(seed)
val = [0, 1, 3, 3, 5, 9, 0]
e = Engine(Simulator())
tally = {}
stops = 0
for g in range(games):
    b, p, mine = chess.Board(), Position(), None
    me = (g+seed) % 2 == 0
    e.setup(p)
    while not b.is_game_over(claim_draw=True) and b.fullmove_number < 90:
        if b.turn == me:
            if rnd.random() < .15:       # interrupt a deep search at a random moment
                e.start(5, rnd.randrange(256), mine)
                time.sleep(rnd.random()*.2)
                e.stop()
                stops += 1
                while (r := e.message())['kind'] != 'best': pass
            else: r = e.think(2, rnd.randrange(256), mine)
            a, c = r['move']
            mine = (c, a)
        else:
            best = max(b.legal_moves, key=lambda m: (val[b.piece_type_at(m.to_square) or 0] + 8*(m.promotion == 5)
                       - (val[b.piece_type_at(m.from_square)] if b.is_attacked_by(not b.turn, m.to_square) else 0), rnd.random()))
            a, c = best.from_square, best.to_square
        m = chess.Move(a, c)
        if b.piece_type_at(a) == 1 and c >> 3 in (0, 7): m.promotion = 5
        assert m in b.legal_moves, (b.fen(), m)
        assert e.move(a, c), (b.fen(), m)
        b.push(m); p = p.play(a, c)
        if rnd.random() < .2:
            got, check = e.legal()
            assert got == {(x.from_square, x.to_square) for x in b.legal_moves} and check == b.is_check(), b.fen()
    o = b.outcome(claim_draw=True)
    r = 'unfinished' if not o else 'draw '+o.termination.name.lower() if o.winner is None else 'MyCPU wins' if o.winner == me else 'MyCPU loses'
    tally[r] = tally.get(r, 0)+1
    if not r.startswith('MyCPU wins'): print(r, b.fen())
print(f'seed {seed}', tally, 'interrupted searches', stops)
