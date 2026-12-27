public class Parser(List<Token> tokens)
{
    int pos;

    Token Peek(int ahead = 0) => tokens[Math.Min(pos + ahead, tokens.Count - 1)];
    Token Next() => tokens[Math.Min(pos++, tokens.Count - 1)];

    Exception Error(string text) => new($"line {Peek().Line}: {text}");

    bool Is(string text) => (Peek().Type is TokenType.Symbol or TokenType.Identifier) && Peek().Text == text;

    bool Accept(string text)
    {
        if (!Is(text)) return false;
        pos++;
        return true;
    }

    void Expect(string text)
    {
        if (!Accept(text)) throw Error($"Expected '{text}', found '{Peek().Text}'");
    }

    static readonly HashSet<string> Reserved =
        ["const", "uint8_t", "uint16_t", "int16_t", "void", "int", "if", "else", "while", "for", "break", "continue", "return"];

    string Name()
    {
        if (Peek().Type != TokenType.Identifier || Reserved.Contains(Peek().Text))
            throw Error($"Expected a name, found '{Peek().Text}'");
        return Next().Text;
    }

    // Reads a type name if there is one.
    bool AcceptType(out int width, out bool signed)
    {
        signed = Is("int16_t");
        width = Is("uint8_t") ? 1 : signed || Is("uint16_t") ? 2 : 0;
        if (width > 0) pos++;
        return width > 0;
    }

    // A size or initial value known while compiling.
    long Constant(string what, long low, long high)
    {
        var error = Error("");
        long? value = Fold(Expression());
        if (value == null || value < low || value > high)
            throw new Exception(error.Message + $"Expected {what} from {low} to {high}{(value == null ? "" : $", found {value}")}");
        return value.Value;
    }

    // Exact value of an expression made of constants, null for anything else.
    public static long? Fold(AstNode node)
    {
        switch (node)
        {
            case NumberNode n: return n.Value;
            case InvertNode i: return ~Fold(i.Value);
            case BinOpNode b when b.Op is "+" or "-" or "*" or "/" or "%" or "&" or "|" or "^" or "<<" or ">>":
                if (Fold(b.Left) is not long x || Fold(b.Right) is not long y) return null;
                if (b.Op is "/" or "%" && y == 0) throw new Exception("Division by zero");
                if (b.Op is "<<" or ">>" && y < 0) throw new Exception("Negative shift");
                if (b.Op is "<<" or ">>") y = Math.Min(y, 40);
                long value = b.Op switch
                {
                    "+" => x + y, "-" => x - y, "*" => x * y, "/" => x / y, "%" => x % y,
                    "&" => x & y, "|" => x | y, "^" => x ^ y, "<<" => x << (int)y, _ => x >> (int)y
                };
                if (value is < -65535 or > 65535) throw new Exception($"Constant {value} does not fit in 16 bits");
                return value;
            default: return null;
        }
    }

    public ProgramNode ParseProgram()
    {
        var globals = new List<GlobalNode>();
        var functions = new List<FunctionNode>();
        while (Peek().Type != TokenType.End)
        {
            int line = Peek().Line;
            bool constant = Accept("const");
            if (!Is("uint8_t") && !Is("uint16_t") && !Is("int16_t") && !Is("void") && !Is("int"))
                throw Error($"Unsupported type or statement outside a function: '{Peek().Text}'");
            string type = Next().Text, name = Name();
            if (Is("(") && !constant) functions.Add(Function(type, name, line));
            else if (type is "void" or "int") throw Error($"Variable {name} must be uint8_t, uint16_t or int16_t");
            else globals.Add(Global(name, type == "uint8_t" ? 1 : 2, type == "int16_t", constant, line));
        }
        return new ProgramNode(globals, functions);
    }

    GlobalNode Global(string name, int width, bool signed, bool constant, int line)
    {
        int most = 0x6C00 / width;      // $0400..$6FFF
        int size = 0;
        bool open = false;
        if (Accept("["))
        {
            if (Is("]")) open = true;
            else size = (int)Constant($"a size for {name}", 1, most);
            Expect("]");
        }
        byte[]? data = null;
        if (Accept("="))
        {
            var values = new List<long>();
            void Value() => values.Add(Constant("a constant", signed ? -32768 : 0, signed ? 32767 : width == 1 ? 255 : 65535));
            if (size == 0 && !open) Value();
            else
            {
                Expect("{");
                while (!Is("}"))
                {
                    Value();
                    if (!Accept(",")) break;
                }
                Expect("}");
                if (open) size = values.Count;
                if (size < 1 || size > most || values.Count > size) throw Error($"Wrong number of values for {name}");
            }
            data = new byte[Math.Max(size, 1) * width];
            for (int i = 0; i < values.Count; i++)
            {
                data[(i + 1) * width - 1] = (byte)values[i];
                if (width == 2) data[i * 2] = (byte)(values[i] >> 8);
            }
        }
        else if (constant || open) throw Error($"{name} needs initial values");
        Expect(";");
        return new GlobalNode(name, width, signed, size, data, constant, line);
    }

    FunctionNode Function(string type, string name, int line)
    {
        if (name == "main" ? type != "int" : type == "int")
            throw Error($"Invalid return type {type} for {name}");
        Expect("(");
        var parameters = new List<ParameterNode>();
        if (Is("void")) Next();
        else if (!Is(")"))
            do
            {
                if (!AcceptType(out int width, out bool signed)) throw Error($"Expected uint8_t, uint16_t or int16_t, found '{Peek().Text}'");
                parameters.Add(new ParameterNode(Name(), width, signed));
            } while (Accept(","));
        Expect(")");
        if (name == "main" && parameters.Count != 0) throw Error("main takes no arguments");
        return new FunctionNode(name, type, parameters, Block(), line);
    }

    List<AstNode> Block()
    {
        Expect("{");
        var body = new List<AstNode>();
        while (!Is("}"))
        {
            if (Peek().Type == TokenType.End) throw Error("Missing closing brace");
            Statement(body);
        }
        Next();
        return body;
    }

    AstNode Condition()
    {
        Expect("(");
        var value = Expression();
        Expect(")");
        return value;
    }

    IfNode If()
    {
        var condition = Condition();
        var yes = Block();
        var no = new List<AstNode>();
        if (Accept("else"))
        {
            int line = Peek().Line;
            if (Accept("if")) no.Add(At(If(), line));
            else no = Block();
        }
        return new IfNode(condition, yes, no);
    }

    static T At<T>(T node, int line) where T : AstNode
    {
        node.Line = line;
        return node;
    }

    void Statement(List<AstNode> body)
    {
        int line = Peek().Line;
        void Add(AstNode node) => body.Add(At(node, line));
        if (Accept("while")) Add(new LoopNode([], Condition(), null, Block()));
        else if (Accept("if")) Add(If());
        else if (Accept("for"))
        {
            Expect("(");
            var init = new List<AstNode>();
            if (!Is(";")) Simple(init);
            Expect(";");
            var condition = Is(";") ? new NumberNode(1) : Expression();
            Expect(";");
            var step = new List<AstNode>();
            if (!Is(")"))
            {
                if (Is("uint8_t") || Is("uint16_t") || Is("int16_t")) throw Error("Declare the loop variable in the first part of for");
                Simple(step);
            }
            Expect(")");
            Add(new LoopNode(init, condition, step.FirstOrDefault(), Block()));
        }
        else
        {
            if (Accept("break")) Add(new BreakNode());
            else if (Accept("continue")) Add(new ContinueNode());
            else if (Accept("return")) Add(new ReturnNode(Is(";") ? null : Expression()));
            else Simple(body);
            Expect(";");
        }
    }

    // Declaration, assignment, x++, x += y or a call, without the semicolon.
    void Simple(List<AstNode> body)
    {
        int line = Peek().Line;
        if (AcceptType(out int width, out bool signed))
        {
            string name = Name();
            if (Is("[")) throw Error("Declare arrays outside functions");
            body.Add(At(new DeclarationNode(name, width, signed), line));
            if (Accept("=")) body.Add(At(new AssignNode(At(new VarNode(name), line), Expression()), line));
            return;
        }
        if (Peek().Type == TokenType.Identifier && Peek(1).Text == "(" && !Reserved.Contains(Peek().Text))
        {
            body.Add(At(Term(), line));
            return;
        }
        string target = Name();
        AstNode place = new VarNode(target);
        if (Accept("["))
        {
            place = new IndexNode(target, Expression());
            Expect("]");
        }
        At(place, line);
        AstNode value;
        if (Accept("=")) value = Expression();
        else if (Accept("++")) value = new BinOpNode(place, "+", new NumberNode(1));
        else if (Accept("--")) value = new BinOpNode(place, "-", new NumberNode(1));
        else if (Peek().Type == TokenType.Symbol && Peek().Text is "+=" or "-=" or "*=" or "/=" or "%=" or "&=" or "|=" or "^=" or "<<=" or ">>=")
            value = new BinOpNode(place, Next().Text[..^1], Expression());
        else throw Error($"Expected an assignment, found '{Peek().Text}'");
        body.Add(At(new AssignNode(place, value), line));
    }

    // C precedence, loosest first.
    static readonly string[][] Levels =
        [["||"], ["&&"], ["|"], ["^"], ["&"], ["==", "!="], ["<", ">", "<=", ">="], ["<<", ">>"], ["+", "-"], ["*", "/", "%"]];

    AstNode Expression(int level = 0)
    {
        if (level == Levels.Length) return Term();
        var left = Expression(level + 1);
        while (Peek().Type == TokenType.Symbol && Levels[level].Contains(Peek().Text))
        {
            int line = Peek().Line;
            string op = Next().Text;
            left = At(new BinOpNode(left, op, Expression(level + 1)), line);
        }
        return left;
    }

    AstNode Term()
    {
        int line = Peek().Line;
        if (Accept("!")) return At(new NotNode(Term()), line);
        if (Accept("-")) return At(new BinOpNode(new NumberNode(0), "-", Term()), line);
        if (Accept("~")) return At(new InvertNode(Term()), line);
        if (Accept("("))
        {
            if (AcceptType(out int width, out bool signed))
            {
                Expect(")");
                return At(new CastNode(width, signed, Term()), line);
            }
            var value = Expression();
            Expect(")");
            return value;
        }
        if (Peek().Type == TokenType.String) return At(new StringNode(Next().Text), line);
        if (Peek().Type == TokenType.Number)
        {
            if (int.Parse(Peek().Text) > 65535) throw Error($"Expected a constant from 0 to 65535, found '{Peek().Text}'");
            return At(new NumberNode(int.Parse(Next().Text)), line);
        }
        string name = Name();
        if (Accept("["))
        {
            var index = Expression();
            Expect("]");
            return At(new IndexNode(name, index), line);
        }
        if (!Accept("(")) return At(new VarNode(name), line);
        var args = new List<AstNode>();
        if (!Is(")"))
            do args.Add(Expression()); while (Accept(","));
        Expect(")");
        return At(new CallNode(name, args), line);
    }
}

