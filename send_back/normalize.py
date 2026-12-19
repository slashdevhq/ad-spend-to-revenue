"""Clean and hash contact details the way each ad platform asks for.

The rules differ, so the same person gets a DIFFERENT hash on each platform:

            Google                                   Meta
    email   lower case, no spaces. For Gmail also    lower case, no spaces around it.
            drop dots and anything after a plus      Dots and plus stay
    phone   +16505551212 (with the plus)             16505551212 (digits only)

Google: https://developers.google.com/data-manager/api/devguides/concepts/formatting
Meta:   https://developers.facebook.com/docs/marketing-api/conversions-api/parameters/customer-information-parameters

Every function returns None when the value is missing or unclear. Never hash an empty or
guessed value: it produces a valid-looking hash that matches nobody, or the wrong person.
"""
import hashlib
import re


# 1, then an area code and an exchange that start with 2 to 9 and do not end in 11 (like 911).
US_OR_CANADA = re.compile(r"1[2-9](?!11)\d\d[2-9](?!11)\d{6}")


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _looks_like_email(email):
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email) is not None


def google_email(raw):
    email = re.sub(r"\s+", "", raw or "").lower()
    if not _looks_like_email(email):
        return None
    name, domain = email.split("@")
    if domain in ("gmail.com", "googlemail.com"):
        name = name.split("+")[0].replace(".", "")
    return f"{name}@{domain}" if name else None


def meta_email(raw):
    email = (raw or "").strip().lower()
    return email if _looks_like_email(email) else None


def google_phone(raw, country_code="1"):
    """E.164 format: a plus sign, the country code, then digits only.

    A number without a plus is only accepted if it could be a real US or Canadian one
    (country_code "1"). For any other country, save numbers with the plus and country code.
    """
    raw = (raw or "").strip()
    if re.search(r"[A-Za-z]|\(0\)", raw):  # "ext. 12", or "+44 (0)20" where the 0 must not be dialled
        return None
    digits = re.sub(r"\D", "", raw)
    if not raw.startswith("+"):
        if country_code != "1":
            return None
        if len(digits) == 10:
            digits = "1" + digits
        elif not (len(digits) == 11 and digits[0] == "1"):
            return None
    if digits.startswith("1") and not US_OR_CANADA.fullmatch(digits):
        return None
    return f"+{digits}" if re.fullmatch(r"[1-9]\d{7,14}", digits) else None


def meta_phone(raw, country_code="1"):
    phone = google_phone(raw, country_code)
    return phone and phone[1:]


def hashed(value):
    return sha256(value) if value else None
