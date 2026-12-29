from types import MappingProxyType

from custom_components.chatgpt_usage.security import redact_mapping


def test_redacts_all_credentials_recursively():
    result = redact_mapping(
        {
            "access_token": "a",
            "refresh_token": "b",
            "id_token": "c",
            "api_key": "d",
            "nested": {"Authorization": "Bearer secret", "safe": 123},
        }
    )
    assert result["access_token"] == "**REDACTED**"
    assert result["refresh_token"] == "**REDACTED**"
    assert result["id_token"] == "**REDACTED**"
    assert result["api_key"] == "**REDACTED**"
    assert result["nested"]["Authorization"] == "**REDACTED**"
    assert result["nested"]["safe"] == 123


def test_read_only_config_and_nested_mappings_are_copied():
    private = (
        "access_token",
        "refresh_token",
        "id_token",
        "api_key",
        "account_id",
        "user_id",
        "email",
        "host",
        "helper_id",
    )
    data = MappingProxyType(
        {
            **dict.fromkeys(private, "fixture"),
            "nested": [MappingProxyType({"Authorization": "fixture"})],
            "provider": "local",
        }
    )
    result = redact_mapping(data)
    assert isinstance(result, dict)
    assert all(result[key] == "**REDACTED**" for key in private)
    assert result["nested"] == [{"Authorization": "**REDACTED**"}]
    assert result["provider"] == "local"
    assert data["nested"][0]["Authorization"] == "fixture"
    assert all(data[key] == "fixture" for key in private)
