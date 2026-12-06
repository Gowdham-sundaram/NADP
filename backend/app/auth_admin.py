import argparse
from getpass import getpass
import secrets

from sqlalchemy import select

from app.auth import hash_password, is_valid_email, normalize_email
from app.db.session import SessionLocal
from app.models.auth import AuthUser


def _prompt_for_password() -> str:
    password = getpass("Password (minimum 12 characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision invite-only OFI-AIP accounts.")
    commands = parser.add_subparsers(dest="command", required=True)
    create_command = commands.add_parser("create-user", help="Create a new login account.")
    create_command.add_argument("--email", required=True)
    create_command.add_argument("--role", choices=("editor", "read-only"), default="editor")
    create_command.add_argument("--generate-password", action="store_true", help="Generate and display a one-time password.")
    reset_command = commands.add_parser("reset-password", help="Set a user's password.")
    reset_command.add_argument("--email", required=True)
    arguments = parser.parse_args()

    email = normalize_email(arguments.email)
    if not is_valid_email(email):
        raise SystemExit("Enter a valid email address.")
    try:
        password = secrets.token_urlsafe(24) if getattr(arguments, "generate_password", False) else _prompt_for_password()
        password_hash = hash_password(password)
    except ValueError as error:
        raise SystemExit(str(error)) from error

    with SessionLocal() as db:
        user = db.scalar(select(AuthUser).where(AuthUser.email == email))
        if arguments.command == "create-user":
            if user:
                raise SystemExit("That account already exists; use reset-password instead.")
            role = "read_only" if arguments.role == "read-only" else "editor"
            db.add(AuthUser(email=email, password_hash=password_hash, is_active=True, role=role))
        else:
            if not user:
                raise SystemExit("No account exists for that email.")
            user.password_hash = password_hash
            user.is_active = True
        db.commit()
    print(f"Account {email} is ready.")
    if getattr(arguments, "generate_password", False):
        print(f"Generated password (shown only once): {password}")


if __name__ == "__main__":
    main()
