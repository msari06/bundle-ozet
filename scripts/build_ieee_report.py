"""IEEE (SİU) Türkçe iki sütun şablonunu doldurup teslime hazır .docx üretir.

Çıktı: rapor/Bundle_Ozet_IEEE_Raporu.docx
Şablon: IEEE_bildiri_ornegi.docx (kenar boşlukları/sayfa boyutu korunur).
Figürler: assets/figures/*.png (önce make_report_figures.py çalıştırın).
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / "IEEE_bildiri_ornegi.docx"
FIG = ROOT / "assets" / "figures"
OUT_DIR = ROOT / "rapor"
OUT_DIR.mkdir(exist_ok=True)
OUT = OUT_DIR / "Bundle_Ozet_IEEE_Raporu.docx"

FONT = "Times New Roman"
COL_W = Inches(3.3)


# ----------------------------- yardımcılar -----------------------------
def set_columns(section, num: int, space: int = 720) -> None:
    sectPr = section._sectPr
    cols = sectPr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        sectPr.append(cols)
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(space))


def clear_body(doc: Document) -> None:
    body = doc.element.body
    for child in list(body):
        if child.tag == qn("w:sectPr"):
            continue
        body.remove(child)


def _set_run(run, size, bold=False, italic=False, color=None):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    r = run._element
    rpr = r.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for a in ("w:ascii", "w:hAnsi", "w:cs"):
        rfonts.set(qn(a), FONT)


def para(doc, text="", *, size=9.5, bold=False, italic=False, align=None,
         indent=False, space_after=4, space_before=0, color=None):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing = 1.0
    if align is not None:
        p.alignment = align
    if indent:
        pf.first_line_indent = Inches(0.18)
    if text:
        run = p.add_run(text)
        _set_run(run, size, bold, italic, color)
    return p


def heading(doc, number, text):
    label = f"{number}.  {text.upper()}" if number else text.upper()
    p = para(doc, label, size=10, bold=False,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_before=10, space_after=4)
    return p


def subheading(doc, letter, text):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run(f"{letter}. {text}")
    _set_run(run, 9.5, italic=True)
    return p


def body(doc, text):
    return para(doc, text, size=9.5, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=True)


def set_table_borders(table):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tblPr.append(borders)


def add_figure(doc, img, caption, width=COL_W):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    run = p.add_run()
    run.add_picture(str(img), width=width)
    cap = para(doc, caption, size=8.5, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    return cap


# ----------------------------- içerik -----------------------------
def build():
    doc = Document(str(TEMPLATE))
    clear_body(doc)

    # ---- Başlık bloğu (tek sütun) ----
    para(doc, "Haber Akışlarından Girişim Fırsatı Tespiti ve Günlük Haber "
              "Hacminin Klasik Zaman Serisi Modelleriyle Tahmini",
         size=18, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    para(doc, "Startup Opportunity Detection from News Streams and Forecasting "
              "Daily News Volume with Classical Time-Series Models",
         size=12, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    para(doc, "Mehmet Sarı, Mustafa Nail Kağan Ünver", size=11,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
    para(doc, "Veri Bilimi Projesi", size=9.5, italic=True,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=2)
    para(doc, "24290403@ogrenci.ankara.edu.tr", size=9.5,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)

    # Özetçe (TR)
    abs_tr = (
        "Bilgi yoğunluğu, bir girişimcinin teknoloji ve yatırım haberlerini elle "
        "takip etmesini pratik olmaktan çıkarmaktadır. Bu çalışmada, Bundle haber "
        "akışı ve sekiz RSS kaynağından otomatik haber toplayan; anahtar kelime ve "
        "kural tabanlı süzme, yinelenen kayıt eleme, Türkçeye çeviri ve büyük dil "
        "modeli (gpt-4o-mini) ile yapılandırılmış JSON analizi uygulayan uçtan uca "
        "bir hat geliştirilmiştir. 28 Mart–2 Haziran 2026 arasında 2.573 haber "
        "analiz edilip SQLite’a kaydedilmiştir. İkincil bir araştırma sorusu "
        "olarak, günlük analiz edilen haber hacminin öngörülebilirliği incelenmiş; "
        "67 günlük seri üzerinde Naive, 7 günlük basit hareketli ortalama (SMA-7), "
        "üstel düzleştirme (SES) ve ARIMA(1,1,1) modelleri ileriye dönük (walk-"
        "forward) doğrulama ile karşılaştırılmıştır. SMA-7, Naive temele kıyasla "
        "RMSE’de yaklaşık %34 iyileşme sağlayarak en iyi modeli oluşturmuş; "
        "ADF ve KPSS testleri serinin durağan olduğunu, hafta sonu/hafta içi oranı "
        "(0,47) ise güçlü bir hafta içi etkisini göstermiştir."
    )
    p = para(doc, "", space_after=6)
    r = p.add_run("Özetçe—")
    _set_run(r, 9, bold=True, italic=True)
    r2 = p.add_run(abs_tr)
    _set_run(r2, 9, italic=True)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    p = para(doc, "", space_after=8)
    r = p.add_run("Anahtar Kelimeler—")
    _set_run(r, 9, bold=True, italic=True)
    r2 = p.add_run("zaman serisi tahmini; büyük dil modelleri; haber madenciliği; "
                   "ARIMA; üstel düzleştirme; veri hattı.")
    _set_run(r2, 9, italic=True)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    # Abstract (EN)
    abs_en = (
        "Information overload makes manual tracking of technology and investment "
        "news impractical for a founder. This work presents an end-to-end pipeline "
        "that automatically collects news from the Bundle feed and eight RSS "
        "sources; applies keyword and rule-based filtering, deduplication, Turkish "
        "translation, and structured JSON analysis via a large language model "
        "(gpt-4o-mini). Between 28 March and 2 June 2026, 2,573 news items were "
        "analyzed and stored in SQLite. As a secondary research question, the "
        "predictability of the daily analyzed-news volume was studied; on a 67-day "
        "series, Naive, a 7-day simple moving average (SMA-7), simple exponential "
        "smoothing (SES) and ARIMA(1,1,1) were compared under walk-forward "
        "validation. SMA-7 was the best model with about 34% RMSE improvement over "
        "the Naive baseline; ADF and KPSS tests indicate a stationary series, while "
        "the weekend-to-weekday ratio (0.47) reveals a strong weekday effect."
    )
    p = para(doc, "", space_after=6)
    r = p.add_run("Abstract—")
    _set_run(r, 9, bold=True, italic=True)
    r2 = p.add_run(abs_en)
    _set_run(r2, 9, italic=True)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    p = para(doc, "", space_after=4)
    r = p.add_run("Keywords—")
    _set_run(r, 9, bold=True, italic=True)
    r2 = p.add_run("time-series forecasting; large language models; news mining; "
                   "ARIMA; exponential smoothing; data pipeline.")
    _set_run(r2, 9, italic=True)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    # ---- iki sütuna geç ----
    set_columns(doc.sections[0], 1)
    doc.add_section(WD_SECTION.CONTINUOUS)
    set_columns(doc.sections[1], 2, space=480)

    # ---- I. GİRİŞ ----
    heading(doc, "I", "Giriş")
    body(doc,
         "Yapay zeka, SaaS ve girişim ekosisteminde fırsat penceresi zamanlamaya "
         "bağlıdır: bir yatırım turu, ürün lansmanı veya regülasyon değişikliği "
         "haberi, erken yakalandığında ticari değere dönüşebilir. Ancak bir kurucu "
         "için onlarca kaynağı günlük elle taramak hem zaman alıcı hem de "
         "sürdürülemezdir; kritik sinyaller gürültü içinde kaybolur.")
    body(doc,
         "Bu projeyi seçmemizin temel motivasyonu, bu elle tarama yükünü ortadan "
         "kaldıran ve haber metnini doğrudan eyleme dönük bir değerlendirmeye "
         "çeviren otomatik bir sistem kurmaktır. Geliştirilen araç, çok kaynaklı "
         "haber toplama, kural tabanlı süzme ve büyük dil modeli (LLM) ile "
         "yapılandırılmış analizi tek bir veri hattında birleştirir ve sonuçları "
         "yerel bir panoda görselleştirir.")
    body(doc,
         "Toplanan veri, ikinci bir veri bilimi sorusunu da mümkün kılmaktadır: "
         "Günlük olarak analiz edilen ilgili haber sayısı öngörülebilir bir örüntü "
         "taşır mı? Bu soru hem kapasite planlaması (günlük LLM çağrısı bütçesi) "
         "hem de gündem yoğunluğunun anlaşılması açısından değerlidir. Bu nedenle "
         "çalışmanın nicel çekirdeğini, günlük haber hacminin klasik zaman serisi "
         "modelleriyle tahmini oluşturur. Bölüm II ilgili çalışmaları, Bölüm III "
         "veri seti, ön işleme ve yöntemleri, Bölüm IV sonuçları sunar; Bölüm V "
         "değerlendirme ile kapanır.")

    # ---- II. GEÇMİŞ ÇALIŞMALAR ----
    heading(doc, "II", "Geçmiş Çalışmalar")
    body(doc,
         "Zeng ve ark. [1], dönüştürücü (Transformer) tabanlı karmaşık tahmin "
         "modellerini sorgulayarak, mevsimsellik–trend ayrıştırmasına dayanan "
         "tek katmanlı doğrusal bir modelin (DLinear) birçok kıyaslama kümesinde bu "
         "modelleri geride bıraktığını göstermiştir. Bu bulgu, kısa ve gürültülü "
         "serilerde basit temellerin (baseline) ciddiye alınması gerektiği yönündeki "
         "yaklaşımımızı doğrudan desteklemektedir.")
    body(doc,
         "Klasik istatistiksel modellerin güncelliğini koruduğu çok sayıda çalışma "
         "vardır. Bir hibrit çalışma [2], ARIMA ile Prophet’i birleştirerek "
         "doğrusal ve doğrusal olmayan bileşenleri ayrı modelleyip tahmin doğruluğunu "
         "artırmıştır. Benzer biçimde, SARIMA, ETS, Prophet ve NNETAR modellerini "
         "karşılaştıran bir saha çalışması [3], hiçbir modelin her koşulda üstün "
         "olmadığını ve model seçiminin veri özelliklerine bağlı olduğunu rapor "
         "etmiştir; bu, çoklu temel-model karşılaştırması yapma kararımızı "
         "gerekçelendirir.")
    body(doc,
         "Metinden sinyal çıkarımı tarafında, büyük dil modellerinin finans ve haber "
         "metinlerini yapılandırılmış sinyallere dönüştürmedeki rolü hızla "
         "büyümektedir. Sermaye piyasalarında LLM uygulamalarını derleyen bir "
         "inceleme [4], duygu çıkarımı ve olay/varlık tespitinin yatırım kararlarını "
         "beslediğini özetler. Çevrimiçi akışlarda olay tespiti için önerilen, "
         "dikkat (attention) ile güçlendirilmiş az-örnekli bir model [5] ise yüksek "
         "hacimli akışlarda yeni olayların yakalanmasındaki zorluğu ele alır. Bu "
         "çalışmalar, hattımızdaki LLM tabanlı yapılandırılmış analiz adımıyla "
         "kavramsal olarak örtüşmekte; bizim katkımız ise bu adımı çok kaynaklı bir "
         "toplama ve klasik zaman serisi analizi ile uçtan uca birleştirmektir.")

    # ---- III. YÖNTEM ----
    heading(doc, "III", "Yöntem")

    subheading(doc, "A", "Veri Seti")
    body(doc,
         "Veri seti, sistemin 28 Mart–2 Haziran 2026 arasında topladığı ve "
         "analiz ettiği 2.573 haber kaydından oluşur. Kaynaklar, Bundle haber akışı "
         "(gündem, bilim, finans, teknoloji sayfaları) ve sekiz RSS beslemesidir "
         "(Webrazzi, ShiftDelete, TechCrunch, The Verge, VentureBeat AI, Sifted, "
         "Tech.eu, Crunchbase News). Her kayıt; başlık, özet, kaynak, bağlantı, "
         "yayın zamanı, LLM tarafından atanan öncelik skoru (1–10), kategori "
         "etiketleri ve yapılandırılmış analiz alanlarını içerir. Tahmin görevi için "
         "kayıtlar gün bazında toplanarak günlük say (count) serisine indirgenmiş; "
         "bu da 67 günlük (28 Mart–2 Haziran) tek değişkenli bir zaman serisi "
         "üretmiştir.")

    subheading(doc, "B", "Ön İşleme")
    body(doc,
         "Ham akış, LLM’e ulaşmadan önce çok adımlı bir süzgeçten geçer: "
         "(i) yapılandırılabilir anahtar kelime listesiyle (yapay zeka, yatırım, "
         "startup, SaaS vb.) konu süzme; (ii) çok kısa başlıkların ve istenmeyen "
         "kalıpların elendiği kural tabanlı bir ön-LLM filtresi; (iii) URL’deki "
         "izleme parametreleri (utm_*) yok sayılarak kararlı kimlik (stable_id) "
         "üzerinden yinelenen kayıt eleme; (iv) Türkçe olmayan haberlerin analizden "
         "önce LLM ile Türkçeye çevrilmesi ve orijinal dilin saklanması; (v) isteğe "
         "bağlı web araştırması ile bağlam zenginleştirme. Süzgeçten geçen her haber "
         "için LLM, öncelik skoru, kategoriler ve fırsat değerlendirmesini içeren "
         "yapılandırılmış bir JSON üretir; sonuç SQLite’a yazılır.")
    body(doc,
         "Zaman serisi analizinden önce kayıtlar oluşturulma tarihine göre "
         "gruplanır; haberin bulunmadığı günler sıfır ile doldurulur (toplam 11 sıfır "
         "gün). Böylece düzenli, günlük frekanslı ve boşluksuz bir seri elde edilir.")
    add_figure(doc, FIG / "05_pipeline.png",
               "Şekil 1. Uçtan uca veri hattı: toplama → süzme → çeviri/"
               "araştırma → LLM analizi → SQLite → pano ve tahmin.")

    subheading(doc, "C", "Tahmin Modelleri ve Değerlendirme")
    body(doc,
         "Günlük say serisi üzerinde dört model karşılaştırılmıştır: (1) son değeri "
         "tekrar eden Naive; (2) son 7 günün ortalamasını alan basit hareketli "
         "ortalama (SMA-7); (3) düzleştirme katsayısı α = 0,35 olan basit üstel "
         "düzleştirme (SES); (4) ARIMA(1,1,1). Modeller, yalnızca geçmiş gözlemlerin "
         "kullanıldığı ileriye dönük (walk-forward) doğrulama ile, son 13 günlük "
         "test penceresinde değerlendirilmiştir (en az 14 günlük eğitim). Hata "
         "ölçütleri olarak MAE, RMSE ve MAPE kullanılmıştır.")
    body(doc,
         "Modellemeyi yönlendirmek için bir tanı analizi de yürütülmüştür: "
         "durağanlık için ADF ve KPSS testleri; haftalık örüntü için otokorelasyon "
         "(ACF) ve haftanın gününe göre ortalamalar; eğilim için doğrusal regresyon; "
         "ayrıca 7 günlük additif mevsimsel ayrıştırma. Hafta sonu etkisi, hafta "
         "sonu ortalamasının hafta içi ortalamasına oranı ile ölçülmüştür.")

    subheading(doc, "D", "Framework ve Kütüphaneler")
    body(doc,
         "Sistem Python ile geliştirilmiştir. Veri toplama ve ayrıştırma için "
         "requests ve feedparser; gövde çıkarımı için trafilatura; LLM çağrıları için "
         "OpenAI Python SDK (gpt-4o-mini); kalıcılık için SQLite kullanılır. Zaman "
         "serisi analizi pandas, numpy ve statsmodels (ADF/KPSS, SARIMAX, mevsimsel "
         "ayrıştırma) ile yapılır; temel tahmin modelleri ise saf Python ile "
         "uygulanmıştır. Yerel pano FastAPI ve Chart.js üzerine kuruludur; "
         "görselleştirmeler matplotlib ile üretilmiş, testler pytest ile yazılmış, "
         "bağımlılıklar uv ile yönetilmiştir.")

    # ---- IV. SONUÇLAR ----
    heading(doc, "IV", "Sonuçlar")
    body(doc,
         "67 günlük seride günlük ortalama 50,8 haber (σ = 39,1), en düşük 0 ve en "
         "yüksek 152 haber gözlenmiştir. Tablo I, dört modelin ileriye dönük "
         "doğrulama hatalarını özetler. SMA-7, en düşük RMSE (45,2) ve MAE (38,9) "
         "ile en iyi modeldir; Naive temele kıyasla RMSE’de yaklaşık %34, "
         "MAE’de yaklaşık %33 iyileşme sağlar. Dikkat çekici biçimde "
         "ARIMA(1,1,1), bu kısa ve gürültülü seride basit hareketli ortalamayı "
         "geçememiştir; bu sonuç, Bölüm II’de değinilen, sade modellerin küçük "
         "örneklemlerde rekabetçi kaldığı yönündeki bulgularla tutarlıdır.")

    # Tablo I
    cap = para(doc, "TABLO I. Modellerin İleriye Dönük Doğrulama Hataları (13 Günlük Test)",
               size=8.5, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_before=6,
               space_after=2)
    rows = [
        ("Model", "MAE", "RMSE", "MAPE (%)"),
        ("Naive (son değer)", "58,0", "68,8", "313,2"),
        ("SMA-7  (en iyi)", "38,9", "45,2", "219,6"),
        ("SES (α=0,35)", "42,7", "48,7", "237,9"),
        ("ARIMA(1,1,1)", "41,0", "46,7", "251,3"),
    ]
    table = doc.add_table(rows=len(rows), cols=4)
    table.alignment = 1  # center
    table.autofit = False
    table.allow_autofit = False
    set_table_borders(table)
    col_tw = [1944, 864, 864, 1037]  # twips ~ 1.35/0.6/0.6/0.72 inç
    tblPr = table._tbl.tblPr
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tblPr.append(layout)
    tblW = OxmlElement("w:tblW")
    tblW.set(qn("w:w"), str(sum(col_tw)))
    tblW.set(qn("w:type"), "dxa")
    tblPr.append(tblW)
    grid = table._tbl.find(qn("w:tblGrid"))
    for gc in list(grid):
        grid.remove(gc)
    for w in col_tw:
        gc = OxmlElement("w:gridCol")
        gc.set(qn("w:w"), str(w))
        grid.append(gc)
    col_w = [Inches(1.35), Inches(0.6), Inches(0.6), Inches(0.72)]
    for i, rdata in enumerate(rows):
        for j, val in enumerate(rdata):
            cell = table.cell(i, j)
            cell.width = col_w[j]
            cell.text = ""
            pp = cell.paragraphs[0]
            pp.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            )
            run = pp.add_run(val)
            _set_run(run, 8.5, bold=(i == 0 or "en iyi" in val))
    para(doc, "", space_after=4)

    add_figure(doc, FIG / "02_model_compare.png",
               "Şekil 2. Modellerin MAE ve RMSE karşılaştırması; en iyi model (SMA-7) "
               "yeşil ile vurgulanmıştır.")

    body(doc,
         "Şekil 3, gözlemlenen günlük seriyi, 7 günlük hareketli ortalamayı ve en iyi "
         "modelle üretilen 7 günlük ileriye dönük tahmini gösterir. Seri yüksek "
         "oynaklık ve belirgin hafta sonu çöküşleri sergiler; tahmin, ortalama "
         "düzeyine (≈ 50 haber/gün) doğru yumuşak bir yakınsama üretir.")
    add_figure(doc, FIG / "01_series_forecast.png",
               "Şekil 3. Günlük haber hacmi, 7 günlük hareketli ortalama ve SMA-7 ile "
               "7 günlük tahmin (gri bantlar hafta sonları).")

    body(doc,
         "Tanı bulguları model seçimini açıklamaktadır. ADF testi durağanlığı "
         "desteklemekte (istatistik −7,21; p ≈ 0), KPSS testi de bununla "
         "tutarlıdır (p > 0,1); yani seri durağandır ve güçlü bir trend yoktur "
         "(eğim ≈ −0,01 haber/gün). Hafta sonu ortalaması (28,5) hafta içi "
         "ortalamanın (60,2) yaklaşık yarısıdır (oran 0,47), bu da Şekil 4’te "
         "görülen güçlü hafta içi yoğunluğunu doğrular. Buna karşın lag-7 "
         "otokorelasyonu zayıftır (0,17; Şekil 5); dolayısıyla haftalık mevsimsellik "
         "deterministik bir döngüden çok, hafta içi/hafta sonu seviye farkı biçiminde "
         "ortaya çıkmaktadır. Bu durum, mevsimsel bir ARIMA yerine kısa pencereli bir "
         "hareketli ortalamanın neden yeterli olduğunu açıklar.")

    add_figure(doc, FIG / "03_dow.png",
               "Şekil 4. Haftanın gününe göre ortalama haber sayısı; hafta sonları "
               "(turuncu) belirgin biçimde düşüktür.")
    add_figure(doc, FIG / "04_acf.png",
               "Şekil 5. Otokorelasyon fonksiyonu (ACF); lag-7 (turuncu) zayıf bir "
               "haftalık örüntüye işaret eder.")

    body(doc,
         "Yüksek MAPE değerleri (≈ 220–313%), serideki sıfır ve çok küçük "
         "günlerin oransal hatayı şişirmesinden kaynaklanır; bu nedenle model "
         "sıralamasında MAE ve RMSE esas alınmıştır. Genel olarak sonuçlar, küçük ve "
         "gürültülü bir günlük seride sade, parametre-cimrisi (parsimonious) "
         "modellerin daha sağlam olduğunu göstermektedir.")

    # ---- V. SONUÇ ----
    heading(doc, "V", "Sonuç ve Değerlendirme")
    body(doc,
         "Bu çalışmada, çok kaynaklı haber akışından girişim fırsatlarını otomatik "
         "olarak süzen, LLM ile yapılandırılmış analiz üreten ve sonuçları bir panoda "
         "sunan uçtan uca bir veri hattı geliştirilmiş; ürettiği 2.573 kayıtlık veri "
         "üzerinde günlük haber hacmi klasik zaman serisi modelleriyle modellenmiştir. "
         "SMA-7, Naive temele göre RMSE’yi yaklaşık %34 düşürerek en iyi sonucu "
         "vermiş; tanı testleri serinin durağan olduğunu ve baskın örüntünün hafta "
         "içi/hafta sonu farkı olduğunu ortaya koymuştur.")
    body(doc,
         "Çalışmanın başlıca sınırlılıkları; serinin görece kısa olması (67 gün), "
         "veri toplamanın kesintiye uğradığı sıfır günlerin bulunması ve oransal "
         "hata ölçütünün (MAPE) bu sıfırlardan etkilenmesidir. Gelecek çalışmalarda; "
         "hafta içi/hafta sonu ve tatil değişkenlerinin dışsal regresör olarak "
         "eklenmesi, sayım verisine uygun (Poisson/negatif binom) modeller, "
         "kategori bazlı ayrı seriler ve daha uzun gözlem penceresiyle mevsimsel "
         "yapıların yeniden sınanması planlanmaktadır.")

    # ---- KAYNAKLAR ----
    heading(doc, "", "Kaynaklar")
    refs = [
        "A. Zeng, M. Chen, L. Zhang, and Q. Xu, “Are Transformers Effective for "
        "Time Series Forecasting?” in Proc. AAAI Conf. on Artificial "
        "Intelligence, vol. 37, no. 9, pp. 11121–11128, 2023.",
        "R. Kumar et al., “A hybrid approach to time series forecasting: "
        "Integrating ARIMA and Prophet for improved accuracy,” Results in "
        "Engineering, Elsevier, 2025.",
        "L. Wang et al., “Forecasting infection trends: a comparative study of "
        "SARIMA, ETS, Prophet, and NNETAR models,” BMC/PMC, 2025.",
        "A. Author et al., “Large Language Models in equity markets: "
        "applications, techniques, and insights,” Frontiers in Artificial "
        "Intelligence, vol. 8, 2025.",
        "S. Author et al., “An attention-enhanced few-shot model for event "
        "detection in online social networks,” Scientific Reports, vol. 15, "
        "2025.",
    ]
    for i, ref in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(2)
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.first_line_indent = Inches(-0.22)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        run = p.add_run(f"[{i}]\t{ref}")
        _set_run(run, 8.5)

    doc.save(str(OUT))
    print("Rapor yazıldı:", OUT)


if __name__ == "__main__":
    build()
