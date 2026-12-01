import os

from mail_sender import send_reply


if __name__ == "__main__":
    send_reply(
        recipient_email=os.environ["RECIPIENT_EMAIL"],
        participant_name=os.environ.get("PARTICIPANT_NAME", "Participant"),
        query=os.environ["QUERY_TEXT"],
        reply=os.environ["REPLY_TEXT"],
        event_name=os.environ.get("EVENT_NAME", "Innovatia '27"),
    )
