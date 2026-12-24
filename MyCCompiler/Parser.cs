using System;
using System.Collections.Generic;

public class Parser
{
    private List<Token> tokens;
    private int pos;

    public Parser(List<Token> t)
    {
        tokens = t;
    }

    private Token Peek() => tokens[pos];
    private Token Next() => tokens[pos++];

    private string Word(string? expected = null)
    {
        if (Peek().Type != TokenType.Identifier || (expected != null && Peek().Text != expected))
            throw new Exception($"Expected {expected ?? "identifier"}, found '{Peek().Text}'");
        return Next().Text;
    }

    public FunctionNode ParseMain()
    {
        Word("int");
        Word("main");
        Expect(TokenType.LParen);
        if (Peek().Type != TokenType.RParen) Word("void");
        Expect(TokenType.RParen);
        var body = Block();
        Expect(TokenType.End);
        return new FunctionNode(body);
    }

    private List<AstNode> Block()
    {
        Expect(TokenType.LBrace);
        var body = new List<AstNode>();
        while (Peek().Type != TokenType.RBrace)
        {
            if (Peek().Type == TokenType.End) throw new Exception("Missing closing brace");
            if (Peek().Text == "if")
            {
                Next();
                Expect(TokenType.LParen);
                var condition = ParseExpression();
                Expect(TokenType.RParen);
                var yes = Block();
                var no = new List<AstNode>();
                if (Peek().Text == "else")
                {
                    Next();
                    no = Block();
                }
                body.Add(new IfNode(condition, yes, no));
            }
            else if (Peek().Text == "for")
            {
                Next();
                Expect(TokenType.LParen);
                Word("uint8_t");
                string name = Word();
                Expect(TokenType.Equals);
                var start = ParseExpression();
                Expect(TokenType.Semicolon);
                Word(name);
                Expect(TokenType.Less);
                var limit = ParseExpression();
                Expect(TokenType.Semicolon);
                Word(name);
                Expect(TokenType.Plus);
                Expect(TokenType.Plus);
                Expect(TokenType.RParen);
                body.Add(new ForNode(name, start, limit, Block()));
            }
            else if (Peek().Text == "uint8_t")
            {
                Next();
                var name = Word();
                body.Add(new DeclarationNode(name));
                if (Peek().Type == TokenType.Equals)
                {
                    Next();
                    body.Add(new AssignNode(name, ParseExpression()));
                }
                Expect(TokenType.Semicolon);
            }
            else if (Peek().Type == TokenType.Identifier && tokens[pos+1].Type == TokenType.LParen)
            {
                body.Add(ParseTerm());
                Expect(TokenType.Semicolon);
            }
            else body.Add(ParseStatement());
        }
        Expect(TokenType.RBrace);
        return body;
    }

    private AstNode ParseStatement()
    {
        if (Peek().Type == TokenType.Return)
        {
            Next();
            var expr = ParseExpression();
            Expect(TokenType.Semicolon);
            return new ReturnNode(expr);
        }

        string name = Word();
        Expect(TokenType.Equals);
        var value = ParseExpression();
        Expect(TokenType.Semicolon);
        return new AssignNode(name, value);
    }

    private AstNode ParseExpression()
    {
        // C addition and subtraction bind more tightly than bitwise AND.
        var left = ParseSum();
        while (Peek().Type == TokenType.Ampersand)
        {
            Next();
            left = new BinOpNode(left, "&", ParseSum());
        }
        return left;
    }

    private AstNode ParseSum()
    {
        var left = ParseTerm();

        while (Peek().Type == TokenType.Plus ||
               Peek().Type == TokenType.Minus)
        {
            var op = Next().Text;
            var right = ParseTerm();
            left = new BinOpNode(left, op, right);
        }

        return left;
    }

    private AstNode ParseTerm()
    {
        var t = Next();
        if (t.Type == TokenType.String) return new StringNode(t.Text);
        if (t.Type == TokenType.LParen)
        {
            var value = ParseExpression();
            Expect(TokenType.RParen);
            return value;
        }

        if (t.Type == TokenType.Number)
        {
            string txt = t.Text;
            if (txt.StartsWith("0x") || txt.StartsWith("0X"))
                return new NumberNode(Convert.ToInt32(txt.Substring(2), 16));
            return new NumberNode(int.Parse(txt));
        }

        if (t.Type == TokenType.Identifier)
        {
            // function call?
            if (Peek().Type == TokenType.LParen)
            {
                Next(); // consume '('
                var args = new List<AstNode>();
                if (Peek().Type != TokenType.RParen)
                {
                    args.Add(ParseExpression());
                    while (Peek().Type == TokenType.Comma)
                    {
                        Next();
                        args.Add(ParseExpression());
                    }
                }
                Expect(TokenType.RParen);
                return new CallNode(t.Text, args);
            }

            return new VarNode(t.Text);
        }

        throw new Exception("Bad expression");
    }

    private void Expect(TokenType type)
    {
        if (Peek().Type != type)
            throw new Exception("Expected " + type);
        Next();
    }
}
