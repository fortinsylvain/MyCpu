"""Compare the real MyCPU with the simulator: move lists, searches and speed.
Usage: check_hardware.py [port]. Replaces the program in MyCPU's RAM."""
import random, sys, time
from link import Engine, Simulator, Position, open_board
board, sim = Engine(open_board(sys.argv[1] if len(sys.argv) > 1 else 'COM4')), Engine(Simulator())
rnd = random.Random(5)
START = ['r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1', '4k3/P6P/8/8/8/8/p6p/4K3 w - - 0 1',
         '8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1']
end = time.monotonic()+20
n = 0
while time.monotonic() < end:
    p = Position(START[n % 3]) if n % 2 else Position()
    for e in (board, sim): e.setup(p)
    for _ in range(12):
        a, b = board.legal(), sim.legal()
        assert a == b, (p.squares, a, b)
        n += 1
        if not a[0]: break
        m = rnd.choice(sorted(a[0]))
        assert board.move(*m) and sim.move(*m)
        p = p.play(*m)
print(n, 'move lists identical')
for fen, depth in [('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1', 3), ('r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3', 2),
                   ('r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 0 1', 2)]:
    out = []
    for e in (sim, board):
        e.setup(Position(fen))
        t = time.monotonic()
        e.start(depth, 9)
        while not (e.port.in_waiting and (r := e.message())['kind'] == 'best'): time.sleep(.002)
        out.append(r); s = time.monotonic()-t
    assert out[0] == out[1], out
    print(f"depth {depth}: identical result {r['move']} score {r['score']} nodes {r['nodes']}, {s:.1f}s on MyCPU")
board.setup(Position()); board.start(5); time.sleep(6); t = time.monotonic(); board.stop()
while not (board.port.in_waiting and board.message()['kind'] == 'best'): time.sleep(.002)
print(f'stop answered in {time.monotonic()-t:.2f}s')
board.quit(); board.port.close(); print('Back in loader')
