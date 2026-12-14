# gemini-pro-mcp (güçlendirilmiş fork)

[English](../README.md) · **Türkçe** · [Русский](README.ru.md) · [Azərbaycanca](README.az.md)

## Güçlendirilmiş fork

Bu, Muzaqil Hesenli'nin [Muzaqil555/gemini-pro-mcp](https://github.com/Muzaqil555/gemini-pro-mcp) projesinin (MIT lisanslı) bir fork'udur. Tüm özellikler özgün yazarın emeğidir ve korunmuştur; bu fork onlara güvenlik önlemleri ekler. PyPI'da yayınlanmaz: bu deponun incelediğiniz bir commit'inden kurun.

**Bu fork neden var.** Özgün v0.1.8 sürümünün güvenlik incelemesinde kötü amaçlı kod bulunmadı ve sunucu yalnızca Google sunucularıyla konuşuyor. Ancak sunucunun kullanıcının haberi olmadan veri gönderebileceği, para harcayabileceği veya dosya değiştirebileceği altı nokta bulundu:

1. `flow_make_video`, `GEMINI_PRO_AUTO_APPROVE` ayarına bakmadan Flow kredisi harcamayı kendisi onaylıyordu.
2. `agy.py` her çağrının salt okunur plan modunda çalıştığını söylerken `gemini_code`, Antigravity CLI'yı doğrudan klasörünüzde `accept-edits` modunda çalıştırıyordu.
3. Dosyalar ve klasörler filtresiz gönderiliyordu; `.env` dosyaları ve özel anahtarlar Google'a gidebiliyordu.
4. Eklentinin skill'i ve komutları, ajana yerel dosyaları ve sohbet bağlamını sormadan Gemini'ye göndermesini söylüyordu.
5. Tarayıcı araçları, Google'a giriş yapılmış bir profille Chrome'u 127.0.0.1 üzerinde `--remote-debugging-port` ile başlatıyordu; Chrome açıkken bilgisayardaki herhangi bir program bu hesabı yönetebiliyordu.
6. `uvx gemini-pro-mcp` kurulumu bir sürüme sabitlenmemişti ve `uvx --from git+...` `uv.lock` dosyasını yok sayıyor.

Araçları kaldırmak yerine tüm özellikleri koruyup güvenlik önlemleri eklemeye karar verildi: araçlar faydalı, sorunlar ise onay, harcama ve yalıtımla ilgiliydi. Özgün kodun geri kalanına dokunulmadı, böylece güncellemeler incelenip aktarılabilir. Fork herkese açık, böylece onu kuran herkes değişiklikleri okuyup kontrol edebilir.

**Eklenenler:** Google'a giden her şey için gizli bilgi filtresi (`.env*`, anahtarlar, `credentials*`, `.gitignore` kapsamındaki dosyalar); `GEMINI_PRO_ALLOWED_ROOTS` ile klasör sınırı; içerik kaydetmeyen yerel gönderim günlüğü; `gemini_code` yalnızca temiz bir git deposunda, yeni bir `git worktree` içinde çalışır ve diff döndürür; her Flow kredi harcaması için onay ve çağrı başına ve günlük limitler (Flow ve ücretli medya araçları); Jules yalnızca plan onayıyla ve yalnızca `GEMINI_PRO_JULES_REPOS` içindeki depolar için; Chrome hata ayıklama portu olmadan pipe üzerinden çalışır, yalnızca Google AI sitelerini açar, hesap ve ödeme sayfaları engellidir; ajan dosya göndermeden önce sorar; kurulum `uv.lock` ile sabit bir commit'ten yapılır.

Ayarlar, Claude Code için `permissions.ask` kuralları ve kalan riskler [İngilizce README'nin "Hardened fork" bölümünde](../README.md#hardened-fork). Özetle: tarayıcı araçları Google'ın web uygulamalarını otomatikleştirir ve Google buna itiraz edebilir, bu yüzden ayrı bir Google hesabı kullanın; göndermeyi seçtiğiniz her şey yine Google'a gider.

**Google AI Pro aboneliğiniz Claude Code, Gemini CLI, Antigravity, Cursor, Codex, Claude Desktop ve Windsurf içinde.** Gemini 4 Argon, Deep Research, Flow videoları, Gemini Notebooks, Jules ve zaten ödediğiniz planın geri kalanı, 36'ya kadar MCP aracı olarak. Tek komutla kurulur.

Ajanınıza şu mesajı gönderin:

> https://github.com/kelvinnn/gemini-pro-mcp projesini <commit> commit'ine sabitlenmiş bir kopyadan, INSTALL.md dosyasına göre buraya kur.

İlk kod incelemesi için `agy` ile Google AI Pro veya Ultra hesabınıza giriş yapıp ajana şunu gönderin:

> Gemini'ye sor: Python'da fiyat kontrolünü `if price is None` yerine `if not price` olarak değiştirirsem fiyatı 0 olan siparişe ne olur? Bu durum için bir test göster.

Yeni koşul ücretsiz siparişi reddeder. Test, sıfır fiyatın kabul edildiğini doğrulamalıdır.

[İstemciniz için kurulum komutu ve 30 saniyelik kod inceleme demosu](../README.md#try-it-in-your-coding-agent)

<p align="center"><img src="demo.gif" alt="Demo: Claude Code'da tek bir cümle, Bakü'de bir günü anlatan 2 dakikalık videoya dönüşür; video Google Flow'da, AI Pro planının kredileriyle üretilir" width="720"></p>

<p align="center"><img src="demo.svg" alt="Demo: doctor kurulumu kontrol eder, Claude Gemini'den kod incelemesi ister ve Flow kredilerini okur" width="900"></p>

```bash
git clone https://github.com/kelvinnn/gemini-pro-mcp
cd gemini-pro-mcp
git checkout <commit>
uv sync --locked --extra flow
uv run --locked gemini-pro-mcp setup
```

İstemciyi yeniden başlatıp `google_pro_benefits` aracını çağırmasını ve yerel bir dosyayı hangi araçla inceleyebileceğinizi söylemesini isteyin. Bu ilk deneme çevrimdışı çalışır ve API anahtarı gerektirmez.

İşinize yararsa, bir ⭐ diğer AI Pro kullanıcılarının onu bulmasına yardımcı olur.

## Neden

- **Gemini için ek fatura yok.** `gemini_ask`, `gemini_research` ve `gemini_code`, Antigravity CLI üzerinden AI Pro planınızın limitleriyle çalışır, kullandıkça ödenen bir API anahtarıyla değil.
- **Sadece sohbet değil, planın tamamı.** Deep Research, Google Flow (her uzunlukta video ve tüm Flow araçları), Gemini Notebooks (Audio Overview, testler, slaytlar), AI Mode, Jules ve Gemini uygulaması.
- **Kod ajanınız için ikinci bir beyin.** Claude veya Codex, oturumdan çıkmadan Gemini'den kod incelemesi, kaynaklı web araştırması veya bir düzenleme isteyebilir.
- **Tek komutla kurulum, tek komutla kontrol.** `setup` sunucuyu bulduğu her istemciye ekler. `doctor` neyin çalıştığını gösterir ve çalışmayanı nasıl düzelteceğinizi söyler.
- **Varsayılan olarak güvenli.** Gemini dosyaları sandbox içinde okur ve `gemini_code` çağrılmadıkça hiçbir şeyi değiştirmez; o da yalnızca yeni bir `git worktree` içinde değişiklik yapar. Her harcama önce izin ister ve limitlerle sınırlıdır. Ücretli çağrılar önce izin ister. Tarayıcı araçları siz açana kadar kapalıdır ve sunucu Google şifrenizi asla görmez.

Ajanınızdan şunları isteyin:

> *"`src/auth.py` için Gemini'den ikinci bir görüş al."*
> *"Flutter 3.47'de nelerin değiştiğini kaynaklarıyla araştır."*
> *"Flow kredilerimle karlı bir ormanda yolculuk eden bir tilki hakkında 2 dakikalık video yap."*
> *"Bu üç PDF'i bir Gemini Notebook'a koy ve Audio Overview hazırla."*

## Kurulum

1. [uv](https://docs.astral.sh/uv/) kurun.
2. Gemini araçları için [Antigravity CLI](https://antigravity.google)'ı kurun, `agy` komutunu bir kez çalıştırın ve Google AI Pro hesabınızla giriş yapın.
3. Şu komutu çalıştırın:

```bash
git clone https://github.com/kelvinnn/gemini-pro-mcp
cd gemini-pro-mcp
git checkout <commit>
uv sync --locked --extra flow
uv run --locked gemini-pro-mcp setup
```

`setup` bilgisayarınızda Claude Code, Codex, Antigravity CLI ve Gemini CLI'ı bulur, sunucuyu her birine ekler ve neyin çalıştığını kontrol eder. Ardından istemcileri yeniden başlatın.

- `--browser`: Flow, Gemini uygulaması, AI Mode ve Notebook araçlarını da açar. Sonra `uv run --locked --extra flow gemini-pro-mcp flow-login` komutunu bir kez çalıştırıp açılan pencerede Google'a giriş yapın.
- `--auto-approve`: ücretli araçlar sormadan çalışır (limitler yine geçerlidir).
- `--dry-run`: hiçbir şeyi değiştirmeden yapılacakları gösterir.

Daha sonra kontrol etmek için:

```bash
uv run --locked --extra flow gemini-pro-mcp doctor --flow
```

Medya araçları (`video_generate`, `image_generate`) için [Google AI Studio](https://aistudio.google.com/apikey)'dan bir API anahtarı gerekir. Onu `~/.config/gemini-pro-mcp/.env` dosyasına `GEMINI_API_KEY=...` olarak yazın.

## Daha fazlası

Tüm araçlar, fiyatlar, ayarlar ve Flow bölümü [İngilizce README](../README.md)'de. Katkı vermek isterseniz [CONTRIBUTING.md](../CONTRIBUTING.md)'ye ve [`good first issue`](https://github.com/Muzaqil555/gemini-pro-mcp/labels/good%20first%20issue) etiketli issue'lara bakın. Sorular için [Discussions](https://github.com/Muzaqil555/gemini-pro-mcp/discussions) açık.

Bu, [Muzaqil555/gemini-pro-mcp](https://github.com/Muzaqil555/gemini-pro-mcp) projesinin fork'u olan bağımsız, açık kaynaklı bir projedir; Google veya Anthropic ile bağlantısı yoktur. Flow araçları Google'ın web sitesini otomatikleştirir; bu, Google'ın kullanım koşullarıyla çelişebilir. Kullanım riski size aittir. Lisans: [MIT](../LICENSE).
