import json
import os
import re
import smtplib
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlparse
from urllib.request import Request, urlopen
from uuid import uuid4

from mail_sender import send_payment_confirmation, send_reply, send_slot_change_confirmation


TABLE = "innovatia_2026_registrations"
OLD_PAYMENTS_TABLE = "verified_teams"
PAYMENTS_TABLE = "verified_teams_9jan"
# Verified from the main project's slot_date column: PostgreSQL date values are
# returned by Supabase as ISO strings (YYYY-MM-DD).
SLOT_9_DATE = "2027-01-09"
SLOT_16_DATE = "2027-01-16"
PAGE_SIZE = 50
QUERY_FIELDS = (
    "registration_id,payment_status,m1_name,m1_email,m2_name,m2_email,"
    "suggestions_query,query_email_sent"
)
PAYMENT_LIST_FIELDS = (
    "registration_id,event_name,team_name,payment_amount,payment_status,"
    "verification_status,m1_name,m1_email,m2_name,m2_email,"
    "payment_confirmation_email_sent"
)
NEW_PAYMENT_LIST_FIELDS = PAYMENT_LIST_FIELDS + (
    ",slot_change_email_sent,"
    "slot_change_email_m1_sent,slot_change_email_m2_sent"
)
REGISTRATION_LIST_FIELDS = (
    "registration_id,event_name,team_name,payment_amount,payment_status,"
    "verification_status,slot_date,m1_name,m1_email,m2_name,m2_email,"
    "payment_confirmation_email_sent"
)
COPY_FIELDS = (
    "college,created_at,department,email,event_name,expectations,Expectations,"
    "full_name,m1_alt_phone,m1_college,m1_department,m1_email,"
    "m1_food_preference,m1_name,m1_whatsapp,m1_year,m2_alt_phone,m2_college,"
    "m2_department,m2_email,m2_food_preference,m2_name,m2_whatsapp,m2_year,"
    "payment_amount,phone,registration_id,registration_type,team_name,"
    "payment_confirmation_email_sent,verification_status,year_of_study"
)
COPY_FIELD_NAMES = tuple(COPY_FIELDS.split(","))


def supabase_request(query, method="GET", payload=None, prefer=None):
    base_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("SUPABASE_KEY", "")
    if not base_url or not api_key:
        raise RuntimeError("Set SUPABASE_URL and SUPABASE_KEY environment variables.")

    url = f"{base_url}/rest/v1/{TABLE}?{urlencode(query, doseq=True)}"
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    request = Request(
        url,
        data=body,
        headers=headers,
        method=method,
    )
    with urlopen(request, timeout=20) as response:
        response_body = response.read()
    if not response_body:
        return []
    result = json.loads(response_body.decode("utf-8"))
    if not isinstance(result, list):
        raise RuntimeError("Supabase returned an unexpected response.")
    return result


def supabase_count(query):
    """Return an exact PostgREST count without loading all matching rows."""
    base_url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("SUPABASE_KEY", "")
    if not base_url or not api_key:
        raise RuntimeError("Set SUPABASE_URL and SUPABASE_KEY environment variables.")
    count_query = dict(query)
    count_query["select"] = "registration_id"
    url = f"{base_url}/rest/v1/{TABLE}?{urlencode(count_query, doseq=True)}"
    request = Request(
        url,
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Prefer": "count=exact",
            "Range": "0-0",
        },
        method="HEAD",
    )
    with urlopen(request, timeout=20) as response:
        content_range = response.headers.get("Content-Range", "")
    total = content_range.rsplit("/", 1)[-1]
    if not total.isdigit():
        raise RuntimeError("Supabase did not return an exact participant count.")
    return int(total)


def payments_count(table, query):
    """Return an exact count from a payments-project table."""
    base_url = os.environ.get("PAYMENTS_SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("PAYMENTS_SUPABASE_KEY", "")
    if not base_url or not api_key:
        raise RuntimeError("Set PAYMENTS_SUPABASE_URL and PAYMENTS_SUPABASE_KEY in the local .env file.")
    count_query = dict(query)
    count_query["select"] = "registration_id"
    url = f"{base_url}/rest/v1/{table}?{urlencode(count_query, doseq=True)}"
    request = Request(
        url,
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Prefer": "count=exact",
            "Range": "0-0",
        },
        method="HEAD",
    )
    with urlopen(request, timeout=20) as response:
        content_range = response.headers.get("Content-Range", "")
    total = content_range.rsplit("/", 1)[-1]
    if not total.isdigit():
        raise RuntimeError("Payments Supabase did not return an exact count.")
    return int(total)


def mark_registration_email_sent(registration_id, column):
    if column not in ("query_email_sent", "payment_confirmation_email_sent"):
        raise ValueError("Unsupported email-status column.")
    rows = supabase_request(
        {
            "registration_id": f"eq.{registration_id}",
            "select": "registration_id",
        },
        method="PATCH",
        payload={column: True},
        prefer="return=representation",
    )
    if not rows:
        raise RuntimeError("Registration email status could not be updated.")


def payments_supabase_request(query, method="GET", payload=None, prefer=None):
    base_url = os.environ.get("PAYMENTS_SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("PAYMENTS_SUPABASE_KEY", "")
    if not base_url or not api_key:
        raise RuntimeError(
            "Set PAYMENTS_SUPABASE_URL and PAYMENTS_SUPABASE_KEY in the local .env file."
        )

    url = f"{base_url}/rest/v1/{PAYMENTS_TABLE}?{urlencode(query, doseq=True)}"
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    request = Request(url, data=body, headers=headers, method=method)
    with urlopen(request, timeout=20) as response:
        response_body = response.read()
    if not response_body:
        return []
    result = json.loads(response_body.decode("utf-8"))
    if not isinstance(result, list):
        raise RuntimeError("Payments Supabase returned an unexpected response.")
    return result


def old_payments_supabase_request(query, method="GET", payload=None, prefer=None):
    """Read the existing 16 January list without writing to it."""
    base_url = os.environ.get("PAYMENTS_SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("PAYMENTS_SUPABASE_KEY", "")
    if not base_url or not api_key:
        raise RuntimeError(
            "Set PAYMENTS_SUPABASE_URL and PAYMENTS_SUPABASE_KEY in the local .env file."
        )
    url = f"{base_url}/rest/v1/{OLD_PAYMENTS_TABLE}?{urlencode(query, doseq=True)}"
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }
    if body is not None:
        headers["Content-Type"] = "application/json"
    if prefer:
        headers["Prefer"] = prefer
    request = Request(url, data=body, headers=headers, method=method)
    with urlopen(request, timeout=20) as response:
        response_body = response.read()
    if not response_body:
        return []
    result = json.loads(response_body.decode("utf-8"))
    if not isinstance(result, list):
        raise RuntimeError("Payments Supabase returned an unexpected response.")
    return result


def delete_old_verified_team(registration_id):
    base_url = os.environ.get("PAYMENTS_SUPABASE_URL", "").rstrip("/")
    api_key = os.environ.get("PAYMENTS_SUPABASE_KEY", "")
    if not base_url or not api_key:
        raise RuntimeError(
            "Set PAYMENTS_SUPABASE_URL and PAYMENTS_SUPABASE_KEY in the local .env file."
        )
    request = Request(
        f"{base_url}/rest/v1/rpc/delete_verified_team_for_slot_move",
        data=json.dumps({"p_registration_id": registration_id}).encode("utf-8"),
        headers={
            "apikey": api_key,
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urlopen(request, timeout=20) as response:
        response_body = response.read()
    rows = json.loads(response_body.decode("utf-8")) if response_body else []
    if not rows:
        raise RuntimeError("The old verified_teams row was not deleted.")


def mark_slot_change_recipient_sent(registration_id, member_number):
    if member_number not in (1, 2):
        raise ValueError("Invalid team-member number.")
    column = f"slot_change_email_m{member_number}_sent"
    payments_supabase_request(
        {"registration_id": f"eq.{registration_id}"},
        method="PATCH",
        payload={column: True},
        prefer="return=minimal",
    )
    existing = get_verified_team(registration_id) or {}
    if existing.get("slot_change_email_m1_sent") and (
        not existing.get("m2_email") or existing.get("slot_change_email_m2_sent")
    ):
        payments_supabase_request(
            {"registration_id": f"eq.{registration_id}"},
            method="PATCH",
            payload={"slot_change_email_sent": True},
            prefer="return=minimal",
        )


def set_main_registration_slot_date(registration_id, slot_date):
    rows = supabase_request(
        {"registration_id": f"eq.{registration_id}", "select": "registration_id"},
        method="PATCH",
        payload={"slot_date": slot_date},
        prefer="return=representation",
    )
    if len(rows) != 1:
        raise RuntimeError(
            f"Expected exactly one main registration row to update; updated {len(rows)}."
        )


def get_verified_team(registration_id, table=PAYMENTS_TABLE):
    request_table = old_payments_supabase_request if table == OLD_PAYMENTS_TABLE else payments_supabase_request
    select_fields = (
        "registration_id,payment_status,m1_email,m2_email,payment_confirmation_email_sent,"
        "slot_change_email_sent,slot_change_email_m1_sent,slot_change_email_m2_sent,imported_at,verified_at"
        if table == PAYMENTS_TABLE
        else "registration_id,payment_status,m1_email,m2_email,payment_confirmation_email_sent,imported_at,verified_at"
    )
    rows = request_table(
        {
            "select": select_fields,
            "registration_id": f"eq.{registration_id}",
            "limit": "2",
        }
    )
    if len(rows) > 1:
        raise RuntimeError(
            f"Multiple {table} rows match this registration ID; resolve duplicates first."
        )
    return rows[0] if rows else None


def database_error_code(error):
    try:
        body = json.loads(error.read().decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return "unknown"
    return str(body.get("code", "unknown"))


def http_error_detail(error):
    try:
        raw = error.read().decode("utf-8")
        body = json.loads(raw)
        message = body.get("message") or raw
        code = body.get("code")
        return f"HTTP {error.code} ({code}): {message}" if code else f"HTTP {error.code}: {message}"
    except (ValueError, UnicodeDecodeError, OSError):
        return f"HTTP {error.code}: {error.reason}"


def sync_verified_team(
    registration,
    payment_sent=False,
    moved_from_old=False,
    prefer_source_values=False,
    target_table=PAYMENTS_TABLE,
):
    registration_id = str(registration["registration_id"])
    request_table = old_payments_supabase_request if target_table == OLD_PAYMENTS_TABLE else payments_supabase_request
    existing = get_verified_team(registration_id, target_table)
    payload = {field: registration.get(field) for field in COPY_FIELD_NAMES}
    payload["team_size"] = 2 if registration.get("m2_name") else 1
    preserved_status = (
        registration.get("payment_status")
        if prefer_source_values
        else (existing or {}).get("payment_status") or registration.get("payment_status")
    )
    if preserved_status not in ("TRUE", "FALSE", "VERIFIED", "CANCELLED", "PENDING"):
        preserved_status = "FALSE"
    payload["payment_status"] = "TRUE" if payment_sent else preserved_status
    payload["payment_confirmation_email_sent"] = bool(
        payment_sent
        or (
            registration.get("payment_confirmation_email_sent", False)
            if prefer_source_values
            else (
                (existing or {}).get("payment_confirmation_email_sent")
                if existing
                else registration.get("payment_confirmation_email_sent", False)
            )
        )
    )
    if target_table == PAYMENTS_TABLE:
        payload["slot_change_email_m1_sent"] = bool(
            (existing or {}).get("slot_change_email_m1_sent", False)
        )
        payload["slot_change_email_m2_sent"] = bool(
            (existing or {}).get("slot_change_email_m2_sent", False)
        )
        payload["slot_change_email_sent"] = bool(
            (existing or {}).get("slot_change_email_sent", False)
        )
    if moved_from_old:
        payload["moved_from_verified_teams_at"] = datetime.now(timezone.utc).isoformat()
        payload["moved_from_table"] = OLD_PAYMENTS_TABLE
    payload["imported_at"] = (existing or {}).get("imported_at") or datetime.now(
        timezone.utc
    ).isoformat()
    if not existing:
        payload["id"] = str(uuid4())
    if payment_sent:
        payload["verified_at"] = datetime.now(timezone.utc).isoformat()
    elif existing and existing.get("verified_at"):
        payload["verified_at"] = existing["verified_at"]

    if existing:
        request_table(
            {"registration_id": f"eq.{registration_id}"},
            method="PATCH",
            payload=payload,
            prefer="return=minimal",
        )
    else:
        request_table(
            {},
            method="POST",
            payload=payload,
            prefer="return=minimal",
        )


class DashboardHandler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        path = urlparse(self.path)
        if path.path == "/":
            try:
                with Path(__file__).with_name("dashboard.html").open("rb") as page:
                    body = page.read()
            except OSError:
                self.send_json(500, {"error": "Could not load dashboard.html."})
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path.path not in ("/api/registrations", "/api/payments"):
            self.send_json(404, {"error": "Not found."})
            return

        try:
            params = parse_qs(path.query)
            offset = int(params.get("offset", ["0"])[0])
        except ValueError:
            self.send_json(400, {"error": "Offset must be a non-negative integer."})
            return
        if offset < 0 or offset > 100000:
            self.send_json(400, {"error": "Offset must be between 0 and 100000."})
            return

        if path.path == "/api/registrations":
            try:
                registration_view = params.get("view", ["queries"])[0]
                if registration_view not in ("queries", "all"):
                    self.send_json(400, {"error": "Registration view must be queries or all."})
                    return
                sent_filter = params.get("sent", [""])[0]
                if sent_filter not in ("", "no"):
                    self.send_json(400, {"error": "The sent filter must be empty or no."})
                    return
                query_filter = (
                    {"suggestions_query": ["not.is.null", "neq."]}
                    if registration_view == "queries"
                    else {}
                )
                if registration_view == "all" and sent_filter == "no":
                    query_filter["or"] = (
                        "(payment_confirmation_email_sent.is.false,"
                        "payment_confirmation_email_sent.is.null)"
                    )
                if registration_view == "all" and params.get("sent", [""])[0] == "no":
                    query_filter = {"payment_confirmation_email_sent": "not.is.true"}
                total_count = supabase_count(query_filter)
                rows = supabase_request(
                    {
                        "select": QUERY_FIELDS if registration_view == "queries" else REGISTRATION_LIST_FIELDS,
                        **query_filter,
                        "order": "registration_id.desc",
                        "limit": str(PAGE_SIZE),
                        "offset": str(offset),
                    }
                )
                for row in rows:
                    row["team_size"] = 2 if row.get("m2_name") else 1
                self.send_json(
                    200,
                    {
                        "registrations": rows,
                        "total_count": total_count,
                        "has_more": len(rows) == PAGE_SIZE,
                        "next_offset": offset + len(rows),
                    },
                )
            except HTTPError as error:
                detail = http_error_detail(error)
                print(f"Registration request failed: {detail}")
                self.send_json(502, {"error": f"Could not load registrations: {detail}"})
            except (URLError, OSError) as error:
                print(f"Supabase registration request failed with {type(error).__name__}.")
                self.send_json(502, {"error": "Could not load registrations from Supabase."})
            except (RuntimeError, json.JSONDecodeError) as error:
                print(f"Configuration or Supabase response error: {error}")
                self.send_json(500, {"error": str(error)})
            return

        try:
            requested_list = params.get("list", ["16jan"])[0]
            if requested_list not in ("16jan", "9jan"):
                self.send_json(400, {"error": "Payment list must be 16jan or 9jan."})
                return
            payment_table = OLD_PAYMENTS_TABLE if requested_list == "16jan" else PAYMENTS_TABLE
            list_filter = {}
            if requested_list == "9jan":
                old_rows_for_overlap = old_payments_supabase_request(
                    {"select": "registration_id", "limit": "100000"}
                )
                old_ids = [str(row["registration_id"]) for row in old_rows_for_overlap]
                if old_ids:
                    list_filter["registration_id"] = "not.in.(" + ",".join(old_ids) + ")"
            total_count = payments_count(payment_table, list_filter)
            total_confirmation_count = payments_count(
                payment_table,
                {**list_filter, "payment_confirmation_email_sent": "eq.true"},
            )
            payment_request = (
                old_payments_supabase_request
                if requested_list == "16jan"
                else payments_supabase_request
            )
            rows = payment_request(
                {
                    "select": NEW_PAYMENT_LIST_FIELDS if requested_list == "9jan" else PAYMENT_LIST_FIELDS,
                    **list_filter,
                    "order": "registration_id.desc",
                    "limit": str(PAGE_SIZE),
                    "offset": str(offset),
                }
            )
            for row in rows:
                row["team_size"] = 2 if row.get("m2_name") else 1
                row["moved_to_9jan"] = requested_list == "9jan"
                row["target_payment_status"] = row.get("payment_status", "FALSE")
            self.send_json(
                200,
                {
                    "registrations": rows,
                    "total_count": total_count,
                    "total_confirmation_count": total_confirmation_count,
                    "has_more": len(rows) == PAGE_SIZE,
                    "next_offset": offset + len(rows),
                },
            )
        except HTTPError as error:
            detail = http_error_detail(error)
            print(f"Payment dashboard request failed: {detail}")
            self.send_json(
                503,
                {
                    "error": f"Could not load {requested_list} registrations: {detail}"
                },
            )
        except (URLError, OSError) as error:
            print(f"Payment dashboard request failed with {type(error).__name__}.")
            self.send_json(502, {"error": "Could not load payment registrations."})
        except (RuntimeError, json.JSONDecodeError) as error:
            print(f"Payment dashboard configuration/response error: {error}")
            self.send_json(500, {"error": str(error)})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/api/replies", "/api/payment-confirmations", "/api/slot-changes"):
            self.send_json(404, {"error": "Not found."})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.send_json(400, {"error": "Invalid Content-Length header."})
            return
        if length <= 0 or length > 16000:
            self.send_json(400, {"error": "Request body must be under 16 KB."})
            return

        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
            self.send_json(400, {"error": "Invalid JSON request body."})
            return

        if path == "/api/replies":
            self.handle_reply(payload)
        elif path == "/api/payment-confirmations":
            self.handle_payment_confirmation(payload)
        else:
            self.handle_slot_change(payload)

    def handle_reply(self, payload: dict) -> None:
        try:
            registration_id = str(payload.get("registration_id", "")).strip()
            recipients = payload.get("recipients")
            if recipients is None:
                recipient_email = str(payload.get("recipient_email", "")).strip()
                recipients = [recipient_email] if recipient_email else []
            reply = str(payload.get("reply", "")).strip()
            if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", registration_id):
                self.send_json(400, {"error": "Invalid registration ID."})
                return
            if (
                not isinstance(recipients, list)
                or not recipients
                or len(recipients) > 2
                or any(not isinstance(email, str) or not email.strip() for email in recipients)
                or len({email.casefold() for email in recipients}) != len(recipients)
            ):
                self.send_json(400, {"error": "Choose one or both valid team-member email addresses."})
                return
            if not reply or len(reply) > 5000:
                self.send_json(400, {"error": "Reply must be between 1 and 5,000 characters."})
                return

            rows = supabase_request(
                {
                    "select": QUERY_FIELDS,
                    "registration_id": f"eq.{registration_id}",
                    "limit": "1",
                }
            )
            if not rows:
                self.send_json(404, {"error": "Registration not found."})
                return
            row = rows[0]
            members = {
                str(row.get(f"m{number}_email") or "").casefold(): (
                    str(row.get(f"m{number}_email") or ""),
                    str(row.get(f"m{number}_name") or "Participant"),
                )
                for number in (1, 2)
                if row.get(f"m{number}_email")
            }
            selected = [members.get(email.casefold()) for email in recipients]
            if any(member is None for member in selected):
                self.send_json(400, {"error": "Recipients must belong to this registration."})
                return
            query = str(row.get("suggestions_query") or "").strip()
            if not query:
                self.send_json(400, {"error": "This registration has no query to reply to."})
                return

            sent_recipients = []
            for recipient_email, participant_name in selected:
                send_reply(
                    recipient_email=recipient_email,
                    participant_name=participant_name,
                    query=query,
                    reply=reply,
                )
                sent_recipients.append(recipient_email)
        except (HTTPError, URLError) as error:
            print(f"Reply registration lookup failed with {type(error).__name__}.")
            self.send_json(502, {"error": "Could not verify the registration with Supabase."})
            return
        except (RuntimeError, OSError, ValueError, smtplib.SMTPException) as error:
            print(f"Reply email could not be sent: {type(error).__name__}.")
            self.send_json(502, {"error": "Reply email could not be sent."})
            return

        try:
            mark_registration_email_sent(registration_id, "query_email_sent")
        except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
            print(f"Reply email sent; original database flag update failed with {type(error).__name__}.")
            self.send_json(
                502,
                {
                    "error": (
                        "Reply email was sent, but query_email_sent could not be updated "
                        "in the original registrations database. Check it before retrying."
                    )
                },
            )
            return
        self.send_json(
            200,
            {
                "message": "Reply email sent and query flag updated in the original database.",
                "sent_recipients": sent_recipients,
            },
        )

    def handle_payment_confirmation(self, payload: dict) -> None:
        registration_id = str(payload.get("registration_id", "")).strip()
        confirmation_message = str(payload.get("message", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", registration_id):
            self.send_json(400, {"error": "Invalid registration ID."})
            return
        if not confirmation_message or len(confirmation_message) > 5000:
            self.send_json(400, {"error": "Confirmation message must be between 1 and 5,000 characters."})
            return
        try:
            rows = supabase_request(
                {
                    "select": COPY_FIELDS + ",slot_date",
                    "registration_id": f"eq.{registration_id}",
                    "limit": "1",
                }
            )
            if not rows:
                self.send_json(404, {"error": "Registration not found."})
                return
            row = rows[0]
            slot_date = row.get("slot_date")
            if slot_date not in (SLOT_9_DATE, SLOT_16_DATE):
                self.send_json(400, {"error": f"No confirmation sent: slot_date is {slot_date!r}; expected {SLOT_9_DATE} or {SLOT_16_DATE}."})
                return
            target_table = PAYMENTS_TABLE if slot_date == SLOT_9_DATE else OLD_PAYMENTS_TABLE
            other_table = OLD_PAYMENTS_TABLE if target_table == PAYMENTS_TABLE else PAYMENTS_TABLE
            target_existing = get_verified_team(registration_id, target_table)
            other_existing = get_verified_team(registration_id, other_table)
            if other_existing:
                self.send_json(409, {"error": f"No confirmation sent: this team already exists in {other_table}, not its main-table slot."})
                return
            already_sent = bool(
                row.get("payment_confirmation_email_sent")
                or (target_existing or {}).get("payment_confirmation_email_sent")
            )
            members = [
                (str(row.get(f"m{number}_email") or ""), str(row.get(f"m{number}_name") or "Participant"))
                for number in (1, 2)
                if row.get(f"m{number}_email")
            ]
            if not members:
                self.send_json(400, {"error": "No confirmation sent: this registration has no participant email addresses."})
                return
            event_name = str(row.get("event_name") or "Innovatia 2026")
            team_name = str(row.get("team_name") or "your team")
            payment_amount = str(row["payment_amount"]) if row.get("payment_amount") is not None else "Not specified"
            if not already_sent:
                for recipient_email, participant_name in members:
                    send_payment_confirmation(
                        recipient_email=recipient_email,
                        participant_name=participant_name,
                        team_name=team_name,
                        registration_id=registration_id,
                        event_name=event_name,
                        payment_amount=payment_amount,
                        confirmation_message=confirmation_message,
                    )
            sync_verified_team(
                row,
                target_table=target_table,
            )
            payments_request = old_payments_supabase_request if target_table == OLD_PAYMENTS_TABLE else payments_supabase_request
            payments_request(
                {"registration_id": f"eq.{registration_id}"},
                method="PATCH",
                payload={"payment_confirmation_email_sent": True},
                prefer="return=minimal",
            )
            if not row.get("payment_confirmation_email_sent"):
                mark_registration_email_sent(registration_id, "payment_confirmation_email_sent")
            self.send_json(200, {"message": "Payment confirmation sent or already recorded; registration copied to its slot table.", "already_sent": already_sent})
        except (HTTPError, URLError, OSError, RuntimeError, ValueError, smtplib.SMTPException) as error:
            detail = http_error_detail(error) if isinstance(error, HTTPError) else type(error).__name__
            print(f"Payment confirmation failed: {detail}")
            self.send_json(502, {"error": f"Payment confirmation failed: {detail}"})

    def handle_slot_change(self, payload: dict) -> None:
        registration_id = str(payload.get("registration_id", "")).strip()
        recipients = payload.get("recipients")
        confirmation_message = str(payload.get("message", "")).strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]{1,128}", registration_id):
            self.send_json(400, {"error": "Invalid registration ID."})
            return
        if (
            not isinstance(recipients, list)
            or not recipients
            or len(recipients) > 2
            or any(not isinstance(email, str) or not email.strip() for email in recipients)
            or len({email.casefold() for email in recipients}) != len(recipients)
        ):
            self.send_json(400, {"error": "Choose one or both valid team-member email addresses."})
            return
        if not confirmation_message or len(confirmation_message) > 5000:
            self.send_json(400, {"error": "Confirmation message must be between 1 and 5,000 characters."})
            return

        try:
            rows = old_payments_supabase_request(
                {
                    "select": COPY_FIELDS,
                    "registration_id": f"eq.{registration_id}",
                    "limit": "1",
                }
            )
        except (HTTPError, URLError, OSError) as error:
            print(f"Payment registration lookup failed with {type(error).__name__}.")
            self.send_json(502, {"error": "Could not verify the registration with Supabase."})
            return
        if not rows:
            self.send_json(404, {"error": "Registration not found."})
            return

        row = rows[0]
        selected = [
            (
                number,
                str(row.get(f"m{number}_email") or ""),
                str(row.get(f"m{number}_name") or "Participant"),
            )
            for number in (1, 2)
            if row.get(f"m{number}_email")
        ]
        if not selected:
            self.send_json(400, {"error": "This registration has no participant email addresses."})
            return

        event_name = str(row.get("event_name") or "Innovatia 2026")
        team_name = str(row.get("team_name") or "your team")
        participant_names = ", ".join(name for _, _, name in selected)
        payment_amount = (
            str(row["payment_amount"])
            if row.get("payment_amount") is not None
            else "Not specified"
        )
        try:
            sync_verified_team(
                row,
                moved_from_old=True,
                prefer_source_values=True,
            )
        except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
            detail = (
                http_error_detail(error)
                if isinstance(error, HTTPError)
                else type(error).__name__
            )
            print(f"Slot-change preflight write failed: {detail}")
            self.send_json(
                503,
                {"error": f"Could not prepare the 9 January row: {detail}"},
            )
            return

        try:
            existing = get_verified_team(registration_id) or {}
        except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
            detail = http_error_detail(error) if isinstance(error, HTTPError) else type(error).__name__
            print(f"Post-write verified_teams_9jan lookup failed: {detail}")
            self.send_json(
                503,
                {"error": f"The new row was written, but its delivery state could not be read: {detail}"},
            )
            return
        members_complete = existing.get("slot_change_email_m1_sent") and (
            not existing.get("m2_email") or existing.get("slot_change_email_m2_sent")
        )
        if members_complete and not existing.get("slot_change_email_sent"):
            try:
                payments_supabase_request(
                    {"registration_id": f"eq.{registration_id}"},
                    method="PATCH",
                    payload={"slot_change_email_sent": True},
                    prefer="return=minimal",
                )
                existing["slot_change_email_sent"] = True
            except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
                detail = http_error_detail(error) if isinstance(error, HTTPError) else type(error).__name__
                print(f"Slot-change completion flag update failed: {detail}")
                self.send_json(
                    503,
                    {"error": f"All member emails were already tracked, but slot_change_email_sent could not be set: {detail}"},
                )
                return
        sent_recipients = []
        for member_number, recipient_email, participant_name in selected:
            if existing.get(f"slot_change_email_m{member_number}_sent"):
                continue
            try:
                send_slot_change_confirmation(
                    recipient_email=recipient_email,
                    participant_name=participant_name,
                    participant_names=participant_names,
                    team_name=team_name,
                    registration_id=registration_id,
                    event_name=event_name,
                    payment_amount=payment_amount,
                    confirmation_message=confirmation_message,
                )
                mark_slot_change_recipient_sent(registration_id, member_number)
                sent_recipients.append(recipient_email)
            except (HTTPError, URLError, RuntimeError, OSError, ValueError, smtplib.SMTPException) as error:
                detail = http_error_detail(error) if isinstance(error, HTTPError) else type(error).__name__
                print(f"Slot-change email/recipient tracking failed: {detail}")
                self.send_json(
                    502,
                    {
                        "error": f"Could not complete delivery tracking for {recipient_email}: {detail}",
                        "sent_recipients": sent_recipients,
                        "failed_recipient": recipient_email,
                    },
                )
                return

        try:
            sync_verified_team(
                row,
                moved_from_old=True,
                prefer_source_values=True,
            )
        except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
            print(f"Slot-change emails sent; new-table sync failed with {type(error).__name__}.")
            self.send_json(
                502,
                {
                    "error": (
                        "Slot-change emails were sent, but the new verified_teams_9jan "
                        "row could not be created. The old row was preserved."
                    ),
                    "email_sent": True,
                    "sent_recipients": sent_recipients,
                },
            )
            return
        try:
            set_main_registration_slot_date(registration_id, SLOT_9_DATE)
        except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
            detail = http_error_detail(error) if isinstance(error, HTTPError) else type(error).__name__
            print(f"Main registration slot_date update failed: {detail}")
            self.send_json(
                502,
                {
                    "error": f"The new row and emails succeeded, but the main registration slot_date could not be updated: {detail}. The old row was preserved.",
                    "email_sent": True,
                    "new_record_created": True,
                    "sent_recipients": sent_recipients,
                },
            )
            return
        try:
            delete_old_verified_team(registration_id)
        except (HTTPError, URLError, OSError, RuntimeError, ValueError) as error:
            print(f"New Jan 9 row created, but old verified_teams deletion failed with {type(error).__name__}.")
            self.send_json(
                502,
                {
                    "error": (
                        "The slot change was emailed and added to verified_teams_9jan, "
                        "but the old verified_teams row could not be deleted."
                    ),
                    "email_sent": True,
                    "new_record_created": True,
                    "sent_recipients": sent_recipients,
                },
            )
            return
        self.send_json(
            200,
            {
                "message": "9 January slot approved, emailed to both participants, and moved successfully.",
                "sent_recipients": sent_recipients,
            },
        )

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.address_string()} - {format % args}")


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    server = HTTPServer((host, port), DashboardHandler)
    print(f"IoTA reply dashboard listening on {host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping dashboard.")
    finally:
        server.server_close()
