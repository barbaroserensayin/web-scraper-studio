import random
import time
from typing import Callable, Optional, Tuple, Any

CHROME_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/127.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
]

USER_AGENTS = CHROME_USER_AGENTS + [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:127.0) Gecko/20100101 Firefox/127.0",
]

BLOCK_SIGNATURES = [
    "cf-browser-verification",
    "just a moment...",
    "attention required! | cloudflare",
    "g-recaptcha",
    "hcaptcha",
    "captcha-delivery",
    "verify you are human",
    "access denied",
]


def get_chrome_user_agent() -> str:
    """Chromium tabanlı tarayıcılar (Playwright/Selenium) için tutarlı Chrome UA döndürür."""
    return random.choice(CHROME_USER_AGENTS)


def get_random_headers(extra_headers: Optional[dict] = None) -> dict:
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
    }
    if extra_headers:
        headers.update(extra_headers)
    return headers


def human_delay(min_sec: float, max_sec: float, log_fn: Optional[Callable[[str], None]] = None) -> None:
    low = max(0.0, float(min_sec))
    high = max(low, float(max_sec))
    if high <= 0:
        return
    wait_time = random.uniform(low, high)
    if log_fn:
        log_fn(f"Hız sınırı: {wait_time:.2f} sn bekleniyor...")
    time.sleep(wait_time)


def detect_block(status_code: int, html_text: str) -> Tuple[bool, str]:
    """HTTP durum kodu ve sayfa içeriğinden bot/CAPTCHA engelini tespit eder."""
    if status_code in (403, 429, 503):
        return True, f"HTTP {status_code} engel/hız sınırı yanıtı alındı."

    sample = (html_text or "")[:15000].lower()
    for sig in BLOCK_SIGNATURES:
        if sig in sample:
            return True, f"Olası CAPTCHA veya bot koruması algılandı ('{sig}')."

    return False, ""


def retry_call(
    func: Callable[[], Any],
    max_retries: int = 3,
    base_wait: float = 2.0,
    log_fn: Optional[Callable[[str], None]] = None,
) -> Any:
    """Başarısız ağ işlemlerini artan bekleme süresiyle yeniden dener."""
    last_error = None
    attempts = max(1, int(max_retries))
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except Exception as exc:
            last_error = exc
            if attempt < attempts:
                wait = base_wait * (2 ** (attempt - 1)) + random.uniform(0.2, 1.0)
                if log_fn:
                    log_fn(f"Deneme {attempt}/{attempts} başarısız ({exc}). {wait:.1f} sn sonra tekrar deneniyor...")
                time.sleep(wait)
            else:
                if log_fn:
                    log_fn(f"Tüm denemeler başarısız oldu ({attempts}/{attempts}): {exc}")
    raise last_error
