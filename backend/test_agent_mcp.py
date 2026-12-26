
import asyncio
import json
import re
import urllib.request
import urllib.error
from getpass import getpass

from app.agent.mcp_client import GenieMCPClient

BASE_URL = "http://127.0.0.1:8000"


def rest_chat(token, message):
    data = json.dumps({"message": message}).encode()

    req = urllib.request.Request(
        BASE_URL + "/api/genie/chat",
        data=data,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
    )

    try:
        with urllib.request.urlopen(req) as response:
            result = json.loads(response.read().decode())
            print(f"\nGENIE ({message}):")
            print(result["reply"])
            return result
    except urllib.error.HTTPError as exc:
        print("REST ERROR:", exc.code, exc.read().decode())
        return None


def parse_result(result):
    if result is None or result.isError:
        raise RuntimeError("MCP tool execution failed")

    texts = [
        item.text for item in result.content
        if hasattr(item, "text")
    ]

    if len(texts) == 1:
        try:
            return json.loads(texts[0])
        except json.JSONDecodeError:
            return texts[0]

    parsed = []
    for value in texts:
        try:
            parsed.append(json.loads(value))
        except json.JSONDecodeError:
            parsed.append(value)

    return parsed


async def main():
    token = getpass("Paste fresh evaluation token: ")
    client = GenieMCPClient(token)

    try:
        await client.connect()
        tools = await client.list_tools()
        print(f"\nMCP connected. {len(tools)} tools discovered.")

        # 1. Search restaurants
        print("\n1. SEARCH RESTAURANTS")
        search_result = await client.call_tool(
            "search_restaurants",
            {"city": "Hyderabad"}
        )
        restaurants = parse_result(search_result)
        print(json.dumps(restaurants, indent=2))

        if not restaurants:
            raise RuntimeError("No restaurants found")

        # 2. Find a restaurant with an eligible dish
        print("\n2. FIND ELIGIBLE DISH")
        selected_dish = None

        for restaurant in restaurants:
            menu_result = await client.call_tool(
                "get_menu",
                {"restaurant_id": restaurant["id"]}
            )
            menu = parse_result(menu_result)

            if menu.get("dishes"):
                selected_dish = menu["dishes"][0]
                print("Restaurant:", restaurant["name"])
                print("Selected dish:", selected_dish)
                break

        if not selected_dish:
            raise RuntimeError("No eligible dish found")

        # 3. Add to cart
        print("\n3. ADD TO CART")
        added = await client.call_tool(
            "add_to_cart",
            {"dish_id": selected_dish["id"], "quantity": 1}
        )
        print(json.dumps(parse_result(added), indent=2))

        # 4. View cart
        print("\n4. VIEW CART")
        cart = await client.call_tool("view_cart", {})
        print(json.dumps(parse_result(cart), indent=2))

        # 5. Preview order
        print("\n5. PREVIEW ORDER")
        preview = await client.call_tool("preview_order", {})
        preview_data = parse_result(preview)
        print(json.dumps(preview_data, indent=2))

        # 6. Explicit user confirmation through Genie
        print("\n6. CONFIRM ORDER")
        confirmation = rest_chat(token, "yes")

        if not confirmation:
            raise RuntimeError("Order confirmation request failed")

        reply = str(confirmation["reply"])

        # High-value orders require a second YES
        if "reply YES again" in reply:
            confirmation = rest_chat(token, "yes")
            if not confirmation:
                raise RuntimeError("Second confirmation failed")
            reply = str(confirmation["reply"])

        match = re.search(
            r"Order ID:\s*([a-fA-F0-9-]+)",
            reply
        )

        if not match:
            raise RuntimeError(
                "Order ID not found. Order may not have been placed."
            )

        order_id = match.group(1)
        print("\nOrder ID:", order_id)

        # 7. Track order
        print("\n7. TRACK ORDER")
        tracked = await client.call_tool(
            "track_order",
            {"order_id": order_id}
        )
        print(json.dumps(parse_result(tracked), indent=2))

        # 8. Cancel order
        print("\n8. CANCEL ORDER")
        cancelled = await client.call_tool(
            "cancel_order",
            {"order_id": order_id}
        )
        print(json.dumps(parse_result(cancelled), indent=2))

        print("\nORDER LIFECYCLE TEST COMPLETED")

    except Exception as exc:
        print("\nTEST FAILED:", str(exc))

    finally:
        await client.close()


if __name__ == "__main__":
    asyncio.run(main())
