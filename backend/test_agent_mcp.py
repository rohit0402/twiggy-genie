
import asyncio
from getpass import getpass

from app.agent.mcp_client import GenieMCPClient


async def main():
    token = getpass("Paste evaluation token: ")

    client = GenieMCPClient(token)

    try:
        await client.connect()
        tools = await client.list_tools()

        print("\nConnected to Twiggy Genie MCP!")
        print("Available tools:")

        for tool in tools:
            print("-", tool.name)

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
