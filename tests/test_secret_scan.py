from codemigrater.security.secrets import scan_secrets


def test_secret_scan_detects_but_redacts_aws_key(tmp_path):
    key = "AKIA" + "1234567890ABCDEF"
    (tmp_path / "settings.py").write_text(
        f'AWS_ACCESS_KEY_ID = "{key}"\\n', encoding="utf-8")
    result = scan_secrets(tmp_path)
    assert len(result.findings) == 1
    assert result.findings[0].rule_id == "SEC-SECRET-AWS"
    assert "AKIA" not in result.findings[0].message


def test_secret_scan_ignores_nonmatching_values(tmp_path):
    (tmp_path / "settings.py").write_text('AWS_REGION = "ap-south-1"\\n', encoding="utf-8")
    assert scan_secrets(tmp_path).findings == []


def test_secret_scan_includes_env_templates_and_private_key_files(tmp_path):
    key = "AKIA" + "1234567890ABCDEF"
    (tmp_path / ".env.example").write_text(
        f'AWS_ACCESS_KEY_ID="{key}"\\n', encoding="utf-8")
    marker = "-----BEGIN " + "PRIVATE KEY-----"
    (tmp_path / "server.pem").write_text(marker + "\\n", encoding="utf-8")
    result = scan_secrets(tmp_path)
    assert {finding.rule_id for finding in result.findings} == {
        "SEC-SECRET-AWS", "SEC-PRIVATE-KEY"
    }
