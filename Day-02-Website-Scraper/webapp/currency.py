"""Shared, conservative currency normalization for extraction and saved reports."""
from html import unescape
from decimal import Decimal
import re
from unicodedata import normalize
CURRENCY_CODES = set("""AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF CLP CNY COP COU CRC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP MRU MUR MVR MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SOS SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD USN UYI UYU UYW UZS VED VES VND VUV WST XAF XAG XAU XBA XBB XBC XBD XCD XCG XDR XOF XPD XPF XPT XSU XUA YER ZAR ZMW ZWG""".split())
AMBIGUOUS_SYMBOLS = {"$", "¥", "kr"}
SYMBOL_CODES = {"£": "GBP", "€": "EUR"}
PRICE_LINE = re.compile(
    r"(?:(?P<prefix>[A-Za-z]{3}|[£€$¥])\s*(?P<amount>\d+(?:\.\d+)?)"
    r"|(?P<suffix_amount>\d+(?:\.\d+)?)\s*(?P<suffix>[A-Za-z]{3}|[£€$¥]))"
)


def currency_from_markdown(markdown, product_name, current_price):
    """Use only standalone prices matching the current amount under the product heading."""
    if not isinstance(markdown, str) or type(current_price) not in (int, float):
        return None
    codes = set()
    in_product = False
    for line in unescape(markdown).splitlines():
        line = normalize("NFKC", line).strip()
        heading = re.fullmatch(r"#{1,6}\s+(.+)", line)
        if heading:
            in_product = " ".join(heading[1].split()).casefold() == product_name.casefold()
        elif re.fullmatch(r"(?:\*\s*){3,}|-{3,}|_{3,}", line):
            in_product = False
        elif in_product and (price := PRICE_LINE.fullmatch(line)):
            amount = price["amount"] or price["suffix_amount"]
            if Decimal(amount) == Decimal(str(current_price)):
                codes.add(normalize_currency(price["prefix"] or price["suffix"]))
    return codes.pop() if len(codes) == 1 else None


def normalize_currency(value):
    """Return a recognized ISO code, never infer a currency from an ambiguous symbol."""
    if not isinstance(value, str):
        return None
    value = normalize("NFKC", unescape(value)).strip()
    code = SYMBOL_CODES.get(value, value.upper())
    return code if code in CURRENCY_CODES else None


def normalize_currencies(rows):
    """Return normalized copies without rewriting saved source observations."""
    return [dict(row, currency=normalize_currency(row.get("currency")))
            if "currency" in row else dict(row) for row in rows]
