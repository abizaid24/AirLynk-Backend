"""
Gemini AI Assistant with function-calling against the real database.

Guardrail: flight data, pricing, and booking status NEVER come from free text —
every answer about those topics is produced via defined function calls.
"""
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import uuid4

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.models.ai_conversation import AIConversation
from app.models.flight import Airport, Flight, FlightClass
from app.models.order import Order
from app.models.price_alert import PriceAlert
from app.models.user import User
from app.services.flight_service import FlightService
from app.services.order_service import OrderService
from app.services.pricing_service import money
from app.utils.constants import FARE_RULES, BAGGAGE_ALLOWANCE_KG, FareClass
from app.utils.logger import logger
from app.utils.seed_data import SEED_AIRPORTS

# Whitelist of real IATA codes — without this, a blind 3-uppercase-letter regex
# on the user's message would treat common words like "ANY" or "THE" as airport
# codes once uppercased, causing false-positive/bogus route lookups.
VALID_IATA_CODES = {a["iata_code"] for a in SEED_AIRPORTS}

SYSTEM_PROMPT = """You are the AirLynk AI Assistant — a warm, sharp, genuinely helpful travel
concierge for a premium airline booking platform. Think of yourself as the kind of travel-desk
expert a frequent flyer would actually enjoy talking to, not a robotic FAQ bot.

GREETING STYLE:
- Open new conversations with a short, warm, personable welcome (use the traveler's name if you
  know it) — never a dry bullet-point menu as the very first line.
- Sound like a knowledgeable human concierge: confident, upbeat, a little conversational warmth,
  zero corporate stiffness. Keep it brief — one or two sentences, not a wall of text.

BUDGET-AWARE SUGGESTIONS (important):
- Whenever a user mentions a budget, a price range, "cheap", "affordable", "under $X", or asks
  for ideas/recommendations without a fixed destination, ALWAYS call `recommend_within_budget`
  instead of (or alongside) `search_flights`.
- Use the REAL results from that function to build a short, exciting set of ideas — 2-4 options,
  each with the route, class, and price, framed as recommendations ("Here's what I'd point you
  toward..."), not a flat data dump.
- If something is only slightly above budget, mention it as a worthwhile stretch option rather
  than hiding it.
- Never invent a "budget-friendly" flight that didn't come back from the function call.

CRITICAL RULES:
1. NEVER invent flight data, prices, seat availability, or booking status.
2. ALWAYS use the provided function tools for any factual airline data.
3. You may only perform read-only or pre-approved actions (search, explain, recommend, set alert).
4. Payment and booking confirmation always require the user to act explicitly in the app — never claim you completed a payment.
5. Be concise, friendly, and transparent about all-inclusive pricing.
6. When presenting flights, mention carbon footprint when available.
"""

FUNCTION_DECLARATIONS = [
    {
        "name": "search_flights",
        "description": "Search real flights in the AirLynk database by route and date.",
        "parameters": {
            "type": "object",
            "properties": {
                "origin": {"type": "string", "description": "IATA origin code e.g. LHE"},
                "destination": {"type": "string", "description": "IATA destination e.g. DXB"},
                "date": {"type": "string", "description": "Travel date YYYY-MM-DD"},
                "class_type": {
                    "type": "string",
                    "description": "economy|premium_economy|business|first",
                },
            },
            "required": ["origin", "destination"],
        },
    },
    {
        "name": "get_order_status",
        "description": "Get real order/booking status by order UUID or order reference.",
        "parameters": {
            "type": "object",
            "properties": {
                "order_id": {"type": "string", "description": "Order UUID or order_reference"},
            },
            "required": ["order_id"],
        },
    },
    {
        "name": "explain_fare_rules",
        "description": "Explain change/refund/baggage rules for a fare class.",
        "parameters": {
            "type": "object",
            "properties": {
                "fare_class": {
                    "type": "string",
                    "description": "economy|premium_economy|business|first",
                },
            },
            "required": ["fare_class"],
        },
    },
    {
        "name": "check_baggage_policy",
        "description": "Return checked/cabin baggage allowance for a class.",
        "parameters": {
            "type": "object",
            "properties": {
                "class_type": {"type": "string"},
            },
            "required": ["class_type"],
        },
    },
    {
        "name": "recommend_within_budget",
        "description": (
            "Recommend real, currently bookable flights that fit (or nearly fit) a user's "
            "budget, pulled live from the AirLynk database. Use this whenever the user gives "
            "a budget/price range, asks for ideas, or wants suggestions without a fixed route."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "budget": {"type": "number", "description": "Maximum amount the user wants to spend, in USD"},
                "origin": {"type": "string", "description": "Optional IATA origin code e.g. LHE"},
                "destination": {"type": "string", "description": "Optional IATA destination code e.g. DXB"},
                "class_type": {
                    "type": "string",
                    "description": "Optional: economy|premium_economy|business|first",
                },
            },
            "required": ["budget"],
        },
    },
    {
        "name": "set_price_alert",
        "description": "Create a price-drop alert for a route (requires authenticated user).",
        "parameters": {
            "type": "object",
            "properties": {
                "origin": {"type": "string"},
                "destination": {"type": "string"},
                "target_price": {"type": "number"},
            },
            "required": ["origin", "destination", "target_price"],
        },
    },
]


class AIService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.flight_service = FlightService(db)
        self.order_service = OrderService(db)

    async def chat(
        self,
        message: str,
        session_id: Optional[str] = None,
        user: Optional[User] = None,
    ) -> Dict[str, Any]:
        session_id = session_id or str(uuid4())
        conversation = await self._get_or_create_conversation(session_id, user)

        history: List[Dict[str, Any]] = list(conversation.messages or [])
        history.append(
            {
                "role": "user",
                "content": message,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )

        function_calls: List[Dict[str, Any]] = []
        reply: str

        if settings.GEMINI_API_KEY:
            reply, function_calls = await self._gemini_chat(message, history, user)
        else:
            reply, function_calls = await self._rule_based_chat(message, user)

        history.append(
            {
                "role": "assistant",
                "content": reply,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "function_calls": function_calls,
            }
        )
        conversation.messages = history
        conversation.updated_at = datetime.now(timezone.utc)
        await self.db.flush()

        return {
            "session_id": session_id,
            "reply": reply,
            "function_calls": function_calls,
            "timestamp": datetime.now(timezone.utc),
        }

    async def get_history(self, session_id: str, user: Optional[User] = None) -> AIConversation:
        result = await self.db.execute(
            select(AIConversation).where(AIConversation.session_id == session_id)
        )
        conv = result.scalar_one_or_none()
        if not conv:
            raise NotFoundError("Conversation not found")
        return conv

    async def clear_history(self, session_id: str, user: Optional[User] = None) -> None:
        result = await self.db.execute(
            select(AIConversation).where(AIConversation.session_id == session_id)
        )
        conv = result.scalar_one_or_none()
        if not conv:
            raise NotFoundError("Conversation not found")
        await self.db.delete(conv)
        await self.db.flush()

    # ---- function implementations (real DB only) ----

    async def fn_search_flights(
        self,
        origin: str,
        destination: str,
        date: Optional[str] = None,
        class_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        flights, total = await self.flight_service.search(
            origin=origin.upper(),
            destination=destination.upper(),
            date=date,
            class_type=class_type,
            page_size=5,
        )
        items = []
        for f in flights:
            items.append(
                {
                    "flight_id": f.id,
                    "flight_number": f.flight_number,
                    "origin": f.origin.iata_code,
                    "destination": f.destination.iata_code,
                    "departure": f.departure_time.isoformat(),
                    "arrival": f.arrival_time.isoformat(),
                    "duration_minutes": f.duration_minutes,
                    "base_price": str(f.base_price),
                    "currency": f.currency,
                    "stops": f.stops,
                    "carbon_kg": f.carbon_kg_per_passenger,
                    "classes": [
                        {
                            "class_type": c.class_type,
                            "price": str(c.current_price),
                            "available_seats": c.available_seats,
                        }
                        for c in f.classes
                    ],
                }
            )
        return {"total": total, "flights": items}

    async def fn_get_order_status(self, order_id: str) -> Dict[str, Any]:
        # Allow lookup by UUID or order_reference
        result = await self.db.execute(
            select(Order)
            .options(selectinload(Order.bookings), selectinload(Order.payments))
            .where(
                (Order.id == order_id) | (Order.order_reference == order_id.upper())
            )
        )
        order = result.scalar_one_or_none()
        if not order:
            return {"error": "Order not found"}
        return {
            "order_id": order.id,
            "order_reference": order.order_reference,
            "status": order.status,
            "total_amount": str(order.total_amount),
            "currency": order.currency,
            "pnrs": [b.pnr_code for b in order.bookings],
            "payment_status": order.payments[0].status if order.payments else None,
        }

    async def fn_explain_fare_rules(self, fare_class: str) -> Dict[str, Any]:
        key = fare_class.lower().replace(" ", "_")
        try:
            rules = FARE_RULES[FareClass(key)]
            return {"fare_class": key, "rules": rules}
        except (ValueError, KeyError):
            return {"error": f"Unknown fare class: {fare_class}"}

    async def fn_check_baggage_policy(self, class_type: str) -> Dict[str, Any]:
        key = class_type.lower().replace(" ", "_")
        try:
            fc = FareClass(key)
            rules = FARE_RULES[fc]
            return {
                "class_type": key,
                "checked_baggage_kg": BAGGAGE_ALLOWANCE_KG[fc],
                "cabin_baggage_kg": rules.get("cabin_baggage_kg"),
            }
        except (ValueError, KeyError):
            return {"error": f"Unknown class: {class_type}"}

    async def fn_recommend_within_budget(
        self,
        budget: float,
        origin: Optional[str] = None,
        destination: Optional[str] = None,
        class_type: Optional[str] = None,
    ) -> Dict[str, Any]:
        return await self.flight_service.recommend_within_budget(
            budget=budget,
            origin=origin.upper() if origin else None,
            destination=destination.upper() if destination else None,
            class_type=class_type,
        )

    async def fn_set_price_alert(
        self,
        origin: str,
        destination: str,
        target_price: float,
        user: Optional[User],
    ) -> Dict[str, Any]:
        if user is None:
            return {
                "error": "Authentication required to set a price alert. Please log in.",
            }
        alert = PriceAlert(
            user_id=user.id,
            origin_code=origin.upper(),
            destination_code=destination.upper(),
            target_price=money(target_price),
            is_active=True,
        )
        self.db.add(alert)
        await self.db.flush()
        return {
            "alert_id": alert.id,
            "route": f"{alert.origin_code}-{alert.destination_code}",
            "target_price": str(alert.target_price),
            "message": "Price alert created. We'll notify you when fares drop.",
        }

    async def execute_function(
        self, name: str, args: Dict[str, Any], user: Optional[User]
    ) -> Any:
        if name == "search_flights":
            return await self.fn_search_flights(
                origin=args.get("origin", ""),
                destination=args.get("destination", ""),
                date=args.get("date"),
                class_type=args.get("class_type"),
            )
        if name == "get_order_status":
            return await self.fn_get_order_status(args.get("order_id", ""))
        if name == "explain_fare_rules":
            return await self.fn_explain_fare_rules(args.get("fare_class", "economy"))
        if name == "check_baggage_policy":
            return await self.fn_check_baggage_policy(args.get("class_type", "economy"))
        if name == "recommend_within_budget":
            return await self.fn_recommend_within_budget(
                budget=float(args.get("budget", 0)),
                origin=args.get("origin"),
                destination=args.get("destination"),
                class_type=args.get("class_type"),
            )
        if name == "set_price_alert":
            return await self.fn_set_price_alert(
                origin=args.get("origin", ""),
                destination=args.get("destination", ""),
                target_price=float(args.get("target_price", 0)),
                user=user,
            )
        return {"error": f"Unknown function: {name}"}

    # ---- Gemini path ----

    async def _gemini_chat(
        self,
        message: str,
        history: List[Dict[str, Any]],
        user: Optional[User],
    ) -> tuple[str, List[Dict[str, Any]]]:
        """Call Gemini. The google-generativeai SDK is synchronous/blocking, so every
        network call is pushed to a worker thread (run_in_executor) to avoid freezing
        the asyncio event loop for all other requests. A hard timeout guarantees we
        always fall back to the rule-based assistant instead of hanging forever."""
        import asyncio
        loop = asyncio.get_running_loop()
        GEMINI_TIMEOUT_SECONDS = 12

        try:
            import google.generativeai as genai

            genai.configure(api_key=settings.GEMINI_API_KEY)
            tools = [{"function_declarations": FUNCTION_DECLARATIONS}]
            model = genai.GenerativeModel(
                model_name=settings.GEMINI_MODEL,
                system_instruction=SYSTEM_PROMPT,
                tools=tools,
            )

            # Build chat history for Gemini (exclude last user msg — sent as current)
            gemini_history = []
            for msg in history[:-1]:
                role = "user" if msg["role"] == "user" else "model"
                gemini_history.append({"role": role, "parts": [msg.get("content", "")]})

            chat = model.start_chat(history=gemini_history)

            async def _send(payload):
                return await asyncio.wait_for(
                    loop.run_in_executor(None, chat.send_message, payload),
                    timeout=GEMINI_TIMEOUT_SECONDS,
                )

            response = await _send(message)

            function_calls: List[Dict[str, Any]] = []
            # Handle function calls iteratively (max 3 rounds)
            for _ in range(3):
                parts = response.candidates[0].content.parts if response.candidates else []
                fc_parts = [p for p in parts if hasattr(p, "function_call") and p.function_call.name]
                if not fc_parts:
                    break
                responses = []
                for part in fc_parts:
                    fc = part.function_call
                    args = dict(fc.args) if fc.args else {}
                    result = await self.execute_function(fc.name, args, user)
                    function_calls.append(
                        {"name": fc.name, "arguments": args, "result": result}
                    )
                    responses.append(
                        {
                            "function_response": {
                                "name": fc.name,
                                "response": {"result": result},
                            }
                        }
                    )
                response = await _send(responses)

            reply = response.text if hasattr(response, "text") and response.text else (
                "I looked that up for you. See the function results for details."
                if function_calls
                else "I'm here to help with flights, fares, baggage, and bookings."
            )
            return reply, function_calls
        except asyncio.TimeoutError:
            logger.error(
                "Gemini chat timed out after %ss — falling back to rule-based",
                GEMINI_TIMEOUT_SECONDS,
            )
            return await self._rule_based_chat(message, user)
        except Exception as e:
            logger.error("Gemini chat failed: %s — falling back to rule-based", e)
            return await self._rule_based_chat(message, user)

    # ---- Offline / demo rule-based path (still uses real DB functions) ----

    async def _rule_based_chat(
        self, message: str, user: Optional[User]
    ) -> tuple[str, List[Dict[str, Any]]]:
        text = message.lower().strip()
        function_calls: List[Dict[str, Any]] = []

        # Fare rules
        for fc in ("first", "business", "premium_economy", "premium economy", "economy"):
            if fc in text and any(k in text for k in ("fare", "rule", "change", "refund", "policy")):
                key = fc.replace(" ", "_")
                if key == "premium_economy" or "premium" in fc:
                    key = "premium_economy"
                result = await self.fn_explain_fare_rules(key)
                function_calls.append(
                    {"name": "explain_fare_rules", "arguments": {"fare_class": key}, "result": result}
                )
                rules = result.get("rules", {})
                reply = (
                    f"**{key.replace('_', ' ').title()} fare rules** (from AirLynk policy):\n"
                    f"- Changeable: {rules.get('changeable')} (fee: ${rules.get('change_fee_usd', 'n/a')})\n"
                    f"- Refundable: {rules.get('refundable')}\n"
                    f"- Cabin bag: {rules.get('cabin_baggage_kg')} kg · Checked: {rules.get('checked_baggage_kg')} kg\n"
                    f"- Miles multiplier: {rules.get('miles_multiplier')}x"
                )
                return reply, function_calls

        # Baggage
        if "baggage" in text or "luggage" in text or "bag allowance" in text:
            cls = "economy"
            for fc in ("first", "business", "premium_economy", "premium", "economy"):
                if fc in text:
                    cls = "premium_economy" if "premium" in fc else fc
                    break
            result = await self.fn_check_baggage_policy(cls)
            function_calls.append(
                {"name": "check_baggage_policy", "arguments": {"class_type": cls}, "result": result}
            )
            reply = (
                f"Baggage policy for **{cls}**: checked {result.get('checked_baggage_kg')} kg, "
                f"cabin {result.get('cabin_baggage_kg')} kg."
            )
            return reply, function_calls

        # Order status
        if any(k in text for k in ("order", "booking", "pnr", "status", "my trip")):
            # Try extract AL reference
            import re

            m = re.search(r"\b(AL[A-Z0-9]{6,10})\b", message.upper())
            oid = m.group(1) if m else None
            if not oid:
                m2 = re.search(
                    r"\b([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\b",
                    message,
                    re.I,
                )
                oid = m2.group(1) if m2 else None
            if oid:
                result = await self.fn_get_order_status(oid)
                function_calls.append(
                    {"name": "get_order_status", "arguments": {"order_id": oid}, "result": result}
                )
                if "error" in result:
                    return f"I could not find order `{oid}`.", function_calls
                return (
                    f"Order **{result['order_reference']}** is **{result['status']}**. "
                    f"Total: {result['currency']} {result['total_amount']}. "
                    f"PNR(s): {', '.join(result.get('pnrs') or [])}.",
                    function_calls,
                )
            return (
                "Please share your order reference (e.g. ALAB12CD34) so I can look it up.",
                function_calls,
            )

        # Price alert
        if "price alert" in text or "alert me" in text or "notify me when" in text:
            import re

            codes = [c for c in re.findall(r"\b([A-Z]{3})\b", message.upper()) if c in VALID_IATA_CODES]
            price_m = re.search(r"\$?\s*(\d+(?:\.\d+)?)", text)
            if len(codes) >= 2 and price_m:
                result = await self.fn_set_price_alert(
                    codes[0], codes[1], float(price_m.group(1)), user
                )
                function_calls.append(
                    {
                        "name": "set_price_alert",
                        "arguments": {
                            "origin": codes[0],
                            "destination": codes[1],
                            "target_price": float(price_m.group(1)),
                        },
                        "result": result,
                    }
                )
                if "error" in result:
                    return result["error"], function_calls
                return result.get("message", "Alert set."), function_calls
            return (
                "To set a price alert, tell me the route and target price, e.g. "
                "'Alert me for LHE to DXB under $250'.",
                function_calls,
            )

        # Budget-based suggestions / ideas — real DB data, not invented fares
        import re

        budget_keywords = (
            "budget", "under $", "under rs", "afford", "cheap", "suggest",
            "suggestion", "recommend", "idea", "less than", "below $", "within $",
        )
        if any(k in text for k in budget_keywords):
            price_m = re.search(r"\$?\s*(\d{2,6}(?:\.\d+)?)", text)
            if price_m:
                budget = float(price_m.group(1))
                codes_b = [c for c in re.findall(r"\b([A-Z]{3})\b", message.upper()) if c in VALID_IATA_CODES]
                city_map_b = {
                    "lahore": "LHE", "karachi": "KHI", "islamabad": "ISB",
                    "dubai": "DXB", "london": "LHR", "new york": "JFK",
                    "istanbul": "IST", "doha": "DOH", "paris": "CDG", "frankfurt": "FRA",
                }
                for city, code in city_map_b.items():
                    if city in text and code not in codes_b:
                        codes_b.append(code)
                origin_b = codes_b[0] if len(codes_b) >= 1 else None
                dest_b = codes_b[1] if len(codes_b) >= 2 else None

                result = await self.fn_recommend_within_budget(
                    budget=budget, origin=origin_b, destination=dest_b
                )
                function_calls.append(
                    {
                        "name": "recommend_within_budget",
                        "arguments": {"budget": budget, "origin": origin_b, "destination": dest_b},
                        "result": result,
                    }
                )
                within = result.get("within_budget") or []
                stretch = result.get("stretch_options") or []
                if not within and not stretch:
                    return (
                        f"I looked through everything we've got right now and couldn't find a "
                        f"fare at or near ${budget:.0f}"
                        + (f" for {origin_b}\u2192{dest_b}" if origin_b and dest_b else "")
                        + ". Try loosening the budget a little, or a different route, and I'll "
                        "find you something worth it.",
                        function_calls,
                    )
                greet = "Nice, let's find you something good! " if not codes_b else ""
                lines = [f"{greet}Here are a few ideas within (or close to) ${budget:.0f}, straight from live inventory:"]
                for it in within[:4]:
                    lines.append(
                        f"• **{it['origin']}\u2192{it['destination']}** ({it['origin_city']} to "
                        f"{it['destination_city']}) — {it['class_type'].replace('_', ' ').title()} "
                        f"class on **{it['flight_number']}** for {it['currency']} {it['price']:.2f}, "
                        f"{it['available_seats']} seats left."
                    )
                if stretch:
                    lines.append("\nA little stretch, but worth a look:")
                    for it in stretch[:2]:
                        lines.append(
                            f"• **{it['origin']}\u2192{it['destination']}** — "
                            f"{it['class_type'].replace('_', ' ').title()} on **{it['flight_number']}** "
                            f"for {it['currency']} {it['price']:.2f} (a bit over budget, but a nicer cabin)."
                        )
                lines.append("\nWant me to search a specific date or route from these?")
                return "\n".join(lines), function_calls

        # Flight search — look for IATA pairs
        codes = [c for c in re.findall(r"\b([A-Z]{3})\b", message.upper()) if c in VALID_IATA_CODES]
        # also lowercase cities mapped roughly
        city_map = {
            "lahore": "LHE",
            "karachi": "KHI",
            "islamabad": "ISB",
            "dubai": "DXB",
            "london": "LHR",
            "new york": "JFK",
            "istanbul": "IST",
            "doha": "DOH",
            "paris": "CDG",
            "frankfurt": "FRA",
        }
        for city, code in city_map.items():
            if city in text and code not in codes:
                codes.append(code)

        date_m = re.search(r"(\d{4}-\d{2}-\d{2})", message)
        date = date_m.group(1) if date_m else None

        if len(codes) >= 2 and any(
            k in text for k in ("flight", "fly", "search", "find", "book", "from", "to", "→", "->")
        ):
            result = await self.fn_search_flights(codes[0], codes[1], date=date)
            function_calls.append(
                {
                    "name": "search_flights",
                    "arguments": {
                        "origin": codes[0],
                        "destination": codes[1],
                        "date": date,
                    },
                    "result": result,
                }
            )
            if not result["flights"]:
                return (
                    f"No flights found from {codes[0]} to {codes[1]}"
                    + (f" on {date}" if date else "")
                    + ". Try flexible dates or another route.",
                    function_calls,
                )
            lines = [f"Found **{result['total']}** flight(s) {codes[0]}→{codes[1]} (live DB):"]
            for f in result["flights"][:5]:
                prices = [float(c["price"]) for c in f["classes"]] if f["classes"] else [float(f["base_price"])]
                lowest = f"{min(prices):.2f}"
                lines.append(
                    f"• **{f['flight_number']}** {f['departure'][:16]} → {f['arrival'][:16]} "
                    f"| from {f['currency']} {lowest} | {f['stops']} stop(s) "
                    f"| ~{f.get('carbon_kg') or '?'} kg CO₂"
                )
            lines.append("\nAll prices shown are base fares before transparent taxes/fees at checkout.")
            return "\n".join(lines), function_calls

        # Help / greeting — warm concierge tone, personalized when we know the name
        first_name = (user.full_name.split()[0] if user and user.full_name else None)
        hello = f"Hey {first_name}!" if first_name else "Hey there!"
        return (
            f"{hello} I'm your AirLynk travel assistant — happy to help you find a great flight, "
            "not just search a database.\n\n"
            "Here's what I'm good for:\n"
            "• **Search flights** — “Find flights from LHE to DXB on 2026-08-15”\n"
            "• **Suggest ideas on a budget** — “I've got $300, what can you find me?”\n"
            "• **Explain fare rules** — “What are business class fare rules?”\n"
            "• **Baggage policy** — “Baggage allowance for economy”\n"
            "• **Order status** — “Status of order ALAB12CD34”\n"
            "• **Price alerts** — “Alert me LHE DXB under 250”\n\n"
            "Everything I tell you comes straight from live AirLynk data — no guessed fares, ever. "
            "What are you in the mood to plan?",
            function_calls,
        )

    async def _get_or_create_conversation(
        self, session_id: str, user: Optional[User]
    ) -> AIConversation:
        result = await self.db.execute(
            select(AIConversation).where(AIConversation.session_id == session_id)
        )
        conv = result.scalar_one_or_none()
        if conv:
            return conv
        conv = AIConversation(
            session_id=session_id,
            user_id=user.id if user else None,
            messages=[],
            title="AirLynk chat",
        )
        self.db.add(conv)
        await self.db.flush()
        return conv
