from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_discloses_non_agent_preview():
    response = client.get('/api/v1/health')
    assert response.status_code == 200
    assert response.json()['architecture'] == 'single_llm_with_deterministic_tools'

def test_demo_data_is_synthetic():
    response = client.get('/api/v1/demo-case')
    assert response.status_code == 200
    payload = response.json()
    assert payload['property']['record_type'] == 'synthetic'
    assert len(payload['comparables']) == 4
    assert all(item['record_type'] == 'synthetic' for item in payload['comparables'])

def test_financial_preview_route():
    response = client.post('/api/v1/financials/preview', json={
        'purchase_price': 320000, 'monthly_rent': 2400, 'annual_property_tax': 6400
    })
    assert response.status_code == 200
    assert response.json()['potential_annual_rent'] == 28800

def test_invalid_financial_inputs_return_422():
    response = client.post('/api/v1/financials/preview', json={
        'purchase_price': -1, 'monthly_rent': 2400
    })
    assert response.status_code == 422
