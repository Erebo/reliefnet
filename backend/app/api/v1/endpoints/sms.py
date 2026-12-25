import json
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.core.security import require_role
from backend.app.models.sms import SMSMessage
from backend.app.models.report import CommunityReport
from backend.app.models.user import User
from backend.app.models.enums import ReportSource, ReportStatus, SeverityLevel
from backend.app.schemas.sms import SMSSimulationRequest, SMSMessageOut, SMSParseResult
from backend.app.nlp.inference import parse_sms_report
from backend.app.services.audit_service import log_audit_event
from backend.app.sms.provider import verify_infobip_signature, verify_twilio_signature

router = APIRouter()


@router.post("/webhook", response_model=SMSParseResult)
async def inbound_sms_webhook(
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Standard HTTP webhook for external SMS gateways (Twilio & Infobip).
    Authenticated via HMAC signature headers (X-Twilio-Signature or
    X-Infobip-Signature / X-Webhook-Signature / X-Hub-Signature-256), not user login.
    """
    raw_body = await request.body()
    twilio_sig = request.headers.get("X-Twilio-Signature")
    infobip_sig = (
        request.headers.get("X-Infobip-Signature")
        or request.headers.get("X-Webhook-Signature")
        or request.headers.get("X-Hub-Signature-256")
    )

    if not twilio_sig and not infobip_sig:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing webhook signature header.",
        )

    secret = (settings.SMS_WEBHOOK_SECRET or settings.SMS_API_SECRET or "").strip()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Webhook signature verification secret is not configured.",
        )

    content_type = (request.headers.get("content-type") or "").lower()
    form_params: dict[str, str] = {}
    sender: str | None = None
    body_text: str | None = None
    message_sid: str | None = None

    if "application/json" in content_type:
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except Exception:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload.")
        # Support both direct fields (From/Body) and Infobip results[0] structure
        if isinstance(payload, dict) and isinstance(payload.get("results"), list) and payload["results"]:
            first = payload["results"][0]
            sender = first.get("from") or first.get("sender")
            body_text = first.get("text") or first.get("cleanText")
            message_sid = first.get("messageId")
        elif isinstance(payload, dict):
            sender = payload.get("From") or payload.get("from") or payload.get("sender")
            body_text = payload.get("Body") or payload.get("body") or payload.get("text")
            message_sid = payload.get("MessageSid") or payload.get("messageId")
    else:
        form = await request.form()
        form_params = {str(k): str(v) for k, v in form.items()}
        sender = form_params.get("From") or form_params.get("from")
        body_text = form_params.get("Body") or form_params.get("body") or form_params.get("text")
        message_sid = form_params.get("MessageSid") or form_params.get("messageId")

    verified = False
    if twilio_sig:
        verified = verify_twilio_signature(str(request.url), form_params, twilio_sig, secret)
    elif infobip_sig:
        verified = verify_infobip_signature(raw_body, infobip_sig, secret)

    if not verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid webhook signature.",
        )

    if not sender or not body_text:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Webhook payload must include sender (From) and message body (Body).",
        )

    return process_inbound_sms(sender=sender, body=body_text, message_sid=message_sid, db=db)


@router.post("/simulate", response_model=SMSParseResult)
def simulate_sms(
    req: SMSSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "OPERATOR"])),
):
    """
    Operator SMS Simulator: Ingests simulated Bangla/English crisis messages
    through the identical processing and parser pipeline.
    """
    sid = f"SIM_{hash(req.sender + req.message)}"
    result = process_inbound_sms(
        sender=req.sender,
        body=req.message,
        message_sid=sid,
        db=db,
        user_id=current_user.id,
        actor_name=current_user.full_name,
    )
    return result


def process_inbound_sms(
    sender: str,
    body: str,
    message_sid: str,
    db: Session,
    user_id: int = None,
    actor_name: str = "SMS Ingestion Gateway"
) -> SMSParseResult:
    """Core deterministic processing pipeline for inbound SMS messages."""
    parsed = parse_sms_report(sender=sender, raw_message=body)

    # 1. Store raw SMS record in audit table
    sms_record = SMSMessage(
        message_sid=message_sid,
        sender=sender,
        recipient="+8801700000000",
        body=body,
        direction="INBOUND",
        is_processed=True,
        parsed_location=parsed.get("location"),
        parsed_need=parsed.get("need_type_string"),
        parsed_severity=parsed.get("severity"),
        parsed_people=parsed.get("people_affected"),
        parsed_households=parsed.get("households_affected"),
        processing_notes=f"Location confidence: {parsed.get('location_confidence')}"
    )
    db.add(sms_record)
    db.flush()

    # 2. Create CommunityReport in database
    report = CommunityReport(
        source=ReportSource.SMS,
        sender_phone=sender,
        reporter_name=f"SMS Sender ({sender[-4:]})",
        raw_message=body,
        division=parsed.get("division"),
        district=parsed.get("district"),
        upazila=parsed.get("upazila"),
        union=parsed.get("union"),
        latitude=parsed.get("lat"),
        longitude=parsed.get("lon"),
        location_confidence=parsed.get("location_confidence"),
        need_type=parsed.get("need_type_string"),
        severity=SeverityLevel(parsed.get("severity")),
        people_affected=parsed.get("people_affected"),
        households_affected=parsed.get("households_affected"),
        is_trapped=parsed.get("is_trapped", False),
        status=ReportStatus.UNVERIFIED,
        notes=f"Ingested via SMS Pipeline (Message ID #{sms_record.id})"
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    # 3. Log Audit Trail
    log_audit_event(
        db=db,
        action="SMS_REPORT_INGESTED",
        entity_type="CommunityReport",
        entity_id=report.id,
        user_id=user_id,
        actor_name=actor_name,
        details=f"Ingested SMS from {sender} -> {parsed.get('upazila')}, {parsed.get('district')} ({parsed.get('severity')})"
    )

    return SMSParseResult(
        raw_message=body,
        sender=sender,
        location=parsed.get("location"),
        division=parsed.get("division"),
        district=parsed.get("district"),
        upazila=parsed.get("upazila"),
        union=parsed.get("union"),
        location_confidence=parsed.get("location_confidence"),
        need_types=parsed.get("need_types", []),
        severity=parsed.get("severity"),
        people_affected=parsed.get("people_affected"),
        households_affected=parsed.get("households_affected"),
        is_urgent=parsed.get("is_urgent", False),
        report_id=report.id
    )


@router.get("/messages", response_model=List[SMSMessageOut])
def get_sms_messages(
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(["ADMIN", "OPERATOR"])),
):
    """Retrieve raw incoming/outgoing SMS history."""
    return db.query(SMSMessage).order_by(SMSMessage.received_at.desc()).limit(limit).all()
