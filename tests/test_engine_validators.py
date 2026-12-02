import pytest


def _eval_engine(page, expr: str, arg=None):
    script = f"""async (arg) => {{
        const validators = await import('/extension/engine/validators.js');
        const patterns = await import('/extension/engine/patterns.js');
        const redactor = await import('/extension/engine/redactor.js');
        {expr}
    }}"""
    return page.evaluate(script, arg)


def test_luhn_valid_cards(engine_page):
    assert _eval_engine(engine_page, "return validators.luhnCheck('4111 1111 1111 1111');") is True
    assert _eval_engine(engine_page, "return validators.luhnCheck('5500-0000-0000-0004');") is True


def test_luhn_invalid_and_repeated_digits(engine_page):
    assert _eval_engine(engine_page, "return validators.luhnCheck('4111111111111112');") is False
    assert _eval_engine(engine_page, "return validators.luhnCheck('0000000000000000');") is False
    assert _eval_engine(engine_page, "return validators.luhnCheck('123456789012345');") is False


def test_iban_valid_tr_and_de(engine_page):
    assert _eval_engine(engine_page, "return validators.ibanCheck('TR33 0006 1005 1978 6457 8413 26');") is True
    assert _eval_engine(engine_page, "return validators.ibanCheck('DE89370400440532013000');") is True


def test_iban_invalid_checksum_or_length(engine_page):
    assert _eval_engine(engine_page, "return validators.ibanCheck('TR340006100519786457841326');") is False
    assert _eval_engine(engine_page, "return validators.ibanCheck('TR33000610051978645784132');") is False


def test_tckn_valid_and_invalid(engine_page):
    assert _eval_engine(engine_page, "return validators.tcknCheck('10000000146');") is True
    assert _eval_engine(engine_page, "return validators.tcknCheck('10000000147');") is False
    assert _eval_engine(engine_page, "return validators.tcknCheck('00000000146');") is False


def test_ssn_valid_and_blocked_ranges(engine_page):
    assert _eval_engine(engine_page, "return validators.ssnCheck('123-45-6789');") is True
    assert _eval_engine(engine_page, "return validators.ssnCheck('000-45-6789');") is False
    assert _eval_engine(engine_page, "return validators.ssnCheck('666-45-6789');") is False
    assert _eval_engine(engine_page, "return validators.ssnCheck('901-45-6789');") is False
    assert _eval_engine(engine_page, "return validators.ssnCheck('123-00-6789');") is False


def test_shannon_entropy_and_false_positive_filter(engine_page):
    res = _eval_engine(
        engine_page,
        """
        return {
            high: validators.shannonEntropy('aB9$kL2!mP7@qR4#zX8&vN5*'),
            low: validators.shannonEntropy('aaaaaaaaaaaa'),
            fpSemver: validators.isFalsePositiveToken('v1.2.3'),
            fpDate: validators.isFalsePositiveToken('2026-12-01'),
            fpRes: validators.isFalsePositiveToken('1920x1080'),
            fpWord: validators.isFalsePositiveToken('authentication'),
        };
        """,
    )
    assert res["high"] >= 3.8
    assert res["low"] == 0
    assert res["fpSemver"] is True
    assert res["fpDate"] is True
    assert res["fpRes"] is True
    assert res["fpWord"] is True


def test_detect_aws_openai_anthropic_github_stripe(engine_page):
    sample = "\n".join([
        "AWS=AKIA9X7K2M4P8Q1R5T3V",
        "OAI=sk-proj-TestKey1234567890abcdefghij",
        "ANT=sk-ant-api03-TestKey1234567890abcdefghij",
        "GH=ghp_1234567890abcdef1234567890abcdef1234",
        "ST=sk_live_51TestStripeKey1234567890",
    ])
    res = _eval_engine(engine_page, "return redactor.redact(arg);", sample)
    assert res["stats"]["totalFindings"] == 5
    for secret in [
        "AKIA9X7K2M4P8Q1R5T3V",
        "sk-proj-TestKey1234567890abcdefghij",
        "sk-ant-api03-TestKey1234567890abcdefghij",
        "ghp_1234567890abcdef1234567890abcdef1234",
        "sk_live_51TestStripeKey1234567890",
    ]:
        assert secret not in res["maskedText"]


def test_detect_google_slack_telegram_jwt_db_uri(engine_page):
    sample = "\n".join([
        "AIzaSyDummyGoogleApiKey12345678901234567",
        "xoxb-1234567890-123456789012-abcdefghijklmnopqrstuvwx",
        "123456789:AAH1234567890abcdefghijklmnopqrstuvw",
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
        "postgres://admin:supersecret@db.internal:5432/prod",
    ])
    res = _eval_engine(engine_page, "return redactor.redact(arg);", sample)
    assert res["stats"]["totalFindings"] == 5
    assert "supersecret" not in res["maskedText"]
    assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in res["maskedText"]


def test_pem_private_key_not_fragmented(engine_page):
    pem = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEowIBAAKCAQEAt1234567890abcdef\n"
        "-----END RSA PRIVATE KEY-----"
    )
    res = _eval_engine(engine_page, "return redactor.redact(arg);", pem)
    assert res["stats"]["totalFindings"] == 1
    assert res["maskedText"] == "[[MD_PEM_KEY_01]]"


def test_env_assignment_preserves_key_masks_value(engine_page):
    res = _eval_engine(engine_page, "return redactor.redact('DATABASE_PASSWORD=MySuperSecret99!');")
    assert res["maskedText"] == "DATABASE_PASSWORD=[[MD_APIKEY_01]]"
    assert "MySuperSecret99!" not in res["maskedText"]


def test_email_phone_private_ip_detection(engine_page):
    sample = "Contact: alice@example.org, +905551234567, host 192.168.10.25/24"
    res = _eval_engine(engine_page, "return redactor.redact(arg);", sample)
    assert res["stats"]["totalFindings"] == 3
    assert "alice@example.org" not in res["maskedText"]
    assert "+905551234567" not in res["maskedText"]
    assert "192.168.10.25/24" not in res["maskedText"]


def test_context_triggers_and_custom_blocklist(engine_page):
    sample = "Müşteri: Acme Holding A.Ş.\nProject Falcon is confidential."
    res = _eval_engine(
        engine_page,
        "return redactor.redact(arg, { customTerms: ['Project Falcon'] });",
        sample,
    )
    assert res["stats"]["totalFindings"] == 2
    assert "Acme Holding A.Ş." not in res["maskedText"]
    assert "Project Falcon" not in res["maskedText"]


def test_normal_code_and_prose_zero_false_positives(engine_page):
    benign = (
        "Release v1.2.3 deployed on 2026-12-01 for 1920x1080 display.\n"
        "Merhaba dünya, bugün hava çok güzel ve sistem normal çalışıyor.\n"
        "function add(alpha, beta) { return alpha + beta; }\n"
        "Order count: 123456789012345 (not Luhn valid)."
    )
    res = _eval_engine(engine_page, "return redactor.redact(arg);", benign)
    assert res["stats"]["totalFindings"] == 0
    assert res["maskedText"] == benign


def test_code_safe_token_mode(engine_page):
    res = _eval_engine(
        engine_page,
        "return redactor.redact('const k = \"AKIA9X7K2M4P8Q1R5T3V\";', { mode: 'code' });",
    )
    assert res["maskedText"] == 'const k = "MD_AWS_KEY_01";'


def test_consistent_session_token_reuse(engine_page):
    text = "First: AKIA9X7K2M4P8Q1R5T3V and Second: AKIA9X7K2M4P8Q1R5T3V"
    res = _eval_engine(engine_page, "return redactor.redact(arg);", text)
    assert res["maskedText"] == "First: [[MD_AWS_KEY_01]] and Second: [[MD_AWS_KEY_01]]"
    assert len(res["vaultEntries"]) == 1


def test_redact_rehydrate_round_trip(engine_page):
    original = (
        "Send to TR330006100519786457841326 with key AKIA9X7K2M4P8Q1R5T3V "
        "and email dev@acme.io."
    )
    restored = _eval_engine(
        engine_page,
        """
        const r = redactor.redact(arg);
        const aiReply = 'Confirmed for ' + r.maskedText;
        return {
            masked: r.maskedText,
            restored: redactor.rehydrate(aiReply, r.vaultEntries),
        };
        """,
        original,
    )
    assert "TR330006100519786457841326" not in restored["masked"]
    assert restored["restored"] == f"Confirmed for {original}"


def test_rehydrate_code_mode_no_prefix_collision(engine_page):
    res = _eval_engine(
        engine_page,
        """
        const vault = {};
        for (let i = 1; i <= 10; i++) {
            vault['MD_KEY_' + String(i).padStart(2, '0')] = 'SECRET_' + i;
        }
        return redactor.rehydrate('MD_KEY_01 and MD_KEY_10', vault);
        """,
    )
    assert res == "SECRET_1 and SECRET_10"


def test_100kb_performance_sla_under_80ms(engine_page):
    block = (
        "2026-12-01 INFO User alice@acme.com connected from 10.0.1.42 "
        "with key AKIA9X7K2M4P8Q1R5T3V and normal log message payload.\n"
    )
    payload = block * 850  # ~104 KB
    assert len(payload) >= 100 * 1024
    # Warm up V8 JIT/RegExp engine before timing the 100 KB SLA
    _eval_engine(engine_page, "return redactor.redact('warmup AKIA9X7K2M4P8Q1R5T3V');")
    res = _eval_engine(engine_page, "return redactor.redact(arg);", payload)
    assert res["stats"]["totalFindings"] > 2000
    assert res["stats"]["durationMs"] < 80.0


def test_redos_resistance_long_adversarial_input(engine_page):
    adversarial = (
        "-----BEGIN RSA PRIVATE KEY-----" + ("A" * 20000) +
        " Bearer " + ("x" * 10000) +
        " API_KEY=" + ("!" * 10000)
    )
    res = _eval_engine(engine_page, "return redactor.redact(arg);", adversarial)
    assert res["stats"]["durationMs"] < 150.0


def test_pattern_count_at_least_25(engine_page):
    count = _eval_engine(engine_page, "return patterns.SECRET_PATTERNS.length;")
    assert count >= 25
