"""Where each bank lists its credit-card pages.

Card pages are found through the bank's sitemap and matched to PayWise's catalogue,
instead of hardcoded URLs (most banks moved to *.bank.in domains in 2025-26 and their
old paths now 404). Banks whose site refuses an honest bot, or that publish no
sitemap of card pages, are marked for a monthly check by hand instead; we don't
try to get around bot protection.
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass(frozen=True)
class BankSource:
    code: str            # matches Bank.code
    name: str
    sitemaps: List[str] = field(default_factory=list)
    # Regex a product page URL must match (checked against the full URL)
    product_pattern: Optional[str] = None
    # Set when the bank can't be scraped automatically; shown to admins
    manual_reason: Optional[str] = None


BANK_SOURCES = {
    s.code: s for s in [
        BankSource("hdfc", "HDFC Bank",
                   ["https://www.hdfc.bank.in/sitemap.xml", "https://www.hdfc.bank.in/main-sitemap.xml"],
                   r"^https://www\.hdfc\.bank\.in/credit-cards/[a-z0-9-]+-credit-card$"),
        BankSource("icici", "ICICI Bank", ["https://www.icici.bank.in/sitemap-index.xml"],
                   r"^https://www\.icici\.bank\.in/personal-banking/cards/credit-card/[a-z0-9-]+$"),
        BankSource("axis", "Axis Bank", ["https://www.axis.bank.in/sitemap.xml"],
                   r"^https://www\.axis\.bank\.in/cards/credit-card/[a-z0-9-]+$"),
        BankSource("idfc", "IDFC First Bank", ["https://www.idfcfirst.bank.in/sitemap-index.xml"],
                   r"^https://www\.idfcfirst\.bank\.in/credit-card/[A-Za-z0-9-]+$"),
        BankSource("rbl", "RBL Bank", ["https://www.rbl.bank.in/sitemap.xml"],
                   r"^https://www\.rbl\.bank\.in/(?:personal-banking/cards/)?credit-cards?/[a-z0-9-]+$"),
        BankSource("federal", "Federal Bank", ["https://www.federalbank.co.in/sitemap.xml"],
                   r"^https://www\.federal(?:bank\.co|\.bank)\.in/[a-z0-9-]*credit-card$"),
        BankSource("sc", "Standard Chartered", ["https://www.sc.bank.in/sitemap.xml"],
                   r"^https://www\.sc\.bank\.in/credit-cards/[a-z0-9-]+/?$"),
        BankSource("hsbc", "HSBC", ["https://www.hsbc.bank.in/sitemaps.xml"],
                   r"^https://www\.hsbc\.bank\.in/credit-cards/products/[a-z0-9-]+/?$"),
        BankSource("sbi", "SBI Card",
                   manual_reason="SBI Card publishes no sitemap of its card pages."),
        BankSource("kotak", "Kotak Mahindra Bank",
                   manual_reason="Kotak publishes no sitemap of its card pages."),
        BankSource("amex", "American Express",
                   manual_reason="Amex's sitemap doesn't list its India card pages."),
        BankSource("indusind", "IndusInd Bank",
                   manual_reason="IndusInd's site refuses automated requests (HTTP 406)."),
        BankSource("au", "AU Small Finance Bank",
                   manual_reason="AU's site refuses automated requests (HTTP 403)."),
        BankSource("bob", "Bank of Baroda",
                   manual_reason="Bank of Baroda's site shows a captcha to automated requests."),
        BankSource("yes", "Yes Bank",
                   manual_reason="Yes Bank's site doesn't respond to automated requests (times out)."),
    ]
}

# URL parts that are never a card's product page, even when they match the pattern
NOT_PRODUCT_WORDS = {
    "faq", "faqs", "apply", "application", "status", "emi", "login", "compare", "eligibility",
    "documents", "fees", "charges", "statement", "bill", "pin", "block", "activate", "activation",
    "cancellation", "address", "change", "request", "consent", "offers", "offer", "benefits",
    "features", "category", "lounge", "airport", "terms", "conditions", "tips", "myths",
}
