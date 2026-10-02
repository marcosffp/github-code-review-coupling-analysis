import matplotlib
import scipy
import statsmodels


def test_analysis_libraries_are_importable() -> None:
    matplotlib.use("Agg")

    assert matplotlib.get_backend().lower() == "agg"
    assert scipy.__version__
    assert statsmodels.__version__
