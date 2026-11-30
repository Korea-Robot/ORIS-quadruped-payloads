# This file is part of ORIS-quadruped-payloads.
# Copyright (C) 2026 KRM Co., Ltd.
# Licensed under the GNU General Public License v3.0 (GPL-3.0).
# See the LICENSE file in the repository root for details.
from oris_payload_sdk.config import SdkConfig
import pytest


def test_defaults():
    c = SdkConfig()
    assert c.namespace == '' and c.service_timeout_s == 5.0
    assert c.resolve('/gnss/imu/data') == '/gnss/imu/data'


def test_yaml_and_env(tmp_path):
    f = tmp_path / 'c.yaml'
    f.write_text('oris_sdk:\n  namespace: robot1\n  service_timeout_s: 1\n')
    c = SdkConfig.load(str(f), environ={})
    assert c.namespace == 'robot1' and c.service_timeout_s == 1.0
    c = SdkConfig.load(None, environ={'ORIS_SDK_CONFIG': str(f),
                                      'ORIS_SDK_NAMESPACE': 'r2'})
    assert c.resolve('/x') == '/r2/x'


@pytest.mark.parametrize('bad', [
    {'service_timeout_s': 0}, {'stale_after_s': -1},
    {'reliability': 'sometimes'}, {'qos_depth': 0},
    {'namespace': '9bad'}, {'unknown_key': 1},
    {'service_timeout_s': float('inf')}, {'qos_depth': True},
    {'stale_after_s': True},
])
def test_rejects_invalid(bad):
    with pytest.raises(ValueError):
        SdkConfig.from_mapping(bad)


def test_malformed_yaml_is_value_error(tmp_path):
    f = tmp_path / 'bad.yaml'
    f.write_text('oris_sdk: [unclosed\n')
    with pytest.raises(ValueError):
        SdkConfig.from_yaml(str(f))
    f.write_text('- a\n- b\n')
    with pytest.raises(ValueError):
        SdkConfig.from_yaml(str(f))


def test_example_config_file_is_valid():
    from pathlib import Path
    path = Path(__file__).resolve().parents[1] / 'config' / \
        'oris_sdk.example.yaml'
    assert SdkConfig.from_yaml(str(path)) == SdkConfig()
