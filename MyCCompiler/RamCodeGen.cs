using System.Text;

// The loader calls $0400 with JSR. Keep its stack balanced and leave
// $0400..$17DF entirely available for code and string data.
public class RamCodeGen
{
    readonly StringBuilder code = new();
    readonly Dictionary<string, int> vars = new();
    readonly HashSet<string> initialized = new();
    readonly List<string> strings = new();
    int next = 0x300, serial;
    bool uart, decimalPrint, lcd, clear, variableMask;

    void Emit(string op) => code.AppendLine("          " + op);
    void Label(string name) => code.AppendLine(name);
    static string Addr(int address) => $"0x{address:X4}";

    int Slot(int address)
    {
        if (address >= 0x3F0) throw new Exception("RAM variable and expression space exhausted");
        return address;
    }

    void Declare(string name)
    {
        if (!vars.TryAdd(name, Slot(next))) throw new Exception($"Duplicate or shadowed variable {name}");
        code.AppendLine($"; {name} at {Addr(next++)}");
    }

    int Lookup(string name) => vars.TryGetValue(name, out var address)
        ? address : throw new Exception("Undeclared variable " + name);

    // Return one byte in A. Evaluate the right side first, saving it above
    // the locals while the left side uses the next temporary slot.
    void Expr(AstNode expr, int tmp)
    {
        switch (expr)
        {
            case NumberNode n when n.Value is >= 0 and <= 255:
                Emit($"LDA #0x{n.Value:X2}");
                break;
            case VarNode v:
                var address = Lookup(v.Name);
                if (!initialized.Contains(v.Name)) throw new Exception("Uninitialized variable " + v.Name);
                Emit("LDA " + Addr(address));
                break;
            case BinOpNode { Op: "&", Right: NumberNode { Value: >= 0 and <= 255 } mask } andExpr:
                Expr(andExpr.Left, tmp);
                Emit($"ANDA #0x{mask.Value:X2}");
                break;
            case BinOpNode b when b.Op is "+" or "-" or "&":
                Expr(b.Right, tmp);
                if (b.Op == "-") { Emit("NOTA"); Emit("INCA"); }
                Emit("STA " + Addr(Slot(tmp)));
                Expr(b.Left, tmp + 1);
                if (b.Op == "&")
                {
                    // MyCPU only has immediate AND. Patch its operand in RAM
                    // after evaluating both sides, so nested ANDs work too.
                    variableMask = true;
                    Emit("STA ANDARG");
                    Emit("LDA " + Addr(tmp));
                    Emit("JSR MASKA");
                }
                else Emit("ADDA " + Addr(tmp));
                break;
            default: throw new Exception("Expected a byte expression with constants in 0..255");
        }
    }

    void LeaveScope(int first, IEnumerable<string> known)
    {
        foreach (string key in vars.Keys.Where(k => vars[k] >= first).ToArray()) vars.Remove(key);
        next = first;
        initialized.Clear();
        initialized.UnionWith(known);
    }

    void Conditional(IfNode branch)
    {
        int id = serial++, first = next;
        var before = initialized.ToArray();
        Expr(branch.Condition, next);
        Emit("TEQA #0x00");
        Emit("JEQ ELSE" + id);
        foreach (var item in branch.Yes) Statement(item);
        var yes = initialized.ToHashSet();
        LeaveScope(first, before);
        if (branch.No.Count > 0) Emit("JMP ENDIF" + id);
        Label("ELSE" + id);
        foreach (var item in branch.No) Statement(item);
        // An outer variable must be initialized on both paths before use.
        yes.IntersectWith(initialized);
        LeaveScope(first, before);
        initialized.UnionWith(yes.Where(vars.ContainsKey));
        if (branch.No.Count > 0) Label("ENDIF" + id);
    }

    void Statement(AstNode statement)
    {
        switch (statement)
        {
            case IfNode branch:
                Conditional(branch);
                break;
            case DeclarationNode d:
                Declare(d.Name);
                break;
            case AssignNode a:
                int dest = Lookup(a.Name);
                Expr(a.Expr, next);
                Emit("STA " + Addr(dest));
                initialized.Add(a.Name);
                break;
            case ReturnNode r:
                Expr(r.Expr, next);
                Emit("RTS");
                break;
            case CallNode c when c.Name == "lcd_clear" && c.Args.Count == 0:
                clear = true;
                Emit("JSR LCDCLEAR");
                break;
            case CallNode c when (c.Name == "uart_print" || c.Name == "lcd_print")
                                  && c.Args is [StringNode text]:
                bool display = c.Name == "lcd_print";
                lcd |= display;
                uart |= !display;
                Emit($"LDX #STR{strings.Count}");
                strings.Add(text.Value);
                Emit(display ? "JSR LCDSTR" : "JSR UARTSTR");
                break;
            case CallNode c when (c.Name == "uart_print_uint" || c.Name == "uart_putc")
                                  && c.Args.Count == 1:
                uart = true;
                Expr(c.Args[0], next);
                decimalPrint |= c.Name == "uart_print_uint";
                Emit(c.Name == "uart_print_uint" ? "JSR PRINTDEC" : "JSR TX");
                break;
            case CallNode c: throw new Exception("Unsupported call or arguments for " + c.Name);
            case ForNode loop:
                // A zero-trip loop must not initialize a variable in outer scope.
                var before = initialized.ToArray();
                int baseSlot = next, id = serial++;
                Declare(loop.Variable);
                Statement(new AssignNode(loop.Variable,loop.Start));
                Label("TEST"+id);
                if (loop.Limit is not (NumberNode or VarNode))
                    throw new Exception("Loop bound must be a byte constant or variable");
                Expr(loop.Limit,next);
                Emit("STA "+Addr(Slot(next)));
                Emit("LDA "+Addr(baseSlot));
                Emit("CMPA "+Addr(next));
                // JRNC is relative. Jump over an absolute JMP so long bodies fit.
                Emit("JRNC BODY"+id);
                Emit("JMP DONE"+id);
                Label("BODY"+id);
                foreach (var item in loop.Body) Statement(item);
                Emit("LDA "+Addr(baseSlot));
                Emit("INCA");
                Emit("STA "+Addr(baseSlot));
                Emit("JMP TEST"+id);
                Label("DONE"+id);
                LeaveScope(baseSlot, before);
                break;
            default: throw new Exception("RAM target supports only uint8_t variables");
        }
    }

    public string Generate(FunctionNode main)
    {
        Emit("ORG/0x0400");
        foreach (var statement in main.Body) Statement(statement);
        if (main.Body.LastOrDefault() is not ReturnNode) { Emit("CLRA"); Emit("RTS"); }
        if (variableMask)
        {
            Label("MASKA");
            Emit("DB 0x33 ; ANDA immediate opcode");
            Label("ANDARG");
            Emit("DB 0x00 ; mask supplied by caller");
            Emit("RTS");
        }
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
        return code.ToString();
    }

    // Runtime scratch $03F0..$03F3. TX preserves X for the string loop.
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
          STA 0x03F0
TXWAIT
          LDA 0x7405
          ANDA #0x20
          TEQA #0x00
          JEQ TXWAIT
          LDA 0x03F0
          STA 0x7400
          RTS
""";

    // Divide by 100 and 10 using bounded subtraction. Print a zero tens
    // digit only if the hundreds digit was printed, e.g. 105.
    const string DecimalRoutine = """
PRINTDEC
          STA 0x03F1
          CLRA
          STA 0x03F2
          STA 0x03F3
HUNDREDS
          LDA 0x03F1
          CMPA #0x64
          JRNC HUNDONE
          ADDA #0x9C
          STA 0x03F1
          LDA 0x03F2
          INCA
          STA 0x03F2
          JMP HUNDREDS
HUNDONE
          LDA 0x03F2
          TEQA #0x00
          JEQ TENS
          ADDA #0x30
          JSR TX
TENS
          LDA 0x03F1
          CMPA #0x0A
          JRNC TENDONE
          ADDA #0xF6
          STA 0x03F1
          LDA 0x03F3
          INCA
          STA 0x03F3
          JMP TENS
TENDONE
          LDA 0x03F3
          ADDA 0x03F2
          TEQA #0x00
          JEQ ONES
          LDA 0x03F3
          ADDA #0x30
          JSR TX
ONES
          LDA 0x03F1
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
