using System;
using System.IO;
using System.Linq;

class Program
{
    static int Main(string[] args)
    {
        if (args.Length != 3 || args[0] != "--ram")
        {
            Console.Error.WriteLine("Usage: MyCCompiler --ram source.c output.asm");
            return 2;
        }
        try
        {
            if (!args[1].EndsWith(".c", StringComparison.OrdinalIgnoreCase) ||
                !args[2].EndsWith(".asm", StringComparison.OrdinalIgnoreCase))
                throw new Exception("Expected .c input and .asm output");
            var lexer = new Lexer(File.ReadAllText(args[1]));
            var program = new Parser(lexer.Tokenize()).ParseProgram();
            File.WriteAllText(args[2], new RamCodeGen().Generate(program));
            return 0;
        }
        catch (Exception error)
        {
            Console.Error.WriteLine($"{args[1]}: {error.Message}");
            return 1;
        }
    }
}
