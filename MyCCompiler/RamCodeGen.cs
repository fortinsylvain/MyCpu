using System.Text;
using System.Text.RegularExpressions;

// The loader calls $0400 with JSR. Keep its stack balanced.
// $0010..$0025 runtime. Parameters, locals and scratch follow from $0026, then
// the global variables that still fit below $0100, where LDA and STA are
// fastest. The others use $0300..$03FF. A program with more than 218 bytes of
// locals gets $0300..$03FF for them, or the last pages of the RAM. $0100..$01FF is the stack and page 2
// belongs to the CPU. The program starts at $0400 and arrays end at $6FFF.
// 16-bit values are stored high byte first, the order LDX and STX use.
public class RamCodeGen
{
    readonly StringBuilder code = new();
    record Variable(int Address, int Width, bool Signed);
    readonly Dictionary<string, Variable> vars = new();
    readonly HashSet<string> initialized = new();
    readonly List<string> strings = new();

    // Arrays with initial values stay in the program image (Label). Others are
    // placed inside one RAM page, so an index only changes the low address byte.
    record Storage(GlobalNode Node, int Address, string? Label);
    readonly Dictionary<string, Storage> globals = new();

    // Each function owns its parameter bytes and a separate block for locals
    // and expression scratch. JSR/RTS use the hardware stack for return PCs.
    record Routine(FunctionNode Definition, string Label, int Parameters)
    {
        public HashSet<Routine> Calls { get; } = new();
    }
    readonly Dictionary<string, Routine> routines = new();
    Routine current = null!;
    record Loop(string Break, string Continue);
    readonly Stack<Loop> loops = new();

    const int ArrayStart = 0x0400, RamEnd = 0x7000;
    readonly int localStart, localEnd, ArrayEnd;
    readonly List<(int Start, int End)> scalarRam;
    RamCodeGen(int localStart, int localEnd, List<(int Start, int End)> scalarRam)
    {
        (this.localStart, this.localEnd, this.scalarRam) = (localStart, localEnd, scalarRam);
        highWater = next = localStart;
        ArrayEnd = localStart >= ArrayStart ? localStart : RamEnd;
        arrayLow = ArrayEnd;
    }
    int highWater, next, serial, line;
    bool receive, ready, pad, uart, decimalPrint, lcd, clear;
    readonly HashSet<string> runtime = new();       // arithmetic routines in use

    // Runtime operands: W and V are 16-bit, or bytes in their low half.
    const int W = 0x10, V = 0x12, REM = 0x16, XP = 0x18;

    const int HighLocals = 0x6000;

    static readonly HashSet<string> BuiltIns =
        ["uart_getc", "uart_ready", "nes_read", "uart_putc", "uart_print", "uart_print_uint", "uart_print_int",
         "lcd_clear", "lcd_print", "lcd_goto", "lcd_putc"];

    void Emit(string op) => code.AppendLine("          " + op);
    void Label(string name) => code.AppendLine(name);
    static string Addr(int address) => $"0x{address:X4}";

    class LocalsFull : Exception
    {
        public LocalsFull() : base("RAM variable and expression space exhausted") { }
    }

    int Slot(int address)
    {
        if (address >= localEnd) throw new LocalsFull();
        highWater = Math.Max(highWater, address + 1);
        return address;
    }

    void Declare(string name, int width, bool signed)
    {
        if (globals.ContainsKey(name) || !vars.TryAdd(name, new Variable(Slot(next + width - 1) - width + 1, width, signed))) throw new Exception($"Duplicate or shadowed variable {name}");
        code.AppendLine($"; {name} at {Addr(next)}");
        next += width;
    }

    // Reading requires a value on every path.
    Variable Lookup(string name, bool read)
    {
        if (globals.TryGetValue(name, out var global))
        {
            if (global.Node.Size != 0) throw new Exception($"Array {name} needs an index");
            if (!read && global.Node.Constant) throw new Exception($"Constant {name} cannot be changed");
            return new Variable(global.Address, global.Node.Width, global.Node.Signed);
        }
        if (!vars.TryGetValue(name, out var variable)) throw new Exception("Undeclared variable " + name);
        if (read && !initialized.Contains(name)) throw new Exception("Uninitialized variable " + name);
        return variable;
    }

    Storage Array(IndexNode element, bool write)
    {
        if (!globals.TryGetValue(element.Name, out var array) || array.Node.Size == 0)
            throw new Exception("Unknown array " + element.Name);
        if (write && array.Node.Constant) throw new Exception($"Constant {element.Name} cannot be changed");
        if (Const(element.Index) is long n && (n < 0 || n >= array.Node.Size))
            throw new Exception($"Index {n} is outside {element.Name}[{array.Node.Size}]");
        return array;
    }

    static bool ContainsCall(AstNode expression) => expression switch
    {
        CallNode => true,
        BinOpNode b => ContainsCall(b.Left) || ContainsCall(b.Right),
        NotNode n => ContainsCall(n.Value),
        InvertNode n => ContainsCall(n.Value),
        CastNode c => ContainsCall(c.Value),
        IndexNode element => ContainsCall(element.Index),
        _ => false
    };

    static bool IsCondition(string op) => op is "==" or "!=" or "<" or ">" or "<=" or ">=" or "&&" or "||";

    static long? Const(AstNode e) => Parser.Fold(e);

    // Bytes needed by an expression on its own. An operand of two bytes makes
    // the whole calculation 16-bit, as does a 16-bit destination.
    int Width(AstNode e)
    {
        if (Const(e) is long value) return value is > -256 and < 256 ? 1 : 2;
        switch (e)
        {
            case VarNode v:
                if (globals.TryGetValue(v.Name, out var g)) return g.Node.Width;
                return vars.TryGetValue(v.Name, out var local) ? local.Width : 1;
            case IndexNode element: return globals.TryGetValue(element.Name, out var array) ? array.Node.Width : 1;
            case CastNode c: return c.Width;
            case InvertNode i: return Width(i.Value);
            case CallNode call: return routines.TryGetValue(call.Name, out var target) && target.Definition.ReturnType is "uint16_t" or "int16_t" ? 2 : 1;
            case BinOpNode b when IsCondition(b.Op): return 1;
            case BinOpNode { Op: "<<" or ">>" } b: return Width(b.Left);
            case BinOpNode b: return Math.Max(Width(b.Left), Width(b.Right));
            default: return 1;
        }
    }

    enum Sign { Neutral, Signed, Unsigned }

    // Bytes and small constants fit either kind of 16-bit number. With both
    // kinds present the result is unsigned, but operations where the sign
    // matters refuse the mixture.
    Sign Kind(AstNode e)
    {
        if (Const(e) is long value) return value > 32767 ? Sign.Unsigned : Sign.Neutral;
        if (Width(e) == 1) return Sign.Neutral;
        if (e is BinOpNode { Op: not ("<<" or ">>") } sum)
        {
            Sign a = Kind(sum.Left), b = Kind(sum.Right);
            return a == Sign.Unsigned || b == Sign.Unsigned ? Sign.Unsigned : a == Sign.Signed ? a : b;
        }
        if (e is BinOpNode shift) return Kind(shift.Left);
        if (e is InvertNode i) return Kind(i.Value);
        bool signed = e switch
        {
            VarNode v => globals.TryGetValue(v.Name, out var g) ? g.Node.Signed : vars.TryGetValue(v.Name, out var local) && local.Signed,
            IndexNode element => globals[element.Name].Node.Signed,
            CastNode c => c.Signed,
            CallNode call => routines[call.Name].Definition.ReturnType == "int16_t",
            _ => false
        };
        return signed ? Sign.Signed : Sign.Unsigned;
    }

    bool IsSigned(AstNode left, string op, AstNode right)
    {
        Sign a = Kind(left), b = Kind(right);
        if (a != b && a != Sign.Neutral && b != Sign.Neutral)
            throw new Exception($"Operator {op} mixes int16_t and uint16_t. Cast one side");
        return a == Sign.Signed || b == Sign.Signed;
    }

    // In int16_t d = (a - b) / 2 with bytes a and b, the division must see a
    // signed number. Mark such places with a cast before generating code.
    AstNode Resolve(AstNode e, Sign context)
    {
        if (Const(e) != null) return e;
        T At<T>(T node) where T : AstNode { node.Line = e.Line; return node; }
        var kind = Kind(e) == Sign.Neutral ? context : Kind(e);
        switch (e)
        {
            case NotNode n: return At(new NotNode(Resolve(n.Value, Sign.Neutral)));
            case InvertNode i: return At(new InvertNode(Resolve(i.Value, kind)));
            case CastNode c: return At(new CastNode(c.Width, c.Signed, Resolve(c.Value, c.Signed ? Sign.Signed : Sign.Neutral)));
            case IndexNode element: return At(new IndexNode(element.Name, Resolve(element.Index, Sign.Neutral)));
            case CallNode call:
                routines.TryGetValue(call.Name, out var target);
                return At(new CallNode(call.Name, call.Args.Select((a, i) => a is StringNode ? a : Resolve(a,
                    i < target?.Definition.Parameters.Count && target.Definition.Parameters[i].Signed ? Sign.Signed : Sign.Neutral)).ToList()));
            case BinOpNode { Op: "&&" or "||" } b:
                return At(new BinOpNode(Resolve(b.Left, Sign.Neutral), b.Op, Resolve(b.Right, Sign.Neutral)));
            case BinOpNode b when IsCondition(b.Op):
            {
                var both = Kind(b.Left) == Sign.Signed || Kind(b.Right) == Sign.Signed ? Sign.Signed : Sign.Neutral;
                return At(new BinOpNode(Resolve(b.Left, both), b.Op, Resolve(b.Right, both)));
            }
            case BinOpNode b:
            {
                bool shift = b.Op is "<<" or ">>";
                AstNode left = Resolve(b.Left, kind), right = Resolve(b.Right, shift ? Sign.Neutral : kind);
                if (b.Op is "/" or "%" or ">>" && kind == Sign.Signed && Kind(b) == Sign.Neutral && (Width(b) == 2 || MayOverflow(b)))
                    left = At(new CastNode(2, true, left));
                return At(new BinOpNode(left, b.Op, right));
            }
            default: return e;
        }
    }

    // For an expression of width 1: could a 16-bit calculation give more than
    // the zero-extended byte? For example 200 + 100, or ~0.
    static bool MayOverflow(AstNode e)
    {
        if (Const(e) is long value) return value is < 0 or > 255;
        return e switch
        {
            InvertNode => true,
            BinOpNode b when IsCondition(b.Op) => false,
            BinOpNode { Op: "+" or "-" or "*" or "<<" } => true,
            BinOpNode { Op: ">>" } b => MayOverflow(b.Left),
            BinOpNode b => MayOverflow(b.Left) || MayOverflow(b.Right),
            _ => false
        };
    }

    bool IsByte(AstNode e) => Width(e) == 1 && !MayOverflow(e);

    // The low byte of + - * & | ^ << ~ only needs the low bytes of the operands.
    // Not so if a byte division or right shift below must be done in 16 bits.
    bool NeedsWord(AstNode e) => Const(e) == null && e switch
    {
        InvertNode i => NeedsWord(i.Value),
        CastNode { Width: 2 } c => NeedsWord(c.Value),
        BinOpNode b when IsCondition(b.Op) => false,
        BinOpNode { Op: "/" or "%" or ">>" } b => Width(b) == 1 && MayOverflow(b),
        BinOpNode { Op: "<<" } b => NeedsWord(b.Left),
        BinOpNode b => NeedsWord(b.Left) || NeedsWord(b.Right),
        _ => false
    };

    void Call(CallNode call, int tmp, bool needsValue)
    {
        if (!routines.TryGetValue(call.Name, out var target) || call.Name == "main" || vars.ContainsKey(call.Name))
            throw new Exception("Invalid function call " + call.Name);
        var parameters = target.Definition.Parameters;
        if (call.Args.Count != parameters.Count)
            throw new Exception($"Wrong argument count for {call.Name}");
        if (needsValue && target.Definition.ReturnType == "void")
            throw new Exception($"Void function {call.Name} has no value");
        current.Calls.Add(target);

        // In f(x, f(y,z)) the inner call could overwrite x. Stage arguments
        // in caller scratch if a later argument can call another routine.
        bool stage = call.Args.Skip(1).Any(ContainsCall);
        int offset = 0;
        for (int i = 0; i < call.Args.Count; offset += parameters[i++].Width)
            Store(call.Args[i], parameters[i].Width, parameters[i].Signed, stage ? tmp + offset : target.Parameters + offset, stage ? tmp + offset + 2 : tmp);
        for (int i = 0; stage && i < offset; i++)
        {
            Emit("LDA " + Addr(tmp + i));
            Emit("STA " + Addr(target.Parameters + i));
        }
        Emit("JSR " + target.Label);
    }

    // Evaluate into a variable or temporary.
    void Store(AstNode value, int width, bool signed, int address, int tmp)
    {
        if (signed && value is NumberNode { Value: > 32767 } n) throw new Exception($"Constant {n.Value} does not fit in int16_t");
        if (address >= localStart && address < localEnd) Slot(address + width - 1);
        if (width == 2)
        {
            Word(value, address, tmp);
            return;
        }
        ByteExpr(value, tmp);
        Emit("STA " + Addr(address));
    }

    void ByteExpr(AstNode value, int tmp)
    {
        if (value is NumberNode { Value: > 255 } n) throw new Exception($"Constant {n.Value} does not fit in uint8_t");
        Expr(value, tmp);
    }

    // Instruction operands for the two halves of a value. Address is set when
    // both halves are neighbours in RAM, Value when it is a constant.
    record Pair(string Hi, string Lo, int? Address = null, int? Value = null)
    {
        public string? X => Address is int a ? Addr(a) : Value is int v ? $"#0x{v:X4}" : null;
    }
    const string Zero = "#0x00";
    static Pair Memory(int address) => new(Addr(address), Addr(address + 1), address);
    static Pair Low(string operand) => new(Zero, operand, null, operand[0] == '#' ? Convert.ToInt32(operand[3..], 16) : null);
    static Pair Number(long value) => new($"#0x{value >> 8 & 255:X2}", $"#0x{value & 255:X2}", null, (int)(value & 65535));

    // Values that need no code: constants, variables, fixed elements, and the
    // halves of those.
    Pair? Simple(AstNode expr)
    {
        if (Const(expr) is long value) return Number(value);
        switch (expr)
        {
            case VarNode v:
            {
                var variable = Lookup(v.Name, true);
                if (globals.TryGetValue(v.Name, out var g) && g.Node.Constant) return Fixed(g.Node, 0);
                return variable.Width == 2 ? Memory(variable.Address) : Low(Addr(variable.Address));
            }
            case IndexNode element when Const(element.Index) is long n:
            {
                var array = Array(element, false);
                if (array.Node.Constant) return Fixed(array.Node, (int)n);
                if (array.Label != null) return null;
                int address = array.Address + (int)n * array.Node.Width;
                return array.Node.Width == 2 ? Memory(address) : Low(Addr(address));
            }
            case CastNode c when Simple(c.Value) is Pair p:
                return c.Width == 2 ? p : Low(p.Lo);
            case BinOpNode { Op: ">>" } b when Const(b.Right) == 8 && Kind(b.Left) != Sign.Signed && Simple(b.Left) is Pair p:
                return Low(p.Hi);
            case BinOpNode { Op: "&" } b when Const(b.Right) == 255 && Simple(b.Left) is Pair p:
                return Low(p.Lo);
            default: return null;
        }
    }

    static Pair Fixed(GlobalNode node, int n) =>
        Number(node.Width == 1 ? node.Data![n] : node.Data![n * 2] << 8 | node.Data[n * 2 + 1]);

    string? Operand(AstNode expr) => Simple(expr)?.Lo ??
        (expr is BinOpNode { Op: ">>" } b && Const(b.Right) == 8 && Kind(b.Left) == Sign.Signed ? Simple(b.Left)?.Hi : null);

    static int Log2(long value) => value > 0 && (value & value - 1) == 0 ? System.Numerics.BitOperations.Log2((ulong)value) : -1;

    void Runtime(string name)
    {
        runtime.Add(name);
        Emit("JSR " + name);
    }

    // A = left op right for & | ^. MyCPU only has immediate forms, so a
    // variable operand is written into the instruction.
    void Logic(string op, string left, string right)
    {
        if (left[0] == '#') (left, right) = (right, left);
        var (name, opcode) = op == "&" ? ("ANDA", 0x33) : op == "|" ? ("ORA", 0x17) : ("XORA", 0x18);
        if (right[0] == '#')
        {
            if (op == "&" && right == Zero) { Emit("CLRA"); return; }
            if (left != "A") Emit("LDA " + left);
            if (right != (op == "&" ? "#0xFF" : Zero)) Emit($"{name} {right}");
            return;
        }
        string operand = "PATCH" + serial++;
        if (left == "A") (left, right) = (right, left);
        if (right != "A") Emit("LDA " + right);
        Emit("STA " + operand);
        Emit("LDA " + left);
        Emit($"DB 0x{opcode:X2} ; {name} value");
        Label(operand);
        Emit("DB 0x00");
    }

    // Low byte of the value in A. Values that do not fit in an operand are
    // saved above the locals, from tmp upward.
    void Expr(AstNode expr, int tmp)
    {
        if (Operand(expr) is string simple)
        {
            Emit("LDA " + simple);
            return;
        }
        bool division = expr is BinOpNode { Op: "/" or "%" or ">>" };
        if (division && Width(expr) == 2 || (Width(expr) == 2 || expr is CastNode { Width: 2 }) && NeedsWord(expr))
        {
            Slot(tmp + 1);
            Word(expr, tmp, tmp + 2);
            Emit("LDA " + Addr(tmp + 1));
            return;
        }
        switch (expr)
        {
            case CallNode { Name: "uart_getc", Args.Count: 0 }:
                receive = true;
                Emit("JSR RX");
                break;
            case CallNode { Name: "uart_ready", Args.Count: 0 }:
                ready = true;
                Emit("JSR RXREADY");
                break;
            case CallNode { Name: "nes_read", Args.Count: 0 }:
                pad = true;
                Emit("JSR NESREAD");
                break;
            case CallNode call:
                Call(call, tmp, true);
                if (Width(call) == 2)
                {
                    Emit("STX " + Addr(W));
                    Emit("LDA " + Addr(W + 1));
                }
                break;
            case IndexNode element:
            {
                var array = Array(element, false);
                if (array.Node.Width == 2)
                {
                    Element(array, element.Index, tmp, false, "LDA", _ => { }, _ => { });
                    break;
                }
                Element(array, element.Index, tmp, true, "LDA", _ => { }, _ => { });
                break;
            }
            case CastNode cast:
                Expr(cast.Value, tmp);
                break;
            case InvertNode invert:
                Expr(invert.Value, tmp);
                Emit("NOTA");
                break;
            case NotNode or BinOpNode when expr is NotNode || IsCondition(((BinOpNode)expr).Op):
            {
                int id = serial++;
                Branch(expr, false, "FALSE" + id, tmp);
                Emit("LDA #0x01");
                Emit("JMP BOOL" + id);
                Label("FALSE" + id);
                Emit("CLRA");
                Label("BOOL" + id);
                break;
            }
            case BinOpNode { Op: "&" or "|" or "^" } logic:
            {
                var (left, right) = Operand(logic.Left) != null ? (logic.Right, logic.Left) : (logic.Left, logic.Right);
                if (Operand(right) is string operand)
                {
                    Expr(left, tmp);
                    Logic(logic.Op, "A", operand);
                    break;
                }
                Expr(left, tmp);
                Emit("STA " + Addr(Slot(tmp)));
                Expr(right, tmp + 1);
                Logic(logic.Op, Addr(tmp), "A");
                break;
            }
            case BinOpNode { Op: "-" } minus when Const(minus.Right) is long n:
                Expr(minus.Left, tmp);
                if ((n & 255) != 0) Emit($"ADDA #0x{-n & 255:X2}");
                break;
            case BinOpNode { Op: "+" or "-" } sum:
            {
                bool minus = sum.Op == "-";
                if (!minus && Operand(sum.Right) is string addend)
                {
                    Expr(sum.Left, tmp);
                    Emit("ADDA " + addend);
                    break;
                }
                Expr(sum.Right, tmp);
                if (minus) { Emit("NOTA"); Emit("INCA"); }
                if (Const(sum.Left) is long zero && (zero & 255) == 0) break;
                if (Operand(sum.Left) is string other) Emit("ADDA " + other);
                else
                {
                    Emit("STA " + Addr(Slot(tmp)));
                    Expr(sum.Left, tmp + 1);
                    Emit("ADDA " + Addr(tmp));
                }
                break;
            }
            case BinOpNode { Op: "<<" or ">>" } shift:
                if (Const(shift.Right) is long count)
                {
                    ByteShift(shift.Left, shift.Op, count, tmp);
                    break;
                }
                string? value = Operand(shift.Left);
                if (value == null)
                {
                    Expr(shift.Left, tmp);
                    value = Addr(Slot(tmp++));
                    Emit("STA " + value);
                }
                Expr(shift.Right, tmp);
                Emit("STA 0x0025");
                Emit("LDA " + value);
                Runtime(shift.Op == "<<" ? "SHL8" : "SHR8");
                break;
            case BinOpNode { Op: "*" } product:
            {
                var (left, right) = Const(product.Left) != null ? (product.Right, product.Left) : (product.Left, product.Right);
                if (Const(right) is long factor)
                {
                    factor &= 255;
                    if (factor == 0) Emit("CLRA");
                    else if (Log2(factor) is >= 0 and var bits) ByteShift(left, "<<", bits, tmp);
                    else
                    {
                        // Double and add, from the top bit of the constant.
                        string? once = Operand(left);
                        Expr(left, tmp);
                        if (once == null) Emit("STA " + (once = Addr(Slot(tmp))));
                        for (int bit = Log2Floor(factor) - 1; bit >= 0; bit--)
                        {
                            Emit("SLLA");
                            if ((factor >> bit & 1) != 0) Emit("ADDA " + once);
                        }
                    }
                    break;
                }
                ByteOperands(left, right, tmp);
                Runtime("MUL8");
                Emit("LDA " + Addr(W + 1));
                break;
            }
            case BinOpNode { Op: "/" or "%" } divide:
                if (Const(divide.Right) is long divisor)
                {
                    // Here the width is one, so the divisor is a byte.
                    divisor &= 255;
                    if (divisor == 0) throw new Exception("Division by zero");
                    if (Log2(divisor) is >= 0 and var power)
                    {
                        if (divide.Op == "/") ByteShift(divide.Left, ">>", power, tmp);
                        else
                        {
                            Expr(divide.Left, tmp);
                            Logic("&", "A", $"#0x{divisor - 1:X2}");
                        }
                        break;
                    }
                }
                ByteOperands(divide.Left, divide.Right, tmp);
                Runtime("DIV8");
                if (divide.Op == "%") Emit("LDA " + Addr(REM + 1));
                break;
            default: throw new Exception("Expected a number");
        }
    }

    static int Log2Floor(long value) => System.Numerics.BitOperations.Log2((ulong)value);

    void ByteShift(AstNode value, string op, long count, int tmp)
    {
        if (count < 0) throw new Exception("Negative shift");
        if (count > 7)
        {
            if (ContainsCall(value)) Expr(value, tmp);
            Emit("CLRA");
            return;
        }
        Expr(value, tmp);
        for (int i = 0; i < count; i++) Emit(op == "<<" ? "SLLA" : "SRLA");
    }

    // Low halves of W and V. Runtime routines inside either operand have
    // finished when the last one is copied.
    void ByteOperands(AstNode left, AstNode right, int tmp)
    {
        if (Operand(right) is string simple)
        {
            Expr(left, tmp);
            Emit("STA " + Addr(W + 1));
            Emit("LDA " + simple);
            Emit("STA " + Addr(V + 1));
            return;
        }
        string? first = Operand(left);
        if (first == null)
        {
            Expr(left, tmp);
            first = Addr(Slot(tmp++));
            Emit("STA " + first);
        }
        Expr(right, tmp);
        Emit("STA " + Addr(V + 1));
        Emit("LDA " + first);
        Emit("STA " + Addr(W + 1));
    }

    // Copy a 16-bit value.
    void Copy(Pair from, int to)
    {
        if (from.Address == to) return;
        if (from.X is string x)
        {
            Emit("LDX " + x);
            Emit("STX " + Addr(to));
            return;
        }
        Emit("LDA " + from.Lo);
        Emit("STA " + Addr(to + 1));
        Emit("LDA " + from.Hi);
        Emit("STA " + Addr(to));
    }

    // Operand for a 16-bit instruction sequence, evaluated into tmp if needed.
    Pair Get(AstNode e, ref int tmp)
    {
        if (Simple(e) is Pair simple) return simple;
        if (IsByte(e))
        {
            Expr(e, tmp);
            int at = Slot(tmp++);
            Emit("STA " + Addr(at));
            return Low(Addr(at));
        }
        int address = tmp;
        Slot(address + 1);
        tmp += 2;
        Word(e, address, tmp);
        return Memory(address);
    }

    // Evaluate in 16 bits and store at dest. Sequences write the low byte of
    // dest first and read only high bytes after that, so x = x + y is safe.
    void Word(AstNode e, int dest, int tmp)
    {
        string hi = Addr(dest), lo = Addr(dest + 1);
        if (Simple(e) is Pair simple)
        {
            Copy(simple, dest);
            return;
        }
        if (IsByte(e))
        {
            Expr(e, tmp);
            Emit("STA " + lo);
            Emit("CLRA");
            Emit("STA " + hi);
            return;
        }
        switch (e)
        {
            case CastNode { Width: 1 } cast:
                Expr(cast.Value, tmp);
                Emit("STA " + lo);
                Emit("CLRA");
                Emit("STA " + hi);
                return;
            case CastNode cast:
                Word(cast.Value, dest, tmp);
                return;
            case CallNode call:
                Call(call, tmp, true);
                Emit("STX " + hi);
                return;
            case IndexNode element:
                Element(Array(element, false), element.Index, tmp, true, "LDA", _ => { },
                    high => Emit("STA " + (high ? hi : lo)));
                return;
            case InvertNode invert:
            {
                var p = Get(invert.Value, ref tmp);
                Emit("LDA " + p.Lo);
                Emit("NOTA");
                Emit("STA " + lo);
                Emit("LDA " + p.Hi);
                Emit("NOTA");
                Emit("STA " + hi);
                return;
            }
            case BinOpNode { Op: "<<" or ">>" } shift:
                WordShift(shift, dest, tmp);
                return;
            case BinOpNode { Op: "*" } product:
                Multiply(product, dest, tmp);
                return;
            case BinOpNode { Op: "/" or "%" } divide:
                Divide(divide, dest, tmp);
                return;
            case BinOpNode { Op: "&" or "|" or "^" } logic:
            {
                Pair a = Get(logic.Left, ref tmp), b = Get(logic.Right, ref tmp);
                Logic(logic.Op, a.Lo, b.Lo);
                Emit("STA " + lo);
                Logic(logic.Op, a.Hi, b.Hi);
                Emit("STA " + hi);
                return;
            }
            case BinOpNode { Op: "+" or "-" } sum:
            {
                var (left, right) = sum.Op == "+" && Const(sum.Left) != null ? (sum.Right, sum.Left) : (sum.Left, sum.Right);
                Pair a = Get(left, ref tmp), b = Get(right, ref tmp);
                if (b.Value is int n)
                {
                    n = (sum.Op == "-" ? -n : n) & 65535;
                    if (n <= 3 && a.X is string x)
                    {
                        Emit("LDX " + x);
                        for (int i = 0; i < n; i++) Emit("INCX");
                        Emit("STX " + hi);
                        return;
                    }
                    b = Number(n);
                }
                else if (sum.Op == "-")
                {
                    // a - b = a + ~b + 1
                    Emit("LDA " + b.Lo);
                    Emit("NOTA");
                    Emit("SCF");
                    Emit("ADCA " + a.Lo);
                    Emit("STA " + lo);
                    Emit("LDA " + b.Hi);
                    Emit("NOTA");
                    Emit("ADCA " + a.Hi);
                    Emit("STA " + hi);
                    return;
                }
                Emit("LDA " + a.Lo);
                Emit("ADDA " + b.Lo);
                Emit("STA " + lo);
                Emit("LDA " + a.Hi);
                Emit("ADCA " + b.Hi);
                Emit("STA " + hi);
                return;
            }
            default: throw new Exception("Expected a number");
        }
    }

    void Double(int address)
    {
        Emit("LDA " + Addr(address + 1));
        Emit("SLLA");
        Emit("STA " + Addr(address + 1));
        Emit("LDA " + Addr(address));
        Emit("ADCA " + Addr(address));
        Emit("STA " + Addr(address));
    }

    void ShiftBy(Pair p, string op, int count, int dest)
    {
        string hi = Addr(dest), lo = Addr(dest + 1);
        if (count > 15) Copy(Number(0), dest);
        else if (count >= 8)
        {
            Emit("LDA " + (op == "<<" ? p.Lo : p.Hi));
            for (int i = 8; i < count; i++) Emit(op == "<<" ? "SLLA" : "SRLA");
            Emit("STA " + (op == "<<" ? hi : lo));
            Emit("CLRA");
            Emit("STA " + (op == "<<" ? lo : hi));
        }
        else if (op == ">>")
        {
            Copy(p, dest);
            for (int i = 0; i < count; i++) { Emit("SRL " + hi); Emit("RRC " + lo); }
        }
        else if (count < 4)
        {
            Copy(p, dest);
            for (int i = 0; i < count; i++) Double(dest);
        }
        else
        {
            // Memory only rotates right. Append a zero byte in V, go right by
            // 8 - count and keep the lower 16 of the 24 bits.
            Copy(p, W);
            Emit("CLRA");
            Emit("STA " + Addr(V));
            for (int i = count; i < 8; i++)
            {
                Emit("SRL " + Addr(W));
                Emit("RRC " + Addr(W + 1));
                Emit("RRC " + Addr(V));
            }
            Copy(Memory(W + 1), dest);
        }
    }

    // Shift right and keep the sign.
    void SignedShift(Pair p, int count, int dest)
    {
        string hi = Addr(dest), lo = Addr(dest + 1);
        if (count < 8) Copy(p, dest);
        else
        {
            // The high byte moves down and its sign fills the high byte.
            count = Math.Min(count, 15) - 8;
            string skip = "SKIP" + serial++;
            Emit("LDA " + p.Hi);
            Emit("STA " + lo);
            Emit("SLLA");
            Emit("CLRA");
            Emit("JRNC " + skip);
            Emit("NOTA");
            Label(skip);
            Emit("STA " + hi);
        }
        for (int i = 0; i < count; i++)
        {
            Emit("LDA " + hi);
            Emit("SLLA");
            Emit("RRC " + hi);
            Emit("RRC " + lo);
        }
    }

    void WordShift(BinOpNode shift, int dest, int tmp)
    {
        bool signed = shift.Op == ">>" && Kind(shift.Left) == Sign.Signed;
        var p = Get(shift.Left, ref tmp);
        if (Const(shift.Right) is long count)
        {
            if (signed)
            {
                SignedShift(p, (int)Math.Min(count, 15), dest);
                return;
            }
            ShiftBy(p, shift.Op, (int)Math.Min(count, 16), dest);
            return;
        }
        Expr(shift.Right, tmp);
        Emit("STA 0x0025");
        Copy(p, W);
        Runtime(shift.Op == "<<" ? "SHL16" : signed ? "SAR16" : "SHR16");
        Copy(Memory(W), dest);
    }

    void Multiply(BinOpNode product, int dest, int tmp)
    {
        var (left, right) = Const(product.Left) != null ? (product.Right, product.Left) : (product.Left, product.Right);
        if (Const(right) is long factor)
        {
            factor &= 65535;
            int bits = factor == 0 ? 0 : Log2Floor(factor), adds = System.Numerics.BitOperations.PopCount((ulong)factor) - 1;
            if (adds <= 0 || bits + adds <= 5)
            {
                var once = Get(left, ref tmp);
                if (factor == 0) Copy(Number(0), dest);
                else if (adds == 0) ShiftBy(once, "<<", bits, dest);
                else
                {
                    Copy(once, W);
                    for (int bit = bits - 1; bit >= 0; bit--)
                    {
                        Double(W);
                        if ((factor >> bit & 1) == 0) continue;
                        Emit("LDA " + Addr(W + 1));
                        Emit("ADDA " + once.Lo);
                        Emit("STA " + Addr(W + 1));
                        Emit("LDA " + Addr(W));
                        Emit("ADCA " + once.Hi);
                        Emit("STA " + Addr(W));
                    }
                    Copy(Memory(W), dest);
                }
                return;
            }
        }
        if (IsByte(left) && IsByte(right))
        {
            ByteOperands(left, right, tmp);
            Runtime("MUL8");
        }
        else
        {
            WordOperands(left, right, tmp);
            runtime.Add("MUL8");
            Runtime("MUL16");
        }
        Copy(Memory(W), dest);
    }

    void WordOperands(AstNode left, AstNode right, int tmp)
    {
        Pair a = Get(left, ref tmp), b = Get(right, ref tmp);
        Copy(a, W);
        Copy(b, V);
    }

    void Divide(BinOpNode divide, int dest, int tmp)
    {
        if (IsSigned(divide.Left, divide.Op, divide.Right))
        {
            if (Const(divide.Right) is long by)
            {
                if (by == 0) throw new Exception("Division by zero");
                if (divide.Op == "/" && Log2(by) is > 0 and < 15 and var bits)
                {
                    // Division rounds toward zero, a shift rounds down.
                    var p = Get(divide.Left, ref tmp);
                    var bias = Number(by - 1);
                    string skip = "SKIP" + serial++;
                    Copy(p, dest);
                    Emit("LDA " + Addr(dest));
                    Emit("SLLA");
                    Emit("JRNC " + skip);
                    Emit("LDA " + Addr(dest + 1));
                    Emit("ADDA " + bias.Lo);
                    Emit("STA " + Addr(dest + 1));
                    Emit("LDA " + Addr(dest));
                    Emit("ADCA " + bias.Hi);
                    Emit("STA " + Addr(dest));
                    Label(skip);
                    SignedShift(Memory(dest), bits, dest);
                    return;
                }
            }
            WordOperands(divide.Left, divide.Right, tmp);
            runtime.UnionWith(["DIV8", "DIV16"]);
            Runtime("DIVS16");
            Copy(Memory(divide.Op == "/" ? W : REM), dest);
            return;
        }
        if (Const(divide.Right) is long divisor)
        {
            divisor &= 65535;
            if (divisor == 0) throw new Exception("Division by zero");
            if (Log2(divisor) is >= 0 and var power)
            {
                var p = Get(divide.Left, ref tmp);
                if (divide.Op == "/") ShiftBy(p, ">>", power, dest);
                else
                {
                    var mask = Number(divisor - 1);
                    Logic("&", p.Lo, mask.Lo);
                    Emit("STA " + Addr(dest + 1));
                    Logic("&", p.Hi, mask.Hi);
                    Emit("STA " + Addr(dest));
                }
                return;
            }
        }
        WordOperands(divide.Left, divide.Right, tmp);
        runtime.Add("DIV8");
        Runtime("DIV16");
        Copy(Memory(divide.Op == "/" ? W : REM), dest);
    }

    // Read or write one array element. The callbacks run before and after the
    // access to each byte. Before may only change A. After must keep X.
    // Without both, only the low byte of a 16-bit element is accessed.
    void Element(Storage array, AstNode index, int tmp, bool both, string op, Action<bool> before, Action<bool> after)
    {
        bool word = array.Node.Width == 2, big = array.Node.Size > 256;
        string at = array.Label ?? Addr(array.Address);
        if (!word && !big)
        {
            Expr(index, tmp);
            Access(array, op, () => before(false));
            after(false);
            return;
        }
        if (word && array.Label == null && array.Node.Bytes <= 256)
        {
            // Inside one page, twice the index fits in the low address byte.
            int start = (array.Address + (both ? 0 : 1)) & 255;
            Expr(index, tmp);
            Emit("SLLA");
            if (start != 0) Emit($"ADDA #0x{start:X2}");
            string first = "INDEX" + serial++, second = "INDEX" + serial++;
            if (both) { Emit("STA " + first); Emit("INCA"); }
            Emit("STA " + second);
            foreach (bool high in both ? new[] { true, false } : new[] { false })
            {
                before(high);
                Emit($"DB 0x{(op == "LDA" ? 0x2A : 0x31):X2} ; {op} {array.Node.Name}[index] {(high ? "high" : "low")}");
                Emit($"DB 0x{array.Address >> 8:X2}");
                Label(high ? first : second);
                Emit("DB 0x00");
                after(high);
            }
            return;
        }
        // Otherwise X holds the offset.
        if (!word && Simple(index) is { X: string x }) Emit("LDX " + x);
        else
        {
            if (big) Word(index, XP, tmp);
            if (!big)
            {
                Expr(index, tmp);
                Emit("SLLA");
                Emit("STA " + Addr(XP + 1));
                Emit("CLRA");
                Emit("ADCA #0x00");
                Emit("STA " + Addr(XP));
            }
            else if (word) Double(XP);
            Emit("LDX " + Addr(XP));
        }
        if (word && both)
        {
            before(true);
            Emit($"{op} ({at},X)");
            after(true);
        }
        if (word) Emit("INCX");
        before(false);
        Emit($"{op} ({at},X)");
        after(false);
    }

    // Byte element, index in A. Reload runs just before the access and may only change A.
    void Access(Storage array, string op, Action reload)
    {
        if (array.Label != null)
        {
            // Start code keeps the high byte at $0024 zero.
            Emit("STA 0x0025");
            Emit("LDX 0x0024");
            reload();
            Emit($"{op} ({array.Label},X)");
            return;
        }
        // Patch the index into the instruction. LDX and LDA (addr,X) take
        // twice as long. DB spells out the instruction to label its last byte.
        if ((array.Address & 255) != 0) Emit($"ADDA #0x{array.Address & 255:X2}");
        string operand = "INDEX" + serial++;
        Emit("STA " + operand);
        reload();
        Emit($"DB 0x{(op == "LDA" ? 0x2A : 0x31):X2} ; {op} {array.Node.Name}[index]");
        Emit($"DB 0x{array.Address >> 8:X2}");
        Label(operand);
        Emit("DB 0x00");
    }

    void Assign(AssignNode a)
    {
        if (a.Target is VarNode v)
        {
            var variable = Lookup(v.Name, false);
            Store(Resolve(a.Expr, variable.Signed ? Sign.Signed : Sign.Neutral), variable.Width, variable.Signed, variable.Address, next);
            initialized.Add(v.Name);
            return;
        }
        var element = (IndexNode)a.Target;
        var array = Array(element, true);
        int width = array.Node.Width;
        if (a.Expr is BinOpNode b && ReferenceEquals(b.Left, element) && ContainsCall(element.Index))
            throw new Exception("Store the index in a variable before changing this element");
        a = new AssignNode(element, Resolve(a.Expr, array.Node.Signed ? Sign.Signed : Sign.Neutral));
        if (Const(element.Index) is long n && array.Label == null)
        {
            Store(a.Expr, width, array.Node.Signed, array.Address + (int)n * width, next);
            return;
        }
        int tmp = next;
        Pair value;
        if (Simple(a.Expr) is Pair simple && !(width == 1 && a.Expr is NumberNode { Value: > 255 })) value = simple;
        else if (width == 2) value = Get(a.Expr, ref tmp);
        else
        {
            Store(a.Expr, 1, false, tmp, tmp);
            value = Low(Addr(tmp++));
        }
        Element(array, Resolve(element.Index, Sign.Neutral), tmp, true, "STA", high => Emit("LDA " + (high ? value.Hi : value.Lo)), _ => { });
    }

    // Jump to target when the condition equals wanted, otherwise fall through.
    void Branch(AstNode condition, bool wanted, string target, int tmp)
    {
        switch (condition)
        {
            case var constant when Const(constant) is long n:
                if (n != 0 == wanted) Emit("JMP " + target);
                return;
            case NotNode not:
                Branch(not.Value, !wanted, target, tmp);
                return;
            case BinOpNode { Op: "&&" or "||" } logic:
                if (logic.Op == "||" == wanted)
                {
                    Branch(logic.Left, wanted, target, tmp);
                    Branch(logic.Right, wanted, target, tmp);
                }
                else
                {
                    string skip = "SKIP" + serial++;
                    Branch(logic.Left, !wanted, skip, tmp);
                    Branch(logic.Right, wanted, target, tmp);
                    Label(skip);
                }
                return;
            case BinOpNode { Op: "==" or "!=" or "<" or ">" or "<=" or ">=" } wide when Width(wide.Left) == 2 || Width(wide.Right) == 2:
                CompareWords(wide, wanted, target, tmp);
                return;
            case BinOpNode { Op: "==" or "!=" } equal:
            {
                var (left, right) = Operand(equal.Right) == null && Operand(equal.Left) != null
                    ? (equal.Right, equal.Left) : (equal.Left, equal.Right);
                Compare("TEQA", left, right, tmp);
                Emit((equal.Op == "==" == wanted ? "JEQ " : "JNE ") + target);
                return;
            }
            case BinOpNode { Op: "<" or ">" or "<=" or ">=" } order:
            {
                // CMPA sets carry when A >= operand. Express each test that way.
                var (left, op, right) = (order.Left, order.Op, order.Right);
                if (op is ">" or "<=")
                {
                    if (Const(right) is long n && (n & 255) < 255)
                        (op, right) = (op == ">" ? ">=" : "<", new NumberNode((int)(n & 255) + 1));
                    else (left, op, right) = (right, op == ">" ? "<" : ">=", left);
                }
                Compare("CMPA", left, right, tmp);
                // Carry branches are relative. Jump over an absolute JMP so
                // long bodies fit.
                string skip = "SKIP" + serial++;
                Emit((op == ">=" == wanted ? "JRNC " : "JRUGE ") + skip);
                Emit("JMP " + target);
                Label(skip);
                return;
            }
            default:
                if (Width(condition) == 2)
                {
                    CompareWords(new BinOpNode(condition, "!=", new NumberNode(0)), wanted, target, tmp);
                    return;
                }
                Expr(condition, tmp);
                Emit("TEQA #0x00");
                Emit((wanted ? "JNE " : "JEQ ") + target);
                return;
        }
    }

    void CompareWords(BinOpNode test, bool wanted, string target, int tmp)
    {
        bool signed = test.Op is not ("==" or "!=") && IsSigned(test.Left, test.Op, test.Right);
        Pair a = Get(test.Left, ref tmp), b = Get(test.Right, ref tmp);
        string op = test.Op, skip = "SKIP" + serial++;
        if (op is "==" or "!=")
        {
            bool equal = op == "==" == wanted;
            if (a.Value != null) (a, b) = (b, a);
            if (b.X is string x && x[0] == '#' && a.X is string from)
            {
                Emit("LDX " + from);
                Emit("TEQX " + x);
            }
            else
            {
                if (a.Hi != Zero || b.Hi != Zero)
                {
                    Emit("LDA " + a.Hi);
                    Emit("TEQA " + b.Hi);
                    Emit("JNE " + (equal ? skip : target));
                }
                Emit("LDA " + a.Lo);
                Emit("TEQA " + b.Lo);
            }
            Emit((equal ? "JEQ " : "JNE ") + target);
            Label(skip);
            return;
        }
        if (op is ">" or "<=") (a, op, b) = (b, op == ">" ? "<" : ">=", a);
        if (signed && b.Value == 0)
        {
            // The sign bit tells.
            Emit("LDA " + a.Hi);
            Emit("SLLA");
            Emit((op == ">=" == wanted ? "JRUGE " : "JRNC ") + skip);
            Emit("JMP " + target);
            Label(skip);
            return;
        }
        if (signed)
        {
            // As below with both sign bits inverted, which puts negative
            // numbers under positive ones.
            string? Constant(Pair p, int flip) => p.Hi[0] == '#' ? $"#0x{Convert.ToInt32(p.Hi[3..], 16) ^ flip:X2}" : null;
            string? left = Constant(a, 0x80), right = Constant(b, 0x7F);
            if (left == null && right == null)
            {
                Emit("LDA " + b.Hi);
                Emit("XORA #0x7F");
                Emit("STA " + (right = Addr(V + 2)));
            }
            Emit("LDA " + a.Lo);
            Emit("CMPA " + b.Lo);
            Emit("LDA " + (left == null ? a.Hi : b.Hi));
            Emit(left == null ? "XORA #0x80" : "XORA #0x7F");
            Emit("ADCA " + (left ?? right));
            Emit((op == ">=" == wanted ? "JRNC " : "JRUGE ") + skip);
            Emit("JMP " + target);
            Label(skip);
            return;
        }
        // Carry of a + ~b + 1 is set when a >= b. CMPA does the low half.
        Emit("LDA " + a.Lo);
        Emit("CMPA " + b.Lo);
        Emit("LDA " + b.Hi);
        Emit("NOTA");
        Emit("ADCA " + a.Hi);
        Emit((op == ">=" == wanted ? "JRNC " : "JRUGE ") + skip);
        Emit("JMP " + target);
        Label(skip);
    }

    void Compare(string op, AstNode left, AstNode right, int tmp)
    {
        if (Operand(right) is string operand) Expr(left, tmp);
        else
        {
            Expr(right, tmp);
            operand = Addr(Slot(tmp));
            Emit("STA " + operand);
            Expr(left, tmp + 1);
        }
        Emit($"{op} {operand}");
    }

    void LeaveScope(int first, IEnumerable<string> known)
    {
        foreach (string key in vars.Keys.Where(k => vars[k].Address >= first).ToArray()) vars.Remove(key);
        next = first;
        initialized.Clear();
        initialized.UnionWith(known.Where(vars.ContainsKey));
    }

    void Conditional(IfNode branch)
    {
        int id = serial++, first = next;
        Branch(Resolve(branch.Condition, Sign.Neutral), false, "ELSE" + id, next);
        var before = initialized.ToArray();
        foreach (var item in branch.Yes) Statement(item);
        var yes = initialized.ToArray();
        LeaveScope(first, before);
        if (branch.No.Count > 0 && !Leaves(branch.Yes)) Emit("JMP ENDIF" + id);
        Label("ELSE" + id);
        foreach (var item in branch.No) Statement(item);
        var no = initialized.ToArray();
        // An outer variable must be initialized on every path that continues.
        LeaveScope(first, Leaves(branch.Yes) ? no : Leaves(branch.No) ? yes : yes.Intersect(no).ToArray());
        if (branch.No.Count > 0) Label("ENDIF" + id);
    }

    void Repeat(LoopNode loop)
    {
        int id = serial++, first = next;
        // The loop variable belongs to the loop. The body may never run, so it
        // cannot initialize outer variables.
        foreach (var item in loop.Init) Statement(item);
        var known = initialized.ToArray();
        Label("LOOP" + id);
        Branch(Resolve(loop.Condition, Sign.Neutral), false, "DONE" + id, next);
        loops.Push(new Loop("DONE" + id, (loop.Step == null ? "LOOP" : "STEP") + id));
        int body = next;
        foreach (var item in loop.Body) Statement(item);
        loops.Pop();
        LeaveScope(body, known);
        if (loop.Step != null)
        {
            Label("STEP" + id);
            Statement(loop.Step);
        }
        Emit("JMP LOOP" + id);
        Label("DONE" + id);
        LeaveScope(first, known);
    }

    void Statement(AstNode statement)
    {
        if (statement.Line > 0) line = statement.Line;
        if (statement is CallNode) statement = Resolve(statement, Sign.Neutral);
        switch (statement)
        {
            case LoopNode loop:
                Repeat(loop);
                break;
            case IfNode branch:
                Conditional(branch);
                break;
            case BreakNode or ContinueNode:
                if (loops.Count == 0) throw new Exception("break or continue outside a loop");
                Emit("JMP " + (statement is BreakNode ? loops.Peek().Break : loops.Peek().Continue));
                break;
            case DeclarationNode d:
                Declare(d.Name, d.Width, d.Signed);
                break;
            case AssignNode a:
                Assign(a);
                break;
            case ReturnNode r:
                if ((r.Expr == null) != (current.Definition.ReturnType == "void"))
                    throw new Exception("Invalid return in " + current.Definition.Name);
                if (r.Expr != null) r = new ReturnNode(Resolve(r.Expr, current.Definition.ReturnType == "int16_t" ? Sign.Signed : Sign.Neutral));
                if (current.Definition.ReturnType is "uint16_t" or "int16_t")
                {
                    // Bytes come back in A, 16-bit values in X.
                    int tmp = next;
                    var result = Get(r.Expr!, ref tmp);
                    if (result.X == null) Copy(result, W);
                    Emit("LDX " + (result.X ?? Addr(W)));
                }
                else if (r.Expr != null) ByteExpr(r.Expr, next);
                Emit("RTS");
                break;
            case CallNode { Name: "lcd_clear", Args.Count: 0 }:
                clear = true;
                Emit("JSR LCDCLEAR");
                break;
            case CallNode { Name: "uart_print" or "lcd_print", Args: [StringNode text] } c:
                bool display = c.Name == "lcd_print";
                lcd |= display;
                uart |= !display;
                Emit($"LDX #STR{strings.Count}");
                strings.Add(text.Value);
                Emit(display ? "JSR LCDSTR" : "JSR UARTSTR");
                break;
            case CallNode { Name: "lcd_goto" or "lcd_putc", Args.Count: 1 } c:
                ByteExpr(c.Args[0], next);
                if (c.Name == "lcd_goto") Emit("ORA #0x80");
                Emit(c.Name == "lcd_goto" ? "STA 0x7C00" : "STA 0x7C01");
                break;
            case CallNode { Name: "uart_print_int", Args.Count: 1 } c:
                uart = true;
                Word(Resolve(c.Args[0], Sign.Signed), W, next);
                runtime.Add("PRINT16");
                Runtime("PRINTINT");
                break;
            case CallNode { Name: "uart_print_uint" or "uart_putc", Args.Count: 1 } c:
                uart = true;
                if (c.Name == "uart_print_uint" && Width(c.Args[0]) == 2)
                {
                    Word(c.Args[0], W, next);
                    Runtime("PRINT16");
                    break;
                }
                ByteExpr(c.Args[0], next);
                decimalPrint |= c.Name == "uart_print_uint";
                Emit(c.Name == "uart_print_uint" ? "JSR PRINTDEC" : "JSR TX");
                break;
            case CallNode { Name: "uart_getc" or "uart_ready" or "nes_read" } c:
                Expr(c, next);
                break;
            case CallNode c:
                Call(c, next, false);
                break;
            default: throw new Exception("Unsupported statement");
        }
    }

    static bool HasBreak(List<AstNode> body) => body.Any(item => item is BreakNode ||
        item is IfNode branch && (HasBreak(branch.Yes) || HasBreak(branch.No)));

    // True when control cannot reach the end of the block.
    static bool Leaves(List<AstNode> body) => body.Any(item =>
        item is ReturnNode or BreakNode or ContinueNode ||
        item is IfNode branch && Leaves(branch.Yes) && Leaves(branch.No) || Endless(item));

    static bool Endless(AstNode item) =>
        item is LoopNode { Condition: NumberNode { Value: not 0 } } loop && !HasBreak(loop.Body);

    static bool Returns(List<AstNode> body) => body.Any(item =>
        item is ReturnNode || Endless(item) || item is IfNode branch && Returns(branch.Yes) && Returns(branch.No));

    void CheckCalls()
    {
        var active = new HashSet<Routine>();
        var depths = new Dictionary<Routine,int>();
        int Depth(Routine routine)
        {
            if (depths.TryGetValue(routine, out int depth)) return depth;
            if (!active.Add(routine))
                throw new Exception("Recursive call involving " + routine.Definition.Name);
            depth = 1 + routine.Calls.Select(Depth).DefaultIfEmpty().Max();
            active.Remove(routine);
            // The stack holds 128 return addresses from $0100 to $01FF. Leave
            // eight for the loader and runtime.
            if (depth > 120) throw new Exception("Call chain exceeds hardware stack budget");
            return depths[routine] = depth;
        }
        foreach (var routine in routines.Values) Depth(routine);
    }

    void GenerateRoutine(Routine routine)
    {
        current = routine;
        var fn = routine.Definition;
        line = fn.Line;
        vars.Clear();
        initialized.Clear();
        code.AppendLine("; Function " + fn.Name);
        Label(routine.Label);
        if (fn.Name == "main") StartCode();
        next = routine.Parameters;
        foreach (var parameter in fn.Parameters)
        {
            Declare(parameter.Name, parameter.Width, parameter.Signed);
            initialized.Add(parameter.Name);
        }
        // Leave room for the deepest temporary used by any earlier routine.
        next = highWater;
        foreach (var statement in fn.Body) Statement(statement);
        if (Returns(fn.Body)) return;
        line = fn.Line;
        if (fn.ReturnType is not ("void" or "int"))
            throw new Exception("Missing return in " + fn.Name);
        if (fn.Name == "main") Emit("CLRA");
        Emit("RTS");
    }

    int arrayLow, arrayHigh = ArrayStart;     // first and last address in use

    void AddGlobals(List<GlobalNode> nodes)
    {
        int id = 0;
        var free = new List<(int Start, int End)>(scalarRam);
        foreach (var node in nodes)
        {
            line = node.Line;
            Storage storage;
            if (node.Size == 0)
            {
                int part = free.FindIndex(r => r.Start + node.Width <= r.End);
                if (part < 0) throw new Exception("Too many global variables");
                storage = new Storage(node, free[part].Start, null);
                free[part] = (free[part].Start + node.Width, free[part].End);
            }
            else storage = new Storage(node, 0, node.Data == null ? null : "TABLE" + id++);
            if (BuiltIns.Contains(node.Name) || !globals.TryAdd(node.Name, storage))
                throw new Exception("Duplicate or reserved variable " + node.Name);
        }
        // Largest first, from the top of the RAM down, so the program can grow.
        // Up to 256 bytes stay inside a page, larger ones start one.
        var pages = new int[(ArrayEnd - ArrayStart) / 256];
        bool Fits(int page, int size) => size <= 256 ? pages[page] + size <= 256 :
            page + (size + 255) / 256 <= pages.Length && pages.Skip(page).Take((size + 255) / 256).All(used => used == 0);
        foreach (var node in nodes.Where(n => n.Size > 0 && n.Data == null).OrderByDescending(n => n.Bytes))
        {
            line = node.Line;
            int size = node.Bytes;
            int page = Enumerable.Range(0, pages.Length).LastOrDefault(p => Fits(p, size), -1);
            if (page < 0) throw new Exception($"No RAM left for array {node.Name}");
            int address = ArrayStart + page * 256 + pages[page];
            for (int left = size; left > 0; left -= 256) pages[page++] += Math.Min(left, 256);
            globals[node.Name] = new Storage(node, address, null);
            arrayLow = Math.Min(arrayLow, address);
            arrayHigh = Math.Max(arrayHigh, address + size);
        }
        // tools/mycc.py compares this with the size of the program.
        code.AppendLine($"; Arrays start at {Addr(arrayLow)}");
        foreach (var g in globals.Values)
            code.AppendLine($"; {g.Node.Name}{(g.Node.Size > 0 ? $"[{g.Node.Size}]" : "")} at {g.Label ?? Addr(g.Address)}");
    }

    void ClearArrays()
    {
        if (arrayHigh <= arrayLow) return;
        // Long areas clear 8 bytes per test. They start on a page.
        int size = arrayHigh - arrayLow, step = size > 256 ? 8 : 1;
        Emit($"LDX #{Addr(arrayLow)}");
        Emit("CLRA");
        Label("ZERO");
        for (int i = 0; i < step; i++)
        {
            Emit("STA (X)");
            Emit("INCX");
        }
        Emit($"TEQX #{Addr(arrayLow + (size + step - 1) / step * step)}");
        Emit("JNE ZERO");
    }

    // RAM holds leftovers from earlier programs. C expects zeroed globals.
    void StartCode()
    {
        ClearArrays();
        var bytes = globals.Values.Where(g => g.Node.Size == 0).ToArray();
        bool tables = globals.Values.Any(g => g.Label != null);
        var values = bytes.SelectMany(g => Enumerable.Range(0, g.Node.Width)
            .Select(i => (Address: g.Address + i, Value: g.Node.Data?[i] ?? 0))).ToArray();
        if (tables || values.Any(v => v.Value == 0)) Emit("CLRA");
        if (tables) Emit("STA 0x0024");
        foreach (var v in values.Where(v => v.Value == 0)) Emit("STA " + Addr(v.Address));
        foreach (var v in values.Where(v => v.Value != 0))
        {
            Emit($"LDA #0x{v.Value:X2}");
            Emit("STA " + Addr(v.Address));
        }
    }

    public static string Compile(ProgramNode program)
    {
        // The first pass only measures the locals. The second gives the RAM after them to the globals.
        List<(int, int)> anywhere = [(0x8000, 0x9000)];
        foreach (var (start, end) in new[] { (0x26, 0x100), (0x300, 0x400), (HighLocals, RamEnd) })
        {
            var measure = new RamCodeGen(start, end, anywhere);
            try { measure.Generate(program); }
            catch (LocalsFull) { continue; }
            int used = measure.highWater;
            if (start == HighLocals)
            {
                // Only take the pages they need. Arrays end below them.
                int size = used - start, first = RamEnd - (size + 255) / 256 * 256;
                return new RamCodeGen(first, first + size, [(0x26, 0x100), (0x300, 0x400)]).Generate(program);
            }
            return new RamCodeGen(start, used, start == 0x26 ? [(used, 0x100), (0x300, 0x400)] : [(0x26, 0x100), (used, 0x400)])
                .Generate(program);
        }
        throw new Exception("Too many local variables");
    }

    string Generate(ProgramNode program)
    {
        try { return Build(program); }
        catch (Exception error) when (error is not LocalsFull)
        {
            throw new Exception(line > 0 ? $"line {line}: {error.Message}" : error.Message);
        }
    }

    string Build(ProgramNode program)
    {
        AddGlobals(program.Globals);
        Emit("ORG/0x0400");
        // Collect signatures first so calls may refer to later definitions.
        foreach (var fn in program.Functions)
        {
            line = fn.Line;
            var routine = new Routine(fn, "FUNC" + routines.Count, next);
            if (BuiltIns.Contains(fn.Name) || globals.ContainsKey(fn.Name) || !routines.TryAdd(fn.Name, routine))
                throw new Exception("Duplicate or reserved function " + fn.Name);
            foreach (var parameter in fn.Parameters)
            {
                next += parameter.Width;
                Slot(next - 1);
            }
        }
        line = 0;
        if (!routines.TryGetValue("main", out var main)) throw new Exception("Missing main");
        GenerateRoutine(main);
        foreach (var routine in routines.Values)
            if (routine != main) GenerateRoutine(routine);
        line = 0;
        CheckCalls();
        foreach (string name in runtime.Order(StringComparer.Ordinal)) code.AppendLine(Arithmetic(name));
        if (receive) code.AppendLine(Rx);
        if (ready) code.AppendLine(RxReady);
        if (pad) code.AppendLine(NesRead);
        if (uart) code.AppendLine(Tx);
        if (decimalPrint) code.AppendLine(DecimalRoutine);
        if (lcd) code.AppendLine(LcdString);
        if (clear) code.AppendLine(LcdClear);
        for (int i=0;i<strings.Count;i++)
        {
            Label("STR"+i);
            foreach (char c in strings[i]) Emit($"DB 0x{(int)c:X2}");
            Emit("DB 0x00");
        }
        foreach (var g in globals.Values.Where(g => g.Label != null))
        {
            Label(g.Label!);
            foreach (byte b in g.Node.Data!) Emit($"DB 0x{b:X2}");
        }
        // The assembler silently accepts a label defined twice.
        var labels = new HashSet<string>();
        foreach (Match m in Regex.Matches(code.ToString(), @"^([A-Z]\w*)\s*$", RegexOptions.Multiline))
            if (!labels.Add(m.Groups[1].Value)) throw new Exception("Compiler error: duplicate label " + m.Groups[1].Value);
        return NameAddresses(code.ToString());
    }

    // LDA, STA and LDX have a short form for page 0. The assembler only takes
    // SRL and RRC with a symbol.
    static string NameAddresses(string text)
    {
        text = Regex.Replace(text, @"\b(LDA|STA|LDX) 0x00([0-9A-F]{2})\b", "$1 s.0x$2");
        var used = new SortedSet<string>(StringComparer.Ordinal);
        text = Regex.Replace(text, @"\b(SRL|RRC) 0x([0-9A-F]{4})", m =>
        {
            used.Add(m.Groups[2].Value);
            return $"{m.Groups[1].Value} RAM{m.Groups[2].Value}";
        });
        return string.Concat(used.Select(a => $"RAM{a} EQU 0x{a}\n")) + text;
    }

    // Routines for operators without an instruction. Operands are in W and V,
    // counts at $0025. DECXL and JNE leave the carry alone.
    static string Arithmetic(string name) => name switch
    {
        "MUL8" => MultiplyRoutine(),
        "PRINT16" => PrintRoutine(),
        _ => Routines[name]
    };

    // W = low(W) * low(V), high byte also in A. The low half shifts multiplier
    // bits out on the right while product bits enter on the left.
    static string MultiplyRoutine()
    {
        var text = new StringBuilder("MUL8\n          CLRA\n          SRL 0x0011\n");
        for (int i = 0; i < 8; i++)
            text.Append($"          JRNC MULBIT{i}\n          ADDA 0x0013\nMULBIT{i}\n          RRCA\n          RRC 0x0011\n");
        return text + "          STA 0x0010\n          RTS";
    }

    // Print W by subtracting powers of ten. $0015 counts, $0018 is set
    // after the first printed digit.
    static string PrintRoutine()
    {
        var text = new StringBuilder("PRINT16\n          CLRA\n          STA 0x0015\n          STA 0x0018\n");
        foreach (int power in new[] { 10000, 1000, 100, 10 })
            text.Append($"""
SUB{power}
          LDA 0x0011
          ADDA #0x{-power & 255:X2}
          STA 0x0014
          LDA 0x0010
          ADCA #0x{-power >> 8 & 255:X2}
          JRNC END{power}
          STA 0x0010
          LDA 0x0014
          STA 0x0011
          LDA 0x0015
          INCA
          STA 0x0015
          JMP SUB{power}
END{power}
          JSR DIGIT16

""");
        return text + """
          LDA 0x0011
          ADDA #0x30
          JMP TX
DIGIT16
          LDA 0x0015
          TEQA #0x00
          JNE SHOW16
          LDA 0x0018
          TEQA #0x00
          JEQ QUIET16
SHOW16
          LDA #0x01
          STA 0x0018
          LDA 0x0015
          ADDA #0x30
          JSR TX
          CLRA
          STA 0x0015
QUIET16
          RTS
""";
    }

    static readonly Dictionary<string, string> Routines = new()
    {
        ["SHL8"] = """
SHL8
          LDX 0x0024
          INCX
SHL8NEXT
          DECXL
          JEQ SHL8END
          SLLA
          JMP SHL8NEXT
SHL8END
          RTS
""",
        ["SHR8"] = """
SHR8
          LDX 0x0024
          INCX
SHR8NEXT
          DECXL
          JEQ SHR8END
          SRLA
          JMP SHR8NEXT
SHR8END
          RTS
""",
        ["SHL16"] = """
SHL16
          LDX 0x0024
          INCX
SHL16NEXT
          DECXL
          JEQ SHL16END
          LDA 0x0011
          SLLA
          STA 0x0011
          LDA 0x0010
          ADCA 0x0010
          STA 0x0010
          JMP SHL16NEXT
SHL16END
          RTS
""",
        ["SHR16"] = """
SHR16
          LDX 0x0024
          INCX
SHR16NEXT
          DECXL
          JEQ SHR16END
          SRL 0x0010
          RRC 0x0011
          JMP SHR16NEXT
SHR16END
          RTS
""",
        ["SAR16"] = """
SAR16
          LDX 0x0024
          INCX
SAR16NEXT
          DECXL
          JEQ SAR16END
          LDA 0x0010
          SLLA
          RRC 0x0010
          RRC 0x0011
          JMP SAR16NEXT
SAR16END
          RTS
""",
        // Divide without signs, then the remainder takes the sign of W and
        // the quotient is negative if the signs differ.
        ["DIVS16"] = """
DIVS16
          LDA 0x0010
          ANDA #0x80
          STA 0x001E
          TEQA #0x00
          JEQ DIVSPOS
          JSR NEGATEW
DIVSPOS
          LDA 0x0012
          ANDA #0x80
          STA 0x001F
          TEQA #0x00
          JEQ DIVSGO
          LDA 0x0013
          NOTA
          ADDA #0x01
          STA 0x0013
          LDA 0x0012
          NOTA
          ADCA #0x00
          STA 0x0012
DIVSGO
          JSR DIV16
          LDA 0x001E
          TEQA #0x00
          JEQ DIVSQUOT
          LDA 0x0017
          NOTA
          ADDA #0x01
          STA 0x0017
          LDA 0x0016
          NOTA
          ADCA #0x00
          STA 0x0016
          LDA 0x001E
DIVSQUOT
          TEQA 0x001F
          JNE NEGATEW
          RTS
NEGATEW
          LDA 0x0011
          NOTA
          ADDA #0x01
          STA 0x0011
          LDA 0x0010
          NOTA
          ADCA #0x00
          STA 0x0010
          RTS
""",
        ["PRINTINT"] = """
PRINTINT
          LDA 0x0010
          SLLA
          JRNC PRINTPOS
          LDA #0x2D
          JSR TX
          LDA 0x0011
          NOTA
          ADDA #0x01
          STA 0x0011
          LDA 0x0010
          NOTA
          ADCA #0x00
          STA 0x0010
PRINTPOS
          JMP PRINT16
""",
        // W = W * V. Only the low bytes of the two cross products count.
        ["MUL16"] = """
MUL16
          CLRA
          STA 0x001C
          LDA 0x0011
          STA 0x001B
          LDA 0x0010
          TEQA #0x00
          JEQ MULHIGH
          STA 0x0011
          JSR MUL8
          LDA 0x0011
          STA 0x001C
MULHIGH
          LDA 0x0012
          TEQA #0x00
          JEQ MULLOW
          STA 0x0011
          LDA 0x0013
          STA 0x001D
          LDA 0x001B
          STA 0x0013
          JSR MUL8
          LDA 0x0011
          ADDA 0x001C
          STA 0x001C
          LDA 0x001D
          STA 0x0013
MULLOW
          LDA 0x001B
          STA 0x0011
          JSR MUL8
          ADDA 0x001C
          STA 0x0010
          RTS
""",
        // low(W) = low(W) / low(V), also in A. Remainder at $0017. DIVMORE
        // continues with a remainder from the byte above. Quotient bits enter
        // W from the carry as dividend bits leave it.
        ["DIV8"] = """
DIV8
          CLRA
          STA 0x0017
DIVMORE
          LDA 0x0013
          NOTA
          INCA
          STA 0x0015
          LDX #0x0008
DIVBIT
          LDA 0x0011
          ADCA 0x0011
          STA 0x0011
          LDA 0x0017
          ADCA 0x0017
          JRUGE DIVFITS
          CMPA 0x0013
          JRNC DIVKEEP
DIVFITS
          ADDA 0x0015
          SCF
DIVKEEP
          STA 0x0017
          DECXL
          JNE DIVBIT
          LDA 0x0011
          ADCA 0x0011
          STA 0x0011
          RTS
""",
        // W = W / V, remainder at $0016.
        ["DIV16"] = """
DIV16
          CLRA
          STA 0x0016
          LDA 0x0012
          TEQA #0x00
          JNE DIVWIDE
          LDA 0x0010
          TEQA #0x00
          JEQ DIV8
          STA 0x0019
          LDA 0x0011
          STA 0x001A
          LDA 0x0019
          STA 0x0011
          JSR DIV8
          STA 0x0010
          LDA 0x001A
          STA 0x0011
          JMP DIVMORE
DIVWIDE
          LDA 0x0010
          STA 0x0017
          CLRA
          STA 0x0010
          LDX #0x0008
DIVWBIT
          LDA 0x0011
          ADCA 0x0011
          STA 0x0011
          LDA 0x0017
          ADCA 0x0017
          STA 0x0017
          LDA 0x0016
          ADCA 0x0016
          STA 0x0016
          LDA 0x0013
          NOTA
          SCF
          ADCA 0x0017
          STA 0x0014
          LDA 0x0012
          NOTA
          ADCA 0x0016
          JRNC DIVWKEEP
          STA 0x0016
          LDA 0x0014
          STA 0x0017
DIVWKEEP
          DECXL
          JNE DIVWBIT
          LDA 0x0011
          ADCA 0x0011
          STA 0x0011
          RTS
"""
    };

    // 1 when a received byte is waiting, otherwise 0
    const string RxReady = """
RXREADY
          LDA 0x7405
          ANDA #0x01
          RTS
""";

    // Buttons held on the NES controller: A B Select Start Up Down Left Right,
    // A in bit 7. Latch is OUT1, clock OUT2, data DSR. Bit 1 keeps RTS active.
    const string NesRead = """
NESREAD
          LDA #0x02
          STA 0x7404
          LDA #0x06
          STA 0x7404
          CLRA
          STA 0x0020
          LDA #0x08
          STA 0x0021
NESBIT
          LDA 0x0020
          SLLA
          STA 0x0020
          LDA 0x7406
          ANDA #0x20
          TEQA #0x00
          JEQ NESCLOCK
          LDA 0x0020
          INCA
          STA 0x0020
NESCLOCK
          LDA #0x0E
          STA 0x7404
          LDA #0x06
          STA 0x7404
          LDA 0x0021
          DECA
          STA 0x0021
          TEQA #0x00
          JNE NESBIT
          LDA 0x0020
          RTS
""";

    const string Rx = """
RX
          LDA 0x7405
          ANDA #0x01
          TEQA #0x00
          JEQ RX
          LDA 0x7400
          RTS
""";

    // Runtime scratch $0020..$0023. TX preserves X for the string loop.
    const string Tx = """
UARTSTR
          LDA (X)
          TEQA #0x00
          JEQ STRDONE
          JSR TX
          INCX
          JMP UARTSTR
STRDONE
          RTS
TX
          STA 0x0020
TXWAIT
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ TXWAIT
          LDA 0x0020
          STA 0x7400
          RTS
""";

    // Divide by 100 and 10 using bounded subtraction. Print a zero tens
    // digit only if the hundreds digit was printed, e.g. 105.
    const string DecimalRoutine = """
PRINTDEC
          STA 0x0021
          CLRA
          STA 0x0022
          STA 0x0023
HUNDREDS
          LDA 0x0021
          CMPA #0x64
          JRNC HUNDONE
          ADDA #0x9C
          STA 0x0021
          LDA 0x0022
          INCA
          STA 0x0022
          JMP HUNDREDS
HUNDONE
          LDA 0x0022
          TEQA #0x00
          JEQ TENS
          ADDA #0x30
          JSR TX
TENS
          LDA 0x0021
          CMPA #0x0A
          JRNC TENDONE
          ADDA #0xF6
          STA 0x0021
          LDA 0x0023
          INCA
          STA 0x0023
          JMP TENS
TENDONE
          LDA 0x0023
          ADDA 0x0022
          TEQA #0x00
          JEQ ONES
          LDA 0x0023
          ADDA #0x30
          JSR TX
ONES
          LDA 0x0021
          ADDA #0x30
          JMP TX
""";

    const string LcdString = """
LCDSTR
          LDA (X)
          TEQA #0x00
          JEQ LCDDONE
          STA 0x7C01
          INCX
          JMP LCDSTR
LCDDONE
          RTS
""";
    const string LcdClear = """
LCDCLEAR
          LDA #0x01
          STA 0x7C00
          LDA #0xFF
LCDWAIT
          DECA
          JNE LCDWAIT
          RTS
""";
}
