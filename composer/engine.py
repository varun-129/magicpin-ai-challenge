"""
composer/engine.py
==================
The Composer class that coordinates LLM generation for Vera messages.

Calls the Gemini API (gemini-3.5-flash by default) to generate the composed
message in a strictly constrained JSON format.
Implements the fail-safe and post-validation behaviors.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Optional

from google import genai
from google.genai import types

from composer.contexts import (
    CategoryContext,
    ComposedMessage,
    CustomerContext,
    MerchantContext,
    TriggerContext,
    Conversation
)
from composer.prompts import build_prompt, build_reply_prompt

logger = logging.getLogger(__name__)


class Composer:
    def __init__(self, api_key: Optional[str] = None):
        """
        Initialize the Composer with a Gemini API key.
        If api_key is None, it reads from the GEMINI_API_KEY environment variable.
        """
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY")
        if not self.api_key:
            logger.warning("No GEMINI_API_KEY provided. Calls to compose() will fail unless mocked.")
            self.client = None
        else:
            self.client = genai.Client(api_key=self.api_key)

        # We can use gemini-3.5-flash for speed and cost-effectiveness while
        # still following all complex instructions.
        self.model_name = "gemini-3.5-flash"

    def compose(
        self,
        category: CategoryContext,
        merchant: MerchantContext,
        trigger: TriggerContext,
        customer: Optional[CustomerContext] = None,
        retries: int = 1,
    ) -> ComposedMessage:
        """
        Compose a Vera message using the Gemini API.
        Enforces JSON output and validates against hard constraints.
        Falls back to a safe minimal message on failure.
        """
        if not self.client:
            return self._fallback(trigger, customer, reason="No API key configured")

        system_prompt, user_prompt = build_prompt(category, merchant, trigger, customer)

        for attempt in range(retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.0,  # Deterministic output required
                        response_mime_type="application/json",
                    ),
                )

                if not response.text:
                    raise ValueError("Empty response from model")

                parsed = self._parse_response(response.text, trigger)

                # Post-validation step (URLs, empty body, taboos)
                validation_err = self._validate_message(parsed, category)
                if validation_err:
                    if attempt < retries:
                        # Append the error and prompt it to try again
                        user_prompt += f"\n\n[SYSTEM ERROR on previous attempt]: {validation_err}\nPlease fix this and output valid JSON again."
                        continue
                    else:
                        logger.error(f"Post-validation failed on final attempt: {validation_err}")
                        return self._fallback(trigger, customer, reason=f"Validation error: {validation_err}")

                return parsed

            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON response: {e}")
                if attempt < retries:
                    user_prompt += f"\n\n[SYSTEM ERROR on previous attempt]: Invalid JSON output. Parse error: {e}. Output ONLY valid JSON."
                    continue
            except Exception as e:
                logger.error(f"LLM API call failed: {e}")
                # Don't retry on API connection errors (e.g., timeout or auth), fallback immediately.
                return self._fallback(trigger, customer, reason=str(e))

        return self._fallback(trigger, customer, reason="Exhausted retries")

    def compose_reply(
        self,
        conversation: Conversation,
        category: Optional[CategoryContext] = None,
        merchant: Optional[MerchantContext] = None,
        customer: Optional[CustomerContext] = None,
        is_intent_transition: bool = False,
        retries: int = 1,
    ) -> ComposedMessage:
        """
        Compose a follow-up reply in an active conversation.
        Enforces intent transition constraints (no questions if transitioning).
        """
        if not self.client:
            return self._fallback_reply(customer, reason="No API key configured")

        system_prompt, user_prompt = build_reply_prompt(
            conversation, category, merchant, customer, is_intent_transition
        )

        for attempt in range(retries + 1):
            try:
                response = self.client.models.generate_content(
                    model=self.model_name,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=0.0,
                        response_mime_type="application/json",
                    ),
                )

                if not response.text:
                    raise ValueError("Empty response from model")

                parsed = self._parse_reply_response(response.text)

                if category:
                    validation_err = self._validate_message(parsed, category)
                    if validation_err:
                        if attempt < retries:
                            user_prompt += f"\n\n[SYSTEM ERROR]: {validation_err}\nPlease fix."
                            continue
                        return self._fallback_reply(customer, reason=validation_err)

                # Intent transition validation: must NOT contain a qualifying question
                if is_intent_transition and "?" in parsed.body:
                    if attempt < retries:
                        user_prompt += f"\n\n[SYSTEM ERROR]: The merchant expressed explicit intent. You MUST NOT ask another qualifying question. Provide a concrete next step without a question mark."
                        continue
                    # Strip the question if we're out of retries
                    parsed.body = parsed.body.split("?")[0].strip() + "."
                    
                return parsed

            except Exception as e:
                logger.error(f"LLM API call failed: {e}")
                if attempt == retries:
                    return self._fallback_reply(customer, reason=str(e))

        return self._fallback_reply(customer, reason="Exhausted retries")

    def _parse_reply_response(self, text: str) -> ComposedMessage:
        """Parse reply response without trigger requirement."""
        text = text.strip()
        if text.startswith("```json"): text = text[7:]
        elif text.startswith("```"): text = text[3:]
        if text.endswith("```"): text = text[:-3]
        text = text.strip()
        data = json.loads(text)
        data.setdefault("suppression_key", "")
        return ComposedMessage(**data)
        
    def _fallback_reply(self, customer: Optional[CustomerContext], reason: str = "") -> ComposedMessage:
        send_as = "merchant_on_behalf" if customer else "vera"
        return ComposedMessage(
            body="Done. I am drafting the message for you to confirm next.",
            cta="open_ended",
            send_as=send_as,
            suppression_key="",
            rationale=f"FALLBACK REPLY: {reason}",
        )

    def _parse_response(self, text: str, trigger: TriggerContext) -> ComposedMessage:
        """Strip markdown fences (if any) and parse JSON."""
        text = text.strip()
        # Defensive parsing against models ignoring response_mime_type
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()

        data = json.loads(text)

        # Force suppression_key to be exactly what was in the trigger,
        # in case the model hallucinates or changes it.
        data["suppression_key"] = trigger.suppression_key

        return ComposedMessage(**data)

    def _validate_message(self, msg: ComposedMessage, category: CategoryContext) -> Optional[str]:
        """
        Validate against hard rules:
        - Body must not be empty
        - Body must not contain URLs (strict constraint from testing-brief)
        - Body must not contain taboo words
        """
        if not msg.body or not msg.body.strip():
            return "Message body is empty."

        # Reject URLs (crude but effective regex for common URL formats)
        if re.search(r"http[s]?://|www\.|[a-zA-Z0-9-]+\.[a-zA-Z]{2,}(?:/[^\s]*)?", msg.body, re.IGNORECASE):
            # A common false positive is something like "Dr.Meera" but typically there's a space.
            # To avoid false positives on sentences ending in . followed by a word without space,
            # we will just look for http://, https://, or www. as a strict fallback.
            # Let's use a safer regex for URLs to avoid breaking on valid text:
            if re.search(r"(https?://\S+|www\.\S+)", msg.body, re.IGNORECASE):
                return "Message body contains a URL, which is strictly forbidden."

        # Check for taboo words
        body_lower = msg.body.lower()
        taboos = category.voice.effective_taboos()
        for word in taboos:
            if word.lower() in body_lower:
                return f"Message body contains a taboo word: '{word}'."

        return None

    def _fallback(self, trigger: TriggerContext, customer: Optional[CustomerContext], reason: str = "") -> ComposedMessage:
        """
        Return a safe, minimal message if the LLM generation completely fails.
        Prevents the application from crashing.
        """
        send_as = "merchant_on_behalf" if customer else "vera"
        
        # Simple generic body that doesn't violate rules but isn't great.
        if customer:
            body = "Hello! We wanted to remind you about your upcoming milestone or appointment. Please contact us for details."
            cta = "none"
        else:
            body = "Hi! You have a new update regarding your business profile. Check your dashboard for details."
            cta = "none"

        return ComposedMessage(
            body=body,
            cta=cta,
            send_as=send_as,
            suppression_key=trigger.suppression_key,
            rationale=f"FALLBACK TRIGGERED: {reason}",
        )
