
import asyncio
import json

from app.agent.nlu import understand_intent


async def main():
    queries = [
        "I'm craving vegetarian food in Hyderabad under 300",
        "Show me places serving South Indian food",
        "I want to see what is in my basket",
        "Can you find restaurants rated above 4?",
        "Put two D0226 in my cart",
        "Tell me about the ordering process",
    ]

    for query in queries:
        result = await understand_intent(query)

        print("\nUSER:", query)
        print("NLU:", json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
