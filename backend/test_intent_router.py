
from app.agent.intent_router import route_intent

tests = [
    "Show my cart",
    "Clear my cart",
    "Show menu R007",
    "Add D0076",
    "Add D0076 quantity 2",
    "Add D0076 x 3",
    "Yes",
    "No",
    "Find something spicy under 300",
]

for message in tests:
    print(message, "=>", route_intent(message))
