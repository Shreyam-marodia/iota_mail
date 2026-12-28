import html
import os
import smtplib
from email.message import EmailMessage
from pathlib import Path

from env_config import load_environment


load_environment()

SMTP_HOST = os.environ.get("SMTP_HOST", "smtp.zoho.in")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "465"))
SENDER_EMAIL = os.environ.get("SENDER_EMAIL", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
PREVIOUS_SLOT = "16 January 2027"
APPROVED_SLOT = "9 January 2027"


def send_reply(
    recipient_email: str,
    participant_name: str,
    query: str,
    reply: str,
    event_name: str = "Innovatia '27",
) -> None:
    if not SENDER_EMAIL or not SMTP_PASSWORD:
        raise RuntimeError("Set SENDER_EMAIL and SMTP_PASSWORD environment variables.")

    template = Path(__file__).with_name("query_mail.html").read_text(encoding="utf-8")
    replacements = {
        "[Participant Name]": html.escape(participant_name),
        "[Event / Workshop Name]": html.escape(event_name),
        "[Briefly summarize or quote the participant's doubt here.]": html.escape(query),
        "[Write the clear, direct answer or instructions here. Include any relevant dates, rules, links, or prerequisites.]": html.escape(
            reply
        ).replace("\n", "<br />"),
    }
    for placeholder, value in replacements.items():
        template = template.replace(placeholder, value)

    message = EmailMessage()
    message["Subject"] = "Clarification Regarding Your Query – Team IoTA"
    message["From"] = f"Team IoTA <{SENDER_EMAIL}>"
    message["To"] = recipient_email
    message.set_content(
        f"Dear {participant_name},\n\n"
        f"Your query: {query}\n\n"
        f"Clarification: {reply}\n\n"
        "Best regards,\nTeam IoTA"
    )
    message.add_alternative(template, subtype="html")

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as smtp:
        smtp.login(SENDER_EMAIL, SMTP_PASSWORD)
        smtp.send_message(message)


def send_payment_confirmation(
    recipient_email: str,
    participant_name: str,
    team_name: str,
    registration_id: str,
    event_name: str,
    payment_amount: str,
    confirmation_message: str,
) -> None:
    if not SENDER_EMAIL or not SMTP_PASSWORD:
        raise RuntimeError("Set SENDER_EMAIL and SMTP_PASSWORD environment variables.")

    template = Path(__file__).with_name("payment_confirmation.html").read_text(
        encoding="utf-8"
    )
    replacements = {
        "[Participant Name]": html.escape(participant_name),
        "[Team Name]": html.escape(team_name),
        "[Registration ID]": html.escape(registration_id),
        "[Event Name]": html.escape(event_name),
        "[Payment Amount]": html.escape(payment_amount),
        "[Confirmation Message]": html.escape(confirmation_message).replace(
            "\n", "<br />"
        ),
    }
    for placeholder, value in replacements.items():
        template = template.replace(placeholder, value)

    message = EmailMessage()
    message["Subject"] = "Payment confirmed – Team IoTA"
    message["From"] = f"Team IoTA <{SENDER_EMAIL}>"
    message["To"] = recipient_email
    message.set_content(
        f"Dear {participant_name},\n\n"
        f"{confirmation_message}\n\n"
        f"Team: {team_name}\n"
        f"Event: {event_name}\n"
        f"Registration ID: {registration_id}\n"
        f"Payment amount: {payment_amount}\n\n"
        "Best regards,\nTeam IoTA"
    )
    message.add_alternative(template, subtype="html")

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as smtp:
        smtp.login(SENDER_EMAIL, SMTP_PASSWORD)
        smtp.send_message(message)


def send_slot_change_confirmation(
    recipient_email: str,
    participant_name: str,
    participant_names: str,
    team_name: str,
    registration_id: str,
    event_name: str,
    payment_amount: str,
    confirmation_message: str,
) -> None:
    """Send the separate HTML email used when a team is moved to 9 January."""
    if not SENDER_EMAIL or not SMTP_PASSWORD:
        raise RuntimeError("Set SENDER_EMAIL and SMTP_PASSWORD environment variables.")

    template = Path(__file__).with_name("slot_change_confirmation.html").read_text(
        encoding="utf-8"
    )
    replacements = {
        "[Participant Name]": html.escape(participant_name),
        "[Participant Names]": html.escape(participant_names),
        "[Team Name]": html.escape(team_name),
        "[Registration ID]": html.escape(registration_id),
        "[Event Name]": html.escape(event_name),
        "[Payment Amount]": html.escape(payment_amount),
        "[Confirmation Message]": html.escape(confirmation_message).replace(
            "\n", "<br />"
        ),
    }
    for placeholder, value in replacements.items():
        template = template.replace(placeholder, value)

    message = EmailMessage()
    message["Subject"] = "9 January slot change approved – Team IoTA"
    message["From"] = f"Team IoTA <{SENDER_EMAIL}>"
    message["To"] = recipient_email
    message.set_content(
        f"Dear {participant_name},\n\n"
        "Your request to shift your team from the 16 January slot to the "
        "9 January slot has been approved.\n\n"
        f"{confirmation_message}\n\n"
        "Previous slot: 16 January 2027\n"
        "New slot: 9 January 2027\n\n"
        f"Team: {team_name}\n"
        f"Participants: {participant_names}\n"
        f"Event: {event_name}\n"
        f"Registration ID: {registration_id}\n"
        f"Payment amount: {payment_amount}\n\n"
        "Best regards,\nTeam IoTA"
    )
    message.add_alternative(template, subtype="html")

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as smtp:
        smtp.login(SENDER_EMAIL, SMTP_PASSWORD)
        smtp.send_message(message)
