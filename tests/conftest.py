from copy import deepcopy
import pytest
from fiber_cure.workbench import Workbench


@pytest.fixture(scope='session')
def bench():
    return Workbench.fixture()


@pytest.fixture
def sample(bench):
    return deepcopy(bench.payload['tickets'][205])
