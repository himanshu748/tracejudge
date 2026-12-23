"""Read only. No wallet, no balance, no spending functions."""
import asyncio, json, os, tempfile, shutil
from pathlib import Path
from datetime import datetime,timezone
from importlib.metadata import version
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import Implementation
from contextlib import AsyncExitStack

INTENT = "TASK_EXECUTION_QUALITY_GENERAL"
NODE="https://devnode.telegraphprotocol.com"

async def main():
    with tempfile.TemporaryDirectory() as home:
        env={k:v for k,v in os.environ.items() if k.lower() in ('path','https_proxy','http_proxy','no_proxy','ssl_cert_file','node_extra_ca_certs')}
        env.update(HOME=home,TELEGRAPH_HOME=home,TELEGRAPH_URL=NODE,NODE_USE_ENV_PROXY="1")
        params=StdioServerParameters(command=shutil.which('node'),args=['node_modules/@telegraphprotocol/telegraph-protocol-mcp/dist/index.js'], env=env)
        async with stdio_client(params) as (r,w), ClientSession(r,w,client_info=Implementation(name="TraceJudge discovery",version="0.3.0")) as session:
            info=await session.initialize()
            print(info.serverInfo,flush=True)
            async def call(tool,**extras):
                args={'intent':INTENT,**extras}
                start=datetime.now(timezone.utc).isoformat()
                result=await session.call_tool(tool,args)
                txt=result.content[0].text
                print(tool,result.isError,txt[:360],flush=True)
                if result.isError:
                    return
                record=dict(time_utc=start,client='TraceJudge discovery 0.3.0 / Python MCP '+version('mcp'),server=info.serverInfo.model_dump(),network=NODE,tool=tool,arguments=args,
                            result=json.loads(txt),accounting='Read-only free lookup. No wallet, API key, debit or paid delivery receipt.')
                Path(tool+'.json').write_text(json.dumps(record,indent=2)+'\n')
            await asyncio.gather(call('telegraph_intent'),call('telegraph_ranking',limit=10),call('telegraph_find_miners',limit=20))
if __name__=='__main__':
    asyncio.run(main())
