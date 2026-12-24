using System;

namespace ReaMcpBridge;

public static class McpBridge
{
    public static void Main(string[] args)
    {
        string backend = "ghidra";
        int port = 8765;
        for (int i = 0; i + 1 < args.Length; i++)
        {
            if (args[i] == "--backend") backend = args[++i];
            else if (args[i] == "--port") int.TryParse(args[++i], out port);
        }
        Console.WriteLine($"rea-reverse-engineer | mcp_backend={backend} | listen=127.0.0.1:{port} | status=READY");
    }
}
