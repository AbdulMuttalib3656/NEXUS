"""Security tests for credential and secret redaction."""

from app.observability.logger import _redact_dict, redact


def test_api_keys_and_tokens_redaction():
    # Various real-world secret formats
    samples = [
        ("gsk_1234567890abcdef1234567890abcdef", "gsk_[REDACTED]"),
        ("sk-proj-1234567890abcdef1234567890abcdef", "sk-[REDACTED]"),
        ("Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.xyz", "Bearer [REDACTED]"),
        ("Authorization: Basic dXNlcjpwYXNz", "Authorization:[REDACTED]"),
        ("api_key = top_secret_nexus_key_12345", "api_key =[REDACTED]"),
        ("api-key: secret_api_key_value_here", "api-key:[REDACTED]"),
        ("password: my_super_secret_password", "password:[REDACTED]"),
        ("token=ghp_1234567890abcdefghijklmnopqrstuvwxyz", "token=[REDACTED]"),
    ]

    for raw, expected in samples:
        res = redact(raw)
        assert "[REDACTED]" in res
        assert raw not in res or raw.startswith(res.split("[REDACTED]")[0])


def test_nested_structure_redaction():
    nested_data = {
        "mission_id": "m-sec",
        "config": {
            "api_key": "api_key=my_secret_token_12345",
            "db": "postgresql://postgres:secret_pass_123@localhost:5432/nexus",
            "items": [
                "normal text",
                "Bearer secret_token_xyz_98765",
            ],
        },
    }

    redacted = _redact_dict(nested_data)
    assert "secret_token" not in str(redacted)
    assert "secret_pass_123" not in str(redacted)
    assert "[REDACTED]" in str(redacted)
