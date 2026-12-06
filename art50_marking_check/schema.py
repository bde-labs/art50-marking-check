"""Strict parsing and validation for synthetic plans."""
import datetime
import json
import re

LAYERS = {"signed-metadata", "watermark", "fingerprint", "logging"}
PRIMARY = {"signed-metadata", "watermark"}
CHANNELS = {"specification", "software", "api"}


class InputError(ValueError):
    """The input is not a valid synthetic plan."""


def parse_strict_date(value: object) -> datetime.date:
    if type(value) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value, re.ASCII):
        raise InputError("Expected a date in YYYY-MM-DD format")
    try:
        return datetime.date(int(value[:4]), int(value[5:7]), int(value[8:]))
    except ValueError as exc:
        raise InputError("Invalid calendar date") from exc


def _object(value: object, keys: set[str], path: str) -> dict:
    if type(value) is not dict or set(value) != keys:
        raise InputError(f"{path} must be an object with exactly the required keys")
    return value


def _boolean(value: object, path: str) -> None:
    if type(value) is not bool:
        raise InputError(f"{path} must be a boolean")


def _number(value: object, path: str, nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if type(value) is not int or value < 0:
        raise InputError(f"{path} must be a non-negative integer" + (" or null" if nullable else ""))


def _items(value: object, path: str, allowed: set[str] | None = None) -> None:
    if type(value) is not list:
        raise InputError(f"{path} must be an array")
    seen = set()
    for item in value:
        if type(item) is not str or (allowed is not None and item not in allowed) or (allowed is None and not re.fullmatch(r"[A-Za-z0-9._-]{1,64}", item, re.ASCII)):
            raise InputError(f"{path} contains an invalid item")
        if item in seen:
            raise InputError(f"{path} contains a duplicate item")
        seen.add(item)


def _pairs(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("Duplicate JSON key")
        result[key] = value
    return result


def _constant(value: str) -> None:
    raise InputError("Non-finite JSON number")


def parse_plan_bytes(raw: bytes) -> dict:
    try:
        text = raw.decode("utf-8", errors="strict")
        if text.startswith("\ufeff") or "\x00" in text:
            raise InputError("BOM and NUL are not allowed")
        plan = json.loads(text, object_pairs_hook=_pairs, parse_constant=_constant)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        raise InputError("Invalid UTF-8 or JSON") from exc
    root = _object(plan, {"system", "outputs", "detection", "interop"}, "$")
    system = _object(root["system"], {"id", "placed_on_market", "monthly_eu_users", "closed_product"}, "$.system")
    if type(system["id"]) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", system["id"], re.ASCII):
        raise InputError("Invalid system id")
    parse_strict_date(system["placed_on_market"])
    _number(system["monthly_eu_users"], "$.system.monthly_eu_users", True)
    _boolean(system["closed_product"], "$.system.closed_product")
    outputs = root["outputs"]
    if type(outputs) is not list or not outputs:
        raise InputError("$.outputs must be a non-empty array")
    for i, item in enumerate(outputs):
        path = f"$.outputs[{i}]"
        out = _object(item, {"kind", "text_form", "typical_tokens", "layers", "metadata"}, path)
        kind, form, tokens = out["kind"], out["text_form"], out["typical_tokens"]
        if type(kind) is not str or kind not in {"image", "audio", "video", "text"}:
            raise InputError(f"{path}.kind is invalid")
        if kind == "text":
            if type(form) is not str or form not in {"free-form", "container"}:
                raise InputError(f"{path}.text_form is invalid")
            _number(tokens, f"{path}.typical_tokens", form == "container")
        elif form is not None or tokens is not None:
            raise InputError(f"{path} has text fields on a non-text output")
        _items(out["layers"], f"{path}.layers", LAYERS)
        meta = _object(out["metadata"], {"signed", "timestamped", "time_available"}, f"{path}.metadata")
        for key in meta:
            _boolean(meta[key], f"{path}.metadata.{key}")
    det = _object(root["detection"], {"offered_as", "covers", "free", "result_fields", "result_signed"}, "$.detection")
    _items(det["offered_as"], "$.detection.offered_as")
    _items(det["covers"], "$.detection.covers", LAYERS)
    _items(det["result_fields"], "$.detection.result_fields")
    _boolean(det["free"], "$.detection.free")
    _boolean(det["result_signed"], "$.detection.result_signed")
    interop = _object(root["interop"], {"option", "date"}, "$.interop")
    if interop["option"] is not None and (type(interop["option"]) is not str or interop["option"] not in {"api", "signpost", "consortium", "other"}):
        raise InputError("Invalid interop option")
    if interop["date"] is not None:
        parse_strict_date(interop["date"])
    return root
