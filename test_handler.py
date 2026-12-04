import pytest
from datetime import datetime
from handler import execute_action, handle_webhook

@pytest.fixture
def tenant_ctx():
    return {"access_token": "test_token_123", "tenant_id": "org_99"}

def test_validate_tax_matrix_consistency_success():
    payload = {
        "ncm_code": "8517.12.31",
        "destination_uf": "RJ",
        "is_simples_nacional": True
    }
    result = execute_action("validate_tax_matrix_consistency", payload, {})
    
    assert result["status"] == "compliant"
    assert result["details"]["ncm_valid"] is True
    assert result["details"]["expected_icms"] == 20.0
    assert result["details"]["cest_mandatory"] is True
    assert "audit_timestamp" in result

def test_auto_correct_fiscal_nature_by_uf_logic():
    # Test interstate scenario
    payload_inter = {"cfop": "5102", "origin_uf": "SP", "destination_uf": "MG"}
    res_inter = execute_action("auto_correct_fiscal_nature_by_uf", payload_inter, {})
    assert res_inter["suggested_cfop"] == "6102"
    assert res_inter["applied"] is True

    # Test intrastate scenario
    payload_intra = {"cfop": "6102", "origin_uf": "SP", "destination_uf": "SP"}
    res_intra = execute_action("auto_correct_fiscal_nature_by_uf", payload_intra, {})
    assert res_intra["suggested_cfop"] == "5102"

def test_sync_ncm_cest_compliance_report_modes(tenant_ctx):
    # Success mode with token
    res_success = execute_action("sync_ncm_cest_compliance_report", {}, tenant_ctx)
    assert res_success["sync_status"] == "success"
    assert len(res_success["report_id"]) == 12

    # Offline mode without token
    res_offline = execute_action("sync_ncm_cest_compliance_report", {}, {})
    assert res_offline["sync_status"] == "offline_mode"

def test_handle_webhook_order_created(tenant_ctx):
    payload = {"ncm": "1234.56.78", "uf": "MG"}
    result = handle_webhook("order.created", payload, tenant_ctx)
    
    assert result["handled"] is True
    assert result["event_type"] == "order.created"
    assert result["audit_summary"]["status"] == "compliant"
    assert result["audit_summary"]["details"]["expected_icms"] == 19.0

def test_handle_webhook_unsupported_event():
    result = handle_webhook("invoice.cancelled", {}, {})
    assert result["handled"] is False
    assert result["reason"] == "unsupported_event"

def test_boundary_and_invalid_inputs():
    # Invalid NCM format
    payload = {"ncm_code": "123", "destination_uf": "SP"}
    result = execute_action("validate_tax_matrix_consistency", payload, {})
    assert result["status"] == "non_compliant"
    assert result["details"]["ncm_valid"] is False

    # Unknown action
    res_unknown = execute_action("invalid_action", {}, {})
    assert "error" in res_unknown
    assert res_unknown["action"] == "invalid_action"

    # Malformed payload
    with pytest.raises(ValueError, match="Invalid payload format"):
        execute_action("validate_tax_matrix_consistency", "not_a_dict", {})

def test_default_uf_fallback():
    # Testing default UF "SP" when destination_uf is missing
    payload = {"ncm_code": "1111.11.11"}
    result = execute_action("validate_tax_matrix_consistency", payload, {})
    assert result["details"]["expected_icms"] == 18.0
    assert result["details"]["cest_mandatory"] is True