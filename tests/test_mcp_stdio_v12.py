import os,sys,asyncio
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client

def test_stdio_real_handshake():
    async def check():
        params=StdioServerParameters(command=sys.executable,args=["-m","aipc","mcp","--profile","full"],
                                     env=dict(os.environ),cwd=str(Path(__file__).resolve().parents[1]))
        async with stdio_client(params) as (read,write):
            async with ClientSession(read,write) as session:
                result=await session.initialize()
                assert result.serverInfo.name=="AiPC"
                listing=await session.list_tools()
                assert len(listing.tools)==151
                assert len({x.name for x in listing.tools})==151
                response=await session.call_tool("python_syntax",{"source":"x = 1\n"})
                assert not response.isError and "valid" in str(response.content)
                response=await session.call_tool("tool_context_size",{"text":"example"})
                assert not response.isError and "schema_bytes" in str(response.content)
    asyncio.run(asyncio.wait_for(check(),timeout=30))
