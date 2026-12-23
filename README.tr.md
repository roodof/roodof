# Roodof: Windows için Claude Code ve Codex kullanım takibi

[English](README.md) · **Türkçe**

Claude Code ve Codex'in ne kullandığını, bilgisayarındaki kendi kayıtlarından gösterir: hangi projede, hangi modelle, ne kadar token; kotanın nereye gittiği; harcamanın nerede biriktiği.

[![Latest release](https://img.shields.io/github/v/release/roodof/roodof?include_prereleases&label=beta)](https://github.com/roodof/roodof/releases) [![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE) ![Windows](https://img.shields.io/badge/platform-Windows-0078D6)

**[Ücretsiz Windows betasını indir](https://roodof.com/tr/)** · hesap ve kayıt gerekmez

![Örnek verili Roodof Kullanım ekranı: Claude Code ve Codex için günlük token, seçilen gün için projeye göre token](docs/screenshots/usage.jpg)
<sub>Tüm ekran görüntülerinde uydurma örnek veri var. Roodof senin bilgisayarındaki Claude Code ve Codex kayıtlarını okur. Ekran görüntülerinde Türkçe ve İngilizce arayüzlerden örnekler yer alır.</sub>

**Neler gösterir**

- **İş akışındaki değişikliği karşılaştır.** Bir aracı veya talimatı değiştirdiğin tarihi seç. Önceki ve sonraki yedi günde yanıt ve oturum başına token kullanımını aynı proje, ajan ve model için karşılaştır. Benzer görevleri seç; sonuç, bağlı her oturumun neden hesaba katıldığını veya katılmadığını listeler. Tek başına fark, nedenini göstermez.
- Claude Code ve Codex için günlük token kullanımı, yan yana
- **Güne göre projeler:** bir gün seç, en çok token kullanan repoyu gör
- Proje ve modele göre token; 5 saatlik ve haftalık kotanın gidişi
- API fiyat karşılığı; abonelik faturası olmadığı açıkça belirtilir

**Verine nasıl davranır**

- **Model çağırmaz.** Ölçmek için tek bir token harcamaz.
- **Ajan verisi yerel kalır.** Uygulama yalnız bu bilgisayarda çalışır (`127.0.0.1`) ve kullanımı çevrimdışı analiz eder. İsteğe bağlı güncelleme kontrolü ajan kayıtlarını veya proje bilgilerini göndermez.
- **Ajan kayıtları değişmez.** Roodof bir üst veri önbelleği tutar. İstemler, yanıtlar, komutlar ve araç çıktıları sayfaya veya önbelleğe ulaşmaz.

## Windows'ta başlarken

**0.9.36 · Windows erken beta** · Ajan çalışırken yenileme hafif kalır. 525 kayıtlık uydurma bir geçmişte yeni bir yanıt 25 saniye yerine 2 saniyede görünür. Saklanan geçmişin sıkıştırılır ve iki katı kayda yer vardır; dolan depo artık verini gizlemez. Güncelleme, yeni kurulmuş Windows'ta ve yavaş bağlantıda da çalışır.

> **Roodof kullanıyorsan** 0.9.36 güncellemesini **Ayarlar → Genel → Güncellemeler** bölümünden kontrol et. Geçmişin ve tercihlerin korunur. Önceki sürümler güncelleme hizmetine ulaşamayabilir, indirmeyi iki dakika sonra kesebilir veya hiç veri göstermeyebilir. Böyle olursa Roodof'u kapat ve aşağıdaki kurulum dosyasını bir kez çalıştır; programı yeniler, geçmişine dokunmaz.

1. **[Roodof-Setup-0.9.36.exe](https://roodof.com/downloads/Roodof-Setup-0.9.36.exe)** dosyasını indir. Yalnız senin kullanıcı hesabına kurulur: yönetici izni ve ayrı Python kurulumu gerekmez.
2. Kurulum dosyası henüz kod imzalı değil, bu yüzden Windows SmartScreen uyarı gösterebilir. İndirmeye güveniyorsan **Ek bilgi → Yine de çalıştır** seç. Dosya boyutları ve SHA-256 değerleri [roodof.com](https://roodof.com/tr/) sayfasında.
3. Roodof'u Başlat'tan veya masaüstü kısayolundan aç ve **Oturumlarını gör** seç. Bir şey görünmezse filtreleri genişlet ya da **Kayıt klasörü ekle** ile başka bir klasör seç (örneğin çalışan bir WSL dağıtımı).

**Kendi verin olmadan dene:** taşınabilir ZIP'i [roodof.com](https://roodof.com/tr/) sayfasından indir, yeni bir klasöre çıkar ve `Roodof-Demo.cmd` dosyasını aç. Yalnız uydurma kayıtları gösterir.

Ayrıntı: [kurulum ve güncelleme](docs/SETUP.md) · [masaüstü kapsamı](docs/DESKTOP.md) · [güncelleme ayrıntıları](docs/UPDATES.md) · [ccusage ve diğer araçlarla karşılaştırma (İngilizce)](https://roodof.com/ccusage-alternative-windows/)

## Kısa tur

### Kullanım: bugünün tokenları nereye gitti

**Kullanım** ekranı (en üstteki görsel) Claude Code ve Codex'i tek grafikte gösterir. Bir güne tıkla ya da **Güne göre projeler** bölümünden seç; o gün her projede kaydedilen tokenları gör. Ajana, döneme (7, 30, 90 gün veya tümü) ve projeye göre filtrele. Dönemler son okuma saatinden geriye sayılır; grafik başlangıç ve bitişini, seçili oturumların tam toplamını ve tarihlenebilen bölümünü birlikte yazar.

### Oturum ayrıntısı ve kullanım uyarısı

![Token dökümü, API fiyat karşılığı, kullanım uyarısı ve iş bağlantısıyla oturum ayrıntısı](docs/screenshots/session-details.jpg)

Herhangi bir oturumu açıp girdi, önbellek ve çıktı tokenlarını ve API fiyat karşılığını gör. İstersen token veya dolar uyarısı kur: Roodof açıkken %80 ve %100'de uyarır, ajanı durdurmaz. Kaydetmediğin eşik, uygulama açıkken o oturumda durur. Oturumu **İşe yaradı** ya da **Boşa gitti** diye işaretleyerek boşa giden oturumların ne tuttuğunu gör ve oturumu bir işe bağla.

### Oturumlar

![Proje, ajan, zaman ve kaydedilen tokenla oturum listesi](docs/screenshots/sessions.jpg)

Proje, model veya oturum koduyla ara. Son etkinliğe, başlangıca, tokena ya da hata ve kesintilere göre sırala. Kayıt kalitesi ve test sonucu ayrı sütunlardadır. Dar pencerede filtreler tek satıra katlanır.

### Hesap kotaları

![Örnek veriyle kalan kota, yenilenme saati ve son ölçüm](docs/screenshots/account-limits-tr.jpg)

Çubuklar **kalan kotayı** gösterir. Her kartta yenilenme saatini ve son ölçüm zamanını görebilirsin. Tahmini dolum saati geçerse yalnızca tahmin kalkar. Kota yenilendiğinde veya ölçüm eskidiğinde Roodof yeni veri bekler.

Bir kez kontrol etmek için **Kayıtları yenile**, uygulama açıkken takip etmek için **Yeni ölçümleri izle** seçeneğini kullan. Codex kota değerlerini yerel kayıtlara yazar. Hiç ölçüm yoksa kart nedenini gösterir. Claude Code için kartta gösterilen, kendi kurulumuna ait komutu terminalde bir kez çalıştır (Windows paketinde `Roodof.cmd statusline --install`). Kotalar hesap genelidir, ekran filtrelerinden etkilenmez. Token tüketimi tek başına kalan kotayı göstermez. Fiyat karşılaştırmasını **Planlar ve token dağılımı** altında bulabilirsin.

### Çalışmalarım ve kayıt incelemesi

| Çalışmalarım | Kayıt incelemesi |
|---|---|
| ![Çalışmalarım: bağlı oturumlarıyla adlandırılmış bir iş](docs/screenshots/my-work.jpg) | ![Kayıt incelemesi: kapsam, gözlemler ve zaman kapsamı](docs/screenshots/record-review.jpg) |
| Bir işe ad ver, onun Claude Code ve Codex oturumlarını bağla. Hedef ve kendi sonuç notunu ekle. | Hangi kayıtların okunduğunu, kayıtlarından çıkan gözlemleri arkasındaki sayılarla ve her toplamın nasıl hesaplandığını gör. |

## Neyi okur

| Ajan | Klasör | Değiştirmek için |
|---|---|---|
| Claude Code | `~/.claude/projects`, `~/.config/claude/projects` | `CLAUDE_CONFIG_DIR` |
| Codex | `~/.codex/sessions`, `~/.codex/archived_sessions` | `CODEX_HOME` |

Claude Code varsayılan olarak 30 günden eski kayıtları siler. Roodof daha önce çıkardığı üst veriyi saklar; böylece aylık toplamlar sessizce küçülmez. İstem, yanıt, komut veya araç çıktısı saklanmaz.

## Komut satırı ve Python sürümü

Python sürümü Python 3.9 veya üstünü ister, başka bağımlılığı yoktur. Bu deponun kökünden:

```
pipx install .
roodof                         # sayfayı tarayıcıda aç
roodof demo                    # uydurma kayıtlarla sayfa
roodof report --json           # makinece okunur rapor
roodof statusline --install    # Claude Code kotasını kaydet (önce sorar, yedek alır)
roodof backup create "gecmisim.roodof-backup.zip"
```

Taşınabilir Windows paketinde `roodof` yerine `Roodof.cmd` kullanılır. Tüm komutlar, seçenekler ve veri kuralları **[başvuru belgesinde](docs/REFERENCE.tr.md)**.

## Sınırlar

- Paketli uygulama şimdilik yalnız Windows'ta. Python sürümü Windows, Linux ve macOS'ta test ediliyor.
- Kurulum dosyası henüz kod imzalı değil.
- Claude Code kotası, yalnız terminaldeki Claude Code'da çalışan durum satırını gerektirir.
- API fiyat karşılığı faturan değildir. Gözlemler kendi kayıtlarından gelir, kontrollü bir deneyin sonucu değildir.
- Roodof bağımsız bir araçtır. Anthropic veya OpenAI tarafından yapılmamıştır, onlarla bağlantılı değildir.

## Destek ve katkı

Soru ve hata bildirimi: [GitHub issues](https://github.com/roodof/roodof/issues) veya support@roodof.com. Lütfen önbellek, arşiv veya ajan kaydı ekleme. Katkı için [CONTRIBUTING.md](CONTRIBUTING.md), güvenlik bildirimleri için [SECURITY.md](SECURITY.md). Testler: `python -m pytest`.

## Lisans

MIT. Bkz. [LICENSE](LICENSE). `docs/design-references` içindeki tasarım referansı kopyaları kendi lisanslarını korur.
