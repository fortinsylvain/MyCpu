"""Search checks in the simulated MyCPU: mates, tactics, clean board state and time.
Usage: check_search.py <python-chess folder>"""
import sys
sys.path.insert(0, sys.argv[1])
import chess
from link import Engine, Simulator, Position
CLOCK = 5_000_000
cases = [  # name, position, depth, accepted moves
 ('mate in 1', '6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1', 2, 'a1a8'),
 ('mate in 1 black', 'r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1', 2, 'a8a1'),
 ('scholar', 'r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 0 1', 2, 'h5f7'),
 ('mate in 2', '7k/8/8/8/8/8/R7/1R4K1 w - - 0 1', 4, ''),
 ('free queen', 'rnb1kbnr/pppp1ppp/8/4p1q1/3PP3/8/PPP2PPP/RNBQKBNR w KQkq - 0 1', 2, 'c1g5'),
 ('avoid poisoned pawn', '4k3/2p5/3p4/8/8/8/3Q4/4K3 w - - 0 1', 2, '!d2d6'),
 ('fork', '4k3/8/8/3q4/8/2N5/8/4K3 w - - 0 1', 2, 'c3d5'),
 ('knight fork', 'r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1', 3, 'b5c7'),
 ('promote', '8/P6k/8/8/8/8/8/K7 w - - 0 1', 1, 'a7a8'),
 ('no stalemate', '7k/5Q2/8/6K1/8/8/8/8 w - - 0 1', 3, '!f7g6 !g5g6 !g5h6x'),
]
e = Engine(Simulator())
bad = 0
for name, fen, depth, want in cases:
    e.setup(Position(fen))
    t = e.port.clocks
    r = e.think(depth)
    e.legal()
    m = chess.Move(*r['move']).uci()
    b = chess.Board(fen)
    ok = chess.Move.from_uci(m) in [chess.Move(x.from_square, x.to_square) for x in b.legal_moves]
    for w in want.split():
        ok &= m != w[1:] if w[0] == '!' else m == w
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {name:20} {m} score {r['score']:6} nodes {r['nodes']}")
fens = [chess.STARTING_FEN, 'r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3',
        'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 8',
        'r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1',
        '8/5pk1/3p2p1/2pP3p/2P1P3/6P1/5PKP/8 w - - 0 1', 'r2q1rk1/1b2bppp/p1n1pn2/1p6/3P4/1BN2N2/PP2QPPP/R1BR2K1 w - - 0 13']
for fen in fens:
    e.setup(Position(fen))
    before = e.legal()
    line = []
    for depth in (1, 2, 3):
        with e.port.idle: mark, t = e.port.marks, e.port.clocks
        r = e.think(depth)
        with e.port.idle: e.port.idle.wait_for(lambda: e.port.marks > mark+1, 20)
        line.append(f"d{depth} {chess.Move(*r['move']).uci()} {r['score']:5} {r['nodes']:5}n {(e.port.clocks-t)/CLOCK:6.1f}s")
        assert e.legal() == before, 'Search changed the position'
    print('  |  '.join(line))
print('stack high-water', e.port.stack, 'failures', bad)
sys.exit(bad > 0)

