"""Readable one-line descriptions of tool calls for the chat window, and code-written replies."""

from app.domain.guards import HIGH_VALUE_LIMIT


def describe(tool: str, args: dict) -> str:
    """What is being done, in words."""
    if tool == "search_restaurants":
        parts = [args.get("query"), args.get("cuisine")]
        parts += ["veg"] if args.get("veg_only") else []
        parts += ["spicy"] if (args.get("min_spice") or 0) >= 3 else []
        parts += [f"under ₹{args['max_price']}"] if args.get("max_price") else []
        parts += [f"within {args['max_eta_minutes']} min"] if args.get("max_eta_minutes") else []
        parts += [f"no {a}" for a in args.get("exclude_allergens") or []]
        return "Searching" + (": " + ", ".join(p for p in parts if p) if any(parts) else "")
    labels = {
        "get_menu": f"Reading the menu of {args.get('restaurant_id')}",
        "add_to_cart": f"Adding {args.get('quantity', 1)} x {args.get('dish_id')}",
        "update_cart_item": f"Setting {args.get('dish_id')} to {args.get('quantity')}",
        "view_cart": "Checking the cart",
        "preview_order": "Pricing your order",
        "place_order": "Placing your order",
        "track_order": "Tracking your order",
        "cancel_order": f"Cancelling order #{args.get('order_id')}",
    }
    return labels.get(tool, tool)


def outcome(tool: str, result: dict) -> str:
    if not result.get("ok"):
        return result.get("message", "Refused")
    if tool == "search_restaurants":
        count = len(result.get("restaurants", []))
        return f"{count} places" if count else result.get("message", "Nothing found")
    if tool == "get_menu":
        allowed = sum(d["allowed"] for d in result.get("dishes", []))
        return f"{allowed} of {len(result.get('dishes', []))} dishes are safe for you"
    if result.get("cart"):
        return f"Cart total ₹{result['cart']['total']}"
    return result.get("message") or "Done"


def preview_text(preview: dict, hinglish: bool) -> str:
    """Written by code, so the last thing the user reads before "yes" is exact."""
    cart = preview["cart"]
    items = ", ".join(f"{i['quantity']} × {i['name']} (₹{i['line_total']})" for i in cart["items"])
    lines = [
        f"{items} from {cart['restaurant_name']}. Total ₹{cart['total']}, about "
        f"{cart['eta_minutes']} min to {preview['address']}."
    ]
    lines += cart["warnings"]
    if preview["requires_second_confirmation"]:
        lines.append(f"It is above ₹{HIGH_VALUE_LIMIT}, so I will ask you to confirm twice.")
    lines.append(
        "Order karne ke liye 'haan' likho, ya batao kya badalna hai."
        if hinglish
        else "Reply 'yes' to place this order, or tell me what to change."
    )
    return "\n".join(lines)


def placed_text(result: dict, hinglish: bool) -> str:
    order = result["order"]
    if hinglish:
        return (
            f"Order #{order['order_id']} place ho gaya: ₹{order['total']}, "
            f"lagbhag {order['eta_minutes']} min mein."
        )
    return (
        f"Order #{order['order_id']} placed: ₹{order['total']} from {order['restaurant_name']}, "
        f"arriving in about {order['eta_minutes']} min."
    )


def second_confirmation_text(total: int, hinglish: bool) -> str:
    if hinglish:
        return (
            f"Total ₹{total} hai, jo ₹{HIGH_VALUE_LIMIT} se zyada hai. "
            "Pakka karne ke liye ek baar phir 'haan' likho."
        )
    return (
        f"Your total is ₹{total}, above ₹{HIGH_VALUE_LIMIT}, so I need a second confirmation. "
        "Reply 'yes' again to place it."
    )
