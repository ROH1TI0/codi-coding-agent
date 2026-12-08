import sys

import pytest
from evals.run import main


def test_cloud_evaluations_require_explicit_opt_in(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["eval", "--mode", "live", "--provider", "openai"])
    with pytest.raises(SystemExit) as result:
        main()
    assert result.value.code == 2
