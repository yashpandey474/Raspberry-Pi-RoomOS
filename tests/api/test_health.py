
from fastapi import FastAPI
from fastapi.testclient import TestClient

from pi_controller.api.routes.health import router


def create_test_app():
    app = FastAPI()
    app.include_router(router)

    app.state.startup_complete = True
    app.state.conversation_store = object()
    app.state.conversation_service = object()
    app.state.ai_engine_client = object()

    return app


def test_liveness():
    client = TestClient(create_test_app())

    response = client.get("/health/live")

    assert response.status_code == 200
    assert response.json()["status"] == "alive"


def test_readiness():
    client = TestClient(create_test_app())

    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_readiness_fails_before_startup():
    app = create_test_app()
    app.state.startup_complete = False

    client = TestClient(app)

    response = client.get("/health/ready")

    assert response.status_code == 503
