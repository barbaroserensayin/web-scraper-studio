import time
from concurrent.futures import ThreadPoolExecutor
from typing import List, Dict

from engines.base import BaseScraper, ScrapeJobConfig, LogCallback, emit_log
from core.parser import parse_html, extract_next_page_url
from core.rate_limiter import get_chrome_user_agent, human_delay, detect_block, retry_call

STEALTH_JS = """
try {
    delete Object.getPrototypeOf(navigator).webdriver;
} catch (e) {}
try {
    delete navigator.webdriver;
} catch (e) {}
Object.defineProperty(navigator, 'languages', { get: () => ['tr-TR', 'tr', 'en-US', 'en'] });
Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
window.chrome = window.chrome || { runtime: {} };
"""


class PlaywrightEngine(BaseScraper):
    """Stealth korumalı Playwright motoru (Colab ve Windows .exe uyumlu)."""

    def _run_in_thread(self, config: ScrapeJobConfig, log_fn: LogCallback) -> List[Dict[str, str]]:
        from playwright.sync_api import sync_playwright

        all_records: List[Dict[str, str]] = []
        visited_urls = set()
        current_url = config.url.strip()

        with sync_playwright() as p:
            launch_args = [
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-blink-features=AutomationControlled",
            ]
            browser = None
            for channel in (None, "msedge", "chrome"):
                try:
                    kwargs = {
                        "headless": config.headless,
                        "args": launch_args,
                        "ignore_default_args": ["--enable-automation"],
                    }
                    if channel:
                        kwargs["channel"] = channel
                    browser = p.chromium.launch(**kwargs)
                    break
                except Exception:
                    continue
            if browser is None:
                raise RuntimeError("Tarayıcı bulunamadı. Windows'ta Microsoft Edge/Chrome kurulu olduğundan emin olun.")

            context = browser.new_context(
                user_agent=get_chrome_user_agent(),
                viewport={"width": 1366, "height": 768},
                locale="tr-TR",
            )
            context.add_init_script(STEALTH_JS)
            page = context.new_page()

            try:
                for page_num in range(1, max(1, int(config.max_pages)) + 1):
                    if not current_url or current_url in visited_urls:
                        break
                    visited_urls.add(current_url)

                    emit_log(log_fn, f"[Playwright] Sayfa {page_num}/{config.max_pages} yükleniyor: {current_url}")

                    def _goto():
                        resp = page.goto(
                            current_url,
                            wait_until="domcontentloaded",
                            timeout=config.timeout * 1000,
                        )
                        if config.wait_selector and config.wait_selector.strip():
                            page.wait_for_selector(config.wait_selector.strip(), timeout=config.timeout * 1000)
                        else:
                            try:
                                page.wait_for_load_state("networkidle", timeout=8000)
                            except Exception:
                                pass
                        return resp

                    try:
                        response = retry_call(_goto, max_retries=config.max_retries, log_fn=log_fn)
                    except Exception as exc:
                        emit_log(log_fn, f"[Playwright] Sayfa yükleme hatası: {exc}")
                        break

                    for s in range(max(0, int(config.scroll_count))):
                        emit_log(log_fn, f"[Playwright] Sayfa aşağı kaydırılıyor ({s + 1}/{config.scroll_count})...")
                        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                        time.sleep(1.5)

                    html_content = page.content()
                    status_code = response.status if response else 200
                    blocked, reason = detect_block(status_code, html_content)
                    if blocked:
                        emit_log(log_fn, f"[Playwright] UYARI: {reason} (Ağır Cloudflare/CAPTCHA için ScraperAPI önerilir.)")
                        break

                    page_records = parse_html(
                        html_content=html_content,
                        base_url=page.url,
                        filters=config.filters,
                        item_selector=config.item_selector,
                        item_selector_type=config.item_selector_type,
                    )
                    all_records.extend(page_records)
                    emit_log(
                        log_fn,
                        f"[Playwright] Sayfa {page_num}: {len(page_records)} kayıt çekildi (Toplam: {len(all_records)}).",
                    )

                    if page_num < config.max_pages and config.pagination_selector:
                        next_url = extract_next_page_url(html_content, page.url, config.pagination_selector)
                        if not next_url:
                            emit_log(log_fn, "[Playwright] Sonraki sayfa bulunamadı, tamamlandı.")
                            break
                        current_url = next_url
                        human_delay(config.delay_min, config.delay_max, log_fn=log_fn)
                    else:
                        break
            finally:
                browser.close()

        return all_records

    def scrape(self, config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
        with ThreadPoolExecutor(max_workers=1) as executor:
            future = executor.submit(self._run_in_thread, config, log_fn)
            return future.result()


class SeleniumEngine(BaseScraper):
    """Alternatif tarayıcı otomasyonu motoru (Headless Chrome)."""

    def scrape(self, config: ScrapeJobConfig, log_fn: LogCallback = None) -> List[Dict[str, str]]:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC

        options = Options()
        if config.headless:
            options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_argument(f"user-agent={get_chrome_user_agent()}")

        try:
            driver = webdriver.Chrome(options=options)
        except Exception as exc:
            emit_log(log_fn, f"[Selenium] Chrome/ChromeDriver başlatılamadı: {exc}. Playwright kullanmanız önerilir.")
            return []

        all_records: List[Dict[str, str]] = []
        visited_urls = set()
        current_url = config.url.strip()

        try:
            driver.set_page_load_timeout(config.timeout)
            for page_num in range(1, max(1, int(config.max_pages)) + 1):
                if not current_url or current_url in visited_urls:
                    break
                visited_urls.add(current_url)

                emit_log(log_fn, f"[Selenium] Sayfa {page_num}/{config.max_pages} yükleniyor: {current_url}")
                driver.get(current_url)

                if config.wait_selector and config.wait_selector.strip():
                    WebDriverWait(driver, config.timeout).until(
                        EC.presence_of_element_located((By.CSS_SELECTOR, config.wait_selector.strip()))
                    )
                else:
                    time.sleep(2.0)

                for _ in range(max(0, int(config.scroll_count))):
                    driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
                    time.sleep(1.5)

                html_content = driver.page_source
                blocked, reason = detect_block(200, html_content)
                if blocked:
                    emit_log(log_fn, f"[Selenium] UYARI: {reason}")
                    break

                page_records = parse_html(
                    html_content=html_content,
                    base_url=driver.current_url,
                    filters=config.filters,
                    item_selector=config.item_selector,
                    item_selector_type=config.item_selector_type,
                )
                all_records.extend(page_records)
                emit_log(log_fn, f"[Selenium] Sayfa {page_num}: {len(page_records)} kayıt çekildi.")

                if page_num < config.max_pages and config.pagination_selector:
                    next_url = extract_next_page_url(html_content, driver.current_url, config.pagination_selector)
                    if not next_url:
                        break
                    current_url = next_url
                    human_delay(config.delay_min, config.delay_max, log_fn=log_fn)
                else:
                    break
        finally:
            driver.quit()

        return all_records
