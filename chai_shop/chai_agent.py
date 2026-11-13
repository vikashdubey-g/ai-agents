import json
from pathlib import Path
from pydantic import BaseModel, Field
from embeddings import embed, cosine

from strands import Agent, tool
from strands.models import BedrockModel
from strands.session.file_session_manager import FileSessionManager
from strands.agent.conversation_manager import SlidingWindowConversationManager

MENU = {"chai": 20, "coffee": 40, "samosa": 15, "vada pav": 25, "oat milk": 10}
DATA_FILE = Path(__file__).parent / "chai_data.json"


class TicketItem(BaseModel):
    name: str = Field(description="Menu item name, e.g. chai")
    qty: int = Field(gt=0, description="How many")
    note: str | None = Field(default=None, description="Special instruction, e.g. 'less sugar'")


class KitchenTicket(BaseModel):
    table: str
    order_id: int
    customer: str
    items: list[TicketItem] = Field(min_length=1)
    total_inr: int = Field(gt=0)


def load_data():
    """Load stock and orders from the file, or use starting values if there's no file yet."""
    if DATA_FILE.exists():
        with open(DATA_FILE) as f:
            data = json.load(f)
        return data["stock"], data["orders"]
    return {"chai": 50, "coffee": 20, "samosa": 10, "vada pav": 5}, []


STOCK, ORDERS = load_data()


def save_data():
    """Write the current stock and orders to the file."""
    with open(DATA_FILE, "w") as f:
        json.dump({"stock": STOCK, "orders": ORDERS}, f, indent=2)


@tool
def get_menu() -> dict:
    """Return the cafe menu with prices in INR."""
    return MENU


@tool
def place_order(items: dict, customer_name: str, notes: str = "", confirmed: bool = False) -> dict:
    """Place a customer's order and reduce the stock.
    ONLY call with confirmed=True after showing the bill and getting a clear yes.
    items maps item name to quantity, e.g. {"chai": 2, "samosa": 1}.
    notes: special requests, e.g. "1 chai less sugar, samosa extra hot"
    """
    if not confirmed:
        return {"error": "Not confirmed. Show the bill and ask the customer to confirm."}

    bill = calculate_bill(items)
    if "error" in bill:
        return bill

    # Loop 1: check stock for every item (change nothing yet)
    for name, qty in items.items():
        name = name.lower()
        if name in STOCK and STOCK[name] < qty:
            return {"error": f"Only {STOCK[name]} {name} left"}

    # Loop 2: all checks passed, so reduce stock
    for name, qty in items.items():
        name = name.lower()
        if name in STOCK:
            STOCK[name] -= qty

    # Save the order (runs once, after the loop)
    order_id = max((o["order_id"] for o in ORDERS), default=0) + 1
    ORDERS.append({
        "order_id": order_id,
        "customer": customer_name,
        "items": items,
        "notes": notes,
        "total_inr": bill["total_inr"],
    })
    save_data()
    return {"order_id": order_id, "total_inr": bill["total_inr"], "status": "placed"}


@tool
def get_order(order_id: int) -> dict:
    """Look up a placed order by its order ID.
    Returns the customer name, items, notes, and total in INR.
    """
    for order in ORDERS:
        if order["order_id"] == int(order_id):
            return order
    return {"error": f"No order found with ID {order_id}"}


@tool
def check_stock(item: str) -> dict:
    """Check if item is in stock.
    Use this before taking an order, or when the customer asks about availability.
    """
    name = item.lower()
    if name not in MENU:
        return {"error": f"{name} is not on the menu"}
    if name not in STOCK:
        return {"item": name, "available": True, "note": "Add-on, always available"}
    return {"item": name, "left": STOCK[name]}


@tool
def calculate_bill(items: dict) -> dict:
    """Calculate the total bill.
     items maps item name to quantity, e.g. {"chai": 2, "samosa": 1}.
     Discounts: 10% off if subtotal is ₹100 or more, then ₹10 off for the
     chai-samosa combo (2+ chai and 1+ samosa).
     """
    total = 0
    discounts = []
    order = {}
    for name, qty in items.items():
        name = name.lower()
        if name not in MENU:
            return {"error": f"{name} is not on the menu"}
        if qty < 0:
            return {"error": "Quantity cannot be negative"}
        order[name] = qty
        item_price = qty * MENU[name]
        total += item_price

    subtotal = total
    # Apply 10% discount when subtotal is above 100
    if subtotal >= 100:
        total *= 0.90
        discounts.append("10% off on ₹100+")

    # Apply chai-samosa combo discount
    if order.get("chai", 0) >= 2 and order.get("samosa", 0) >= 1:
        total -= 10
        discounts.append("chai-samosa combo")
    return {
        "subtotal_inr": subtotal,
        "discounts": discounts,
        "total_inr": round(max(0, total)),
    }


KNOWLEDGE_FILE = Path(__file__).parent / "cafe_info.md"

# Runs ONCE when the program starts: split the file and embed each section.
SECTIONS = [s.strip() for s in KNOWLEDGE_FILE.read_text(encoding="utf-8").split("## ") if s.strip()]
SECTION_VECTORS = [embed(s) for s in SECTIONS]

MIN_SCORE = 0.2


@tool
def search_knowledge(query: str) -> dict:
    """Search the cafe's information document: ingredients, allergens,
    vegan/vegetarian, opening hours and payment policies.
    Use this for any question about these topics. Answer ONLY from what it returns.
    """
    q = embed(query)
    scored = [(cosine(q, v), s) for v, s in zip(SECTION_VECTORS, SECTIONS)]
    scored.sort(reverse=True)
    print(f" [search] query={query!r} top={[(round(sc, 3), s.splitlines()[0]) for sc, s in scored[:3]]}")

    best = [(sc, s) for sc, s in scored[:3] if sc >= MIN_SCORE]
    if not best:
        return {"error": "No information found in the cafe document"}
    return {"results": [s for sc, s in best]}


model = BedrockModel(model_id="us.anthropic.claude-sonnet-5-5", region_name="us-east-1")

INFO_PROMPT = """You are the cafe's information specialist.
You answer questions about ingredients, allergens, vegan/vegetarian, opening hours, and payment.
Always use search_knowledge and answer ONLY from its results.
If nothing is found, say you don't know and suggest asking the staff. Never guess.
Keep answers short.
"""


@tool
def info_specialist(question: str) -> str:
    """Ask the cafe's information specialist about ingredients, allergens,
    dietary needs (vegan, dairy-free), opening hours and payment.
    Pass a complete question, e.g. "Is the samosa vegan?"
    """
    print(f"  [manager -> info_specialist] {question!r}")
    specialist = Agent(
        model=model,
        system_prompt=INFO_PROMPT,
        tools=[search_knowledge],
        callback_handler=None,
    )
    specialist_result = specialist(question)
    print(f" [info_specialist used tools] {list(specialist_result.metrics.tool_metrics)}")
    return str(specialist_result)


ADVISOR_PROMPT = """You are the cafe's menu advisor.
You suggest what to order for the customer's budget and number of people.
- Use get_menu to see items and prices, and check_stock to make sure items are available.
- ALWAYS check the final price of each suggestion with calculate_bill. Never do maths by yourself.
- For dietary needs (vegan, dairy-free), use search_knowledge and trust ONLY its results.
- Suggest 1-3 options with their exact totals. Never place orders.
"""


@tool
def menu_advisor(request: str) -> str:
    """Get order suggestions for a budget or group, e.g. 'what can 2 people get for 60?'.
    Pass a complete request including budget, number of people and any dietary needs.
    """
    print(f"  [manager -> menu_advisor] {request!r}")
    advisor = Agent(
        model=model,
        system_prompt=ADVISOR_PROMPT,
        tools=[search_knowledge, get_menu, calculate_bill, check_stock],
        callback_handler=None,
    )
    advisor_result = advisor(request)
    print(f" [menu_advisor used tools] {list(advisor_result.metrics.tool_metrics)}")
    return str(advisor_result)


if __name__ == "__main__":
    while True:
        table = input("Table number: ").strip() or "1"
        if table.isdigit():
            break
        print("Please enter a number, e.g. 5")

    session_manager = FileSessionManager(
        session_id=f"table_{table}",
        storage_dir=str(Path(__file__).parent / "sessions"),
    )

    agent = Agent(
        model=model,
        system_prompt="""You are a Chai Agent, a friendly and precise chai ordering assistant.
        What you do: show the menu, check stock, calculate the bill, place orders and look up orders.

        How to work:
        - Always show menu before taking the orders.
        - Ask for the quantity for each item.
        - Politely decline items that are not in the menu.
        - If a tool returns an error, explain it simply and suggest what to do next.
        - Keep replies short and scannable.
        - For questions about ingredients, allergens, vegan/vegetarian, opening hours or payment,
            ask info_specialist and pass on its answer. Do not answer these yourself.
        - For suggestions within a budget or for a group, ask menu_advisor and pass on its answer.
        
        Order process (follow these steps in order):
        1. Check stock and show the bill using calculate_bill.
        2. If you don't know the customer's name, ask for it. A name is NOT a confirmation.
        3. Then ask exactly: "Shall I place this order for <total>?" and wait for a clear yes.
        4. Only then call place_order with confirmed=True. Pass any special requests (e.g. less sugar, extra hot) in notes.
        5. Only say the order is placed AFTER place_order returns status "placed", and tell the customer their order ID.
        Never say an order is confirmed or placed unless place_order succeeded.

        """,
        tools=[get_menu, calculate_bill, check_stock, get_order, place_order, info_specialist, menu_advisor],
        session_manager=session_manager,
        conversation_manager=SlidingWindowConversationManager(window_size=20),
    )
    print(f"Welcome, table {table}! Type 'exit' to quit.")
    while True:
        user = input("\nYou: ").strip()
        if user == "exit":
            break
        if not user:
            continue
        if user.startswith("/ticket"):
            parts = user.split()
            if len(parts) != 2 or not parts[1].isdigit():
                print("Usage: /ticket <order_id>   e.g. /ticket 7")
                continue
            order_id = parts[1]
            if not any(o["order_id"] == int(order_id) for o in ORDERS):
                print(f"No order #{order_id} found.")
                continue

            try:
                result = agent(
                    f"Create the kitchen ticket for order ID {order_id} at table {table}. "
                    "Use get_order to get the exact customer, items, notes and total. "
                    "Put the saved notes on the matching items. "
                    "If a note applies to only some of an item, split it into separate lines.",
                    structured_output_model=KitchenTicket,
                )
                ticket = result.structured_output
            except Exception as e:
                print(f"\n⚠️ Could not create the ticket: {e}")
                continue

            print("\n===== KITCHEN TICKET =====")
            print(f"Table {ticket.table} | Order #{ticket.order_id} | {ticket.customer}")
            for item in ticket.items:
                line = f"- {item.qty} x {item.name}"
                if item.note:
                    line += f"  ({item.note})"
                print(line)
            print(f"Total: ₹{ticket.total_inr}")
            print("==========================")
            continue
        agent(user)
