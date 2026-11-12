from harness.metadata import collect_metadata, config_hash


def test_metadata_keys():
    meta = collect_metadata()
    assert set(meta) == {"config_hash", "git_commit", "hostname", "gpu_name"}
    assert all(isinstance(v, str) and v for v in meta.values())


def test_config_hash_is_deterministic():
    assert config_hash() == config_hash()
    assert len(config_hash()) == 64


def test_config_hash_ignores_key_order_and_formatting(tmp_path):
    a = tmp_path / "a.yaml"
    b = tmp_path / "b.yaml"
    a.write_text("x: 1\ny: [1, 2]\n")
    b.write_text("y: [1,  2]\nx: 1\n")
    assert config_hash(a) == config_hash(b)
