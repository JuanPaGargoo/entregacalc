from datetime import date

import pytest

from entregacalc import crear_app

# Las pruebas fijan «hoy» para que el caso del 18 dic 2026 siga siendo válido sin importar la fecha real.
HOY = date(2026, 11, 27)


@pytest.fixture
def app():
    return crear_app(hoy=lambda: HOY)


@pytest.fixture
def cliente(app):
    return app.test_client()
