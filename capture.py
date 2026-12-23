"""Generate a local MCP exchange with the official SDK. No external network."""
import json
import anyio
from mcp import ClientSession, types
from mcp.server.lowlevel import Server
from mcp.shared.memory import create_client_server_memory_streams
from judge import Snapshot
from hydra_core import RecallEngine

rows = [["81","prod","active",0.8,"Dispatch Tuesday"],
        ["82","dev","active",0.9,"Dispatch Thursday"],
        ["83","prod","superseded",1,"Dispatch Friday"]]
server = Server("tracejudge-readonly")
schema = {"type":"object","required":["query","scope"],"additionalProperties":False,
          "properties":{"query":{"type":"string"},"scope":{"type":"string"}}}

@server.list_tools()
async def tools():
    return [types.Tool(name="recall",description="Return matching memory IDs",inputSchema=schema)]

@server.call_tool()
async def run_tool(name, arguments):
    if name!="recall" or arguments["scope"]=="unavailable":
        return types.CallToolResult(content=[types.TextContent(type="text",text="Scope unavailable")],isError=True)
    hits=RecallEngine(Snapshot(rows)).recall(**arguments)
    return [types.TextContent(type="text",text=json.dumps([hit["id"] for hit in hits]))]

class Observer:
    def __init__(self,stream,events):
        self.stream,self.events=stream,events
    async def send(self,item):
        self.events.append(item.message.model_dump(mode="json",by_alias=True,exclude_none=True))
        await self.stream.send(item)
    async def aclose(self):
        await self.stream.aclose()
    async def __aenter__(self):
        return self
    async def __aexit__(self,*args):
        await self.aclose()

async def main():
    events=[]
    async with create_client_server_memory_streams() as ((cr,cw),(sr,sw)):
        async with anyio.create_task_group() as group:
            group.start_soon(server.run,sr,Observer(sw,events),server.create_initialization_options())
            async with ClientSession(cr,Observer(cw,events)) as client:
                await client.initialize()
                await client.list_tools()
                events.clear()
                for scope in ("prod","dev","unavailable"):
                    r=await client.call_tool("recall",{"scope":scope,"query":"dispatch"})
                    assert bool(r.isError)==(scope=="unavailable")
            group.cancel_scope.cancel()
    assert len(events)==6
    assert [events[i]["result"]["content"][0]["text"] for i in [1,3]]==['["81"]','["82"]']
    return events

if __name__=="__main__":
    print(json.dumps(anyio.run(main),indent=2,sort_keys=True))
