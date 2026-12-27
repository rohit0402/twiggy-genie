
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client
import os

class GenieMCPClient:
    def __init__(self, token: str):
        self.token = token
        self._client_context = None
        self._session_context = None
        self.session = None

    async def connect(self):
        self._client_context = streamablehttp_client(
            f"http://127.0.0.1:{os.getenv('PORT', '8000')}/mcp/",
            headers={"Authorization": f"Bearer {self.token}"},
        )

        try:
            read_stream, write_stream, _ = (
                await self._client_context.__aenter__()
            )

            self._session_context = ClientSession(
                read_stream,
                write_stream,
            )

            self.session = await self._session_context.__aenter__()
            await self.session.initialize()

            return self

        except Exception:
            await self.close()
            raise

    async def list_tools(self):
        result = await self.session.list_tools()
        return result.tools

    async def call_tool(self, name: str, arguments: dict):
        return await self.session.call_tool(name, arguments)
    
    async def close(self):
        if self._session_context:
            await self._session_context.__aexit__(None, None, None)
            self._session_context = None

        if self._client_context:
            await self._client_context.__aexit__(None, None, None)
            self._client_context = None

        self.session = None
