import re
from typing import Optional


def clean_value(value: Optional[str], mode: str = "trim") -> str:
    """Ham metni seçilen temizleme kuralına göre düzenler."""
    if value is None:
        return ""

    text = str(value)
    mode = (mode or "trim").strip().lower()

    if mode == "none":
        return text

    # Fazla boşluk, tab ve satır sonlarını tek boşluğa indirger
    normalized = re.sub(r"\s+", " ", text).strip()

    if mode == "trim":
        return normalized

    if mode == "number":
        # Sayı, nokta ve virgül dışındaki karakterleri (TL, $, €, adet vb.) at
        match = re.search(r"-?\d[\d.,]*", normalized)
        if not match:
            return ""
        num_str = match.group(0)

        # Hem nokta hem virgül varsa son ayırıcı ondalık kısmıdır
        if "." in num_str and "," in num_str:
            if num_str.rfind(",") > num_str.rfind("."):
                # Örn: 1.250,90 -> 1250.90
                num_str = num_str.replace(".", "").replace(",", ".")
            else:
                # Örn: 1,250.90 -> 1250.90
                num_str = num_str.replace(",", "")
        elif "," in num_str:
            # Sadece virgül varsa ondalık ayırıcı kabul et (örn: 49,90)
            parts = num_str.split(",")
            if len(parts[-1]) == 3 and len(parts) == 2 and len(parts[0]) <= 3:
                num_str = num_str.replace(",", "")
            else:
                num_str = num_str.replace(",", ".")
        return num_str

    if mode == "lower":
        return normalized.lower()

    if mode == "upper":
        return normalized.upper()

    return normalized
