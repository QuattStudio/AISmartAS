from getpass import getpass
import re
import sys


def run_initial_admin_setup(database, input_fn=input, password_fn=getpass, output_fn=print):
    """Create the first administrator from the application's console."""
    if database.setup_status().get("initialized"):
        return True
    if not sys.stdin.isatty() and input_fn is input:
        output_fn("First-time setup needs an interactive terminal. Run the app from CMD or PowerShell.")
        return False

    output_fn("\nClassSync first-time setup")
    output_fn("Create the main administrator account to finish setup.\n")
    while True:
        name = input_fn("Administrator full name: ").strip()
        email = input_fn("Email address: ").strip()
        phone = input_fn("Phone number (10 digits): ").strip()
        if not name:
            output_fn("Name is required.\n")
            continue
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            output_fn("Enter a valid email address.\n")
            continue
        if not re.fullmatch(r"\d{10}", phone):
            output_fn("Phone number must be exactly 10 digits.\n")
            continue
        password = password_fn("Set administrator password (8+ characters): ")
        confirmation = password_fn("Confirm administrator password: ")
        if len(password) < 8 or len(password) > 128:
            output_fn("Password must be 8 to 128 characters.\n")
            continue
        if password != confirmation:
            output_fn("Passwords do not match. Try again.\n")
            continue
        created, message = database.create_initial_admin(name, email, phone, password)
        output_fn(message)
        if created:
            output_fn("Setup is complete. The main administrator account is ready.\n")
            return True
        if database.setup_status().get("initialized"):
            return True
        output_fn("Please correct the information and try again.\n")
