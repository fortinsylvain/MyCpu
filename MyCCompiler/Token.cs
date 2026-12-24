public enum TokenType
{
    Identifier,
    Number,
    String,
    Less,
    Ampersand,

    Plus,
    Minus,
    Equals,
    Semicolon,
    LParen,
    RParen,
    Comma,
    LBrace,
    RBrace,
    LBracket,
    RBracket,

    Return,

    End
}

public class Token
{
    public TokenType Type;
    public string Text;

    public Token(TokenType type, string text)
    {
        Type = type;
        Text = text;
    }
}
