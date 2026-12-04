import json
import hashlib
import hmac
import re
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any, Optional

def _calculate_mod11(value: str) -> int:
    """Calculates MOD11 check digit for Brazilian fiscal documents."""
    total = 0
    weight = 2
    for digit in reversed(value):
        total += int(digit) * weight
        weight = 2 if weight == 9 else weight + 1
    remainder = total % 11
    return 0 if remainder < 2 else 11 - remainder

def _validate_ncm_format(ncm: str) -> bool:
    """Validates NCM format (8 digits)."""
    return bool(re.match(r'^\d{4}\.\d{2}\.\d{2}$', ncm))

def _get_tax_rules(uf: str, is_simples: bool) -> Dict[str, Any]:
    """Mock database of fiscal rules per UF."""
    rules = {
        "SP": {"icms_base": 18.0, "cest_required": True},
        "RJ": {"icms_base": 20.0, "cest_required": True},
        "MG": {"icms_base": 19.0, "cest_required": True}
    }
    return rules.get(uf, {"icms_base": 17.0, "cest_required": False})

def execute_action(action: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Executes fiscal auditing logic for FiscalGuard."""
    if not isinstance(payload, dict):
        raise ValueError("Invalid payload format")

    if action == "validate_tax_matrix_consistency":
        ncm = payload.get("ncm_code", "")
        uf = payload.get("destination_uf", "SP")
        is_simples = payload.get("is_simples_nacional", True)
        
        rules = _get_tax_rules(uf, is_simples)
        is_valid = _validate_ncm_format(ncm)
        
        return {
            "status": "compliant" if is_valid else "non_compliant",
            "audit_timestamp": datetime.utcnow().isoformat(),
            "details": {
                "ncm_valid": is_valid,
                "expected_icms": rules["icms_base"],
                "cest_mandatory": rules["cest_required"]
            }
        }

    elif action == "auto_correct_fiscal_nature_by_uf":
        origin = payload.get("origin_uf")
        dest = payload.get("destination_uf")
        cfop = "5102" if origin == dest else "6102"
        return {"original_cfop": payload.get("cfop"), "suggested_cfop": cfop, "applied": True}

    elif action == "sync_ncm_cest_compliance_report":
        # Placeholder for httpx integration if tenant_ctx has access_token
        token = tenant_ctx.get("access_token")
        return {
            "sync_status": "success" if token else "offline_mode",
            "report_id": hashlib.sha256(str(datetime.now()).encode()).hexdigest()[:12]
        }

    return {"error": "Unknown action", "action": action}

def handle_webhook(event_type: str, payload: Dict[str, Any], tenant_ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Classifies and processes Bling ERP webhooks."""
    handled_events = ["order.created", "invoice.issued", "payment.received"]
    
    if event_type not in handled_events:
        return {"handled": False, "event_type": event_type, "reason": "unsupported_event"}

    # Deterministic logic: trigger audit on order creation
    audit_result = {}
    if event_type == "order.created":
        audit_result = execute_action("validate_tax_matrix_consistency", {
            "ncm_code": payload.get("ncm", "0000.00.00"),
            "destination_uf": payload.get("uf", "SP")
        }, tenant_ctx)

    return {
        "handled": True,
        "event_type": event_type,
        "processed_at": datetime.utcnow().isoformat(),
        "audit_summary": audit_result
    }

def verify_signature(payload_str: str, signature: str, secret: str) -> bool:
    """Verifies HMAC-SHA256 signature for incoming webhooks."""
    expected = hmac.new(secret.encode(), payload_str.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)