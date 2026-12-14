"""
conversation/handler.py
=======================
Handles conversational turns after Vera sends an initial message.
Implements auto-reply detection, intent transitions, hostile/off-topic handling,
and normal engaged follow-ups via the Composer.
"""

from typing import Any, Optional
import difflib
import logging
import re

from composer.contexts import ContextStore, ConversationStore, ConversationTurnRecord
from composer.engine import Composer

logger = logging.getLogger(__name__)

# Intent transition keywords
INTENT_KEYWORDS = [
    "let's do it", "ok go ahead", "yes proceed", "haan kar do", 
    "chalo start karo", "yes please", "sure", "sounds good", 
    "do it", "send it", "draft it", "ok", "yes", "proceed"
]

# Hostile keywords
HOSTILE_KEYWORDS = [
    "stop", "useless", "spam", "bothering", "fuck", "shit", 
    "unsubscribe", "shut up", "don't message", "leave me alone"
]

# Canned auto-reply phrases
CANNED_AUTO_REPLIES = [
    "will respond shortly", "thank you for contacting", 
    "away right now", "out of office", "automated message"
]

def _matches_any(message: str, keywords: list[str]) -> bool:
    """Match keywords on word boundaries so substrings like 'ok' in 'book' don't false-trigger."""
    msg_lower = message.lower()
    return any(re.search(rf"\b{re.escape(kw)}\b", msg_lower) for kw in keywords)


def _is_hostile(message: str) -> bool:
    return _matches_any(message, HOSTILE_KEYWORDS)


def _is_intent_transition(message: str) -> bool:
    return _matches_any(message, INTENT_KEYWORDS)


def respond(
    conversation_id: str,
    merchant_id: Optional[str],
    customer_id: Optional[str],
    from_role: str,
    message: str,
    turn_number: int,
    store: ContextStore,
    conv_store: ConversationStore,
    composer: Composer,
) -> dict[str, Any]:
    
    conv = conv_store.get_or_create(conversation_id, merchant_id, customer_id)

    # 1. Hostile / Opt-out Detection
    if _is_hostile(message):
        conv_store.end(conversation_id)
        return {
            "action": "end",
            "rationale": "Sender explicitly opted out or was hostile. Closing conversation."
        }

    # 2. Auto-Reply Detection
    sender_turns = [t for t in conv.turns if t.from_role == from_role]
    consecutive_auto = 0
    
    if len(sender_turns) > 0:
        last_msg = sender_turns[-1].body.lower()
        is_auto = any(c in last_msg for c in CANNED_AUTO_REPLIES)
        if not is_auto and len(sender_turns) > 1:
            ratio = difflib.SequenceMatcher(None, last_msg, sender_turns[-2].body.lower()).ratio()
            if ratio > 0.9:
                is_auto = True
                
        if is_auto:
            consecutive_auto = 1
            for i in range(len(sender_turns)-2, -1, -1):
                prev_msg = sender_turns[i].body.lower()
                ratio = difflib.SequenceMatcher(None, last_msg, prev_msg).ratio()
                if ratio > 0.9 or any(c in prev_msg for c in CANNED_AUTO_REPLIES):
                    consecutive_auto += 1
                else:
                    break

    if consecutive_auto > 0:
        if consecutive_auto <= 2:
            conv_store.set_waiting(conversation_id, 86400)
            return {
                "action": "wait",
                "wait_seconds": 86400,
                "rationale": f"Detected auto-reply (streak={consecutive_auto}). Waiting 24h before retry."
            }
        else:
            conv_store.end(conversation_id)
            return {
                "action": "end",
                "rationale": "Same auto-reply three times in a row. Closing conversation."
            }

    
    # Check if we should end due to too many unanswered nudges (graceful exit)
    vera_turns = [t for t in conv.turns if t.from_role == "vera"]
    sender_turns = [t for t in conv.turns if t.from_role in ("merchant", "customer")]
    if len(vera_turns) >= 4 and len(sender_turns) <= 1: # 3 unanswered nudges
        conv_store.end(conversation_id)
        return {
            "action": "end",
            "rationale": "Too many unanswered nudges. Graceful exit."
        }
        
    # We need the contexts to generate a reply
    trigger_id = None
    # We infer trigger_id from the conversation_id if it follows our format: conv_{merchant_id}_{trigger_kind}_{short_uuid}
    # Wait, the trigger_id itself isn't stored in conv. Let's just resolve based on merchant/customer if possible,
    # or pass trigger_id from the initial state. Since we don't have it directly, we will construct a prompt 
    # using the merchant context and the current conversation history.
    
    resolved = None
    if merchant_id:
        merchant = store.get_merchant(merchant_id)
        if merchant:
            category = store.get_category(merchant.category_slug)
            customer = store.get_customer(customer_id) if customer_id else None
            # Find any active trigger for this merchant to get baseline context
            # We don't have the exact trigger_id, but the conversation history contains the context.
            resolved = {
                "category": category,
                "merchant": merchant,
                "customer": customer
            }

    # 3. Intent Transition & Off-topic handling via Composer
    is_intent = _is_intent_transition(message)
    
    try:
        reply_msg = composer.compose_reply(
            conversation=conv,
            category=resolved["category"] if resolved else None,
            merchant=resolved["merchant"] if resolved else None,
            customer=resolved["customer"] if resolved else None,
            is_intent_transition=is_intent
        )
        
        # Anti-repetition check
        if conv_store.is_repeat(conversation_id, reply_msg.body):
            # Try once more or fallback
            reply_msg.body = f"Got it. {reply_msg.body}" # slight modification
            
        conv.add_turn(from_role="vera", body=reply_msg.body)
        
        return {
            "action": "send",
            "body": reply_msg.body,
            "cta": reply_msg.cta,
            "rationale": reply_msg.rationale
        }
    except Exception as e:
        logger.error(f"Error composing reply: {e}")
        # Safe fallback
        fallback = "Got it, here's what's next..."
        conv.add_turn(from_role="vera", body=fallback)
        return {
            "action": "send",
            "body": fallback,
            "cta": "open_ended",
            "rationale": f"Fallback reply due to composition error: {e}"
        }
