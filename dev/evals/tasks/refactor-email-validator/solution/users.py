from validators import is_valid_email

USERS = {}


def register(email):
    if not is_valid_email(email):
        raise ValueError("invalid email")
    USERS[email] = {"email": email, "active": True}
    return USERS[email]


def invite(email):
    if not is_valid_email(email):
        raise ValueError("invalid email")
    return f"Invitation sent to {email}"


def update_email(user, email):
    if not is_valid_email(email):
        raise ValueError("invalid email")
    user["email"] = email
    return user
