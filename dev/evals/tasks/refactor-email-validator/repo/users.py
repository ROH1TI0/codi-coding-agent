import re

USERS = {}


def register(email):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("invalid email")
    USERS[email] = {"email": email, "active": True}
    return USERS[email]


def invite(email):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("invalid email")
    return f"Invitation sent to {email}"


def update_email(user, email):
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("invalid email")
    user["email"] = email
    return user
