public enum TokenType { Identifier, Number, String, Symbol, End }

public record Token(TokenType Type, string Text, int Line);
