# Roodof 0.9.36 — Windows erken beta, 23 Aralık 2026

Yenileme yalnız değişen günlükleri ve onlarla kayıt paylaşanları okur. Tam okuma her açılışta ve günde bir kez yapılır. Geçmiş, sıkıştırılmış `metadata-archive-v2.json` dosyasına taşınır; eski dosya bir kez devralınır ve 30 gün kalır. Dolu arşiv taramayı artık durdurmaz. Güncelleme denetimi yeni kurulmuş Windows'ta da çalışır, indirme süresi paket boyutuna göre belirlenir. Pencere kapatıldıktan hemen sonra gelen açılış önceki işlemin bitmesini bekler ve kendi penceresini açar.

Paket ve kurucu, yayın dalındaki commit'ten GitHub Actions üzerinde derlenir (`windows-build.yml`). Python paketi aynı commit'ten üretilir ve içindeki dosyalar Windows ZIP'iyle karşılaştırılır. Güncelleme kanalı biçimi 2, kullanım şeması, iş kaydı biçimi ve yedek biçimi değişmedi. Herkese açık kanalda 0.9.33 ve 0.9.35'ten doğrudan 0.9.36'ya geçilir. Güncelleme bilgisi mevcut anahtarla imzalıdır. Windows kurucusunda yayıncı imzası yoktur.

Güncelleme denetimi başarısız olan, indirmesi iki dakikada kesilen veya veri göstermeyen eski sürümlerde kurucu bir kez elle çalıştırılır. Geçmiş korunur.

# Roodof 0.9.35 — Windows erken beta, 22 Aralık 2026

Uygulama betikleri derlemede kaydedilen SHA-256 değerleriyle hem paket denetiminde hem tarayıcıda doğrulanır. Taşınabilir uygulama, yerel güncelleme durumunu okuyup düğmeyi etkinleştirmeden hazır sayılmaz. Bu kontrol internet bağlantısı gerektirmez.

Ön yüz veya betik değişikliğinde `frontend` dizininde `npm run build` çalıştırın. Üretilen dosyaları ve `src/pler/web/index.html` içindeki bütünlük değerlerini birlikte paketleyin. Kurulu 0.9.34 üzerinden 0.9.35 yükseltmesi yerel olarak doğrulandı. Herkese açık kanalda 0.9.33’ten doğrudan 0.9.35’e geçilir. Ayarlar → Genel → Güncellemeler bölümünden kontrol edebilirsiniz. Güncelleme bilgisi imzalıdır. Windows kurucusunda yayıncı imzası yoktur.

# Roodof 0.9.34 — Windows yerel test sürümü

İkinci açılış aynı Windows oturumundaki aynı kurulumun penceresini öne getirir. Yeni sunucu veya tarama başlatmaz. Yeniden başlatma sırasında ikinci açılış isteği sürüm geçişini engellemez.

Güncelleme yarıda kalırsa hata nedeni, önceki sürümde kalındığı bilgisi ve yeniden deneme adımı görünür. Otomatik kontrol bu mesajı silmez. Güncelleme yardımcısı kurulu sürümden çalıştığı için bu davranış 0.9.34 kurulduktan sonraki güncellemelerde geçerlidir.

Bu deneme sırasında canlı sürüm 0.9.33’tü. Bu yerel aday güncelleme kanalına yüklenmedi.

---

# Roodof 0.9.33 — Windows erken beta, 21 Aralık 2026

İlk kullanım raporu Git incelemesini beklemeden açılıyor. Hesap kotalarında kalan yüzde, yenilenme saati ve son ölçüm zamanı birlikte gösteriliyor. Dolum tahmininin süresi geçince güncel bir ölçüm korunuyor. Yeni ölçüm yoksa veya kota yenilendiyse uygulama kalan miktarı tahmin etmiyor.

“Yeni ölçümleri izle” açıkken son dosyalar, sırayla daha eski dosyalar ve Claude durum satırı günlüğü kontrol ediliyor. Claude Code aynı değeri yeniden gönderirse en erken 10 dakika sonra tekrar kaydediliyor. Veri dizini, arşiv biçimi ve kullanıcının izleme tercihi korunuyor.

## Doğrulama

- İki sürümde aynı 449 log, 57 oturum ve sıfır atlanan dosya. Test sırasında değişen iki dosya hariç tutuldu. Önbellekli ilk rapor 21,22 sn → 11,94 sn, boş önbellekte 48,14 sn → 37,81 sn. Her iki karşılaştırmada oturum bazında token ve çağrı sayıları eşleşti. Süreler tek bilgisayarda tarama başlangıcından rapor hazırlanana kadar ölçüldü. Masaüstü pencere açılışı bu süreye dahil değil.
- Tekrarlanan Codex yanıtı bir kez sayıldı. Sadece Claude kota günlüğüne gelen ölçüm, açık hesap kotaları ekranını yeniledi. Elle yenileme toplamı korudu.
- Türkçe ve İngilizce ekranlar 390, 1000 ve 1366 piksel genişliklerinde kontrol edildi. Güncel örnekler Türkçe ve İngilizce README dosyalarında.

## Yayın durumu

0.9.32 sürümünden geçmek için Ayarlar → Genel → Güncellemeler bölümünü açın. Güncelleme bilgileri mevcut güven anahtarıyla imzalanır. Windows kurucusunda yayıncı imzası yoktur. Uygulama verileri ve kayıtlı tercihler korunur. Arşivdeki sürümler kendi tarihleriyle aşağıda yer alır.

---

# Roodof 0.9.29 — ürün adı değişikliği

Site V13 ve GitHub ön sürümü yayımlandı. Canlı 19 indirme (16 eski), yeni Roodof adresleri ve EN/TR sayfalar doğrulandı. Kanıt: ../../reports/rebrand-roodof-v1/REPORT.md.

PLER ürününün yeni adı Roodof. Görünen uygulama, masaüstü pencere/kurulum, yardım ve site adı güncellendi. Mevcut geçmiş, yedek biçimleri, imza güven kökü ve eski indirme/güncelleme adresleri uyumluluk için korunur. Önceki sürüm kayıtları tarihsel adlarını korur. 400 seçici değişmedi; gerçek ortam kabulü Q01 SON/açık.

---

# Current release — PLER0.9.28, 10 November 2026

Free Windows beta. Settings → General holds language, Help and Updates. Record review separates warnings/observations/method/chart notes from Usage; counters distinguish totals and warnings. Includes the0.9.22–0.9.27 UI fixes and Windows inspector fit. [0.9.28 installer](https://roodof.com/downloads/PLER-Setup-0.9.28.exe). Publication evidence: ../../reports/publish-0.9.28/REPORT.md.400and updater2/schema2/work3/backup1 unchanged. Clean Windows/agent/WSL/user acceptance and licensing/Authenticode remain open. Older records below are historical.

---

# Current release — PLER0.9.21, 10 November 2026

Free Windows x64 desktop beta. The primary download is [PLER-Setup-0.9.21.exe](https://roodof.com/downloads/PLER-Setup-0.9.21.exe); portable ZIP and Python wheel remain optional. The setup installs for the current user, writes Start/desktop shortcuts and a Windows Apps entry, and keeps history by default on uninstall. [Setup details](SETUP.md).

This release includes the0.9.14–0.9.20 session, settings, search, first-use, terminology, logo and loading-motion changes plus the reviewed installer safeguards in0.9.21. The400work picker remains unchanged. Recorded API price equivalents are not bills. Free beta needs no PLER account or payment.

The updater remains format2, usage schema2, work3, backup1. Its signed feed retains the existing public trust key and points to the portable ZIP, which contains the same application source as the installer and wheel. The owner key stays outside product/Site/GitHub source. Update metadata signatures are separate from Authenticode; no Windows publisher signature was added.

Publication artifacts, exact hashes, checks, GitHub source commit and live results are recorded in `../../reports/publish-0.9.21/REPORT.md`. Independent clean-Windows installation/update/removal, real-agent/WSL acceptance, real user value and license/signing decisions remain open. Source stays private; the public GitHub distribution repo holds binaries and release documentation only. Previous downloads retain immutable filenames and bytes.

## Publication verified — 10 November 2026

[English site](https://roodof.com/) · [Türkçe](https://roodof.com/tr/) · [0.9.21 installer](https://roodof.com/downloads/PLER-Setup-0.9.21.exe).

The live installer, portable ZIP and Python wheel were downloaded and verified, together with all10historical downloads. The signed updater feed uses the existing trust key and expires8February2027. EN/TR1440px/390px pages, installer hash feedback, release details and no-JavaScript download links passed.931Python tests ran with5skips and no failures;25Site checks passed. Native package integrity/startup/shutdown passed. These checks do not replace independent clean-Windows or real-user acceptance.

| Download | Bytes | SHA-256 |
| --- | ---: | --- |
| PLER-Setup-0.9.21.exe | 169755136 | `89c2d6f9434cb08c08c60ddb9d9d76694100d42c537891d41b9956b138bb60c6` |
| PLER-0.9.21-windows-x64.zip | 169587230 | `478b5a31ff1ccd8ea05dded0c27b3db98468366a7d2cbc3d6e2e5830cf9d9250` |
| pler-0.9.21-py3-none-any.whl | 969794 | `cada245473622289a0f80924ab510ec3c658cbe17edc6cd01b56c1173b950fd9` |

Source remains private. The public distribution repository contains release parts, optional wheel, signed metadata and checksums. Complete Windows downloads are streamed by the Site as ordinary same-origin files. Previous public bytes were preserved.

The older records below describe previous releases and checks; they are not current0.9.21acceptance.

---

# Release and support gates

This is the maintainer's release procedure and evidence record. The current public beta and its open acceptance tasks are recorded below. The product is a personal application reading retained logs on the same computer. It has no team identity, access roles, shared server, complete account ledger or billing reconciliation.

**Local candidate, 9 November 2026 — 0.9.13:** in-app trusted-backup review, explicit new-folder restoration and desktop history selection/return. Normal desktop launches remember the choice; explicit data-folder launches remain process-scoped. The previous source is preserved at `0948eb4` / `candidate/0.9.12`; the new source receives its own local candidate record. [Recovery contract](HISTORY-RECOVERY.md) and [package/developer evidence](../../reports/history-recovery-v1/REPORT.md). Source records are local only. Public Site/download/feed remain 0.9.11. Q01 clean-Windows/real-user acceptance is still the final task; licensing and Windows signing remain separate open decisions.

**Historical free desktop beta: 0.9.11 (8 November 2026).** The owner requested matching the Site, download and first-use experience. The launch site served the Windows x64 desktop ZIP and matching terminal/browser wheel in English and Turkish. [0.9.11 ZIP](https://roodof.com/downloads/PLER-0.9.11-windows-x64.zip). The desktop ZIP is 169,550,182 bytes; SHA-256 `62a704f08a155a85dbbc0c389f99024e49bbf1bed2ff2a3a8b7c1f9d94056f85`. The old 0.2.28–0.2.31 download URLs and bytes are preserved. [Publication and verification](../../reports/beta-alignment-v1/REPORT.md).

The first move from browser-era 0.2.31 or earlier is manual: close it, keep a checked private backup, and extract the entire desktop ZIP into a new folder. Desktop updater compatibility is 2; usage schema 2, work format 3 and backup format 1 remain unchanged. The same pinned owner key signs the release feed, expiring 6 February 2027; this is separate from Windows executable signing. Windows Authenticode, product distribution-license decisions, clean-Windows/real-user acceptance and physical platform checks remain open. Q01 remains the final task. Publishing this free beta does not establish demand, savings or production readiness. No messages or invitations were sent.

**Historical published package, 2 November 2026:** **0.2.31**, Windows x64 portable and matching Python wheel, early beta. The launch site served .31 in English and Turkish. [0.2.31 ZIP](https://roodof.com/downloads/PLER-0.2.31-windows-x64.zip). Windows ZIP SHA-256: `e50e8cf0e0380214537ead276b7aecf8cbcdcc553a5c465a404a2406ad680da2`; wheel: `5b67f041fbb0b3e7376476f82fa391efd018fbbb34928eb12e66cd79db3aba88`. [Exact package/test report](../../reports/updater-v1/REPORT.md), [publication](../../reports/updater-v1/publication.json), [live verification](../../reports/updater-v1/live-check.json). The native packaged updater verified the production feed with its embedded trust key and the live package bytes; .30 remains unchanged at its old URL. No outreach was performed. Windows executable code signing remains open.

**Current support and data boundary:** publisher PLER and support support@roodof.com are already selected. The previous public 0.2.29 [package report](../../reports/first-use-v1/REPORT.md) remains historical evidence. Y02/Y03/Y04/Y05/E01/E02/E04/E05 changes are included in 0.2.30. Parser is `accounting-2026-11-01.1`, usage schema 2, work component 3. Older work-component readers cannot read format 3; rollback needs a checked backup compatible with the older reader, made before incompatible writes. A new format-3 backup does not make 0.2.29 compatible. Signing, product license, clean-machine/physical platform acceptance and real pilot remain open.

**In-app updates, 0.2.31:** [UPDATES.md](UPDATES.md) defines the implemented Windows portable format-1 updater. Manual checks and optional launch checks retrieve signed metadata; installation requires a click. A verified private backup, isolated candidate, atomic version pointer, startup test and rollback protect the running installation without restoring old metadata over newer work. Clients on .30 or earlier need one manual upgrade. Source/wheel/macOS/Linux installation remains manual. The owner key is current-user DPAPI protected outside source and Site folders; only its public key ships. Signed release metadata is not an Authenticode signature. Independent clean-machine/physical power-loss/platform acceptance and owner key recovery remain separate release responsibilities. R02–R07 remain in [REMAINING.md](REMAINING.md).

**3 November 2026 follow-up:** the launch Site now requires its offline release-consistency gate during the normal build/package flow; the same final source passed 14 acceptance tests before publication. Live checks verified all eight download hashes and both language pages; all 28 public files and application .31 remained unchanged. [Gate evidence](../../reports/release-gate-v1/REPORT.md). The current source (including the later Help clarification) also passed the original Windows scale budgets in nine sequential AC-powered runs across Python 3.9/3.12/3.14: [current evidence](../../reports/scale-refresh-v1/REPORT.md). Neither result closes independent clean-machine, full CI or physical accessibility acceptance. A predeclared [pilot annex](PILOT-WORKFLOWS.md) is prepared; no participant evidence or outreach was produced.

**Required offline review gate:** `python tools/check_compatibility.py`, using today's UTC date. [COMPATIBILITY.md](COMPATIBILITY.md) defines source/fixture review, official price-source facts, freshness and interpretation changes. The workflow runs the gate and discovers every browser suite; configuration is not a passed CI execution. The last recorded account-blocked CI is not retried by this work.

**Historical private candidate: 0.2.25, 30 October 2026 — verified private backup and new-folder recovery.** Final tested application source is `a78f0b6` (feature `9a428d6`, followed by module exit-code correction). The [current report](../../reports/backup-v1/REPORT.md) records exact hashes, deleted-source recovery through both packages, installed acceptance and actual browser download/check. Platform CI has not run for 0.2.25; the last known 0.2.24 12-job run (41056121858) ran zero steps because GitHub reported account payment/spending limits. This is not a passed check for the new candidate. The user deferred advertising and participant recruitment until satisfied with the product; approximately $3/month is a tentative target, not a completed pricing or demand validation. No professional pilot, clean-machine acceptance, trusted application signature or public release has been recorded.

## Historical package evidence (0.2.25; not current source acceptance)

| Gate | Available evidence | What still counts as completion |
|---|---|---|
| Reader correctness and privacy | Synthetic regressions, local package checks and dated reports in `../../reports/` | All tests pass on the exact candidate; unexplained totals and unsupported histories remain labelled incomplete |
| Windows source/wheel | 0.2.25 feature source: 3.9 pytest 667 passed/13 skipped; 3.12 671 run/5 skipped; 3.14 680 run/4 skipped, no failures. Final module fix: 22 CLI/help checks on both 3.9 and 3.14. Final installed wheel: 672 run/5 skipped; all 51 source files byte-identical | Exact-candidate platform CI and remaining selected desktop combinations |
| Windows without Python | Final 0.2.25 bundled runtime with no Python on PATH: backup/check/new-folder restore, deleted-source totals/quality, verdict/quota times, actual local server, EN/TR help, private backup API roundtrip and clean exit | These exact bytes on a clean Windows account/machine without a developer checkout |
| macOS and Linux | Final 0.2.25 WSL2 Ubuntu Python 3.14.4: 681/681. No new macOS CI. Last successful matrix was 0.2.22, a different candidate | Exact-candidate CI plus physical macOS/Linux browser acceptance |
| Fast decoders | Local feature-source native-decoder tests passed where available; older-runtime skips recorded. Final Linux native decoder suite passed. No new optional-decoder CI | Optional `zstandard` and standard-library matrix on the exact candidate |
| Accessibility and browser downloads | Final installed 0.2.25: actual private backup saved and rechecked in browser, private scope, EN/TR and clean close; Node 47/47. Earlier full navigation/mobile evidence is historical | Full selected browser/download/mobile and physical screen-reader matrix in [ACCEPTANCE.md](ACCEPTANCE.md) |
| Retained history recovery | Final wheel and portable recover deleted-source totals/quality, verdicts and quota times into a new folder; existing target and damaged input refused; current data preserved | Same-machine/same-selected-roots recovery only; source relocation and in-place merging are not supported |
| Useful professional work | Proposed tasks and measures | A real professional pilot meets the criteria in [PILOT.md](PILOT.md); no participant results have been invented |
| Distribution rights and identity | Publisher PLER and support address recorded; product distribution license remains open | PLER and support are selected; owner still approves the license, distribution rights, channels and signing identity |
| Signing and clean update | No claim of a trusted publisher signature | Signed final bytes, signature verification and clean install/update/remove evidence, using the approved publisher |

The [active work register](REMAINING.md) and quality register remain authoritative. The table above is historical. Latest recorded package evidence is the [0.2.29 report](../../reports/first-use-v1/REPORT.md); later source evidence has its own candidate identity and does not replace installed acceptance. A prepared, queued or account-blocked workflow is not a passed gate. Installed help is bundled locally.

To rebuild the private Windows candidate: `python tools/build_windows_portable.py --runtime <CPython folder> --compiler <Windows .NET csc.exe> --output <new folder>`. Use the extracted official Windows embeddable package of CPython 3.14 or newer: verify its SHA-256 against the python.org release page and its Authenticode signatures first. The 3.14 standard-library zstd decoder makes the first read about three times faster than an installed 3.12 folder, which the tool still accepts. The tool downloads nothing, refuses to overwrite and writes a manifest of SHA-256 hashes plus a ZIP next to the folder.

## Candidate procedure

1. Stop the running application. Build from this repository's root (where `pyproject.toml` is) after the full Python and Node suites pass. In the enclosing workspace that root is named `product/`. Record application, parser and schema versions; keep a copy of the exact candidate and its SHA-256.
2. Build without fetching dependencies: `python -m pip wheel . --no-index --no-deps --no-build-isolation --wheel-dir dist`. Build tools must already be available. This command does not install Python or signing tools.
3. Install only that wheel into a new environment with `python -m pip install --no-index --no-deps <candidate.whl>`. Test the installed package, not an accidental checkout on `PYTHONPATH`. Check `pler --version` and confirm imported files are inside the new environment.
4. Follow [ACCEPTANCE.md](ACCEPTANCE.md) using invented logs before allowing a real pilot. Keep failing checks open; changing a label does not complete a test.
5. Finish the owner's decisions below. Keep test evidence with the artifact. Only publish the tested, approved artifact; this procedure itself performs no upload or publication.
6. Record the channel, version, artifact hash, compatibility, known limits and withdrawal route. Never include real transcripts, startup access links or local source paths in public evidence.

For a local update, stop PLER, install the new wheel in the same environment and restart from the new startup link. If the new version fails, stop it and reinstall the retained previous wheel; the original agent logs are unchanged. Rebuildable reader caches can be reset with `pler cache reset`, which preserves retained history. Do not delete the whole cache/data folder: metadata of already-deleted sources can exist only in its archive. Preserve a private archive backup when needed before update/rollback. Old JSON exports keep their original parser/schema interpretation.

## Platform CI

[The workflow](../.github/workflows/quality.yml) is manual (`workflow_dispatch`). Since 28 October 2026 `product/` is the root of a private GitHub repository and the workflow has run there; see the release gate table above for results. If a larger repository is used instead, adjust the checkout working directory before enabling it.

The main matrix runs Windows, macOS and Linux on Python 3.9, 3.12 and 3.14, plus Node browser-logic tests. Each job builds a wheel, creates a fresh environment, installs offline from that wheel, runs installed tests, checks the version and uninstalls. Three separate Python 3.12 jobs exercise the optional `zstandard` reader. Test inputs are synthetic fixtures; no provider accounts, model calls or credentials are required.

CI setup downloads its runners/runtimes and test build dependencies when dispatched. It does not constitute an offline machine acceptance, browser/screen-reader test, code signing or a professional pilot. It was first dispatched on 28 October 2026. Action versions and usage were checked against the official [checkout](https://github.com/actions/checkout), [setup-python](https://github.com/actions/setup-python), [setup-node](https://github.com/actions/setup-node) and [workflow shell](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idstepsshell) documentation on 28 October 2026. Python 3.14's decoder is an optional standard module according to the [Python documentation](https://docs.python.org/3.14/library/compression.zstd.html); the CI job deliberately fails if it is absent instead of silently testing the fallback.

## Owner decisions before distribution

- Choose the distribution license and confirm ownership/redistribution rights for product code, bundled runtime, fonts and optional libraries. No license grant is implied by this repository's current absence of a product license. The unrelated experiment fixture licenses are not PLER's license.
- Confirm a public name/package identifier and its availability in the intended channels. Source install commands do not reserve a PyPI name. Do not tell users to install an unverified public package named `pler`.
- PLER and support@roodof.com are the selected publisher/support identity. Set the signing credentials and security-contact procedure with the owner; do not invent an organization, support SLA or trusted signature.
- Decide which exact operating systems, architectures, Python/runtime versions and browsers are supported for that release. Label other combinations experimental until actually tested.

## Evidence record

Use one row per actual check: date, candidate version/hash, OS/architecture/runtime/browser, fixture set, expected result, observed result, pass/fail, evidence link and tester. Leave unexecuted rows as **not run**. Record failures and withdrawn candidates; never replace an observed failure with the planned result.
