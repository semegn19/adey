"""Deduplicated importer for researched Ethiopian GBV directory CSVs and hotlines."""

import csv
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.directory.models import ServiceListing
from app.modules.resources.models import Resource

_SERVICE_TYPE_MAP: dict[str, str] = {
    "S1": "health",
    "S2": "one_stop_centre",
    "S3": "legal",
    "S4": "police",
    "S5": "social",
    "S6": "psychosocial",
    "S7": "shelter",
    "S9": "humanitarian",
    "S10": "economic",
    "S11": "helpline",
}

# Overlapping OSCs already represented with Nov 2026 updates in GBV_services.csv
_OSC_OVERLAP_PREFIXES = (
    "gandhi memorial hospital one-stop center",
    "menelik ii referral hospital one-stop center",
    "chifra hospital one-stop center",
    "arba minch referral hospital one-stop center",
    "gambella general hospital one-stop center",
    "assosa one-stop center",
)


def _clean_text(val: str | None) -> str | None:
    if val is None:
        return None
    stripped = val.strip()
    if not stripped or stripped.lower() in ("not stated", "not found"):
        return None
    return stripped


def _is_confidential_shelter(
    *,
    category: str,
    raw_address: str | None,
    notes: str | None,
) -> bool:
    """Keep confidential shelters/safe houses out of public map listings."""
    if category == "shelter":
        return True
    addr_low = (raw_address or "").lower()
    notes_low = (notes or "").lower()
    if "do not map" in addr_low:
        return True
    if "safe housing component kept confidential" in notes_low:
        return True
    return False


def _build_address_text(
    *,
    raw_address: str | None,
    host: str | None,
    woreda: str | None,
    zone: str | None,
    city: str | None,
    region: str,
    facility_meta: dict[str, Any] | None,
) -> str | None:
    """Build a clear public address from explicit landmark, host facility, or admin area."""
    cleaned_addr = _clean_text(raw_address)
    note_suffix: str | None = None
    if cleaned_addr and cleaned_addr.lower().startswith("not stated"):
        # Extract parenthetical note like "not stated (intake via Call Centre)"
        rest = cleaned_addr[len("not stated") :].strip()
        if rest.startswith("(") and rest.endswith(")"):
            note_suffix = rest[1:-1].strip()
        cleaned_addr = None

    parts: list[str] = []
    seen_lower: list[str] = []

    def _add_part(candidate: str | None) -> None:
        if not candidate:
            return
        text = candidate.strip()
        if not text:
            return
        low = text.lower()
        if any(low in existing or existing in low for existing in seen_lower):
            return
        parts.append(text)
        seen_lower.append(low)

    if cleaned_addr:
        _add_part(cleaned_addr)

    cleaned_host = _clean_text(host)
    if cleaned_host and not cleaned_addr:
        # Avoid repeating generic parenthetical notes if host is useful
        _add_part(cleaned_host)

    # Include street/neighborhood from exact Nominatim facility lookup when helpful
    if facility_meta and not cleaned_addr:
        display_name = str(facility_meta.get("display_name") or "")
        osm_parts = [p.strip() for p in display_name.split(",") if p.strip()]
        # Skip leading facility name and trailing country/region noise; take up to 2 local segments
        local_segments = [
            seg
            for seg in osm_parts[1:4]
            if seg.lower() not in ("ኢትዮጵያ", "ethiopia")
            and not seg.isdigit()
        ]
        for seg in local_segments[:2]:
            _add_part(seg)

    _add_part(woreda)
    _add_part(zone)
    _add_part(city)
    _add_part(region)

    if not parts:
        return None
    joined = ", ".join(parts)
    if note_suffix and note_suffix.lower() not in joined.lower():
        joined = f"{joined} ({note_suffix})"
    return joined[:300]


def _parse_phones(raw: str | None) -> list[dict[str, str]]:
    cleaned = _clean_text(raw)
    if not cleaned:
        return []
    parts = [p.strip() for p in cleaned.split(";") if p.strip()]
    return [{"label": "Public", "number": p} for p in parts]


def _load_geocodes(data_dir: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    geo_path = data_dir / "geocoded_coords.json"
    if not geo_path.is_file():
        return {}, {}
    payload = json.loads(geo_path.read_text(encoding="utf-8"))
    return payload.get("facilities", {}), payload.get("cities", {})


def _parse_csv_coord(raw: str | None) -> float | None:
    cleaned = _clean_text(raw)
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _resolve_coords(
    *,
    name: str,
    csv_lat: float | None,
    csv_lng: float | None,
    facilities: dict[str, Any],
) -> tuple[float | None, float | None, str]:
    # Only return verified facility coordinates; never approximate to city centers.
    if csv_lat is not None and csv_lng is not None:
        return csv_lat, csv_lng, "exact_facility"
    if name in facilities:
        hit = facilities[name]
        return float(hit["lat"]), float(hit["lng"]), "exact_facility"
    return None, None, "none"


def _parse_accessibility(raw: str | None) -> list[str]:
    cleaned = _clean_text(raw)
    if not cleaned:
        return []
    return [t.strip().lower().replace(" ", "_") for t in cleaned.split(",") if t.strip()]


def _upsert_researched_listing(
    db: AsyncSession,
    *,
    existing_by_ref: dict[str, ServiceListing],
    ext_ref: str,
    name: str,
    category: str,
    region: str,
    zone: str | None,
    woreda: str | None,
    city: str | None,
    host: str | None,
    raw_address: str | None,
    hours: str | None,
    confidence: str,
    op_status: str,
    services_summary: str | None,
    website: str | None,
    phone_numbers: list[dict[str, str]],
    accessibility_tags: list[str],
    provenance_src: str,
    notes: str | None,
    facilities: dict[str, Any],
    now: datetime,
    csv_lat: float | None = None,
    csv_lng: float | None = None,
    coord_source: str | None = None,
) -> bool:
    """Insert or sync a researched CSV directory listing; returns True if newly inserted."""
    is_shelter = _is_confidential_shelter(
        category=category,
        raw_address=raw_address,
        notes=notes,
    )
    do_not_map = is_shelter or "do not map" in f"{raw_address or ''} {notes or ''}".lower()
    is_high_operational = confidence == "HIGH" and op_status == "operational"
    # Expose non-HIGH public listings (MEDIUM/LOW) too, while keeping shelters hidden
    ver_status = "pending" if is_shelter else "approved"
    avail_verified = bool(is_high_operational and hours is not None)
    accepts_referrals = bool(is_high_operational and not is_shelter)

    if do_not_map:
        lat, lng, precision = None, None, "none"
    else:
        lat, lng, precision = _resolve_coords(
            name=name,
            csv_lat=csv_lat,
            csv_lng=csv_lng,
            facilities=facilities,
        )
    address_text = _build_address_text(
        raw_address=raw_address,
        host=host,
        woreda=woreda,
        zone=zone,
        city=city,
        region=region,
        facility_meta=facilities.get(name) if precision == "exact_facility" else None,
    )
    if precision == "exact_facility":
        src_note = coord_source or (facilities.get(name) or {}).get("source") or "Verified facility"
        provenance = f"{provenance_src[:170]} | Coords: {src_note[:60]}"
    else:
        provenance = provenance_src[:255]
    provenance = provenance[:255]

    existing = existing_by_ref.get(ext_ref)
    if existing is not None:
        if existing.address_text != address_text:
            existing.address_text = address_text
        if (
            existing.lat != lat
            or existing.lng != lng
            or existing.coordinate_precision != precision
        ):
            existing.lat = lat
            existing.lng = lng
            existing.coordinate_precision = precision
        if existing.verification_status != ver_status:
            existing.verification_status = ver_status
        if existing.confidence != confidence:
            existing.confidence = confidence
        if existing.accepts_referrals != accepts_referrals:
            existing.accepts_referrals = accepts_referrals
        if existing.availability_verified != avail_verified:
            existing.availability_verified = avail_verified
        if existing.operating_hours != hours:
            existing.operating_hours = hours
        if existing.services_summary != services_summary:
            existing.services_summary = services_summary
        if existing.website != website:
            existing.website = website
        if existing.phone_numbers != phone_numbers:
            existing.phone_numbers = phone_numbers
        if existing.source_provenance != provenance:
            existing.source_provenance = provenance
        return False

    row = ServiceListing(
        external_ref=ext_ref,
        name_i18n={"en": name},
        category=category,
        region=region,
        zone=zone,
        woreda=woreda,
        city=city,
        address_text=address_text,
        lat=lat,
        lng=lng,
        coordinate_precision=precision,
        services_summary=services_summary,
        website=website,
        confidence=confidence,
        phone_numbers=phone_numbers,
        operating_hours=hours,
        accepts_referrals=accepts_referrals,
        availability_verified=avail_verified,
        accessibility_tags=accessibility_tags,
        verification_status=ver_status,
        source_provenance=provenance,
        last_checked_at=now if is_high_operational else None,
    )
    db.add(row)
    existing_by_ref[ext_ref] = row
    return True


async def import_researched_directory(db: AsyncSession, *, data_dir: Path) -> dict[str, int]:
    """Idempotently import GBV_services.csv, One-stop-centers.csv, and active hotlines."""
    facilities, _ = _load_geocodes(data_dir)
    now = datetime.now(UTC)
    existing_rows = (
        await db.execute(
            select(ServiceListing).where(ServiceListing.external_ref.is_not(None))
        )
    ).scalars().all()
    existing_by_ref: dict[str, ServiceListing] = {
        row.external_ref: row for row in existing_rows if row.external_ref is not None
    }

    imported_listings = 0
    seen_refs: set[str] = set()
    gbv_csv = data_dir / "GBV_services.csv"
    if gbv_csv.is_file():
        with gbv_csv.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                ext_ref = row["id"].strip()
                seen_refs.add(ext_ref)
                if _upsert_researched_listing(
                    db,
                    existing_by_ref=existing_by_ref,
                    ext_ref=ext_ref,
                    name=row["name"].strip(),
                    category=_SERVICE_TYPE_MAP.get(row["service_type"].strip(), "other"),
                    region=row["region"].strip(),
                    zone=_clean_text(row.get("zone")),
                    woreda=_clean_text(row.get("woreda")),
                    city=_clean_text(row.get("city")),
                    host=row.get("host"),
                    raw_address=row.get("address_or_landmark"),
                    hours=_clean_text(row.get("hours")),
                    confidence=_clean_text(row.get("confidence")) or "LOW",
                    op_status=(_clean_text(row.get("status")) or "unknown").lower(),
                    services_summary=_clean_text(row.get("services")),
                    website=_clean_text(row.get("website")),
                    phone_numbers=_parse_phones(row.get("public_phone")),
                    accessibility_tags=_parse_accessibility(row.get("accessibility")),
                    provenance_src=_clean_text(row.get("source_urls"))
                    or "Researched GBV Directory",
                    notes=row.get("notes"),
                    facilities=facilities,
                    now=now,
                    csv_lat=_parse_csv_coord(row.get("latitude")),
                    csv_lng=_parse_csv_coord(row.get("longitude")),
                    coord_source=_clean_text(row.get("coordinate_source")),
                ):
                    imported_listings += 1

    osc_csv = data_dir / "One-stop-centers.csv"
    if osc_csv.is_file():
        with osc_csv.open(encoding="utf-8") as f:
            for idx, row in enumerate(csv.DictReader(f), start=1):
                name = row["center name"].strip()
                if name.lower() in _OSC_OVERLAP_PREFIXES:
                    continue
                ext_ref = f"OSC-{idx:02d}"
                seen_refs.add(ext_ref)
                if _upsert_researched_listing(
                    db,
                    existing_by_ref=existing_by_ref,
                    ext_ref=ext_ref,
                    name=name,
                    category="one_stop_centre",
                    region=row["region"].strip(),
                    zone=_clean_text(row.get("zone")),
                    woreda=_clean_text(row.get("woreda")),
                    city=_clean_text(row.get("city/town")),
                    host=row.get("host hospital"),
                    raw_address=row.get("address/landmark"),
                    hours=_clean_text(row.get("hours")),
                    confidence=_clean_text(row.get("confidence")) or "LOW",
                    op_status=(_clean_text(row.get("status")) or "unknown").lower(),
                    services_summary=_clean_text(row.get("services")),
                    website=None,
                    phone_numbers=_parse_phones(row.get("public phone")),
                    accessibility_tags=[],
                    provenance_src=_clean_text(row.get("source URLs"))
                    or "Researched OSC Directory",
                    notes=None,
                    facilities=facilities,
                    now=now,
                    csv_lat=_parse_csv_coord(row.get("latitude")),
                    csv_lng=_parse_csv_coord(row.get("longitude")),
                    coord_source=_clean_text(row.get("coordinate source")),
                ):
                    imported_listings += 1

    if gbv_csv.is_file() and osc_csv.is_file():
        for ref, existing_row in existing_by_ref.items():
            if (ref.startswith("ET-") or ref.startswith("OSC-")) and ref not in seen_refs:
                await db.delete(existing_row)

    imported_resources = await _import_verified_hotlines_and_shelter_guide(db, now=now)
    return {"listings": imported_listings, "resources": imported_resources}


def _merge_missing_i18n(
    existing: dict[str, Any] | None,
    incoming: dict[str, Any] | None,
) -> tuple[dict[str, Any], bool]:
    merged = dict(existing or {})
    changed = False
    for lang, val in (incoming or {}).items():
        if val and not (merged.get(lang) or "").strip():
            merged[lang] = val
            changed = True
    return merged, changed


async def _import_verified_hotlines_and_shelter_guide(
    db: AsyncSession,
    *,
    now: datetime,
) -> int:
    """Seed verified active hotlines from Section C (excluding closed 6388) and shelter guide."""
    existing_by_title: dict[str, Resource] = {}
    for row in (await db.execute(select(Resource))).scalars().all():
        if isinstance(row.title_i18n, dict) and row.title_i18n.get("en"):
            existing_by_title[row.title_i18n["en"]] = row

    hotline_specs: list[dict[str, Any]] = [
        {
            "category": "emergency_contact",
            "title_i18n": {
                "en": "EWLA National SGBV Legal Aid Hotline (7711)",
                "am": "የEWLA ብሔራዊ የSGBV ነፃ የሕግ እገዛ መስመር (7711)",
                "om": "Sarara Bilisaa Deeggarsa Seeraa Biyyaalessaa SGBV EWLA (7711)",
                "ti": "ናይ EWLA ሃገራዊ መስመር ነጻ ሕጋዊ ሓገዝ SGBV (7711)",
                "so": "Khadka Qaranka ee Gargaarka Sharciga SGBV ee EWLA (7711)",
            },
            "summary_i18n": {
                "en": "Toll-free legal advice, counseling, and GBV referrals nationwide.",
                "am": "በመላው አገሪቱ ነፃ የሕግ ምክር፣ የሥነ-ልቦና ምክር እና የGBV ቅብብሎሾች።",
                "om": "Biyya guutuutti gorsa seeraa bilisaa, gorsa xiin-sammuu fi ergguu GBV.",
                "ti": "ኣብ መላእ ሃገር ነጻ ሕጋዊ ምኽሪ፣ ምኽሪ ስነ-ኣእምሮን መላኣኽቲ GBVን።",
                "so": "Talo sharci oo bilaash ah, la-talin, iyo gudbinta GBV guud ahaan dalka.",
            },
            "body_i18n": {
                "en": (
                    "Operated by the Ethiopian Women Lawyers Association (EWLA). Provides free legal "
                    "advice, counseling, and referrals in Amharic, Afaan Oromo, Tigrigna, and English."
                ),
                "am": (
                    "በኢትዮጵያ የሴቶች የሕግ ባለሙያዎች ማኅበር (EWLA) የሚተዳደር። "
                    "በአማርኛ፣ በኦሮምኛ፣ በትግርኛ እና በእንግሊዝኛ ነፃ የሕግ ምክር፣ የምክር አገልግሎት እና ቅብብሎሽ ይሰጣል።"
                ),
                "om": (
                    "Waldaa Ogeeyyii Seeraa Dubartootaa Itoophiyaa (EWLA)tiin kan gaggeeffamu. "
                    "Afaan Amaaraa, Afaan Oromoo, Afaan Tigree fi Ingiliffaan gorsa seeraa bilisaa, gorsaa fi ergguu kenna."
                ),
                "ti": (
                    "ብማሕበር ሕጋዊያን ደቂ ኣንስትዮ ኢትዮጵያ (EWLA) ዝመሓደር። "
                    "ብኣምሓርኛ፣ ኦሮምኛ፣ ትግርኛን እንግሊዝኛን ነጻ ሕጋዊ ምኽሪ፣ ማዕዳን መላኣኽትን ይህብ።"
                ),
                "so": (
                    "Waxaa maamula Ururka Qareennada Haweenka Itoobiya (EWLA). Wuxuu bixiyaa talo sharci "
                    "oo bilaash ah, la-talin, iyo gudbin ku baxa Af-Axmaari, Af-Oromo, Af-Tigrinya, iyo Ingiriisi."
                ),
            },
            "contacts": [
                {"label": "Toll-free Hotline", "number": "7711"},
                {"label": "EWLA HQ", "number": "+251 11 550 8783"},
            ],
            "provenance": "EWLA 2023 Annual Report / U.S. State Dept (2026-09-17)",
            "status": "published",
        },
        {
            "category": "emergency_contact",
            "title_i18n": {
                "en": "UNHCR Ethiopia Addis Ababa GBV Call Centre",
                "am": "የUNHCR ኢትዮጵያ አዲስ አበባ የGBV የጥሪ ማዕከል",
                "om": "Wiirtuu Bilbilaa GBV UNHCR Itoophiyaa Finfinnee",
                "ti": "UNHCR ኢትዮጵያ ኣዲስ ኣበባ ማእከል ስልኪ GBV",
                "so": "Xarunta Wicitaanka GBV ee UNHCR Itoobiya Addis Ababa",
            },
            "summary_i18n": {
                "en": "GBV case management and referrals for urban refugees/asylum-seekers.",
                "am": "በከተማ ለሚገኙ ስደተኞች/ጥገኝነት ጠያቂዎች የGBV ጉዳይ አያያዝ እና ቅብብሎሾች።",
                "om": "Baqattoota/koolu-galtoota magaalaa keessaniif bulchiinsa dhimma GBV fi ergguu.",
                "ti": "ኣብ ከተማ ንዝርከቡ ስደተኛታት/ሓተትቲ ዑቕባ ምሕደራ ጉዳይ GBVን መላኣኽትን።",
                "so": "Maaraynta kiisaska GBV iyo gudbinta qaxootiga/magangalyo-doonka magaalooyinka.",
            },
            "body_i18n": {
                "en": (
                    "Intake hours: Mon-Thu 08:30-17:00, Fri 08:30-14:00. Provides confidential social "
                    "worker follow-up and consent-based referrals to One-Stop Centers and safe spaces."
                ),
                "am": (
                    "የቅበላ ሰዓት: ሰኞ–ሐሙስ 08:30–17:00፣ ዓርብ 08:30–14:00። "
                    "ሚስጥራዊ የማኅበራዊ ሠራተኛ ክትትል እና በፈቃድ ላይ የተመሠረተ ወደ አንድ መስኮት ማዕከላትና ደህንነታቸው የተጠበቁ ቦታዎች ቅብብሎሽ ይሰጣል።"
                ),
                "om": (
                    "Sa'aatii simannaa: Wixata–Kamisaa 08:30–17:00, Jimaata 08:30–14:00. "
                    "Hordoffii hojjetaa hawaasummaa iccitii fi hayyama irratti hundaa'ee gara Wiirtuuwwan One-Stop fi iddoowwan nageenyaatti ergguu kenna."
                ),
                "ti": (
                    "ሰዓታት ምቕባል: ሰኑይ–ሓሙስ 08:30–17:00፣ ዓርቢ 08:30–14:00። "
                    "ምስጢራዊ ክትትል ማሕበራዊ ሰራሕተኛን ብፍቓድ ዝተደገፈ ናብ ማእከላት ሓደ-መስኮትን ውሑሳት ቦታታትን ምልኣኽ ይህብ።"
                ),
                "so": (
                    "Saacadaha qaadashada: Isn-Kha 08:30-17:00, Jimce 08:30-14:00. Waxay bixisaa dabagal "
                    "shaqaale bulsho oo qarsoodi ah iyo gudbin ku salaysan oggolaansho oo loo diro Xarumaha Hal-Joojinta iyo goobaha ammaanka ah."
                ),
            },
            "contacts": [
                {"label": "Call Centre", "number": "0905012823"},
                {"label": "Office", "number": "+251 11 617 0590"},
            ],
            "provenance": "UNHCR Ethiopia Help Page (2026-11-17)",
            "status": "published",
        },
        {
            "category": "emergency_contact",
            "title_i18n": {
                "en": "Ethiopian Red Cross Society Emergency Ambulance (907)",
                "am": "የኢትዮጵያ ቀይ መስቀል ማኅበር የአደጋ ጊዜ አምቡላንስ (907)",
                "om": "Ambulaansii Balaa Tasaa Waldaa Fannoo Diimaa Itoophiyaa (907)",
                "ti": "ህጹጽ ኣምቡላንስ ማሕበር ቀይሕ መስቀል ኢትዮጵያ (907)",
                "so": "Ambalaasta Degdegga ah ee Ururka Bisha Cas ee Itoobiya (907)",
            },
            "summary_i18n": {
                "en": "National emergency medical ambulance dispatch and first aid.",
                "am": "ብሔራዊ የአደጋ ጊዜ የሕክምና አምቡላንስ ስምሪት እና የመጀመሪያ እርዳታ።",
                "om": "Ergama ambulaansii yaalaa balaa tasaa biyyaalessaa fi gargaarsa jalqabaa.",
                "ti": "ሃገራዊ ህጹጽ ሕክምናዊ ኣምቡላንስን ቀዳማይ ረድኤትን።",
                "so": "Dirista ambalaasta caafimaadka degdegga ah ee qaranka iyo gargaarka degdegga ah.",
            },
            "body_i18n": {
                "en": (
                    "General emergency ambulance dispatch (not GBV-specialized). Call 907 for urgent "
                    "medical transport."
                ),
                "am": "አጠቃላይ የአደጋ ጊዜ አምቡላንስ አገልግሎት (ለGBV ልዩ ያልሆነ)። ለአስቸኳይ የሕክምና ትራንስፖርት 907 ይደውሉ።",
                "om": "Tajaajila ambulaansii balaa tasaa waliigalaa (GBV qofaaf kan adda hin baane). Geejjiba yaalaa ariifachiisaaf 907 bilbili.",
                "ti": "ሓፈሻዊ ህጹጽ ኣገልግሎት ኣምቡላንስ (ንGBV ፍሉይ ዘይኮነ)። ንህጹጽ ሕክምናዊ መጓዓዝያ 907 ደውሉ።",
                "so": "Dirista ambalaasta degdegga ah ee guud (uma gaar aha GBV). Wac 907 gaadiidka caafimaadka ee degdegga ah.",
            },
            "contacts": [{"label": "Ambulance", "number": "907"}],
            "provenance": "U.S. State Dept (2026-09-17) / ERCS",
            "status": "published",
        },
        {
            "category": "emergency_contact",
            "title_i18n": {
                "en": "EHRC Human Rights Violation Reporting Line (7307)",
                "am": "የኢሰመኮ (EHRC) የሰብዓዊ መብት ጥሰት ሪፖርት መስመር (7307)",
                "om": "Sarara Gabaasa Cabiinsa Mirga Namoomaa EHRC (7307)",
                "ti": "መስመር ጸብጻብ ጥሕሰት ሰብኣዊ መሰላት EHRC (7307)",
                "so": "Khadka Warbixinta Ku-xadgudubka Xuquuqda Aadanaha ee EHRC (7307)",
            },
            "summary_i18n": {
                "en": "Toll-free human rights reporting including Women & Child Rights.",
                "am": "የሴቶች እና የሕፃናት መብቶችን ጨምሮ ነፃ የሰብዓዊ መብቶች ሪፖርት መስመር።",
                "om": "Mirga Dubartootaa fi Daa'immanii dabalatee gabaasa mirga namoomaa bilisaa.",
                "ti": "መሰላት ደቂ ኣንስትዮን ቆልዑን ሓዊሱ ነጻ መስመር ጸብጻብ ሰብኣዊ መሰላት።",
                "so": "Warbixinta xuquuqda aadanaha oo bilaash ah oo ay ku jiraan Xuquuqda Haweenka & Carruurta.",
            },
            "body_i18n": {
                "en": (
                    "Operated by the Ethiopian Human Rights Commission. Hours and direct line "
                    "languages pending human verification."
                ),
                "am": "በኢትዮጵያ ሰብዓዊ መብቶች ኮሚሽን የሚተዳደር። የሥራ ሰዓታት እና የቀጥታ መስመር ቋንቋዎች የሰው ማረጋገጫ በመጠባበቅ ላይ ናቸው።",
                "om": "Komishinii Mirga Namoomaa Itoophiyaatiin kan gaggeeffamu. Sa'aatiin hojii fi afaanonni sarara kallattii mirkaneessa namaa eegaa jiru.",
                "ti": "ብኮሚሽን ሰብኣዊ መሰላት ኢትዮጵያ ዝመሓደር። ሰዓታት ስራሕን ቋንቋታት ቀጥታዊ መስመርን ናይ ሰብ ምርግጋጽ ይጽበዩ ኣለዉ።",
                "so": "Waxaa maamula Guddiga Xuquuqul Insaanka Itoobiya. Saacadaha iyo luqadaha khadka tooska ah waxay sugayaan xaqiijinta aadanaha.",
            },
            "contacts": [{"label": "Toll-free", "number": "7307"}],
            "provenance": "EHRC Official Contact Page (MEDIUM confidence)",
            "status": "pending_review",
        },
        {
            "category": "emergency_contact",
            "title_i18n": {
                "en": "MoH / EPHI Public Health & Mental Health Line (8335)",
                "am": "የጤና ሚኒስቴር / EPHI የሕዝብ ጤና እና የአእምሮ ጤና መስመር (8335)",
                "om": "Sarara Fayyaa Uummataa fi Fayyaa Sammuu MoH / EPHI (8335)",
                "ti": "መስመር ህዝባዊ ጥዕናን ጥዕና ኣእምሮን MoH / EPHI (8335)",
                "so": "Khadka Caafimaadka Dadweynaha & Caafimaadka Maskaxda ee MoH / EPHI (8335)",
            },
            "summary_i18n": {
                "en": "Public health emergency and mental health helpline (verify 24/7 scope).",
                "am": "የሕዝብ ጤና አደጋ ጊዜ እና የአእምሮ ጤና የእርዳታ መስመር (የ24/7 አገልግሎቱን ያረጋግጡ)።",
                "om": "Sarara gargaarsa balaa tasaa fayyaa uummataa fi fayyaa sammuu (tajaajila 24/7 mirkaneeffadhu).",
                "ti": "መስመር ሓገዝ ህጹጽ ህዝባዊ ጥዕናን ጥዕና ኣእምሮን (24/7 ኣገልግሎት ኣረጋግጹ)።",
                "so": "Khadka caawinta xaaladaha degdegga ah ee caafimaadka dadweynaha iyo maskaxda (xaqiiji adeegga 24/7).",
            },
            "body_i18n": {
                "en": "Pending direct EPHI verification of 24/7 GBV trauma counseling scope.",
                "am": "የ24/7 የGBV የሥነ-ልቦና ምክር አገልግሎት ወሰን በEPHI በቀጥታ እስኪረጋገጥ በመጠባበቅ ላይ።",
                "om": "Daangaan tajaajila gorsa miidhaa sammuu GBV 24/7 kallattiin EPHItiin mirkanaa'uu eegaa jira.",
                "ti": "24/7 ወሰን ምኽሪ ስምብራት GBV ብቀጥታ ብEPHI ክረጋገጽ ይጽበ ኣሎ።",
                "so": "Waxaa la sugayaa xaqiijin toos ah oo ka timaada EPHI oo ku saabsan baaxadda la-talinta dhaawaca nafsiga ah ee GBV 24/7.",
            },
            "contacts": [{"label": "Hotline", "number": "8335"}],
            "provenance": "EPHI / UNICEF / directories (MEDIUM confidence)",
            "status": "pending_review",
        },
        {
            "category": "social",
            "title_i18n": {
                "en": "How Confidential Safe Houses & Shelters Work in Ethiopia",
                "am": "ሚስጥራዊ ደህንነታቸው የተጠበቁ መጠለያዎች በኢትዮጵያ እንዴት እንደሚሠሩ",
                "om": "Manneen Nageenyaa fi Qubsumaa Iccitii Itoophiyaa Keessatti Akkamitti Akka Hojjetan",
                "ti": "ምስጢራዊ ውሑሳት መጽለሊ ኣባይቲ ኣብ ኢትዮጵያ ከመይ ከም ዝሰርሑ",
                "so": "Sida Guryaha Ammaanka ah ee Qarsoodiga ah iyo Hoygu uga Shaqeeyaan Itoobiya",
            },
            "summary_i18n": {
                "en": (
                    "Shelter locations are kept confidential for survivor safety; placement is by "
                    "referral only."
                ),
                "am": "ለተጎጂዎች ደህንነት ሲባል የመጠለያ ቦታዎች በሚስጥር ይያዛሉ፤ መግባት የሚቻለው በቅብብሎሽ ብቻ ነው።",
                "om": "Nageenya miidhamtootaatiif bakki manneen nageenyaa iccitiin qabama; seenumsi ergguu qofaan ta'a.",
                "ti": "ንደሕንነት ተጎዳእቲ ቦታታት መጽለሊ ብምስጢር ይተሓዙ፤ ምእታው ብመላኣኽቲ ጥራይ እዩ።",
                "so": "Goobaha hoyga waxaa loo hayaa si qarsoodi ah badbaadada badbaadayaasha awgeed; gelitaanku waa gudbin keliya.",
            },
            "body_i18n": {
                "en": (
                    "Safe houses (including AWSAD, ENWS network shelters, and UNHCR safe spaces) do "
                    "not publish street addresses. Request a referral through a hospital One-Stop "
                    "Center, EWLA (7711), BoWSA, or UNHCR Call Centre (0905012823)."
                ),
                "am": (
                    "ደህንነታቸው የተጠበቁ መጠለያዎች (AWSAD፣ የENWS መረብ መጠለያዎች እና የUNHCR ደህንነታቸው የተጠበቁ ቦታዎችን ጨምሮ) "
                    "የመንገድ አድራሻቸውን አያሳትሙም። በሆስፒታል አንድ መስኮት ማዕከል፣ EWLA (7711)፣ BoWSA ወይም UNHCR የጥሪ ማዕከል (0905012823) በኩል ቅብብሎሽ ይጠይቁ።"
                ),
                "om": (
                    "Manneen nageenyaa (AWSAD, manneen qubsumaa waldaa ENWS fi iddoowwan nageenyaa UNHCR dabalatee) "
                    "teessoo daandii hin maxxansan. Karaa Wiirtuu One-Stop hospitaalaa, EWLA (7711), BoWSA ykn Wiirtuu Bilbilaa UNHCR (0905012823) ergguu gaafadhu."
                ),
                "ti": (
                    "ውሑሳት ኣባይቲ (AWSAD፣ መርበብ መጽለሊ ENWSን ውሑሳት ቦታታት UNHCRን ሓዊሱ) ኣድራሻ ጎደና ኣይሕትሙን እዮም። "
                    "ብማእከል ሓደ-መስኮት ሆስፒታል፣ EWLA (7711)፣ BoWSA ወይ ማእከል ስልኪ UNHCR (0905012823) መላኣኽቲ ሕተቱ።"
                ),
                "so": (
                    "Guryaha ammaanka ah (oo ay ku jiraan AWSAD, hoyga shabakadda ENWS, iyo goobaha ammaanka ah ee UNHCR) "
                    "ma daabacaan cinwaannada waddooyinka. Ka codso gudbin adigoo maraya Xarunta Hal-Joojinta isbitaalka, EWLA (7711), BoWSA, ama Xarunta Wicitaanka UNHCR (0905012823)."
                ),
            },
            "contacts": [
                {"label": "EWLA Referral Hotline", "number": "7711"},
                {"label": "UNHCR Call Centre", "number": "0905012823"},
            ],
            "provenance": "Ethiopia GBV Services Directory Section B (2026-12-01)",
            "status": "published",
        },
    ]

    added = 0
    for item in hotline_specs:
        title_en = item["title_i18n"]["en"]
        trs = {"en": "human_reviewed", "am": "draft", "om": "draft", "ti": "draft", "so": "draft"}
        existing = existing_by_title.get(title_en)
        if existing is not None:
            t_merged, t_ch = _merge_missing_i18n(existing.title_i18n, item["title_i18n"])
            s_merged, s_ch = _merge_missing_i18n(existing.summary_i18n, item["summary_i18n"])
            b_merged, b_ch = _merge_missing_i18n(existing.body_i18n, item["body_i18n"])
            r_merged, r_ch = _merge_missing_i18n(existing.translation_review_status, trs)
            if t_ch:
                existing.title_i18n = t_merged
            if s_ch:
                existing.summary_i18n = s_merged
            if b_ch:
                existing.body_i18n = b_merged
            if r_ch:
                existing.translation_review_status = r_merged
            continue
        is_pub = item["status"] == "published"
        db.add(
            Resource(
                category=item["category"],
                title_i18n=item["title_i18n"],
                summary_i18n=item["summary_i18n"],
                body_i18n=item["body_i18n"],
                translation_review_status=trs,
                contacts=item["contacts"],
                source_provenance=item["provenance"],
                source_type="curated" if is_pub else "researched",
                status=item["status"],
                last_verified_at=now if is_pub else None,
            )
        )
        added += 1
    return added
