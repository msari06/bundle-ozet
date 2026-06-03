# Bundle özet

[Bundle](https://www.bundle.app) `get-feed` API’si ve isteğe bağlı RSS kaynaklarından haber çeker; yapılandırılabilir anahtar kelimelerle süzer; [system_prompt.md](system_prompt.md) ile tanımlı rolde bir LLM’den yapılandırılmış JSON analizi alır. İsteğe bağlı olarak haber başlığıyla ek web araştırması yapıp bunu AI analizine bağlar. Türkçe olmayan haberler analiz öncesi AI ile Türkçeye çevrilir ve orijinal dil bilgisi ayrıca saklanır. Başarılı her analiz **SQLite**’a yazılır; **yerel detay panosu** (FastAPI + tarayıcı) listede ve `/a/{id}` sayfasında haber kaynağı, özet, detaylı AI değerlendirmesi ve otomatik araştırma kaynaklarını gösterir. Eşik üstü öğeler için `notify-send` ile bildirim gider; gövdede **Detay (pano):** satırında `http://127.0.0.1:PORT/a/{id}` linki yer alır (masaüstü ortamına göre tıklanabilir olmayabilir; o zaman linki tarayıcıya yapıştırın). İsteğe bağlı tkinter popup da vardır.

## Uyarı (ToS ve yük)

Bundle içeriğine `https://www.bundle.app/api/main/get-feed` üzerinden erişilir. İstek sıklığını düşük tutun (`poll_seconds`); [kullanım koşullarını](https://www.bundle.app/tr/kullanim-kosullari) kendiniz değerlendirin. Bu araç resmi bir entegrasyon değildir; API yapısı önceden haber verilmeksizin değişebilir.

Bazı RSS siteleri bot koruması (ör. Cloudflare) veya kısa `User-Agent` nedeniyle **403** dönebilir. Varsayılan yapılandırmada RSS için tarayıcı benzeri `feed_user_agent` kullanılır; tek kaynak hata verse bile diğer RSS kaynakları işlenmeye devam eder. Sorunlu URL’yi `rss.sources` listesinden kaldırın veya erişilebilir bir feed ile değiştirin.

### Daha hızlı / “anlık” hissi

- **`bundle.poll_seconds`**: Bundle yoklama aralığı (ör. 60–120 sn). Çok düşük değerler API ve ToS açısından riskli olabilir.
- **`rss.poll_seconds`**: RSS ayrı aralıkta yoklanır; genelde Bundle’dan daha seyrek tutulabilir.
- **`llm.max_analyses_per_cycle`**: Bir turda kaç haber analiz edilir; patlama anlarında artırmak kuyruğu hızlı eritir, **token maliyetini** artırır.
- **`llm.backlog_resleep_seconds`**: Bu turda `max_analyses_per_cycle` yüzünden kalan haber varsa worker bir sonraki uykuyu en fazla bu süreyle kısaltır (kuyruk birikmesin diye).
- İşlem süresini kısaltmak için (daha hızlı tek haber): `research.enabled: false` veya `translation.quality_mode: balanced`, `fetch_article.enabled: false` (zaten varsayılan) düşünülebilir.

## Kurulum

```bash
cd /path/to/bundle_özet
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
# .env içine OPENAI_API_KEY yazın
```

`dry_run_llm: true` iken API anahtarı gerekmez; sabit örnek analiz ve bildirim akışını deneyebilirsiniz.

## Çalıştırma

Proje kökünden tek script (`.env` varsa otomatik yüklenir):

```bash
./run.sh -v
```

İsteğe bağlı: farklı config için `BUNDLE_OZET_CONFIG=/yol/config.yaml ./run.sh`

Klasik yol:

```bash
source .venv/bin/activate
export OPENAI_API_KEY=...   # systemd kullanmıyorsanız
python -m bundle_ozet -c config.yaml -v
```

Tek tur:

```bash
python -m bundle_ozet -c config.yaml --once
```

LLM anahtarı olmadan denemek:

```bash
python -m bundle_ozet -c config.yaml --once --dry-run
```

## systemd (kullanıcı servisi)

[deploy/bundle-ozet.service.example](deploy/bundle-ozet.service.example) dosyasındaki `WorkingDirectory`, `EnvironmentFile` ve `ExecStart` yollarını kendi makinenize göre düzenleyin, ardından:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/bundle-ozet.service.example ~/.config/systemd/user/bundle-ozet.service
# dosyayı düzenleyin
systemctl --user daemon-reload
systemctl --user enable --now bundle-ozet.service
```

Otomatik kurulum için:

```bash
./scripts/install-linux-app.sh
systemctl --user enable --now bundle-ozet.service
```

Bu script şunları yapar:
- `~/.config/systemd/user/bundle-ozet.service`
- `~/.local/share/applications/bundle-ozet.desktop`
- `~/.local/share/icons/hicolor/512x512/apps/bundle-ozet.png`

Sistemin açılışından sonra da çalışmasını istiyorsanız:

```bash
loginctl enable-linger "$USER"
```

## Linux masaüstü uygulaması

Yerel panoyu masaüstü penceresinde açmak için:

```bash
./scripts/launch-ui.sh
```

veya kurulumdan sonra uygulama menüsünden `Bundle Ozet`.

Uygulama ikonu proje içinde `assets/bundle-ozet-icon.png` olarak tutulur ve kurulum sırasında kullanıcı ikon dizinine kopyalanır.

Davranış:
- Arka planda worker servisi çalışıyorsa mevcut `ui` sunucusuna bağlanır.
- Açık bir pano yoksa aynı veritabanını okuyarak kendi yerel UI sürecini açar.
- `pywebview` varsa native pencere açılır; değilse varsayılan tarayıcıya düşer.

## Detay panosu (`ui`)

Worker ile aynı süreçte, varsayılan olarak `http://127.0.0.1:8743/` adresinde pano açılır ([config.yaml](config.yaml) içindeki `ui` bölümü: `enabled`, `host`, `port`, `page_size`, `public_base_url`, `open_browser_on_start`). Sunucu yalnızca yapılandırılan arayüzde dinler; **dış ağa açmayın**; `GET /export.json` kimlik doğrulaması içermez.

Listede arama (`q`), sayfalama (`page`), kategori (`cat`), global kaynak (`scope=global`), minimum öncelik (`min_priority`), sıralama (`sort=date|priority`), kayıt tarihi aralığı (`from` / `to`, `YYYY-MM-DD`, `created_at` bazlı) ve `GET /health` (kayıt sayısı, günlük LLM sayacı, son çekim hatası) vardır. Pano için: [scripts/open-pano.sh](scripts/open-pano.sh) veya üst menüdeki **Grafikler** / **Girişim Fabrikası** / **durum** linkleri.

**Grafik panosu:** [http://127.0.0.1:8743/dashboard](http://127.0.0.1:8743/dashboard) (aynı adres `/istatistik` ile yönlendirilir). Chart.js ile günlük/haftalık hacim, öncelik histogramı, kategori (halka), kaynak, sinyal türü, tur, coğrafya, şirket/yatırımcı tekrarları, Bundle vs global ve “Yapay zeka” etiketli kayıtların ortalama skor karşılaştırması. Ham veri: `GET /api/stats.json`. İsteğe bağlı yönetici özeti: panodaki **Özet üret** → `POST /api/dashboard-summary` (LLM; `dashboard` ve `llm` yapılandırması). Yerel kullanım dışına açmayın.

**Girişim Fabrikası:** [http://127.0.0.1:8743/girisim-fabrikasi](http://127.0.0.1:8743/girisim-fabrikasi). Seçilen dönemdeki (günlük/haftalık/aylık) haberlerden kategori yoğunluğu çıkarır, iki aşamalı LLM akışıyla önce yeni girişim fırsatları üretir, sonra bu fırsatları pazar/ticari potansiyel açısından analiz eder (`POST /api/startup-factory?period=daily|weekly|monthly`; yapılandırma: `startup_factory`).

### Veri bilimi (Seçenek A — günlük haber sayısı)

- CSV: `uv run python -m bundle_ozet --export-timeseries data/daily_timeseries.csv` veya `scripts/export_timeseries_csv.py`
- Tahmin raporu (JSON): `uv run python -m bundle_ozet --forecast`
- API: `GET /api/forecast.json?horizon=7` (walk-forward MAE/RMSE/MAPE + en iyi modelle 7 gün tahmin)
- Not defterleri: `notebooks/` (`uv sync --extra ds` ile pandas/statsmodels)

### Dışa aktarma ve cron özeti

- JSON: `GET /export.json?limit=100` (isteğe bağlı `q`, `min_priority`, `cat`, `scope`, `from`, `to`) veya worker olmadan `python -m bundle_ozet --export-json /tmp/alerts.json --export-limit 500`.
- Başlık listesi (LLM yok): `python -m bundle_ozet --digest-text` — `digest.list_limit` ile sınır. Haftalık cron örneği: [scripts/digest.sh](scripts/digest.sh) (`0 9 * * MON .../scripts/digest.sh >> ~/bundle-ozet-digest.log`).

## Yapılandırma

- [config.yaml](config.yaml): Bundle sayfaları, RSS, anahtar kelimeler, `pre_llm`, `fetch_article` (`only_when_keywords`: gövde çekimini yalnızca bu kelime eşleşmelerinde sınırlar; tamamen çekmek için `[]`), `research`, `llm` (`provider`: `openai` / `anthropic`, `daily_max_analyses`), `notify` (sessiz saat), `channels` (Slack, Telegram, SMTP; isteğe bağlı `slack_min_priority`, `telegram_min_priority`, `email_min_priority` — `null` ise masaüstü ile aynı eşik), `categories`, `ui`, `dashboard`, `startup_factory`, `founder_context` / `founder_context_file` (LLM system prompt ile birleşir; örnek: [founder_context.example.md](founder_context.example.md)), `digest`. RSS linklerinde `utm_*` vb. sorgu parametreleri `stable_id` tekilleştirmesinde yok sayılır. Daha fazla global haber için `bundle.pages`, `rss.sources` ve `keywords` listesini büyütebilirsiniz; yabancı haberler otomatik Türkçeleştirilir.
- Ortam: `.env` içinde `OPENAI_API_KEY` veya Anthropic kullanımında `ANTHROPIC_API_KEY` ([.env.example](.env.example)).
- Veritabanı: `data_dir` altında `state.sqlite3` (`seen`, `alerts`, `worker_meta`).

## Testler

```bash
pytest -q
```
