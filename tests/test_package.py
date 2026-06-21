def test_package_exposes_version():
    import hme_bench

    assert hme_bench.__version__ == "0.1.0"
