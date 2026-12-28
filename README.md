# Web Scraper Studio

Çoklu motor destekli (Requests+BeautifulSoup, Scrapy, Playwright, Selenium, ScraperAPI), favori şablonlu ve filtre tabanlı web kazıma uygulaması.

## Özellikler
- **4 Scraping Ekolü:** Statik, yüksek hızlı, JS/dinamik tarayıcı otomasyonu ve hazır API desteği
- **Favori Siteler (SQLite):** URL, motor ve veri filtrelerini kaydetme / tek tıkla geri yükleme
- **Esnek Ayrıştırma & Temizleme:** CSS / XPath seçicileri, sayı/para birimi ve metin temizleme
- **Sayfalama & Hız Sınırlama:** Otomatik sonraki sayfa takibi, rastgele bekleme, retry ve CAPTCHA tespiti
- **Dışa Aktarma:** Excel (`.xlsx`), CSV, JSON ve doğrudan MySQL aktarımı

## Çalıştırma (Kaynak Koddan)
```bash
pip install -r requirements.txt
python launcher.py
