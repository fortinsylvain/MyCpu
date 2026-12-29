// MyCPU simulator.
//   verify <urom.lst>            check the fast model against the real microcode, write cycle table
//   run <image.bin> <cycles.txt> run a RAM image at $0400, UART on stdin/stdout
//                                a 32768-byte image is the EEPROM and starts at its reset vector
//   live <image.bin> <cycles.txt> <speed>  same, but time passes while the program polls (1 = 5 MHz)
// In run mode, while the program idles on the UART, "idle <instructions> <cycles>" goes to stderr.
using System.Collections.Concurrent;
using System.Globalization;
using System.Text.RegularExpressions;

static class Program
{
    static int Main(string[] a)
    {
        if (a.Length == 2 && a[0] == "verify") return Verify.Run(a[1]);
        if (a.Length == 3 && a[0] == "run") return Runner.Run(a[1], a[2]);
        if (a.Length == 4 && a[0] == "live") return Runner.Run(a[1], a[2], double.Parse(a[3], CultureInfo.InvariantCulture));
        Console.Error.WriteLine("verify <urom.lst> | run <image.bin> <cycles.txt> | live <image.bin> <cycles.txt> <speed>");
        return 2;
    }
}

/// Executes the micro-operations printed in urom.lst, one per clock.
class Micro
{
    struct Op { public int Kind, A, B; }
    readonly Op[] rom = new Op[8192];
    readonly bool[] used = new bool[8192];
    public byte[] M;
    readonly int[] r = new int[8];
    int ah, al, uh, ul, a, q, pc;
    static int Phys(int listed) => (listed >> 8) * 128 + (listed & 127);

    public Micro(string lst, byte[] memory)
    {
        M = memory;
        foreach (var line in File.ReadLines(lst))
        {
            var m = Regex.Match(line, @"^([0-9A-F]{4})\s+[0-9A-F]{4}\s\s(.{1,18})");
            if (!m.Success) continue;
            int at = Phys(int.Parse(m.Groups[1].Value, NumberStyles.HexNumber));
            rom[at] = Parse(m.Groups[2].Value.Trim());
            used[at] = true;
        }
    }

    static int D(char c) => c - '0';
    static Op Parse(string s)
    {
        Op O(int k, int x = 0, int y = 0) => new Op { Kind = k, A = x, B = y };
        Match m;
        if (s == "JMP") return O(1);
        if (s == "JMP_A=0") return O(2);
        if (s == "JMP_A=1") return O(3);
        if ((m = Regex.Match(s, @"^R(\d)-(\d)>A$")).Success) return O(4, D(m.Groups[1].Value[0]), D(m.Groups[2].Value[0]));
        if ((m = Regex.Match(s, @"^Q(\d)>A$")).Success) return O(5, D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^A>Q(\d)$")).Success) return O(6, D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^(AND|OR|XOR|XNOR) R(\d)-(\d)$")).Success)
            return O(m.Groups[1].Value switch { "AND" => 7, "OR" => 8, "XOR" => 9, _ => 10 }, D(m.Groups[2].Value[0]), D(m.Groups[3].Value[0]));
        if ((m = Regex.Match(s, @"^NOT A-(\d)$")).Success) return O(11, D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^Q>R(\d)$")).Success) return O(12, D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^DATA>R(\d)$")).Success) return O(13, D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^R(\d)>DATA$")).Success) return O(14, D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^R(\d)>(AH|AL|UH|UL)$")).Success)
            return O(15 + Array.IndexOf(new[] { "AH", "AL", "UH", "UL" }, m.Groups[2].Value), D(m.Groups[1].Value[0]));
        if ((m = Regex.Match(s, @"^([0-9A-F]{2})H>(AH|AL|UH|UL)$")).Success)
            return O(19 + Array.IndexOf(new[] { "AH", "AL", "UH", "UL" }, m.Groups[2].Value), int.Parse(m.Groups[1].Value, NumberStyles.HexNumber));
        if ((m = Regex.Match(s, @"^([0-9A-F]{2})H>R(\d)$")).Success)
            return O(23, int.Parse(m.Groups[1].Value, NumberStyles.HexNumber), D(m.Groups[2].Value[0]));
        throw new Exception("Unknown micro-op " + s);
    }

    void SetQ(int bit, int v) => q = (q & ~(1 << bit)) | (v << bit);

    /// Run one instruction from OpExec, or the reset sequence from address 0. Returns clocks used.
    public int Step(bool reset = false)
    {
        pc = reset ? 0 : Phys(0x0100);
        int n = 0;
        while (true)
        {
            if (!used[pc]) throw new Exception($"Unused microcode address {pc:X}");
            var o = rom[pc++];
            n++;
            switch (o.Kind)
            {
                case 1: case 2: case 3:
                    if (o.Kind == 1 || a == o.Kind - 2)
                    {
                        pc = uh * 128 + (ul & 127);
                        if (pc == Phys(0x0100)) return n;
                        // NextOpExec first steps IP past the last operand, then is OpExec.
                    }
                    break;
                case 4: a = r[o.A] >> o.B & 1; break;
                case 5: a = q >> o.A & 1; break;
                case 6: SetQ(o.A, a); break;
                case 7: SetQ(o.B, a & (r[o.A] >> o.B)); break;
                case 8: SetQ(o.B, a | (r[o.A] >> o.B & 1)); break;
                case 9: SetQ(o.B, a ^ (r[o.A] >> o.B & 1)); break;
                case 10: SetQ(o.B, 1 ^ a ^ (r[o.A] >> o.B & 1)); break;
                case 11: SetQ(o.A, 1 ^ a); break;
                case 12: r[o.A] = q; break;
                case 13: r[o.A] = M[ah << 8 | al]; break;
                case 14: M[ah << 8 | al] = (byte)r[o.A]; break;
                case 15: ah = r[o.A]; break;
                case 16: al = r[o.A]; break;
                case 17: uh = r[o.A]; break;
                case 18: ul = r[o.A]; break;
                case 19: ah = o.A; break;
                case 20: al = o.A; break;
                case 21: uh = o.A; break;
                case 22: ul = o.A; break;
                case 23: r[o.B] = o.A; break;
            }
            if (n > 5000) throw new Exception("Microcode does not return");
            // The next opcode fetch inside NextOpExec ends this instruction.
            if (pc == nextFetch) { nextDone = true; }
            if (nextDone) { nextDone = false; return -n; }
        }
    }
    bool nextDone;
    // Address of "DATA>R3 ; Read OP. Code" in NextOpExec, found by scanning.
    int nextFetch = -1;
    public void FindNextFetch()
    {
        for (int p = Phys(0x0200); p < Phys(0x0300); p++)
            if (used[p] && rom[p].Kind == 13 && rom[p].A == 3) { nextFetch = p; return; }
        throw new Exception("NextOpExec not found");
    }
}

class Fast
{
    public byte[] M = new byte[65536];
    public int PC, A, X, SP, E, C;
    public Func<int, int> ReadIO;
    public Action<int, int> WriteIO;
    // Page 2 belongs to the CPU. Programs that touch it are reported like bad I/O.
    int Rd(int p) { p &= 0xffff; return ReadIO != null && (p >= 0x7000 || p >> 8 == 2) ? ReadIO(p) : M[p]; }
    void Wr(int p, int v) { p &= 0xffff; if (WriteIO != null && (p >= 0x7000 || p >> 8 == 2)) WriteIO(p, v); else M[p] = (byte)v; }
    void Push(int v) { M[0x100 | SP] = (byte)v; SP = SP + 1 & 255; }
    int Pop() { SP = SP - 1 & 255; return M[0x100 | SP]; }
    int Imm() { int v = M[PC]; PC = (PC + 1) & 0xffff; return v; }
    int Abs() { int h = Imm(); return h << 8 | Imm(); }
    void Add(int v, int c) { int s = A + v + c; A = s & 255; C = s >> 8; }
    void Cmp(int v) { E = A == v ? 1 : 0; C = A >= v ? 1 : 0; }
    void Rel(bool take) { int d = Imm(); if (take) PC = (PC + (sbyte)d) & 0xffff; }
    public bool Taken;

    /// Returns opcode. Unknown opcodes throw.
    public int Step()
    {
        int op = Imm(), t, u;
        Taken = false;
        switch (op)
        {
            case 0x03: A = (A + 1) & 255; E = A == 0 ? 1 : 0; break;
            case 0x04: X = Abs(); break;
            case 0x05: X = (X + 1) & 0xffff; break;
            case 0x06: t = Abs(); Push(PC >> 8); Push(PC); PC = t; break;
            case 0x07: t = Pop(); PC = Pop() << 8 | t; break;
            case 0x09: break;
            case 0x0A: A = Rd(X); break;
            case 0x0B: Wr(X, A); break;
            case 0x0C: Rel(true); break;
            case 0x0D: C = A & 1; A >>= 1; break;
            case 0x0E: C = A >> 7; A = A << 1 & 255; break;
            case 0x0F: Taken = C == 0; Rel(Taken); break;
            case 0x10: t = A & 1; A = A >> 1 | C << 7; C = t; break;
            case 0x11: C = 0; break;
            case 0x12: C = 1; break;
            case 0x13: t = (X & 255) - 1 & 255; X = X & 0xff00 | t; E = t == 0 ? 1 : 0; break;
            case 0x14: t = Abs(); u = Rd(t); Wr(t, u >> 1 | C << 7); C = u & 1; break;
            case 0x15: t = Abs(); u = Rd(t); Wr(t, u >> 1); C = u & 1; break;
            case 0x16: t = Abs(); Wr(t, X >> 8); Wr(t + 1, X & 255); break;
            case 0x17: A |= Imm(); break;
            case 0x18: A ^= Imm(); break;
            case 0x19: A ^= 255; break;
            case 0x1A: E = X == Abs() ? 1 : 0; break;
            case 0x1B: t = Imm(); X = M[t] << 8 | M[t + 1 & 255]; break;
            case 0x1C: A = Rd(Abs() + X); break;
            case 0x1D: Wr(Abs() + X, A); break;
            case 0x1E: X = 0; E = 1; break;
            case 0x1F: Cmp(Rd(Abs())); break;
            case 0x20: A = A - 1 & 255; E = A == 0 ? 1 : 0; break;
            case 0x21: E = A == Imm() ? 1 : 0; break;
            case 0x22: E = A == Rd(Abs()) ? 1 : 0; break;
            case 0x23: Taken = C == 1; Rel(Taken); break;
            case 0x24: Push(A); break;
            case 0x25: A = Pop(); break;
            case 0x26: A = 0; E = 1; break;
            case 0x27: A = M[0x100 | SP + Imm() & 255]; break;
            case 0x28: Add(Rd(Abs()), C); break;
            case 0x29: Add(Rd(Abs()), 0); break;
            case 0x2A: A = Rd(Abs()); break;
            case 0x2B: t = Abs(); if (Taken = E == 0) PC = t; break;
            case 0x2C: t = Abs(); if (Taken = E == 1) PC = t; break;
            case 0x2D: Cmp(Imm()); break;
            case 0x2E: Add(Imm(), C); break;
            case 0x2F: Add(Imm(), 0); break;
            case 0x30: A = Imm(); break;
            case 0x31: Wr(Abs(), A); break;
            case 0x32: PC = Abs(); break;
            case 0x33: A &= Imm(); break;
            case 0x34: t = Abs(); X = Rd(t) << 8 | Rd(t + 1); break;
            case 0x35: Taken = E == 0; Rel(Taken); break;
            case 0x37: A = M[Imm()]; break;
            case 0x38: M[Imm()] = (byte)A; break;
            default: throw new Exception($"Opcode {op:X2} at {PC - 1:X4}");
        }
        return op;
    }
    public static readonly int[] Ops = Enumerable.Range(3, 0x36).Where(o => o != 8 && o != 0x36).ToArray();
}

static class Verify
{
    public static int Run(string lst)
    {
        var rnd = new Random(1);
        var f = new Fast();
        var mem = new byte[65536];
        var micro = new Micro(lst, mem);
        micro.FindNextFetch();
        rnd.NextBytes(mem);
        micro.Step(true);
        if (mem[0x2f0] != 0 || mem[0x2fe] != mem[0xfffe] || mem[0x2ff] != mem[0xffff])
        {
            Console.WriteLine("MISMATCH in the reset sequence");
            return 1;
        }
        // Data anywhere except the CPU registers.
        int Data() { int t; do t = rnd.Next(3) == 0 ? rnd.Next(0x200) : rnd.Next(0x300, 0x7000); while ((t + 1) >> 8 == 2); return t; }
        var sum = new double[256, 2]; var cnt = new int[256, 2];
        foreach (int op in Fast.Ops)
            for (int k = 0; k < 4000; k++)
            {
                rnd.NextBytes(mem);
                int pc = rnd.Next(0x400, 0x6f00), x = Data(), sp = rnd.Next(256);
                if (k % 7 == 0) x |= 0xff;
                if (k % 11 == 0) x &= 0xff00;
                if (x >> 8 == 2) x += 0x100;
                mem[0x2f0] = (byte)sp; mem[0x2f3] = (byte)(x >> 8); mem[0x2f4] = (byte)x;
                mem[0x2fa] = (byte)rnd.Next(2); mem[0x2fb] = (byte)rnd.Next(2);
                if (k % 5 == 0) mem[0x2fc] = (byte)(k % 2 == 0 ? 0 : k % 3);
                mem[0x2fe] = (byte)(pc >> 8); mem[0x2ff] = (byte)pc;
                mem[pc] = (byte)op;
                if (op is 0x14 or 0x15 or 0x16 or 0x1f or 0x22 or 0x28 or 0x29 or 0x2a or 0x31 or 0x34)
                {
                    int t; do t = k % 6 == 0 ? rnd.Next(3, 0x6f) << 8 | 0xff : Data(); while (t >= pc - 2 && t <= pc + 4);
                    mem[pc + 1] = (byte)(t >> 8); mem[pc + 2] = (byte)t;
                    if (k % 4 == 0) mem[t] = mem[0x2fc];
                }
                if (op is 0x1c or 0x1d)
                {
                    int t; do t = Data(); while (t >= pc - 2 && t <= pc + 4);
                    int b = t - x & 0xffff; mem[pc + 1] = (byte)(b >> 8); mem[pc + 2] = (byte)b;
                }
                if (op == 0x0b && x >= pc - 1 && x <= pc + 4) continue;
                if (op is 0x21 or 0x2d && k % 4 == 0) mem[pc + 1] = mem[0x2fc];
                if (op == 0x1a && k % 4 == 0) { mem[pc + 1] = (byte)(x >> 8); mem[pc + 2] = k % 8 == 0 ? (byte)x : mem[pc + 2]; }
                Array.Copy(mem, f.M, 65536);
                f.PC = pc; f.X = x; f.SP = sp; f.A = mem[0x2fc]; f.E = mem[0x2fa]; f.C = mem[0x2fb];
                f.Step();
                int n = micro.Step();
                bool next = n < 0;
                if (next) n = -n;
                int mp = mem[0x2fe] << 8 | mem[0x2ff];
                bool ok = mp == f.PC && mem[0x2fc] == f.A && mem[0x2f0] == f.SP && (mem[0x2fa] & 1) == f.E &&
                          (mem[0x2fb] & 1) == f.C && (mem[0x2f3] << 8 | mem[0x2f4]) == f.X;
                for (int i = 0; ok && i < 65536; i++) ok = i is >= 0x2ec and < 0x300 || mem[i] == f.M[i];
                if (!ok)
                {
                    Console.WriteLine($"MISMATCH op {op:X2} k={k} pc {mp:X4}/{f.PC:X4} A {mem[0x2fc]:X2}/{f.A:X2} X {mem[0x2f3]:X2}{mem[0x2f4]:X2}/{f.X:X4} SP {mem[0x2f0]:X2}/{f.SP:X2} E {mem[0x2fa]}/{f.E} C {mem[0x2fb]}/{f.C}");
                    return 1;
                }
                // NextOpExec overlaps the following fetch: OpExec would spend 8 clocks before IncIP.
                if (next) n -= 8;
                sum[op, f.Taken ? 1 : 0] += n; cnt[op, f.Taken ? 1 : 0]++;
            }
        using var o = new StreamWriter(Path.Combine(AppContext.BaseDirectory, "cycles.txt"));
        foreach (int op in Fast.Ops)
        {
            double a = cnt[op, 0] > 0 ? sum[op, 0] / cnt[op, 0] : 0, b = cnt[op, 1] > 0 ? sum[op, 1] / cnt[op, 1] : a;
            string s = string.Format(CultureInfo.InvariantCulture, "{0:X2} {1:F1} {2:F1}", op, a, b);
            o.WriteLine(s); Console.Write(s + "   ");
        }
        Console.WriteLine($"\n{Fast.Ops.Length} opcodes match the microcode");
        return 0;
    }
}

static class Runner
{
    public static int Run(string image, string cyc, double live = 0)
    {
        var cost = new double[256, 2];
        foreach (var l in File.ReadLines(cyc))
        {
            var p = l.Split(' ');
            int op = int.Parse(p[0], NumberStyles.HexNumber);
            cost[op, 0] = double.Parse(p[1], CultureInfo.InvariantCulture);
            cost[op, 1] = double.Parse(p[2], CultureInfo.InvariantCulture);
        }
        var f = new Fast();
        new Random(7).NextBytes(f.M);                       // RAM powers up with junk
        var bin = File.ReadAllBytes(image);
        bool eeprom = bin.Length == 32768;
        if (bin.Length > (eeprom ? 32768 : 0x7000 - 0x400)) throw new Exception("Image too large");
        Array.Copy(bin, 0, f.M, eeprom ? 0x8000 : 0x400, bin.Length);
        if (eeprom) f.PC = f.M[0xfffe] << 8 | f.M[0xffff];
        else { f.PC = 0x400; f.SP = 2; f.M[0x100] = 0xff; f.M[0x101] = 0xff; }       // RTS from main ends the run
        var rx = new BlockingCollection<byte>();
        var input = Console.OpenStandardInput();
        new Thread(() =>
        {
            var b = new byte[4096]; int n;
            while ((n = input.Read(b)) > 0) for (int i = 0; i < n; i++) rx.Add(b[i]);
            rx.CompleteAdding();
        }) { IsBackground = true }.Start();
        var output = Console.OpenStandardOutput();
        var tx = new List<byte>();
        long count = 0, last = -100; double cycles = 0; int polls = 0, maxSp = 0, lcr = 3, previous = 0;
        int pending = -1;
        // MYCPU_PAD=100-150:04,300-350:10 holds NES buttons (hex mask, A in bit 7) between two times in ms.
        var pad = (Environment.GetEnvironmentVariable("MYCPU_PAD") ?? "").Split(',', StringSplitOptions.RemoveEmptyEntries)
            .Select(s => s.Split('-', ':')).Select(s => (From: int.Parse(s[0]), To: int.Parse(s[1]), Mask: Convert.ToInt32(s[2], 16))).ToArray();
        int padBits = 0;
        var clock = System.Diagnostics.Stopwatch.StartNew();
        // MYCPU_PROFILE=file writes the clocks spent at each address on exit.
        string profileFile = Environment.GetEnvironmentVariable("MYCPU_PROFILE");
        double[] profile = profileFile == null ? null : new double[65536];
        void Flush() { if (tx.Count > 0) { output.Write(tx.ToArray()); output.Flush(); tx.Clear(); } }
        // MYCPU_RAM=2000 gives the RAM size of the 8K option of DECODER.PLD.
        string ramText = Environment.GetEnvironmentVariable("MYCPU_RAM");
        int ramEnd = ramText == null ? 0x7000 : int.Parse(ramText, NumberStyles.HexNumber);
        f.ReadIO = p =>
        {
            if (eeprom && p >= 0x8000) return f.M[p];
            // Only programs started through the EEPROM may look at the CPU registers.
            if (eeprom && p >> 8 == 2)
                return p switch { 0x2f0 => f.SP, 0x2f3 => f.X >> 8, 0x2f4 => f.X & 255, 0x2fa => f.E, 0x2fb => f.C, 0x2fc => f.A, _ => f.M[p] };
            if (p == 0x7405)
            {
                if (pending < 0 && rx.TryTake(out var b)) pending = b;
                if (pending < 0 && live > 0)
                {
                    Flush();
                    if (rx.IsCompleted) throw new EndOfStreamException();
                    if (cycles / 5000 / live > clock.Elapsed.TotalMilliseconds + 1) Thread.Sleep(1);
                }
                else if (pending < 0)
                {
                    polls = count - last < 12 ? polls + 1 : 0;
                    last = count;
                    if (polls > 40)
                    {
                        Flush();
                        Console.Error.WriteLine(string.Format(CultureInfo.InvariantCulture, "idle {0} {1:F0} {2:X2}", count, cycles, maxSp));
                        if (!rx.TryTake(out b, -1)) throw new EndOfStreamException();
                        pending = b; polls = 0;
                    }
                }
                return 0x60 | (pending >= 0 ? 1 : 0);
            }
            if (p is 0x7401 or 0x7403 or 0x7404 or 0x7407) return f.M[p];
            if (p == 0x7406) return (padBits & 0x80) >> 2;      // DSR, 0 without a pad
            if (p == 0x7402) return 0xc1;       // FIFO enabled, no interrupt
            if (p == 0x7400) { int v = pending < 0 ? 0 : pending; pending = -1; return v; }
            throw new Exception($"Read {p:X4} from PC {f.PC:X4}");
        };
        f.WriteIO = (p, v) =>
        {
            if (eeprom && p >> 8 == 2)
            {
                if (p == 0x2f0) f.SP = v;
                else if (p == 0x2f3) f.X = v << 8 | f.X & 255;
                else if (p == 0x2f4) f.X = f.X & 0xff00 | v;
                else if (p == 0x2fa) f.E = v & 1;
                else if (p == 0x2fb) f.C = v & 1;
                else f.M[p] = p is < 0x2f0 or (> 0x2f4 and < 0x2fa) ? (byte)v : throw new Exception($"Write {p:X4} from PC {f.PC:X4}");
            }
            else if (p == 0x7404)
            {
                if (v == 2) { double ms = cycles / 5000; padBits = pad.Where(b => ms >= b.From && ms <= b.To).Aggregate(0, (m, b) => m | b.Mask); }
                else if (v == 0x0e) padBits <<= 1;
                f.M[p] = (byte)v;
            }
            else if (p is >= 0x7401 and <= 0x7407) { f.M[p] = (byte)v; if (p == 0x7403) lcr = v; }
            else if (p == 0x7400 && lcr >= 0x80) { }        // baud rate divisor
            else if (p == 0x7400) { tx.Add((byte)v); if (tx.Count >= 16) Flush(); }
            else if (p is 0x7c00 or 0x7c01 or 0x7800) { }
            else throw new Exception($"Write {p:X4} from PC {f.PC:X4}");
        };
        try
        {
            while (f.PC != 0xffff)
            {
                int at = f.PC, before = f.SP, op;
                try { op = f.Step(); }
                catch (Exception e) { throw new Exception($"{e.Message}, the instruction before was at {previous:X4}"); }
                previous = at;
                if (ramEnd < 0x7000) Array.Fill(f.M, (byte)0xff, ramEnd, 0x7000 - ramEnd);
                if (op is 0x06 or 0x24 && f.SP < before) throw new Exception($"Stack full at {at:X4}");
                if (op is 0x07 or 0x25 && f.SP > before) throw new Exception($"Stack empty at {at:X4}");
                double spent = cost[op, f.Taken ? 1 : 0];
                count++; cycles += spent;
                if (profile != null) profile[at] += spent;
                if (f.SP > maxSp) maxSp = f.SP;
            }
        }
        catch (EndOfStreamException) { }
        Flush();
        if (profile != null)
            File.WriteAllLines(profileFile, Enumerable.Range(0, 65536).Where(i => profile[i] > 0)
                .Select(i => FormattableString.Invariant($"{i:X4} {profile[i]:F0}")));
        Console.Error.WriteLine(string.Format(CultureInfo.InvariantCulture, "exit {0} {1:F0} {2:X2}", count, cycles, maxSp));
        return 0;
    }
}

