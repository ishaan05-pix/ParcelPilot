from __future__ import annotations

import re


def classify_severity(text: str) -> tuple[str, str]:
    lowered = text.lower()
    if re.search(r"api key|credential|secret|token.*expos|expos.*key|security incident", lowered):
        return "P1", "Suspected credential exposure or security incident requires immediate escalation."
    if re.search(r"every user|all .*fail|complete .*outage|shipment creation.*fail|http 500", lowered):
        return "P1", "A broad production outage appears to prevent core shipment creation with no workaround."
    if re.search(r"bulk upload|intermittent|major feature|materially degraded|unavailable", lowered):
        return "P2", "A major feature is unavailable or materially degraded while core operations may remain possible."
    return "P3", "This appears to be a minor defect, how-to question, configuration request, or limited-impact issue."

