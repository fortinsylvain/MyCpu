public abstract class AstNode
{
    public int Line;
}

public class NumberNode(int value) : AstNode
{
    public int Value { get; } = value;
}

public class StringNode(string value) : AstNode
{
    public string Value { get; } = value;
}

public class VarNode(string name) : AstNode
{
    public string Name { get; } = name;
}

public class IndexNode(string name, AstNode index) : AstNode
{
    public string Name { get; } = name;
    public AstNode Index { get; } = index;
}

// Op is + - * / % & | ^ << >> or a condition: == != < > <= >= && ||
public class BinOpNode(AstNode left, string op, AstNode right) : AstNode
{
    public AstNode Left { get; } = left;
    public string Op { get; } = op;
    public AstNode Right { get; } = right;
}

public class NotNode(AstNode value) : AstNode
{
    public AstNode Value { get; } = value;
}

// ~value
public class InvertNode(AstNode value) : AstNode
{
    public AstNode Value { get; } = value;
}

// Width is 1 for uint8_t and 2 for uint16_t or, if Signed, int16_t. Same below.
public class CastNode(int width, bool signed, AstNode value) : AstNode
{
    public bool Signed { get; } = signed;
    public int Width { get; } = width;
    public AstNode Value { get; } = value;
}

public class CallNode(string name, List<AstNode> args) : AstNode
{
    public string Name { get; } = name;
    public List<AstNode> Args { get; } = args;
}

public class DeclarationNode(string name, int width, bool signed) : AstNode
{
    public bool Signed { get; } = signed;
    public int Width { get; } = width;
    public string Name { get; } = name;
}

// Target is a VarNode or an IndexNode.
public class AssignNode(AstNode target, AstNode expr) : AstNode
{
    public AstNode Target { get; } = target;
    public AstNode Expr { get; } = expr;
}

public class IfNode(AstNode condition, List<AstNode> yes, List<AstNode> no) : AstNode
{
    public AstNode Condition { get; } = condition;
    public List<AstNode> Yes { get; } = yes;
    public List<AstNode> No { get; } = no;
}

// while and for. A missing condition is always true.
public class LoopNode(List<AstNode> init, AstNode condition, AstNode? step, List<AstNode> body) : AstNode
{
    public List<AstNode> Init { get; } = init;
    public AstNode Condition { get; } = condition;
    public AstNode? Step { get; } = step;
    public List<AstNode> Body { get; } = body;
}

public class BreakNode : AstNode { }
public class ContinueNode : AstNode { }

public class ReturnNode(AstNode? expr) : AstNode
{
    public AstNode? Expr { get; } = expr;
}

// Size counts elements, 0 for a plain variable. Data holds the initial bytes
// if values were given. 16-bit values have the high byte first, as LDX reads them.
public record GlobalNode(string Name, int Width, bool Signed, int Size, byte[]? Data, bool Constant, int Line)
{
    public int Bytes => Math.Max(Size, 1) * Width;
}

public record ParameterNode(string Name, int Width, bool Signed);

public record FunctionNode(string Name, string ReturnType, List<ParameterNode> Parameters, List<AstNode> Body, int Line);

public record ProgramNode(List<GlobalNode> Globals, List<FunctionNode> Functions);
