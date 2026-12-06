"""Evaluate validated plans in a deterministic order."""
from dataclasses import dataclass
from datetime import date
from .schema import CHANNELS, PRIMARY, parse_plan_bytes, parse_strict_date


@dataclass(frozen=True)
class Finding:
    check_id: str
    path: str
    level: str
    detail: str

    def __str__(self) -> str:
        return f"{self.check_id} {self.path}: [{self.level}] {self.detail}"


def evaluate_plan(plan: dict, today: date) -> list[Finding]:
    findings: list[Finding] = []
    def emit(check: str, path: str, level: str, detail: str) -> None:
        findings.append(Finding(check, path, level, detail))
    system, detection = plan["system"], plan["detection"]
    used = set()
    for i, out in enumerate(plan["outputs"]):
        path = f"$.outputs[{i}]"
        layers = set(out["layers"])
        primary = layers & PRIMARY
        used |= primary
        aux = bool(layers) and layers <= {"fingerprint", "logging"}
        if out["kind"] == "text" and out["text_form"] == "free-form":
            tokens = out["typical_tokens"]
            if tokens < 200:
                emit("very-short-text", path, "info", f"free-form text ({tokens} tokens < 200) requires no marking layer")
            elif tokens == 200 and "watermark" not in layers:
                emit("boundary-200", path, "warning", "free-form text at exactly 200 tokens without watermark falls between shorter-than-200 and longer-than-200 rules")
            elif tokens > 200 and "watermark" not in layers:
                detail = "free-form text longer than 200 tokens requires watermark"
                emit("layers-insufficient" if aux else "layers-missing", path + ".layers", "error", ("fingerprint/logging alone is not sufficient; " if aux else "") + detail)
        elif aux:
            emit("layers-insufficient", path + ".layers", "error", "fingerprint/logging alone is not sufficient without a primary marking layer")
        elif system["closed_product"]:
            if not primary:
                emit("layers-missing", path + ".layers", "error", "closed-product output requires at least one of signed-metadata or watermark")
        elif missing := sorted(PRIMARY - primary):
            emit("layers-missing", path + ".layers", "error", "missing required layer(s): " + ", ".join(missing))
        metadata = out["metadata"]
        if "signed-metadata" in layers:
            if not metadata["signed"]:
                emit("metadata-unsigned", path + ".metadata.signed", "error", "signed-metadata layer requires metadata.signed to be true")
            if not metadata["timestamped"] and metadata["time_available"]:
                emit("metadata-untimestamped", path + ".metadata.timestamped", "error", "signed-metadata layer requires metadata.timestamped to be true when time_available is true")
    if not detection["offered_as"]:
        emit("detection-offered-as", "$.detection.offered_as", "error", "offered_as must be non-empty and use only specification, software, or api")
    elif bad := sorted(set(detection["offered_as"]) - CHANNELS):
        emit("detection-offered-as", "$.detection.offered_as", "error", "invalid detection channel(s): " + ", ".join(bad) + "; allowed: api, software, specification")
    if missing := sorted(used - set(detection["covers"])):
        emit("detection-uncovered", "$.detection.covers", "error", "detection.covers missing primary layer(s): " + ", ".join(missing))
    if not detection["result_signed"]:
        emit("detection-result-unsigned", "$.detection.result_signed", "error", "detection.result_signed must be true")
    if missing := [f for f in ("content_hash", "detector_id", "timestamp") if f not in detection["result_fields"]]:
        emit("detection-result-fields", "$.detection.result_fields", "error", "missing required result field(s): " + ", ".join(missing))
    if not detection["free"]:
        users = system["monthly_eu_users"]
        if users is not None and users < 1_000_000:
            emit("fee-conditional", "$.detection.free", "info", "fee allowed only above reasonable per-user volume (< 1,000,000 monthly EU users); free unlimited access required for authorities, media, fact-checkers, researchers, and civil society")
        else:
            emit("fee-not-allowed", "$.detection.free", "error", "detection.free must be true when monthly_eu_users is null or >= 1,000,000")
    placed = parse_strict_date(system["placed_on_market"])
    due = date(2026, 12, 2) if placed < date(2026, 8, 2) else placed
    delta = (due - today).days
    emit("marking-due", "$.system.placed_on_market", "info", f"marking-due {due.isoformat()} " + (f"({delta} days from --today)" if delta >= 0 else "(passed)"))
    interop = plan["interop"]
    deadline = date(2027, 2, 2)
    if today >= deadline and interop["option"] is None:
        emit("interop-missing", "$.interop.option", "error", "interop.option must be set on or after 2027-02-02")
    if interop["date"] is not None and parse_strict_date(interop["date"]) > deadline:
        emit("interop-late", "$.interop.date", "error", f"interop.date {interop['date']} is after 2027-02-02")
    return findings


def check_plan_bytes(raw: bytes, today_str: str) -> tuple[int, list[str]]:
    today = parse_strict_date(today_str)
    findings = evaluate_plan(parse_plan_bytes(raw), today)
    return (int(any(f.level == "error" for f in findings)), [str(f) for f in findings])
