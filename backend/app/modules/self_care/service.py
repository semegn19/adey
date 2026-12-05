"""Self-care feed and relationship self-assessment service (F-16, F-19)."""

import json
import uuid
from typing import Any

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import ActorContext
from app.core.exceptions import (
    ConsentRequiredError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from app.core.i18n import resolve_i18n
from app.core.security import FieldEncryptor
from app.modules.consent.service import has_active_consent
from app.modules.self_care.models import (
    MoodCheckIn,
    SelfAssessmentRecord,
    SelfAssessmentTemplate,
    SelfCareItem,
)
from app.modules.self_care.schemas import (
    AssessmentQuestionView,
    AssessmentRecommendation,
    MoodCheckInRequest,
    MoodCheckInResponse,
    MoodHistoryResponse,
    MoodValue,
    SavedAssessmentResponse,
    SelfAssessmentEvaluateRequest,
    SelfAssessmentEvaluateResponse,
    SelfAssessmentTemplateResponse,
    SelfCareCreateRequest,
    SelfCareItemResponse,
)

_FREQUENCY_SCORE = {"never": 0, "sometimes": 1, "often": 2, "skipped": 0}
_REVERSE_FREQUENCY_SCORE = {"never": 2, "sometimes": 1, "often": 0, "skipped": 0}

_RECOMMENDATION_CATALOG: dict[str, dict[str, Any]] = {
    "safety_plan": {
        "page": "emergency",
        "title": {
            "en": "Review safety options & trusted contacts",
            "am": "የደህንነት አማራጮችንና የታመኑ ሰዎችን ይገምግሙ",
            "om": "Filannoowwan nageenyaa fi namoota amanamoo ilaali",
            "ti": "ናይ ድሕነት ኣማራጺታትን እሙናት ሰባትን ርኣዪ",
            "so": "Dib u eeg ikhtiyaarrada badbaadada iyo xiriirrada la aamino",
        },
        "description": {
            "en": "Set up discreet SOS contacts, duress mode, or plan a safe exit on your own terms.",
            "am": "ሚስጥራዊ የSOS እውቂያዎችን ያዘጋጁ ወይም በራስዎ ፍጥነት የደህንነት እቅድ ያውጡ።",
            "om": "Quunnamtii SOS iccitii qopheessi ykn akkaataa siif mijatuun karoora nageenyaa qabadhu.",
            "ti": "ምስጢራዊ SOS ርክባት ኣዳልዊ ወይ ብናይ ባዕልኺ ፍጥነት መደብ ድሕነት ኣውጽኢ።",
            "so": "Deji xiriirrada SOS ee qarsoodiga ah ama qorshee badbaado adigoo xor ah.",
        },
    },
    "support_directory": {
        "page": "support",
        "title": {
            "en": "Explore verified support & helplines",
            "am": "የተረጋገጡ የድጋፍ ማዕከላትንና የእርዳታ መስመሮችን ይመልከቱ",
            "om": "Giddugala deeggarsaa mirkanaa’oo fi sarara gargaarsaa ilaali",
            "ti": "ዝተረጋገጹ ማእከላት ደገፍን መስመራት ሓገዝን ርኣዪ",
            "so": "Sahami taageerada la xaqiijiyay iyo khadadka caawimada",
        },
        "description": {
            "en": "Find one-stop centers, legal aid, psychosocial counselors, and shelters near you.",
            "am": "በአቅራቢያዎ የሚገኙ የአንድ መስኮት ማዕከላትን፣ የህግ እርዳታን፣ አማካሪዎችንና መጠለያዎችን ያግኙ።",
            "om": "Giddugala tokkichaa, deeggarsa seeraa, gorsitootaa fi bakka qubannaa naannoo kee argadhu.",
            "ti": "ኣብ ከባቢኺ ዝርከቡ ማእከላት፣ ሕጋዊ ሓገዝ፣ ኣማኸርትን መዕቆብን ርኸቢ።",
            "so": "Ka hel xarumo hal-meel ah, kaalmo sharci, la-taliyeyaal, iyo hoy kuu dhow.",
        },
    },
    "incident_diary": {
        "page": "incidents",
        "title": {
            "en": "Keep a private encrypted diary",
            "am": "ሚስጥራዊ የተመሰጠረ ማስታወሻ ይያዙ",
            "om": "Yaadannoo dhuunfaa icciitiidhaan eegamu qabadhu",
            "ti": "ምስጢራዊ ዝተመስጠረ መዝገብ ሓዚ",
            "so": "Hayso xusuus-qor qarsoodi ah oo sir ah",
        },
        "description": {
            "en": "Safely record dates or details in an encrypted log only you control.",
            "am": "እርስዎ ብቻ በሚቆጣጠሩት የተመሰጠረ መዝገብ ቀናትንና ዝርዝሮችን በደህና ያስቀምጡ።",
            "om": "Guyyootaa fi bal’ina isaa galmee iccitii ati qofti to’attu keessatti eeggadhu.",
            "ti": "ዕለታትን ዝርዝራትን ንስኺ ጥራይ እትቆጻጸርዮ ምስጢራዊ መዝገብ ብድሕነት ኣቐምጢ።",
            "so": "Si ammaan ah ugu kaydi taariikho ama faahfaahin diiwaan sir ah oo adigu keliya maamusho.",
        },
    },
    "digital_safety": {
        "page": "guide/digital",
        "title": {
            "en": "Strengthen digital & phone privacy",
            "am": "የዲጂታልና የስልክ ግላዊነትዎን ያጠናክሩ",
            "om": "Iccitii bilbilaa fi dijitaalaa kee cimsi",
            "ti": "ናይ ዲጂታልን ተሌፎንን ምስጢርነትኪ ኣሐይሊ",
            "so": "Xooji asturnaanta taleefanka iyo dhijitaalka",
        },
        "description": {
            "en": "Learn practical steps for device privacy, location permissions, and Adey’s camouflage cover.",
            "am": "ስለ መሳሪያ ግላዊነት፣ የአካባቢ ፈቃዶችና ስለ አደይ የሽፋን ካላንደር ተግባራዊ እርምጃዎችን ይወቁ።",
            "om": "Tarkaanfii qabatamaa iccitii bilbilaa, eeyyama iddoo fi haguuggii kaalaandarii Adey baradhu.",
            "ti": "ብዛዕባ ምስጢርነት መሳርሒ፣ ፍቓድ ቦታን ናይ ኣደይ መሸፈኒ ካላንደርን ግብራዊ ስጉምትታት ተማሃሪ።",
            "so": "Baro tallaabooyin wax ku ool ah oo ku saabsan asturnaanta qalabka iyo daboolka qarinta ee Adey.",
        },
    },
    "ask_adey": {
        "page": "ask",
        "title": {
            "en": "Ask Adey privately",
            "am": "አደይን በግል ይጠይቁ",
            "om": "Adey kophaatti gaafadhu",
            "ti": "ንኣደይ ብግሊ ሕተቲ",
            "so": "Si qarsoodi ah u weydii Adey",
        },
        "description": {
            "en": "Explore rights, boundaries, and local options in a private conversation.",
            "am": "ስለ መብቶች፣ ድንበሮችና የአካባቢ አማራጮች በግል ውይይት ይመርምሩ።",
            "om": "Mirga, daangaa fi filannoowwan naannoo marii dhuunfaatiin qoradhu.",
            "ti": "ብዛዕባ መሰላት፣ ዶባትን ከባብያዊ ኣማራጺታትን ብግላዊ ዝርርብ ርኣዪ።",
            "so": "Ku baadh xuquuqda, xuduudaha, iyo ikhtiyaarrada maxalliga ah wada-hadal gaar ah.",
        },
    },
    "community_circles": {
        "page": "circles",
        "title": {
            "en": "Connect in anonymous circles",
            "am": "በስም-አልባ ክበቦች ውስጥ ይገናኙ",
            "om": "Gareewwan maqaa dhoksaan wal qunnami",
            "ti": "ብስም-ኣልቦ ክበባት ተራኸቢ",
            "so": "Ku xidhnow goobo qarsoodi ah",
        },
        "description": {
            "en": "Hear from other women in moderated, pseudonymous support circles.",
            "am": "ቁጥጥር በሚደረግባቸው የብዕር ስም ክበቦች ውስጥ ከሌሎች ሴቶች ጋር ይገናኙ።",
            "om": "Gareewwan deeggarsaa maqaa dhoksaa to’ataman keessatti dubartoota biroo waliin wal argi.",
            "ti": "ኣብ ዝተቖጻጸሩ ናይ ብርዒ ስም ክበባት ምስ ካልኦት ኣንስቲ ተራኸቢ።",
            "so": "La xidhiidh haweenka kale ee ku jira goobaha taageerada ee magaca qarsoodiga ah.",
        },
    },
    "wellbeing_reading": {
        "page": "reading",
        "title": {
            "en": "Explore healthy boundaries reading",
            "am": "ስለ ጤናማ ድንበሮች ንባቦችን ይመልከቱ",
            "om": "Barreeffama daangaa fayyaa ilaali",
            "ti": "ብዛዕባ ጥዕናዊ ዶባት ንባባት ርኣዪ",
            "so": "Akhri maqaallada xuduudaha caafimaadka qaba",
        },
        "description": {
            "en": "Short articles on mutual respect, communication, and everyday emotional wellbeing.",
            "am": "ስለ መከባበር፣ ግንኙነትና የዕለት ተዕለት ስሜታዊ ደህንነት አጭር ጽሑፎች።",
            "om": "Barreeffamoota gaggabaaboo kabaja walii, waliigaltee fi fayyaa miiraa irratti.",
            "ti": "ብዛዕባ ምክብባር፣ ርክብን መዓልታዊ ስምዒታዊ ደሓንን ሓጸርቲ ጽሑፋት።",
            "so": "Maqaallo gaagaaban oo ku saabsan ixtiraamka, wada-hadalka, iyo fayo-qabka shucuurta.",
        },
    },
}


def _build_recommendations(
    *,
    lang: str,
    reflection_band: str,
    flagged_domains: list[str],
    critical_trigger: bool,
    has_support_network: bool | None,
) -> list[AssessmentRecommendation]:
    keys: list[str] = []
    if critical_trigger or reflection_band == "elevated" or "physical_safety" in flagged_domains:
        keys.extend(["safety_plan", "support_directory", "incident_diary"])
    elif reflection_band == "moderate":
        keys.extend(["support_directory", "ask_adey"])

    if "digital" in flagged_domains and "digital_safety" not in keys:
        keys.append("digital_safety")
    if "economic" in flagged_domains and "support_directory" not in keys:
        keys.append("support_directory")
    if "respect_emotional" in flagged_domains and "incident_diary" not in keys and reflection_band != "low":
        keys.append("incident_diary")
    if has_support_network is False or "autonomy" in flagged_domains:
        if "community_circles" not in keys:
            keys.append("community_circles")
        if "ask_adey" not in keys:
            keys.append("ask_adey")

    if not keys:
        keys = ["wellbeing_reading", "ask_adey", "support_directory"]

    out: list[AssessmentRecommendation] = []
    for key in keys[:4]:
        meta = _RECOMMENDATION_CATALOG.get(key)
        if not meta:
            continue
        out.append(
            AssessmentRecommendation(
                key=key,
                page=meta["page"],
                title=resolve_i18n(meta["title"], requested_lang=lang),
                description=resolve_i18n(meta["description"], requested_lang=lang),
            )
        )
    return out


async def list_self_care_feed(
    db: AsyncSession,
    *,
    lang: str,
    item_type: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[SelfCareItemResponse]:
    """Return non-distressing published self-care content (FR-190, FR-191)."""
    stmt = (
        select(SelfCareItem)
        .where(SelfCareItem.is_published.is_(True))
        .order_by(SelfCareItem.display_order, SelfCareItem.created_at)
    )
    if item_type:
        stmt = stmt.where(SelfCareItem.item_type == item_type)

    rows = (await db.execute(stmt.offset(offset).limit(limit))).scalars().all()
    return [
        SelfCareItemResponse(
            id=row.id,
            item_type=row.item_type,
            title=resolve_i18n(
                row.title_i18n,
                requested_lang=lang,
                review_status=row.translation_review_status,
            ),
            content=resolve_i18n(
                row.content_i18n,
                requested_lang=lang,
                review_status=row.translation_review_status,
            ),
            duration_minutes=row.duration_minutes,
            display_order=row.display_order,
        )
        for row in rows
    ]


async def create_self_care_item(
    db: AsyncSession,
    *,
    payload: SelfCareCreateRequest,
) -> SelfCareItemResponse:
    row = SelfCareItem(
        item_type=payload.item_type,
        title_i18n=payload.title_i18n,
        content_i18n=payload.content_i18n,
        translation_review_status=payload.translation_review_status,
        duration_minutes=payload.duration_minutes,
        display_order=payload.display_order,
        is_published=payload.is_published,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return SelfCareItemResponse(
        id=row.id,
        item_type=row.item_type,
        title=resolve_i18n(row.title_i18n, requested_lang="en"),
        content=resolve_i18n(row.content_i18n, requested_lang="en"),
        duration_minutes=row.duration_minutes,
        display_order=row.display_order,
    )


async def _get_active_template(db: AsyncSession) -> SelfAssessmentTemplate:
    template = (
        await db.execute(
            select(SelfAssessmentTemplate)
            .where(SelfAssessmentTemplate.is_active.is_(True))
            .order_by(desc(SelfAssessmentTemplate.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if template is None:
        raise NotFoundError("No active self-assessment checklist is configured.")
    return template


async def get_current_assessment(
    db: AsyncSession,
    *,
    lang: str,
) -> SelfAssessmentTemplateResponse:
    tpl = await _get_active_template(db)
    questions = [
        AssessmentQuestionView(
            id=q["id"],
            category=q["category"],
            domain=str(q.get("domain") or q["category"]),
            domain_label=(
                resolve_i18n(q["domain_label_i18n"], requested_lang=lang)
                if q.get("domain_label_i18n")
                else None
            ),
            prompt=resolve_i18n(q["prompt_i18n"], requested_lang=lang, safety_sensitive=True),
            help_text=(
                resolve_i18n(q["help_text_i18n"], requested_lang=lang)
                if q.get("help_text_i18n")
                else None
            ),
            quick_checkin=bool(q.get("quick_checkin", False)),
            reverse_scored=bool(q.get("reverse_scored", False)),
        )
        for q in tpl.questions
    ]
    return SelfAssessmentTemplateResponse(
        version=tpl.version,
        title=resolve_i18n(tpl.title_i18n, requested_lang=lang),
        disclaimer=resolve_i18n(tpl.disclaimer_i18n, requested_lang=lang, safety_sensitive=True),
        questions=questions,
    )


async def evaluate_assessment(
    db: AsyncSession,
    *,
    actor: ActorContext | None,
    lang: str,
    payload: SelfAssessmentEvaluateRequest,
) -> SelfAssessmentEvaluateResponse:
    """Statelessly evaluate self-reflection responses unless save=True with explicit consent."""
    tpl = await _get_active_template(db)
    q_map: dict[str, dict[str, Any]] = {q["id"]: q for q in tpl.questions}

    total_score = 0
    domain_scores: dict[str, int] = {}
    domain_has_often: set[str] = set()
    critical_trigger = False
    has_support_network: bool | None = None

    for item in payload.answers:
        q = q_map.get(item.question_id)
        if q is None or item.frequency == "skipped":
            continue

        weight = int(q.get("weight", 1))
        is_reverse = bool(q.get("reverse_scored", False))
        score_map = _REVERSE_FREQUENCY_SCORE if is_reverse else _FREQUENCY_SCORE
        pts = weight * score_map[item.frequency]
        total_score += pts

        if is_reverse and q.get("domain") == "support_network":
            has_support_network = item.frequency in ("sometimes", "often")
            continue

        domain = str(q.get("domain") or q.get("category") or "general")
        domain_scores[domain] = domain_scores.get(domain, 0) + _FREQUENCY_SCORE[item.frequency]
        if item.frequency == "often":
            domain_has_often.add(domain)

        crit_min = q.get("critical_min_frequency")
        if crit_min in _FREQUENCY_SCORE and (
            _FREQUENCY_SCORE[item.frequency] >= _FREQUENCY_SCORE[crit_min]
        ):
            critical_trigger = True

    flagged_domains = [
        dom
        for dom, sc in sorted(domain_scores.items(), key=lambda pair: pair[1], reverse=True)
        if sc >= 2 or dom in domain_has_often
    ]

    selected_band = tpl.guidance_bands[-1]
    if not critical_trigger:
        for band in tpl.guidance_bands:
            if total_score <= int(band["max_score"]):
                selected_band = band
                break

    band_name = str(selected_band["band"])

    saved_id: uuid.UUID | None = None
    saved = False
    if payload.save:
        if actor is None:
            raise UnauthorizedError(
                "A guest or registered session token is required to save reflections."
            )
        has_consent = await has_active_consent(
            db,
            subject_type=actor.subject_type,
            subject_id=actor.subject_id,
            purpose="self_assessment_save",
        )
        if not has_consent:
            raise ConsentRequiredError(
                "Explicit consent for 'self_assessment_save' is required to save responses.",
                details={"purpose": "self_assessment_save"},
            )

        encryptor = FieldEncryptor()
        serialized = json.dumps(
            {
                "answers": [a.model_dump() for a in payload.answers],
                "flagged_domains": flagged_domains,
                "context_relation": payload.context_relation,
            }
        )
        record = SelfAssessmentRecord(
            subject_type=actor.subject_type,
            subject_id=actor.subject_id,
            template_version=tpl.version,
            responses_encrypted=encryptor.encrypt_text(serialized),
            reflection_band=band_name,
        )
        db.add(record)
        await db.commit()
        await db.refresh(record)
        saved = True
        saved_id = record.id

    recommendations = _build_recommendations(
        lang=lang,
        reflection_band=band_name,
        flagged_domains=flagged_domains,
        critical_trigger=critical_trigger,
        has_support_network=has_support_network,
    )

    return SelfAssessmentEvaluateResponse(
        template_version=tpl.version,
        disclaimer=resolve_i18n(tpl.disclaimer_i18n, requested_lang=lang, safety_sensitive=True),
        reflection_band=band_name,
        guidance=resolve_i18n(selected_band["guidance_i18n"], requested_lang=lang),
        support_note=(
            "If you feel unsafe or would like someone to talk to, explore the Support Directory "
            "or Emergency Resources at any time."
        ),
        flagged_domains=flagged_domains,
        critical_trigger=critical_trigger,
        has_support_network=has_support_network,
        recommendations=recommendations,
        saved=saved,
        saved_record_id=saved_id,
    )


def _unpack_saved_payload(raw_json: str) -> tuple[list[dict[str, str]], list[str]]:
    parsed = json.loads(raw_json)
    if isinstance(parsed, list):
        return parsed, []
    if isinstance(parsed, dict):
        answers = parsed.get("answers")
        flagged = parsed.get("flagged_domains")
        return (
            answers if isinstance(answers, list) else [],
            [str(d) for d in flagged] if isinstance(flagged, list) else [],
        )
    return [], []


async def list_saved_assessments(
    db: AsyncSession,
    *,
    actor: ActorContext,
) -> list[SavedAssessmentResponse]:
    rows = (
        await db.execute(
            select(SelfAssessmentRecord)
            .where(
                SelfAssessmentRecord.subject_type == actor.subject_type,
                SelfAssessmentRecord.subject_id == actor.subject_id,
            )
            .order_by(desc(SelfAssessmentRecord.created_at))
        )
    ).scalars().all()
    encryptor = FieldEncryptor()
    out: list[SavedAssessmentResponse] = []
    for row in rows:
        answers, flagged_domains = _unpack_saved_payload(
            encryptor.decrypt_text(row.responses_encrypted)
        )
        out.append(
            SavedAssessmentResponse(
                id=row.id,
                template_version=row.template_version,
                reflection_band=row.reflection_band,
                flagged_domains=flagged_domains,
                answers=answers,
                created_at=row.created_at,
            )
        )
    return out


async def delete_saved_assessment(
    db: AsyncSession,
    *,
    record_id: uuid.UUID,
    actor: ActorContext,
) -> None:
    row = (
        await db.execute(select(SelfAssessmentRecord).where(SelfAssessmentRecord.id == record_id))
    ).scalar_one_or_none()
    if row is None:
        raise NotFoundError("Saved reflection not found.")
    if row.subject_type != actor.subject_type or row.subject_id != actor.subject_id:
        raise ForbiddenError("You cannot delete another user's saved reflection.")
    await db.delete(row)
    await db.commit()


def _mood_to_response(row: MoodCheckIn, encryptor: FieldEncryptor | None = None) -> MoodCheckInResponse:
    note: str | None = None
    if row.note_encrypted:
        enc = encryptor or FieldEncryptor()
        note = enc.decrypt_text(row.note_encrypted)
    mood: MoodValue = row.mood  # type: ignore[assignment]
    return MoodCheckInResponse(
        id=row.id,
        mood=mood,
        note=note,
        created_at=row.created_at,
    )


async def record_mood_checkin(
    db: AsyncSession,
    *,
    actor: ActorContext,
    payload: MoodCheckInRequest,
) -> MoodCheckInResponse:
    """Persist a private per-actor mood check-in."""
    encryptor = FieldEncryptor()
    encrypted_note = (
        encryptor.encrypt_text(payload.note.strip())
        if payload.note and payload.note.strip()
        else None
    )
    row = MoodCheckIn(
        subject_type=actor.subject_type,
        subject_id=actor.subject_id,
        mood=payload.mood,
        note_encrypted=encrypted_note,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return _mood_to_response(row, encryptor=encryptor)


async def get_mood_history(
    db: AsyncSession,
    *,
    actor: ActorContext,
    limit: int = 10,
) -> MoodHistoryResponse:
    """Return the latest and recent mood check-ins for the current actor."""
    rows = (
        await db.execute(
            select(MoodCheckIn)
            .where(
                MoodCheckIn.subject_type == actor.subject_type,
                MoodCheckIn.subject_id == actor.subject_id,
            )
            .order_by(desc(MoodCheckIn.created_at))
            .limit(limit)
        )
    ).scalars().all()
    encryptor = FieldEncryptor() if any(r.note_encrypted for r in rows) else None
    items = [_mood_to_response(row, encryptor=encryptor) for row in rows]
    return MoodHistoryResponse(
        latest=items[0] if items else None,
        history=items,
    )
