from typing import List, Dict
import requests

from engines.base import BaseScraper, ScrapeJobConfig, LogCallback, emit_log
from core.parser import parse_html, extract_next_page_url
from core.rate_limiter import get_random_headers, human_delay, detect_block, retry_call


class BS4Engine(BaseScraper):
    def scrape(self, config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
        session = requests.Session()
        all_records: List[Dict[str, str]] = []
        visited_urls = set()
        current_url = config.url.strip()

        for page in range(1, max(1, int(config.max_pages)) + 1):
            if not current_url or current_url in visited_urls:
                break
            visited_urls.add(current_url)

            emit_log(log_fn, f"[BS4] Sayfa {page}/{config.max_pages} indiriliyor: {current_url}")

            def _fetch():
                resp = session.get(
                    current_url,
                    headers=get_random_headers(),
                    timeout=config.timeout,
                )
                # 403 bot engelinde retry döngüsüne girmeden doğrudan detect_block'a geçir
                if resp.status_code in (403, 429, 503):
                    return resp
                resp.raise_for_status()
                return resp

            try:
                response = retry_call(_fetch, max_retries=config.max_retries, log_fn=log_fn)
            except Exception as exc:
                emit_log(log_fn, f"[BS4] Hata - sayfa atlandı: {exc}")
                break

            blocked, reason = detect_block(response.status_code, response.text)
            if blocked:
                emit_log(log_fn, f"[BS4] UYARI: {reason} (Playwright Stealth veya ScraperAPI önerilir.)")
                break

            page_records = parse_html(
                html_content=response.text,
                base_url=response.url,
                filters=config.filters,
                item_selector=config.item_selector,
                item_selector_type=config.item_selector_type,
            )
            all_records.extend(page_records)
            emit_log(log_fn, f"[BS4] Sayfa {page}: {len(page_records)} kayıt çekildi (Toplam: {len(all_records)}).")

            if page < config.max_pages and config.pagination_selector:
                next_url = extract_next_page_url(response.text, response.url, config.pagination_selector)
                if not next_url:
                    emit_log(log_fn, "[BS4] Sonraki sayfa bağlantısı bulunamadı, tarama tamamlandı.")
                    break
                current_url = next_url
                human_delay(config.delay_min, config.delay_max, log_fn=log_fn)
            else:
                break

        return all_records
