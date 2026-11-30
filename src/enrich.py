"""Optional registry enrichment by registered domain (RDAP, crt.sh) (design step 15)."""

from datetime import date


def rdap_creation(domain, cache) -> date | None:
    """Domain creation date from RDAP. Built in step 15."""
    raise NotImplementedError("design step 15")


def first_cert_date(domain, cache) -> date | None:
    """First certificate date from crt.sh. Built in step 15."""
    raise NotImplementedError("design step 15")
