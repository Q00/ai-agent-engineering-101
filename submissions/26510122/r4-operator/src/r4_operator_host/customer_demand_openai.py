"""One Responses API call for structured demand interpretation."""

import json
from urllib.request import Request

from decisions import DecisionsClient, MAX_BYTES

ENDPOINT = "https://api.openai.com/v1/responses"
MODELS = {"gpt-6-luna", "gpt-4.1-mini-2025-04-14"}


def _object(**properties):
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _array(items, maximum):
    return {"type": "array", "items": items, "maxItems": maximum}


def _enum(*values):
    return {"type": "string", "enum": list(values)}


_STRING = {"type": "string"}
_ITEM = _object(product_phrase=_STRING, canonical=_STRING, queries={"type": "array", "items": _STRING, "minItems": 1, "maxItems": 1})
_GROUP = _object(relation=_enum("all_of", "any_of"), items={"type": "array", "items": _ITEM, "minItems": 1, "maxItems": 4})
_CONSTRAINT = _object(kind=_enum("price_max", "quantity", "grade", "expiry", "other"),
                      source_span=_STRING, value={"type": ["string", "null"]})
_INTERPRETATION = _object(groups=_array(_GROUP, 4), constraints=_array(_CONSTRAINT, 8),
                          intent=_enum("inquiry", "conditional_purchase", "purchase", "other"))
SCHEMA = _object(events={"type": "array", "items": _object(event_ref=_STRING, interpretation=_INTERPRETATION),
                         "minItems": 1, "maxItems": 4})


class DemandResponseError(RuntimeError):
    pass


class OpenAIDemand:
    provider = "openai"

    def __init__(self, api_key, model, *, transport=None):
        if (not isinstance(api_key, str) or not api_key or not api_key.isascii()
                or any(not 33 <= ord(char) <= 126 for char in api_key)):
            raise ValueError("invalid demand model credential")
        if not isinstance(model, str) or model not in MODELS:
            raise ValueError("unapproved demand model")
        self._api_key = api_key
        self.model = model
        self._transport = DecisionsClient() if transport is None else transport

    def complete(self, messages, *, timeout, max_tokens):
        if type(timeout) not in (float, int) or not 0 < timeout <= 20 or type(max_tokens) is not int or not 1 <= max_tokens <= 2000:
            raise ValueError("invalid demand model budget")
        payload = {
            "model": self.model, "input": messages, "store": False, "max_output_tokens": max_tokens,
            "text": {"format": {"type": "json_schema", "name": "customer_demand", "strict": True, "schema": SCHEMA}},
        }
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()
        request = Request(ENDPOINT, data=raw, method="POST", headers={
            "Authorization": "Bearer " + self._api_key, "Content-Type": "application/json",
        })
        response = self._transport._bounded_response(request, timeout)
        if len(response) > MAX_BYTES:
            raise DemandResponseError("response_too_large")
        try:
            record = json.loads(response)
        except (UnicodeError, ValueError, RecursionError):
            raise DemandResponseError("invalid_response") from None
        if not isinstance(record, dict) or record.get("status") != "completed":
            raise DemandResponseError("incomplete_response")
        outputs = record.get("output")
        if not isinstance(outputs, list):
            raise DemandResponseError("invalid_response")
        contents = [item.get("content") for item in outputs if isinstance(item, dict)
                    and item.get("type") == "message" and item.get("role") == "assistant"]
        if len(contents) != 1 or not isinstance(contents[0], list) or len(contents[0]) != 1:
            raise DemandResponseError("invalid_response")
        part = contents[0][0]
        if not isinstance(part, dict) or part.get("type") != "output_text" or not isinstance(part.get("text"), str):
            raise DemandResponseError("refusal_or_invalid_response")
        try:
            text = part["text"]
            if len(text) > 32_768 or not isinstance(json.loads(text), dict):
                raise ValueError()
        except (ValueError, RecursionError):
            raise DemandResponseError("invalid_structured_output") from None
        return text
