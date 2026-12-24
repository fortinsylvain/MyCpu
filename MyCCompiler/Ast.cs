public abstract class AstNode { }

public class WhileNode(AstNode condition, List<AstNode> body) : AstNode
{
    public AstNode Condition { get; } = condition;
    public List<AstNode> Body { get; } = body;
}

public class TableNode(string name, byte[] data) : AstNode
{
    public string Name { get; } = name;
    public byte[] Data { get; } = data;
}

public class IndexNode(string name, AstNode index) : AstNode
{
    public string Name { get; } = name;
    public AstNode Index { get; } = index;
}

public class IfNode(AstNode condition, List<AstNode> yes, List<AstNode> no) : AstNode
{
    public AstNode Condition { get; } = condition;
    public List<AstNode> Yes { get; } = yes;
    public List<AstNode> No { get; } = no;
}

public class NumberNode : AstNode
{
    public int Value;
    public NumberNode(int v) { Value = v; }
}

public class VarNode : AstNode
{
    public string Name;
    public VarNode(string n) { Name = n; }
}

public class BinOpNode : AstNode
{
    public AstNode Left;
    public AstNode Right;
    public string Op;

    public BinOpNode(AstNode l, string op, AstNode r)
    {
        Left = l;
        Op = op;
        Right = r;
    }
}

public class AssignNode : AstNode
{
    public string Name;
    public AstNode Expr;

    public AssignNode(string name, AstNode expr)
    {
        Name = name;
        Expr = expr;
    }
}

public class ReturnNode : AstNode
{
    public AstNode? Expr;

    public ReturnNode(AstNode? e)
    {
        Expr = e;
    }
}

public record ProgramNode(List<TableNode> Tables, List<FunctionNode> Functions);

public record FunctionNode(string Name, string ReturnType, List<string> Parameters, List<AstNode> Body);

public class CallNode : AstNode
{
    public string Name;
    public List<AstNode> Args;

    public CallNode(string name, List<AstNode> args)
    {
        Name = name;
        Args = args;
    }
}

public class DeclarationNode(string name) : AstNode
{
    public string Name { get; } = name;
}

public class StringNode(string value) : AstNode
{
    public string Value { get; } = value;
}

public class ForNode(string variable, AstNode start, AstNode limit, List<AstNode> body) : AstNode
{
    public string Variable { get; } = variable;
    public AstNode Start { get; } = start;
    public AstNode Limit { get; } = limit;
    public List<AstNode> Body { get; } = body;
}
