# MaskDock 1.2.1: store submission kit (Chrome, Edge, Firefox)

Everything below can be pasted into the store consoles as it is. Build the three packages first:

```powershell
python -B tools/build_store_bundles.py
```

This writes `dist/maskdock_chrome_mv3.zip`, `dist/maskdock_edge_mv3.zip`, `dist/maskdock_firefox_mv3.zip` and `dist/SHA256SUMS.txt`
(all three under 250 KB; the build refuses a package that contains tests, `.git`, `__pycache__` or key material).

| Store | File to upload | Notes |
| --- | --- | --- |
| Chrome Web Store | `maskdock_chrome_mv3.zip` | Developer dashboard, new item. Privacy tab: "I do not collect user data". |
| Microsoft Edge Add-ons | `maskdock_edge_mv3.zip` | Same content as the Chrome package. |
| Firefox AMO | `maskdock_firefox_mv3.zip` | Listed (public) add-on; upload the source (see "Firefox source review"). |

## Short description (max 132 characters)

- EN: `Masks API keys, IBANs, IDs and secrets locally before you paste them into an AI chat. Runs on your device, no account, no tracking.`
- TR: `API anahtarı, IBAN, kimlik no ve sırları yapay zekâ sohbetine yapıştırmadan önce yerelde maskeler. %100 çevrimdışı, hesapsız.`

## Long description

### English

MaskDock is a privacy airlock for AI chat. When you paste or type something sensitive into ChatGPT, Claude, Gemini, DeepSeek, Perplexity or
Copilot, MaskDock replaces it with a harmless token before the message leaves your browser. The real values stay in memory in your tab and
can be restored in the reply.

* Detects API keys, tokens, private keys, IBANs, card numbers, national ID numbers, e-mail addresses, phone numbers, crypto seed phrases and your own custom terms.
* Cleans files you attach (text, CSV, JSON, DOCX, XLSX, PDF text) and can black out screenshots.
* Masking works completely offline. No account, no analytics, no remote code. The browser policy allows one connection only: checking a Pro license key with Creem, the payment provider. Free users never make it.
* Pro ($19) unlocks Office files, auto restore, profiles, the unlimited dictionary and a printable privacy receipt. A license is a signed
  key checked locally on your device.

Looking for company-wide, OS-level protection with signed audit reports? See VERITAS-GATE (information only; the extension never contacts it).

### Türkçe

MaskDock, yapay zekâ sohbeti için bir gizlilik hava kilididir. ChatGPT, Claude, Gemini, DeepSeek, Perplexity veya Copilot'a hassas bir şey
yapıştırdığınızda ya da yazdığınızda, mesaj tarayıcınızdan çıkmadan önce zararsız bir jetonla değiştirilir. Gerçek değerler yalnızca sekmenizin
belleğinde kalır ve yanıtta geri yüklenebilir.

* API anahtarı, jeton, özel anahtar, IBAN, kart numarası, T.C. kimlik no, e-posta, telefon, kripto kurtarma sözcükleri ve kendi özel terimlerinizi bulur.
* Eklediğiniz dosyaları (metin, CSV, JSON, DOCX, XLSX, PDF metni) temizler, ekran görüntülerini karartabilir.
* Tamamen çevrimdışı çalışır. Hesap, analitik, uzak kod, sunucu yok. Eklenti sayfaları ağ erişimini yasaklayan bir politikayla çalışır.
* Pro (19 $): Office dosyaları, otomatik geri yükleme, profiller, sınırsız sözlük ve yazdırılabilir gizlilik makbuzu. Lisans, cihazınızda yerelde
  doğrulanan imzalı bir anahtardır.

Şirket çapında, işletim sistemi düzeyinde koruma ve imzalı denetim raporu mu arıyorsunuz? VERITAS-GATE'e bakın (yalnız bilgi; eklenti ona asla bağlanmaz).

## Permission justifications (one sentence each)

| Manifest entry | Justification |
| --- | --- |
| `storage` | Saves your settings, custom dictionary and license key on your own device (`chrome.storage.local`); nothing is synced or uploaded. |
| `activeTab` | Lets the toolbar popup scan and mask text in the current tab only when you click the button. |
| `host_permissions` (chatgpt.com, claude.ai, gemini.google.com, chat.deepseek.com, perplexity.ai, www.perplexity.ai, copilot.microsoft.com) | The content scripts run on exactly these AI chat sites to mask sensitive text in the prompt before it is sent. |
| `optional_host_permissions` (`https://*/*`) | Never requested automatically; Universal Site Mode asks for one site at a time, only after the user turns it on. |
| `content_scripts` with `world: MAIN` (`network_airlock.js`) | Inspects the outgoing prompt of the page's own `fetch`/XHR/WebSocket/beacon at the last moment so a secret typed or pasted by script is still masked; it sends nothing anywhere. |
| `web_accessible_resources` (`engine/*.js`, `adapters/*.js`, `ui/*.js`) | The content script loads these local modules into the six chat sites listed above; they are not exposed to other sites. |
| `content_security_policy` | `script-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'; connect-src https://api.creem.io`: no remote script, no inline style, and one reachable address, the license check. |

## Reviewer notes (paste into "Notes for reviewers" / "Notes to reviewer")

Local privacy tool. Masking makes no network request. The only request the extension can make is the license check at `https://api.creem.io/v1/client/licenses/`
(`creem_client.js`), after the user enters a Creem key; `connect-src https://api.creem.io` blocks everything else. It carries the key and an activation id. There is no
analytics, no telemetry and no remote code, and no `eval` or `new Function`. Signed `MDK1.<payload>.<signature>` keys (ECDSA P-256)
are verified entirely in the browser with `crypto.subtle.verify`, using only the public key embedded in `engine/license_verifier.js`, without a request.
Both kinds are entered in Settings, License & Pro; there is no other activation path.
Test steps: open https://chatgpt.com/, paste `AWS_ACCESS_KEY_ID=` followed by an example key; the field shows a `[[MD_...]]` token instead of the key.

## Firefox source review (AMO)

The Firefox package is the Chrome package with three manifest changes made by `tools/build_store_zip.py::transform_manifest_for_browser`:
`browser_specific_settings.gecko` (id `maskdock@maskdock.dev`, `strict_min_version` 140.0, `data_collection_permissions: none`),
`background.scripts` next to `service_worker`, and `options_page` turned into `options_ui`. No minifier, bundler or transpiler is used,
so the source code is the `extension/` folder as shipped.

Reviewer build instructions (Python 3.12, standard library only, no network):

```powershell
git clone https://github.com/BFTYYR/maskdock.git
cd maskdock
python -B tools/build_store_bundles.py
Get-Content dist/SHA256SUMS.txt
```

The build is reproducible: file order, timestamps and compression are fixed, so the SHA-256 printed for `maskdock_firefox_mv3.zip` must equal the one of the uploaded file.

## Before every upload

1. `python -B tools/build_store_bundles.py` and compare the printed sizes and hashes with `dist/SHA256SUMS.txt`.
2. Bump `version` only in `extension/manifest.json` (every package name and note reads it from there).
3. Do not upload from a folder that holds a private key. Licenses are issued only with `tools/fulfill_order.py`, using a key stored outside the repository.
