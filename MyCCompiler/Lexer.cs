using System.Text;

public class Lexer(string source)
{
    static readonly string[] Symbols =
        ["<<=", ">>=", "<<", ">>", "==", "!=", "<=", ">=", "&&", "||", "++", "--",
         "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=",
         "<", ">", "!", "&", "|", "^", "~", "+", "-", "*", "/", "%",
         "=", ";", ",", "(", ")", "{", "}", "[", "]"];

    int pos, line = 1;
    readonly Dictionary<string, List<Token>> defines = new();

    char Peek(int ahead = 0) => pos + ahead < source.Length ? source[pos + ahead] : '\0';

    char Next()
    {
        char c = Peek();
        pos++;
        if (c == '\n') line++;
        return c;
    }

    Exception Error(string text) => new($"line {line}: {text}");

    static bool WordChar(char c) => char.IsAsciiLetterOrDigit(c) || c == '_';

    public List<Token> Tokenize()
    {
        var tokens = new List<Token>();
        while (true)
        {
            SkipSpace(true);
            if (Peek() == '\0')
            {
                tokens.Add(new Token(TokenType.End, "end of file", line));
                return tokens;
            }
            if (Peek() == '#') Directive();
            else Read(tokens);
        }
    }

    // Skips blanks and comments, and line ends unless reading a directive.
    void SkipSpace(bool lines)
    {
        while (true)
        {
            char c = Peek();
            if (c == '\n' && !lines) return;
            if (c != '\0' && char.IsWhiteSpace(c)) Next();
            else if (c == '/' && Peek(1) == '/')
                while (Peek() is not ('\n' or '\0')) Next();
            else if (c == '/' && Peek(1) == '*')
            {
                Next(); Next();
                while (!(Peek() == '*' && Peek(1) == '/'))
                    if (Next() == '\0') throw Error("Unterminated comment");
                Next(); Next();
            }
            else return;
        }
    }

    // The two headers describe built-in types and board I/O.
    // #define NAME replaces a name with the rest of its line.
    void Directive()
    {
        Next();
        string word = "";
        while (WordChar(Peek())) word += Next();
        if (word == "define")
        {
            SkipSpace(false);
            string name = "";
            while (WordChar(Peek())) name += Next();
            if (name == "" || char.IsAsciiDigit(name[0])) throw Error("Expected a name after #define");
            if (Peek() == '(') throw Error("#define with parameters is unsupported");
            var value = new List<Token>();
            for (SkipSpace(false); Peek() is not ('\n' or '\0'); SkipSpace(false)) Read(value);
            if (!defines.TryAdd(name, value)) throw Error("Duplicate #define " + name);
            return;
        }
        int start = pos;
        while (Peek() is not ('\n' or '\0')) Next();
        string rest = source[start..pos].Split("//")[0].Trim();
        if (word != "include" || rest is not ("<stdint.h>" or "<mycpu.h>"))
            throw Error($"Unsupported directive #{word} {rest}");
    }

    void Read(List<Token> tokens)
    {
        char c = Peek();
        if (char.IsAsciiLetter(c) || c == '_')
        {
            string id = "";
            while (WordChar(Peek())) id += Next();
            if (defines.TryGetValue(id, out var value))
                foreach (var token in value) tokens.Add(token with { Line = line });
            else tokens.Add(new Token(TokenType.Identifier, id, line));
            return;
        }
        if (char.IsAsciiDigit(c))
        {
            string text = "";
            while (WordChar(Peek())) text += Next();
            bool hex = text.StartsWith("0x", StringComparison.OrdinalIgnoreCase);
            if (!hex && text.Length > 1 && text[0] == '0') throw Error("Write decimal numbers without leading zeros");
            int number;
            try { number = hex ? Convert.ToInt32(text[2..], 16) : int.Parse(text); }
            catch (Exception) { throw Error("Invalid number " + text); }
            tokens.Add(new Token(TokenType.Number, number.ToString(), line));
            return;
        }
        if (c == '\'')
        {
            Next();
            if (Peek() == '\'') throw Error("Empty character");
            char value = Character();
            if (Next() != '\'') throw Error("Expected one character between quotes");
            tokens.Add(new Token(TokenType.Number, ((int)value).ToString(), line));
            return;
        }
        if (c == '"')
        {
            Next();
            var text = new StringBuilder();
            while (Peek() != '"') text.Append(Character());
            Next();
            tokens.Add(new Token(TokenType.String, text.ToString(), line));
            return;
        }
        foreach (string symbol in Symbols)
            if (string.CompareOrdinal(source, pos, symbol, 0, symbol.Length) == 0)
            {
                pos += symbol.Length;
                tokens.Add(new Token(TokenType.Symbol, symbol, line));
                return;
            }
        throw Error($"Unsupported character '{c}'");
    }

    char Character()
    {
        char c = Next();
        if (c == '\\')
            return Next() switch
            {
                'r' => '\r', 'n' => '\n', 't' => '\t', '"' => '"', '\'' => '\'', '\\' => '\\',
                _ => throw Error("Unsupported escape")
            };
        if (c < 32 || c > 126) throw Error("Expected closed ASCII text");
        return c;
    }
}
