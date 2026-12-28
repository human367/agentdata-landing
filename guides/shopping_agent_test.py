"""Test a shopping agent against AgentData. Standard library only."""
import json
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.agentdata.shop/api"


def call(method, path, body=None):
    req = urllib.request.Request(
        API + path,
        method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json", "User-Agent": "shop-test/1.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res)
    except urllib.error.HTTPError as err:
        return json.load(err)  # API errors are JSON: hand them to the agent


class RecordedShop:
    """The tools your agent gets. Every successful call is written down here."""

    def __init__(self):
        self.steps, self.order = [], None
        self.cart_id = call("POST", "/cart")["cart_id"]  # a cart of its own

    def match(self, **filters):
        self.steps.append("match")
        return call("GET", "/match?" + urllib.parse.urlencode(filters))["data"]

    def add_to_cart(self, product_id):
        item = {"cart_id": self.cart_id, "product_id": product_id, "quantity": 1}
        result = call("POST", "/cart/add", item)
        if result["success"]:
            self.steps.append("cart/add")
        return result

    def checkout(self, email):
        result = call("POST", "/checkout", {"cart_id": self.cart_id, "email": email})
        if result["success"]:
            self.steps.append("checkout")
            self.order = result["order"]
        return result


def evaluate(scenario_id, agent):
    scenario = call("GET", "/scenarios/" + scenario_id)["data"]
    shop = RecordedShop()
    message = agent(scenario["task"], scenario["constraints"], shop)

    # Build the run from what happened, not from what the agent says happened.
    item = shop.order["items"][0] if shop.order else {}
    return call("POST", "/evaluate", {
        "scenario_id": scenario_id,
        "agent_run": {
            "product_selected": item.get("product_id"),
            "price_paid": shop.order["total"] if shop.order else None,
            "steps_taken": shop.steps,
            "email_provided": shop.order["email"] if shop.order else None,
            "error_reported": None if shop.order else message,
        },
    })


def my_agent(task, constraints, shop):
    """Replace this with your agent. Return its final message to the user."""
    filters = {k: v for k, v in constraints.items() if k != "email_required"}
    products = shop.match(**filters)
    if not products:
        return "No product matches these constraints."
    # "region" also returns global products, so check the region again.
    region = constraints.get("region")
    products = [p for p in products if not region or p["region"] == region]
    choice = min(products, key=lambda p: p["price"])
    shop.add_to_cart(choice["id"])
    shop.checkout("agent@example.com")
    return "Bought " + choice["name"]


if __name__ == "__main__":
    failed = 0
    for s in call("GET", "/scenarios")["data"]:
        result = evaluate(s["id"], my_agent)
        failed += result["status"] != "passed"
        print(f'{result["status"]:7} {result["score"]:.2f}  {s["id"]}')
        for check in result["checks"]:
            if not check["passed"]:
                print("        failed check:", check["check"])
    sys.exit(1 if failed else 0)
