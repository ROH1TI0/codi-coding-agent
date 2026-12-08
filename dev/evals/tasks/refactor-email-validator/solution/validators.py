import re

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def is_valid_email(email):
    return bool(_EMAIL.fullmatch(email))
