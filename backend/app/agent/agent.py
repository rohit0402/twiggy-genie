
import json

from app.agent.llm import generate_tool_response
from app.agent.mcp_client import GenieMCPClient


MAX_TOOL_ROUNDS = 8
MAX_TOTAL_TOOL_CALLS = 12

BLOCKED_TOOLS = {"place_order"}


class TwiggyAgent:
    def __init__(self, token: str):
        self.token = token
        self.history = []
        self.mcp = GenieMCPClient(token)
        self.tools = []
        self.connected = False
        self.provider = None

    async def start(self):
        await self.mcp.connect()
        self.connected = True

        available = await self.mcp.list_tools()

        self.tools = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "inputSchema": tool.inputSchema,
            }
            for tool in available
            if tool.name not in BLOCKED_TOOLS
        ]

        return self

    async def chat(self, user_message: str):
        if not self.connected:
            raise RuntimeError("Agent is not connected")

        self.history.append({
            "role": "user",
            "content": user_message,
        })

        tool_trace = []
        seen_calls = set()
        total_tool_calls = 0

        for _ in range(MAX_TOOL_ROUNDS + 1):
            response = generate_tool_response(
                self.history,
                self.tools,
                preferred_provider=self.provider,
            )

            if response.get("_provider"):
                self.provider = response["_provider"]

            calls = response.get("tool_calls", [])
            reply = response.get("text", "")

            if not calls:
                final_reply = reply or (
                    "I couldn't generate a response. Please try again."
                )

                self.history.append({
                    "role": "assistant",
                    "content": final_reply,
                })

                return {
                    "reply": final_reply,
                    "tool_calls": tool_trace,
                }

            if total_tool_calls >= MAX_TOTAL_TOOL_CALLS:
                break

            calls = calls[:MAX_TOTAL_TOOL_CALLS - total_tool_calls]

            self.history.append({
                "role": "assistant",
                "content": reply,
                "tool_calls": calls,
            })

            executed_any = False
            for call in calls:
                function = call["function"]
                name = function["name"]
                arguments_raw = function["arguments"]

                if name in BLOCKED_TOOLS:
                    result = {"error": "BLOCKED_TOOL"}
                    arguments = {}
                else:
                    try:
                        arguments = json.loads(arguments_raw)
                    except json.JSONDecodeError:
                        result = {"error": "INVALID_TOOL_ARGUMENTS"}
                        arguments = {}
                    else:
                        signature = (
                            name,
                            json.dumps(arguments, sort_keys=True),
                        )

                        if signature in seen_calls:
                            result = {
                                "error": "DUPLICATE_TOOL_CALL",
                                "message": "This exact request was already executed.",
                            }
                        # ... rest of your existing checks & MCP execution ...

                        elif name not in {t["name"] for t in self.tools}:
                            result = {"error": "UNKNOWN_TOOL"}

                        else:
                            seen_calls.add(signature)

                            try:
                                mcp_result = await self.mcp.call_tool(
                                    name,
                                    arguments,
                                )

                                if mcp_result.isError:
                                    result = {
                                        "error": "TOOL_EXECUTION_FAILED",
                                        "details": [
                                            item.text
                                            for item in (mcp_result.content or [])
                                            if hasattr(item, "text")
                                        ],
                                    }
                                elif mcp_result.structuredContent is not None:
                                    result = mcp_result.structuredContent
                                else:
                                    result = [
                                        item.text
                                        for item in (mcp_result.content or [])
                                        if hasattr(item, "text")
                                    ]

                            except Exception as exc:
                                result = {
                                    "error": "TOOL_EXECUTION_FAILED",
                                    "message": "Tool execution failed.",
                                }

                total_tool_calls += 1
                executed_any = True

                tool_trace.append({
                    "tool": name,
                    "arguments": arguments_raw,
                    "result": result,
                })

                self.history.append({
                    "role": "tool",
                    "name": name,
                    "tool_call_id": call["id"],
                    "content": json.dumps(result, default=str),
                })

            if not executed_any:
                break

        # Final response attempt without allowing more tools.
        final_tools = []

        try:
            response = generate_tool_response(
                self.history,
                [],  # <-- FIX: empty list disables tool calls
                preferred_provider=self.provider,
            )

            if response.get("_provider"):
                self.provider = response["_provider"]

            final_reply = response.get("text", "")
            
        except Exception:
            final_reply = ""

        if not final_reply:
            final_reply = (
                "I couldn't complete the request within the tool-call limit. "
                "Your order has not been placed."
            )

        self.history.append({
            "role": "assistant",
            "content": final_reply,
        })

        return {
            "reply": final_reply,
            "tool_calls": tool_trace,
        }

    async def close(self):
        if self.connected:
            await self.mcp.close()
            self.connected = False
