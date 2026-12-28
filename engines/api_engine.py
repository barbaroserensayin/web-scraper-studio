from typing import List, Dict
import requests

from engines.base import BaseScraper, ScrapeJobConfig, LogCallback, emit_log
from core.parser import parse_html, extract_next_page_url
from core.rate_limiter import human_delay, detect_block, retry_call


class ScraperAPIEngine(BaseScraper):
    ENDPOINT = "https://api.scraperapi.com"

    def scrape(self, config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
        if not config.api_key or not config.api_key.strip():
            emit_log(log_fn, "[ScraperAPI] HATA: Bu motor için geçerli bir ScraperAPI anahtarı girmelisiniz.")
            return []

        all_records: List[Dict[str, str]] = []
        visited_urls = set()
        current_url = config.url.strip()

        for page in range(1, max(1, int(config.max_pages)) + 1):
            if not current_url or current_url in visited_urls:
                break
            visited_urls.add(current_url)

            emit_log(log_fn, f"[ScraperAPI] Sayfa {page}/{config.max_pages} isteniyor (JS={config.render_js}): {current_url}")

            params = {
                "api_key": config.api_key.strip(),
                "url": current_url,
                "render": "true" if config.render_js else "false",
            }

            def _fetch():
                resp = requests.get(self.ENDPOINT, params=params, timeout=max(60, config.timeout))
                resp.raise_for_status()
                return resp

            try:
                response = retry_call(_fetch, max_retries=config.max_retries, log_fn=log_fn)
            except Exception as exc:
                emit_log(log_fn, f"[ScraperAPI] İstek hatası: {exc}")
                break

            blocked, reason = detect_block(response.status_code, response.text)
            if blocked:
                emit_log(log_fn, f"[ScraperAPI] UYARI: {reason}")

            page_records = parse_html(
                html_content=response.text,
                base_url=current_url,
                filters=config.filters,
                item_selector=config.item_selector,
                item_selector_type=config.item_selector_type,
            )
            all_records.extend(page_records)
            emit_log(log_fn, f"[ScraperAPI] Sayfa {page}: {len(page_records)} kayıt çekildi (Toplam: {len(all_records)}).")

            if page < config.max_pages and config.pagination_selector:
                next_url = extract_next_page_url(response.text, current_url, config.pagination_selector)
                if not next_url:
                    emit_log(log_fn, "[ScraperAPI] Sonraki sayfa bağlantısı bulunamadı.")
                    break
                current_url = next_url
                human_delay(config.delay_min, config.delay_max, log_fn=log_fn)
            else:
                break

        return all_records
