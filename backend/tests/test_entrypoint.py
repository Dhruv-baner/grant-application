def test_the_host_entry_point_exposes_the_real_app():
    import index
    from app.main import app
    assert index.app is app
