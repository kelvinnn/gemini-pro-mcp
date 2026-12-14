# gemini-pro-mcp (gücləndirilmiş fork)

[English](../README.md) · [Türkçe](README.tr.md) · [Русский](README.ru.md) · **Azərbaycanca**

## Gücləndirilmiş fork

Bu, Muzaqil Hesenli-nin [Muzaqil555/gemini-pro-mcp](https://github.com/Muzaqil555/gemini-pro-mcp) layihəsinin (MIT lisenziyası) fork-udur. Bütün imkanlar orijinal müəllifin əməyidir və saxlanılıb; bu fork onlara təhlükəsizlik tədbirləri əlavə edir. PyPI-da dərc olunmur: bu reponun yoxladığınız bir commit-indən quraşdırın.

**Bu fork niyə var.** Orijinal v0.1.8 versiyasının təhlükəsizlik yoxlaması zərərli kod tapmadı və server yalnız Google serverləri ilə əlaqə saxlayır. Amma serverin istifadəçinin xəbəri olmadan məlumat göndərə, pul xərcləyə və ya faylları dəyişə biləcəyi altı yer tapıldı:

1. `flow_make_video` `GEMINI_PRO_AUTO_APPROVE` ayarına baxmadan Flow kreditlərinin xərclənməsini özü təsdiqləyirdi.
2. `agy.py` hər çağırışın yalnız oxuma (plan) rejimində işlədiyini desə də, `gemini_code` Antigravity CLI-ni birbaşa qovluğunuzda `accept-edits` rejimində işə salırdı.
3. Fayllar və qovluqlar filtrsiz göndərilirdi, ona görə `.env` faylları və gizli açarlar Google-a gedə bilərdi.
4. Plaginin skill-i və əmrləri agentə lokal faylları və söhbət kontekstini soruşmadan Gemini-yə göndərməyi deyirdi.
5. Brauzer alətləri Google-a daxil olunmuş profil ilə Chrome-u 127.0.0.1-də `--remote-debugging-port` ilə açırdı; Chrome işlədiyi müddətdə kompüterdəki istənilən proqram bu hesabı idarə edə bilərdi.
6. `uvx gemini-pro-mcp` quraşdırması versiyaya sabitlənməmişdi, `uvx --from git+...` isə `uv.lock` faylını nəzərə almır.

Alətləri silmək əvəzinə bütün imkanları saxlayıb təhlükəsizlik tədbirləri əlavə etmək qərara alındı: alətlər faydalıdır, problemlər isə razılıq, xərc və təcridlə bağlı idi. Orijinal kodun qalan hissəsinə toxunulmayıb ki, yeniləmələri yoxlayıb köçürmək mümkün olsun. Fork açıqdır ki, onu quraşdıran hər kəs dəyişiklikləri oxuyub yoxlaya bilsin.

**Nə əlavə olunub:** Google-a gedən hər şey üçün gizli məlumat filtri (`.env*`, açarlar, `credentials*`, `.gitignore`-un əhatə etdiyi fayllar); `GEMINI_PRO_ALLOWED_ROOTS` ilə qovluq məhdudiyyəti; məzmunu yazmayan lokal göndərmə jurnalı; `gemini_code` yalnız təmiz git reposunda, yeni `git worktree`-də işləyir və diff qaytarır; hər Flow kredit xərci üçün təsdiq, çağırış və gün üzrə limitlər (Flow və ödənişli media alətləri); Jules yalnız plan təsdiqi ilə və yalnız `GEMINI_PRO_JULES_REPOS`-dakı repolar üçün; Chrome debug portu olmadan pipe üzərindən işləyir, yalnız Google AI saytlarını açır, hesab və ödəniş səhifələri bloklanıb; agent fayl göndərməzdən əvvəl soruşur; quraşdırma `uv.lock` ilə sabit commit-dən aparılır.

Ayarlar, Claude Code üçün `permissions.ask` qaydaları və qalan risklər [ingiliscə README-nin "Hardened fork" bölməsindədir](../README.md#hardened-fork). Qısaca: brauzer alətləri Google-un veb tətbiqlərini avtomatlaşdırır və Google buna etiraz edə bilər, ona görə ayrıca Google hesabından istifadə edin; göndərməyi seçdiyiniz hər şey yenə Google-a gedir.

**Google AI Pro abunəliyiniz Claude Code, Gemini CLI, Antigravity, Cursor, Codex, Claude Desktop və Windsurf daxilində.** Gemini 4 Argon, Deep Research, Flow videoları, Gemini Notebooks, Jules və artıq ödədiyiniz planın qalan imkanları, 36-ya qədər MCP aləti kimi. Bir əmrlə qurulur.

Agentə bunu göndərin:

> https://github.com/kelvinnn/gemini-pro-mcp layihəsini <commit> commit-inə sabitlənmiş nüsxədən, INSTALL.md-yə uyğun olaraq bura quraşdır.

İlk kod icmalı üçün `agy` ilə Google AI Pro və ya Ultra hesabınıza daxil olun və agentə bunu göndərin:

> Gemini-dən soruş: Python-da qiymət yoxlamasını `if price is None` yerinə `if not price` yazsam, qiyməti 0 olan sifarişə nə olacaq? Bu hal üçün bir test göstər.

Gözlənilən nəticə: yeni şərt pulsuz sifarişi rədd edir. Test sıfır qiymətin qəbul olunduğunu yoxlamalıdır.

[Klientiniz üçün quraşdırma əmri və 30 saniyəlik kod icmalı demosu](../README.md#try-it-in-your-coding-agent)

<p align="center"><img src="demo.gif" alt="Demo: Claude Code-da bir cümlə Bakıda bir gün haqqında 2 dəqiqəlik videoya çevrilir; video Google Flow-da, AI Pro planının kreditləri ilə hazırlanır" width="720"></p>

<p align="center"><img src="demo.svg" alt="Demo: doctor quraşdırmanı yoxlayır, Claude Gemini-dən kod yoxlaması istəyir və Flow kreditlərini oxuyur" width="900"></p>

```bash
git clone https://github.com/kelvinnn/gemini-pro-mcp
cd gemini-pro-mcp
git checkout <commit>
uv sync --locked --extra flow
uv run --locked gemini-pro-mcp setup
```

Klienti yenidən başladın və ondan `google_pro_benefits` alətini çağırıb lokal faylı hansı alətlə yoxlaya biləcəyinizi soruşun. Bu ilk sınaq internet və API açarı tələb etmir. Sonra `agy` ilə hesabınıza daxil olub Gemini-dən bir fayl haqqında ikinci rəy alın.

Faydalı olsa, bir ⭐ digər AI Pro istifadəçilərinin onu tapmasına kömək edir.

## Niyə

- **Gemini üçün əlavə hesab yoxdur.** `gemini_ask`, `gemini_research` və `gemini_code` Antigravity CLI vasitəsilə AI Pro planınızın limitləri ilə işləyir, ödənişli API açarı ilə yox.
- **Təkcə çat yox, bütün plan.** Deep Research, Google Flow (istənilən uzunluqda video və bütün Flow alətləri), Gemini Notebooks (Audio Overview, test, slaydlar), AI Mode, Jules və Gemini tətbiqi.
- **Kod agentiniz üçün ikinci beyin.** Claude və ya Codex sessiyadan çıxmadan Gemini-dən kod yoxlaması, mənbəli veb araşdırma və ya tapşırıq istəyə bilər.
- **Bir əmrlə qurulur, bir əmrlə yoxlanılır.** `setup` serveri tapdığı bütün klientlərə əlavə edir. `doctor` nəyin işlədiyini göstərir və işləməyəni necə düzəltməyi deyir.
- **Standart olaraq təhlükəsiz.** Gemini faylları sandbox-da oxuyur və `gemini_code` çağırılmasa heç nəyi dəyişmir, o da yalnız yeni `git worktree`-də dəyişiklik edir. Hər xərc əvvəlcə icazə soruşur və limitlərlə məhduddur. Pullu çağırışlar əvvəlcə icazə soruşur. Brauzer alətləri siz açana qədər bağlıdır, server Google parolunuzu heç vaxt görmür.

Agentinizdən belə şeylər istəyin:

> *"`src/auth.py` faylına Gemini-dən ikinci rəy al."*
> *"Flutter 3.47-də nəyin dəyişdiyini mənbələrlə araşdır."*
> *"Flow kreditlərimlə tülkünün qarlı meşədəki səyahəti haqqında 2 dəqiqəlik video düzəlt."*
> *"Bu üç PDF-i Gemini Notebook-a qoy və Audio Overview hazırla."*

## Quraşdırma

1. [uv](https://docs.astral.sh/uv/) quraşdırın.
2. Gemini alətləri üçün [Antigravity CLI](https://antigravity.google) quraşdırın, `agy` əmrini bir dəfə işə salın və Google AI Pro hesabınızla daxil olun.
3. Bu əmri işə salın:

```bash
git clone https://github.com/kelvinnn/gemini-pro-mcp
cd gemini-pro-mcp
git checkout <commit>
uv sync --locked --extra flow
uv run --locked gemini-pro-mcp setup
```

`setup` kompüterinizdə Claude Code, Codex, Antigravity CLI və Gemini CLI-ni tapır, serveri hər birinə əlavə edir və nəyin işlədiyini yoxlayır. Sonra klientləri yenidən başladın.

- `--browser`: Flow, Gemini tətbiqi, AI Mode və Notebook alətlərini də açır. Sonra `uv run --locked --extra flow gemini-pro-mcp flow-login` əmrini bir dəfə işə salıb açılan pəncərədə Google-a daxil olun.
- `--auto-approve`: pullu alətlər soruşmadan işləyir (limitlər yenə qüvvədədir).
- `--dry-run`: heç nəyi dəyişmədən nə ediləcəyini göstərir.

Sonradan yoxlamaq üçün:

```bash
uv run --locked --extra flow gemini-pro-mcp doctor --flow
```

Media alətləri (`video_generate`, `image_generate`) üçün [Google AI Studio](https://aistudio.google.com/apikey)-dan API açarı lazımdır. Onu `~/.config/gemini-pro-mcp/.env` faylına `GEMINI_API_KEY=...` kimi yazın.

## Ətraflı

Bütün alətlər, qiymətlər, ayarlar və Flow bölməsi [ingiliscə README](../README.md)-dədir. Töhfə vermək istəyirsinizsə, [CONTRIBUTING.md](../CONTRIBUTING.md)-yə və [`good first issue`](https://github.com/Muzaqil555/gemini-pro-mcp/labels/good%20first%20issue) etiketli issue-lara baxın. Suallar üçün [Discussions](https://github.com/Muzaqil555/gemini-pro-mcp/discussions) açıqdır.

Bu, [Muzaqil555/gemini-pro-mcp](https://github.com/Muzaqil555/gemini-pro-mcp) layihəsinin fork-u olan müstəqil açıq mənbəli layihədir, Google və ya Anthropic ilə əlaqəsi yoxdur. Flow alətləri Google-un saytını avtomatlaşdırır, bu, Google-un qaydaları ilə ziddiyyət təşkil edə bilər. Öz riskinizlə istifadə edin. Lisenziya: [MIT](../LICENSE).
