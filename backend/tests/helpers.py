from fastapi.testclient import TestClient

DEFAULT_PASSWORD = "correct-horse-battery"


def signup(client: TestClient, email: str, password: str = DEFAULT_PASSWORD):
    return client.post("/api/auth/signup", json={"email": email, "password": password})


def signup_client(app, email: str, password: str = DEFAULT_PASSWORD) -> TestClient:
    client = TestClient(app)
    response = signup(client, email, password)
    assert response.status_code == 201, response.text
    return client


def create_agent(client: TestClient, **overrides):
    payload = {
        "name": "Triage agent",
        "model": "claude-sonnet-5-5",
        "systemPrompt": "Sort incoming requests.",
        **overrides,
    }
    response = client.post("/api/agents", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["agent"]


TEST_KEY = "sk-test-0000000000000000"


def add_key(client: TestClient, provider: str = "anthropic", key: str = TEST_KEY):
    """Save a workspace model key. Provider calls in tests are always faked."""
    response = client.post(
        "/api/connections", json={"kind": "llm", "provider": provider, "apiKey": key}
    )
    assert response.status_code == 201, response.text
    return response.json()["connection"]


def create_workflow(client: TestClient, name: str = "Inbox triage"):
    response = client.post("/api/workflows", json={"name": name})
    assert response.status_code == 201, response.text
    return response.json()["workflow"]


def chain_graph(agent_id: str) -> dict:
    return {
        "nodes": [
            {"id": "start", "type": "input", "position": {"x": 0, "y": 0}, "data": {}},
            {
                "id": "triage",
                "type": "agent",
                "position": {"x": 240, "y": 0},
                "data": {"agentSource": "saved", "agentId": agent_id, "prompt": "{{input}}"},
            },
            {"id": "out", "type": "output", "position": {"x": 480, "y": 0}, "data": {}},
        ],
        "edges": [
            {"id": "e1", "source": "start", "target": "triage"},
            {"id": "e2", "source": "triage", "target": "out"},
        ],
    }
