"""Compare move generation in the simulated MyCPU with python-chess.
Usage: check_moves.py <python-chess folder> [positions] [seed]"""
import random, sys
sys.path.insert(0, sys.argv[1])
import chess
from link import Engine, Simulator, Position

count = int(sys.argv[2]) if len(sys.argv) > 2 else 500
seed = int(sys.argv[3]) if len(sys.argv) > 3 else 1
SPECIAL = ['r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1',
           '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1', 'n1n5/PPPk4/8/8/8/8/4Kppp/5N1N b - - 0 1',
           'r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1',
           'rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8',
           'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1', '4k3/P6P/8/8/8/8/p6p/4K3 w - - 0 1',
           '8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1', '7k/5Q2/6K1/8/8/8/8/8 b - - 0 1', chess.STARTING_FEN]
rnd = random.Random(seed)
e = Engine(Simulator())
seen = dict(castle=0, ep=0, promo=0, check=0, mate=0, stale=0)
done = 0
while done < count:
    b = chess.Board(rnd.choice(SPECIAL) if rnd.random() < .7 else chess.STARTING_FEN)
    p = Position(b.fen())
    e.setup(p)
    for _ in range(rnd.randrange(20, 120)):
        got, check = e.legal()
        want = {(m.from_square, m.to_square) for m in b.legal_moves}
        assert got == want, (b.fen(), 'missing', want-got, 'extra', got-want)
        assert check == b.is_check(), b.fen()
        pseudo = [m for m in b.pseudo_legal_moves if (m.from_square, m.to_square) not in want]
        if pseudo:                      # illegal moves must be refused and leave no trace
            m = rnd.choice(pseudo)
            assert not e.move(m.from_square, m.to_square), b.fen()
        done += 1
        seen['check'] += check
        seen['mate'] += b.is_checkmate(); seen['stale'] += b.is_stalemate()
        if not want: break
        moves = list(b.legal_moves)
        odd = [m for m in moves if m.promotion or b.is_castling(m) or b.is_en_passant(m)]
        m = rnd.choice(odd if odd and rnd.random() < .5 else moves)
        seen['castle'] += b.is_castling(m); seen['ep'] += b.is_en_passant(m); seen['promo'] += bool(m.promotion)
        promo = chess.piece_symbol(m.promotion).upper() if m.promotion else 'Q'
        assert e.move(m.from_square, m.to_square, promo), (b.fen(), m)
        p = p.play(m.from_square, m.to_square, promo)
        b.push(m)
        q = Position(b.fen(en_passant='fen'))
        assert p.key()[:3] == q.key()[:3] and p.ep == q.ep and p.clock == q.clock, (b.fen(), m)
e.quit()
print(f'seed {seed}: {done} positions agree', seen)
