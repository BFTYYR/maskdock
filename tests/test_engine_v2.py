import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EXT_DIR = REPO_ROOT / "extension"


def test_engine_v2_has_50_plus_signatures_and_categories(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const p = await import('/extension/engine/patterns.js');
            const missingCat = p.SECRET_PATTERNS.filter(r => !r.category).map(r => r.id);
            return { count: p.SECRET_PATTERNS.length, missingCat };
        }"""
    )
    assert res["count"] >= 50
    assert res["missingCat"] == []


def test_new_saas_cloud_and_webhook_signatures(engine_page):
    sample = "\n".join([
        "GL=glpat-AbCdEfGhIjKlMnOpQrSt12",
        "SG=SG.abcdefghijklmnop1234.uvwxyz0123456789ABCDEFGH",
        "CF=cf_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789",
        "SB=sbp_0123456789abcdef0123456789abcdef01234567",
        "VC=vercel_AbCdEfGhIjKlMnOpQrStUvWxYz",
        "HF=hf_AbCdEfGhIjKlMnOpQrStUvWxYz012345",
        "TW=SK0123456789abcdef0123456789abcdef",
        "NPM=npm_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789",
        "PYPI=pypi-AgEIcHlwaS5vcmcCJGYwYjE1N2I2LWRhM2UtNGI5MC04M2Q2LTEyMzQ1Njc4OTAxMg",
        'GCP={"private_key_id": "a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4e5f6a1b2"}',
        "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjMifQ.SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
        "Authorization: Basic dXNlcjpzdXBlcnNlY3JldHBhc3M=",
    ])
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            return r.redact(txt);
        }""",
        sample,
    )
    types = {f["tokenType"] for f in res["findings"]}
    assert "GITLAB_TOKEN" in types
    assert "SENDGRID_KEY" in types
    assert "CF_TOKEN" in types
    assert "SUPABASE_TOKEN" in types
    assert "VERCEL_TOKEN" in types
    assert "HF_TOKEN" in types
    assert "TWILIO_KEY" in types
    assert "NPM_TOKEN" in types
    assert "PYPI_TOKEN" in types
    assert "GCP_SA_KEY" in types
    assert "JWT" in types or "AUTH_HEADER" in types
    assert "AUTH_HEADER" in types


def test_aba_routing_371_checksum_uk_nino_and_eu_vat(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const v = await import('/extension/engine/validators.js');
            const r = await import('/extension/engine/redactor.js');
            const red = r.redact('ABA routing: 021000021 bad: routing: 021000022 NINO: AB123456C badNino: BG123456C VAT: DE123456789');
            return {
                abaValid: v.abaRoutingCheck('021000021'),
                abaInvalid: v.abaRoutingCheck('021000022'),
                ninoValid: v.ukNinoCheck('AB 12 34 56 C'),
                ninoInvalidPrefix: v.ukNinoCheck('BG123456C'),
                vatValid: v.euVatCheck('DE123456789'),
                masked: red.maskedText,
                types: red.findings.map(f => f.tokenType),
            };
        }"""
    )
    assert res["abaValid"] is True
    assert res["abaInvalid"] is False
    assert res["ninoValid"] is True
    assert res["ninoInvalidPrefix"] is False
    assert res["vatValid"] is True
    assert "021000021" not in res["masked"]
    assert "021000022" in res["masked"]
    assert "AB123456C" not in res["masked"]
    assert "BG123456C" in res["masked"]
    assert "DE123456789" not in res["masked"]


def test_bip39_seed_phrase_detected_but_normal_prose_ignored(engine_page):
    seed = "abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon abandon about"
    prose = "The developer wrote a clean module that processes incoming requests without storing anything."
    res = engine_page.evaluate(
        """async ({ seed, prose }) => {
            const r = await import('/extension/engine/redactor.js');
            return {
                seedRes: r.redact('Wallet: ' + seed),
                proseRes: r.redact(prose),
            };
        }""",
        {"seed": seed, "prose": prose},
    )
    assert any(f["tokenType"] == "SEED_PHRASE" for f in res["seedRes"]["findings"])
    assert seed not in res["seedRes"]["maskedText"]
    assert res["proseRes"]["findings"] == []


def test_structural_key_value_awareness_json_yaml_env_toml(engine_page):
    txt = "\n".join([
        '{"api_key": "prod_custom_val_987654", "version": "v1.2.3"}',
        "db_password: MyUltraSecretPassword!99",
        "APP_COOKIE=session_cookie_value_xyz123",
        'access_key = "toml_access_secret_4567"',
    ])
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            return r.redact(txt);
        }""",
        txt,
    )
    masked = res["maskedText"]
    assert "prod_custom_val_987654" not in masked
    assert "MyUltraSecretPassword!99" not in masked
    assert "session_cookie_value_xyz123" not in masked
    assert "toml_access_secret_4567" not in masked
    assert "v1.2.3" in masked


def test_developer_false_positive_immunity_matrix_zero_alarms(engine_page):
    benign_code = """
    // React + Python realistic developer snippet with doc examples & hashes
    const requestId = "550e8400-e29b-41d4-a716-446655440000";
    const commitSha = "4c752b5f8e9a1b2c3d4e5f6a7b8c9d0e1f2a3b4c";
    const shortSha = "5332530";
    const themeBg = "#0F172A";
    const accent = "#10B981";
    const sha256 = "91ceb1936dfed8c4d14ebd4eb50b38c2015c64b16122a6b92add48cf47026701";
    const version = "v2.4.1";
    const releaseDate = "2026-12-01";
    const localUrl = "http://127.0.0.1:8080/health";
    const localhostUrl = "http://localhost:3000/api";
    const docAws = "AKIAIOSFODNN7EXAMPLE";
    const docEmail = "user@example.com";
    const docSk = "sk-1234567890";
    def greet(name: str) -> str:
        return f"Hello {name} on {releaseDate}"
    """
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            return r.redact(txt);
        }""",
        benign_code,
    )
    assert res["findings"] == [], f"Unexpected false positives: {res['findings']}"


def test_synthetic_mode_mod97_luhn_and_perfect_rehydrate(engine_page):
    txt = (
        "IBAN1=TR330006100519786457841326 IBAN2=DE89370400440532013000 "
        "CARD=4111111111111111 EMAIL=alice@acme-corp.io IP=192.168.10.42 "
        "KEY=sk-proj-RealKey9876543210abcdefghij"
    )
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            const v = await import('/extension/engine/validators.js');
            const red = r.redact(txt, { mode: 'synthetic' });
            const restored = r.rehydrate(red.maskedText, red.vaultEntries);
            const synIbans = red.findings.filter(f => f.tokenType === 'IBAN').map(f => f.token);
            const synCards = red.findings.filter(f => f.tokenType === 'CARD').map(f => f.token);
            return {
                masked: red.maskedText,
                restored,
                synIbans,
                synCards,
                ibansValid: synIbans.every(x => v.ibanCheck(x)),
                cardsValid: synCards.every(x => v.luhnCheck(x)),
                findings: red.findings,
            };
        }""",
        txt,
    )
    assert res["restored"] == txt
    assert len(res["synIbans"]) == 2, f"findings={res['findings']} masked={res['masked']}"
    assert res["synIbans"][0] != res["synIbans"][1]
    assert res["ibansValid"] is True
    assert len(res["synCards"]) == 1
    assert res["cardsValid"] is True
    assert "@maskdock.invalid" in res["masked"]
    assert "10.255." in res["masked"]
    assert "sk_test_maskdock_" in res["masked"]


def test_findings_include_offsets_category_and_rule_id(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const r = await import('/extension/engine/redactor.js');
            return r.redact('Prefix AKIA9X7K2M4P8Q1R5T3V suffix');
        }"""
    )
    assert len(res["findings"]) == 1
    f = res["findings"][0]
    assert f["start"] == 7
    assert f["end"] == 27
    assert f["category"] == "api"
    assert f["ruleId"] == "aws_access_key"
    assert f["confidence"] == "high"


def test_ignored_hashes_skips_ignored_secret_only(engine_page):
    res = engine_page.evaluate(
        """async () => {
            const r = await import('/extension/engine/redactor.js');
            const ignored = [r.hashValueSync('AKIA9X7K2M4P8Q1R5T3V')];
            return r.redact('A=AKIA9X7K2M4P8Q1R5T3V B=sk-proj-RealKey9876543210abcdefghij', {
                ignoredHashes: ignored,
            });
        }"""
    )
    assert "AKIA9X7K2M4P8Q1R5T3V" in res["maskedText"]
    assert "sk-proj-RealKey9876543210abcdefghij" not in res["maskedText"]
    assert len(res["findings"]) == 1


def test_engine_v2_100kb_performance_sla_under_80ms(engine_page):
    line = "const ok = 'v1.2.3'; // 550e8400-e29b-41d4-a716-446655440000 #0F172A\n"
    payload = (line * 1500) + "KEY=AKIA9X7K2M4P8Q1R5T3V IBAN=TR330006100519786457841326\n"
    assert len(payload) >= 100_000
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            return r.redact(txt);
        }""",
        payload,
    )
    assert res["stats"]["durationMs"] < 80.0
    assert res["stats"]["totalFindings"] == 2


def test_i18n_en_default_and_tr_locales_parity(engine_page):
    en_json = json.loads((EXT_DIR / "_locales" / "en" / "messages.json").read_text(encoding="utf-8"))
    tr_json = json.loads((EXT_DIR / "_locales" / "tr" / "messages.json").read_text(encoding="utf-8"))
    assert set(en_json.keys()) == set(tr_json.keys())

    res = engine_page.evaluate(
        """async () => {
            const i18n = await import('/extension/engine/i18n.js');
            return {
                enTitle: i18n.t('airlockTitle', {}, 'en'),
                trTitle: i18n.t('airlockTitle', {}, 'tr'),
                enCount: i18n.t('airlockBlockedCount', { count: 3 }, 'en'),
                trCount: i18n.t('airlockBlockedCount', { count: 3 }, 'tr'),
            };
        }"""
    )
    assert res["enTitle"] == "MaskDock Airlock"
    assert res["trTitle"] == "MaskDock Hava Kilidi"
    assert "3" in res["enCount"]
    assert "3" in res["trCount"]


def test_manifest_has_default_locale_en_and_msg_placeholders():
    manifest = json.loads((EXT_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["default_locale"] == "en"
    assert manifest["name"] == "__MSG_extName__"
    assert manifest["description"] == "__MSG_extDesc__"


def test_discord_and_slack_webhooks_detected(engine_page):
    txt = (
        "https://hooks.slack.com/services/T01234567/B01234567/abcdefghijklmnopqrstuvwx "
        "https://discord.com/api/webhooks/123456789012345678/abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345"
    )
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            return r.redact(txt);
        }""",
        txt,
    )
    types = {f["tokenType"] for f in res["findings"]}
    assert "SLACK_WEBHOOK" in types
    assert "DISCORD_WEBHOOK" in types


def test_synthetic_mode_tckn_ssn_aba_unique_and_valid(engine_page):
    txt = "TCKN1=10000000146 TCKN2=11111111110 SSN=123-45-6789 routing: 021000021"
    res = engine_page.evaluate(
        """async (txt) => {
            const r = await import('/extension/engine/redactor.js');
            const v = await import('/extension/engine/validators.js');
            const red = r.redact(txt, { mode: 'synthetic' });
            const tckns = red.findings.filter(f => f.tokenType === 'TCKN').map(f => f.token);
            const abas = red.findings.filter(f => f.tokenType === 'ABA_ROUTING').map(f => f.token);
            return {
                tckns,
                abas,
                tcknsValid: tckns.every(x => v.tcknCheck(x)),
                abasValid: abas.every(x => v.abaRoutingCheck(x)),
                restored: r.rehydrate(red.maskedText, red.vaultEntries),
            };
        }""",
        txt,
    )
    assert res["tcknsValid"] is True
    assert res["abasValid"] is True
    assert res["restored"] == txt
