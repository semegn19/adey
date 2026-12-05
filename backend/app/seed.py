"""Idempotent seed script for operational roles and dummy Fayda-verified demo users."""

import asyncio
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import models as _models  # noqa: F401
from app.core.audit import AuditEvent
from app.core.database import AsyncSessionLocal
from app.core.security import FieldEncryptor, hash_password
from app.modules.auth.models import PublicProfile, RefreshToken, UserAccount
from app.modules.community.models import (
    Circle,
    CircleMembership,
    ForumComment,
    ForumPost,
    ForumPostLike,
)
from app.modules.directory.importer import import_researched_directory
from app.modules.directory.models import AssistanceRequest, ServiceListing
from app.modules.educational.models import EducationalContent
from app.modules.institutions.models import InstitutionalReview
from app.modules.messaging.models import Conversation, Message
from app.modules.resources.guidelines_importer import import_curated_guidelines_and_playbooks
from app.modules.resources.models import Resource, ResourceBookmark
from app.modules.safety.models import AlertDelivery, SafetyEvent
from app.modules.self_care.models import (
    SelfAssessmentRecord,
    SelfAssessmentTemplate,
    SelfCareItem,
)
from app.modules.sessions.models import GroupSession, GroupSessionParticipant
from app.modules.verification.models import (
    Organization,
    OrganizationMember,
    ProfessionalProfile,
)
from app.modules.walking_buddy.models import WalkingBuddyMatch, WalkingBuddyRequest


@dataclass(frozen=True)
class SeedUserSpec:
    phone: str
    email: str | None
    password: str
    pseudonym: str
    roles: list[str]
    is_fayda_verified_dummy: bool = False
    fayda_dummy_ref: str | None = None


DEMO_USERS: tuple[SeedUserSpec, ...] = (
    SeedUserSpec(
        phone="+251900000001",
        email="admin@bruhenat.local",
        password="AdminDemo!2026",
        pseudonym="platform_admin",
        roles=["user", "admin", "human_verifier", "moderator"],
    ),
    SeedUserSpec(
        phone="+251900000002",
        email="verifier@bruhenat.local",
        password="VerifierDemo!2026",
        pseudonym="human_verifier_1",
        roles=["user", "human_verifier"],
    ),
    SeedUserSpec(
        phone="+251900000003",
        email="moderator@bruhenat.local",
        password="ModeratorDemo!2026",
        pseudonym="community_mod_1",
        roles=["user", "moderator"],
    ),
    SeedUserSpec(
        phone="+251900000004",
        email="policymaker@bruhenat.local",
        password="PolicyDemo!2026",
        pseudonym="policy_analyst_1",
        roles=["user", "policymaker"],
    ),
    SeedUserSpec(
        phone="+251900000005",
        email="professional@bruhenat.local",
        password="ProDemo!2026",
        pseudonym="dr_selam_health",
        roles=["user", "verified_professional"],
    ),
    # Seeded dummy Fayda-verified users for Walking Buddy testing (FR-010, FR-011)
    SeedUserSpec(
        phone="+251911000101",
        email="fayda.demo1@bruhenat.local",
        password="BuddyDemo!2026",
        pseudonym="acacia_fayda_1",
        roles=["user", "restricted_user"],
        is_fayda_verified_dummy=True,
        fayda_dummy_ref="FAYDA-DEMO-001",
    ),
    SeedUserSpec(
        phone="+251911000102",
        email="fayda.demo2@bruhenat.local",
        password="BuddyDemo!2026",
        pseudonym="olive_fayda_2",
        roles=["user", "restricted_user"],
        is_fayda_verified_dummy=True,
        fayda_dummy_ref="FAYDA-DEMO-002",
    ),
)


async def seed_demo_data(
    db: AsyncSession,
    *,
    include_community_posts: bool = False,
) -> None:
    """Create initial operational accounts and dummy Fayda-verified users if absent."""
    for spec in DEMO_USERS:
        existing = (
            await db.execute(select(UserAccount).where(UserAccount.phone == spec.phone))
        ).scalar_one_or_none()
        if existing is not None:
            continue

        account = UserAccount(
            phone=spec.phone,
            email=spec.email,
            password_hash=hash_password(spec.password),
            roles=list(spec.roles),
            is_fayda_verified_dummy=spec.is_fayda_verified_dummy,
            fayda_dummy_ref=spec.fayda_dummy_ref,
        )
        db.add(account)
        await db.flush()

        profile = PublicProfile(
            user_id=account.id,
            pseudonym_handle=spec.pseudonym,
            avatar_seed=secrets.token_hex(8),
        )
        db.add(profile)
    await db.flush()
    await _seed_phase2_demo_data(db)
    await _seed_phase3_demo_data(db)
    await _seed_educational_reading(db)
    await _seed_consultation_professionals(db)
    await _seed_demo_organizations_and_intakes(db)
    if include_community_posts:
        await _seed_community_posts(db)
        await _seed_showcase_portals_and_analytics(db)
    data_dir = Path(__file__).resolve().parent.parent / "data"
    if data_dir.is_dir():
        await import_researched_directory(db, data_dir=data_dir)
        await import_curated_guidelines_and_playbooks(db, data_dir=data_dir)
    await db.commit()


async def _seed_phase3_demo_data(db: AsyncSession) -> None:
    """Seed initial open topic Circles (F-26) idempotently by slug."""
    existing_slugs = set((await db.execute(select(Circle.slug))).scalars().all())
    circles_to_seed = [
        Circle(
            slug="healing-and-self-care",
            name_i18n={
                "en": "Healing & Self-Care",
                "am": "ማገገም እና ራስን መንከባከብ",
                "om": "Fayyuu fi Of Eeggannoo",
                "ti": "ምሕዋይን ርእሰ ክንክንን",
                "so": "Bogsashada iyo Is-daryeelka",
            },
            description_i18n={
                "en": "Supportive peer space for grounding, rest, and everyday encouragement.",
                "am": "ለመረጋጋት፣ ለእረፍት እና ለዕለት ተዕለት ማበረታቻ የሚሆን ደጋፊ የእኩዮች መድረክ።",
                "om": "Bakka hiriyaa tasgabbaa'uu, boqochuu fi jajjabina guyyaa guyyaa itti argatan.",
                "ti": "ንምርግጋእ፣ ዕረፍትን መዓልታዊ ምትብባዕን ዝኸውን ደጋፊ ቦታ መዛኑ።",
                "so": "Goob taageero asaag ah oo loogu talagalay degenaansho, nasasho, iyo dhiirrigelin maalinle ah.",
            },
            membership_policy="open",
            is_public_readable=True,
            has_assigned_moderator=False,
        ),
        Circle(
            slug="knowing-your-rights",
            name_i18n={
                "en": "Knowing Your Rights",
                "am": "መብቶችዎን ማወቅ",
                "om": "Mirga Kee Beekuu",
                "ti": "መሰላትኪ ምፍላጥ",
                "so": "Ogaanshaha Xuquuqdaada",
            },
            description_i18n={
                "en": "Questions and shared resources on legal protections and support steps.",
                "am": "ስለ ሕጋዊ ጥበቃዎች እና የድጋፍ ደረጃዎች ጥያቄዎች እና የተጋሩ መረጃዎች።",
                "om": "Gaaffilee fi qabeenya qoodame waa'ee eegumsa seeraa fi tarkaanfiiwwan deeggarsaa.",
                "ti": "ብዛዕባ ሕጋዊ ሓለዋታትን ስጉምትታት ደገፍን ሕቶታትን ዝተካፈሉ ጸጋታትን።",
                "so": "Su'aalo iyo ilo la wadaago oo ku saabsan ilaalinta sharciga iyo tallaabooyinka taageerada.",
            },
            membership_policy="open",
            is_public_readable=True,
            has_assigned_moderator=False,
        ),
        Circle(
            slug="relationships-and-boundaries",
            name_i18n={
                "en": "Relationships & Boundaries",
                "am": "ግንኙነቶች እና የግል ድንበሮች",
                "om": "Hariiroo fi Daangaa",
                "ti": "ዝምድናታትን ዶባትን",
                "so": "Xiriirrada iyo Xuduudaha",
            },
            description_i18n={
                "en": (
                    "Peer reflection on healthy boundaries, respect, and safety in relationships."
                ),
                "am": "በግንኙነቶች ውስጥ ስለ ጤናማ ድንበሮች፣ መከባበር እና ደህንነት የእኩዮች ውይይት።",
                "om": "Marii hiriyaa waa'ee daangaa fayyaa qabuu, kabajaa fi nageenya hariiroo keessaa.",
                "ti": "ኣብ ዝምድናታት ብዛዕባ ጥዑያት ዶባት፣ ምክብባርን ድሕነትን ዝግበር ምስትንታን መዛኑ።",
                "so": "Milicsiga asaagga ee ku saabsan xuduudaha caafimaadka qaba, ixtiraamka, iyo badbaadada xiriirrada.",
            },
            membership_policy="open",
            is_public_readable=True,
            has_assigned_moderator=False,
        ),
        Circle(
            slug="health-and-wellbeing",
            name_i18n={
                "en": "Health & Wellbeing",
                "am": "ጤና እና ደህንነት",
                "om": "Fayyaa fi Nagaa",
                "ti": "ጥዕናን ደሓንነትን",
                "so": "Caafimaadka iyo Fayoqabka",
            },
            description_i18n={
                "en": "Supportive questions on physical recovery, clinics, and personal health.",
                "am": "ስለ አካላዊ ማገገም፣ ክሊኒኮች እና የግል ጤና ደጋፊ ጥያቄዎች።",
                "om": "Gaaffilee deeggarsaa waa'ee fayyina qaamaa, kilinikootaa fi fayyaa dhuunfaa.",
                "ti": "ብዛዕባ ኣካላዊ ምሕዋይ፣ ክሊኒካትን ውልቃዊ ጥዕናን ደገፍቲ ሕቶታት።",
                "so": "Su'aalo taageero leh oo ku saabsan soo kabashada jireed, rugaha caafimaadka, iyo caafimaadka shakhsi ahaaneed.",
            },
            membership_policy="open",
            is_public_readable=True,
            has_assigned_moderator=False,
        ),
        Circle(
            slug="digital-safety",
            name_i18n={
                "en": "Digital Safety & Privacy",
                "am": "የዲጂታል ደህንነት እና ግላዊነት",
                "om": "Nageenya Diijitaalaa",
                "ti": "ዲጂታላዊ ድሕነትን ብሕታውነትን",
                "so": "Badbaadada Dijitaalka",
            },
            description_i18n={
                "en": "Practical tips on securing phones, accounts, and shared devices.",
                "am": "ስልኮችን፣ መለያዎችን እና በጋራ የሚጠቀሙባቸውን መሣሪያዎች ስለመጠበቅ ተግባራዊ ምክሮች።",
                "om": "Gorsa qabatamaa waa'ee bilbila, herregaa fi meeshaalee waliin itti fayyadaman eeguu.",
                "ti": "ስልክታት፣ ሕሳባትን ብሓባር ዝጥቀሙሎም መሳርሒታትን ንምሕላው ግብራዊ ምኽርታት።",
                "so": "Talooyin wax ku ool ah oo ku saabsan ilaalinta taleefannada, koontooyinka, iyo qalabka la wadaago.",
            },
            membership_policy="open",
            is_public_readable=True,
            has_assigned_moderator=False,
        ),
        Circle(
            slug="everyday-support",
            name_i18n={
                "en": "Everyday Encouragement",
                "am": "የዕለት ተዕለት ማበረታቻ",
                "om": "Jajjabina Guyyaa Guyyaa",
                "ti": "መዓልታዊ ምትብባዕ",
                "so": "Dhiirrigelinta Maalinlaha ah",
            },
            description_i18n={
                "en": "A gentle space to share small wins, resilience, and kindness.",
                "am": "ትናንሽ ስኬቶችን፣ ጥንካሬን እና ደግነትን ለማጋራት ረጋ ያለ ቦታ።",
                "om": "Bakka laafaa milkaa'ina xixiqqoo, jabinaa fi gaarummaa itti qoodan.",
                "ti": "ንኣሽቱ ዓወታት፣ ጽንዓትን ለውሃትን ንምክፋል ልኡም ቦታ።",
                "so": "Goob degan oo lagu wadaago guulaha yaryar, adkeysiga, iyo naxariista.",
            },
            membership_policy="open",
            is_public_readable=True,
            has_assigned_moderator=False,
        ),
    ]
    for c in circles_to_seed:
        if c.slug not in existing_slugs:
            db.add(c)


async def _seed_phase2_demo_data(db: AsyncSession) -> None:
    """Seed dummy Phase 2 directory, resource, self-care, and assessment data."""
    now = datetime.now(UTC)

    existing_org = (
        await db.execute(
            select(Organization).where(Organization.name == "Demo Addis One-Stop Centre")
        )
    ).scalar_one_or_none()
    if existing_org is not None:
        demo_listing = (
            (
                await db.execute(
                    select(ServiceListing).where(ServiceListing.organization_id == existing_org.id)
                )
            )
            .scalars()
            .first()
        )
        if (
            demo_listing is not None
            and demo_listing.lat is not None
            and demo_listing.lng is not None
            and demo_listing.coordinate_precision != "exact_facility"
        ):
            demo_listing.coordinate_precision = "exact_facility"
    if existing_org is None:
        demo_org = Organization(
            name="Demo Addis One-Stop Centre",
            org_type="one_stop_centre",
            region="Addis Ababa",
            zone="Kirkos",
            woreda="02",
            public_contact_info={"phone": "+251-11-000-0001 (DEMO)"},
            description_i18n={
                "en": "Dummy hackathon demonstration centre offering medical and legal intake.",
                "am": "የሙከራ አንድ-መስኮት የድጋፍ ማዕከል (ዲሞ)።",
                "om": "Wiirtuu agarsiisaa (demo) kan simannaa yaalaa fi seeraa kennu.",
                "ti": "ሕክምናውን ሕጋውን ኣገልግሎት ዝህብ ናይ መርኣዪ ማእከል (ዲሞ)።",
                "so": "Xarun tijaabo ah (demo) oo bixisa qaabilaadda caafimaadka iyo sharciga.",
            },
            services_offered=["medical", "legal", "psychosocial"],
            allows_assistance_requests=True,
            accessibility_tags=["wheelchair"],
            verification_status="approved",
            verified_at=now,
        )
        db.add(demo_org)
        await db.flush()

        db.add_all(
            [
                ServiceListing(
                    organization_id=demo_org.id,
                    name_i18n={
                        "en": "Demo Addis One-Stop Support Centre",
                        "am": "የሙከራ አዲስ አበባ የድጋፍ ማዕከል",
                        "om": "Wiirtuu Deeggarsa One-Stop Finfinnee (Demo)",
                        "ti": "ናይ መርኣዪ ኣዲስ ኣበባ ማእከል ደገፍ ሓደ-መስኮት",
                        "so": "Xarunta Taageerada Hal-Joojinta ee Addis (Demo)",
                    },
                    category="one_stop_centre",
                    region="Addis Ababa",
                    zone="Kirkos",
                    woreda="02",
                    address_text="Kirkos Subcity (Demo Location)",
                    lat=9.0054,
                    lng=38.7636,
                    coordinate_precision="exact_facility",
                    phone_numbers=[{"label": "Demo Desk", "number": "+251-11-000-0001"}],
                    operating_hours="24/7 (Demo)",
                    accepts_referrals=True,
                    availability_verified=True,
                    accessibility_tags=["wheelchair"],
                    verification_status="approved",
                    source_provenance="Hackathon Demo Seed (replace with verified data)",
                    last_checked_at=now,
                ),
                ServiceListing(
                    name_i18n={
                        "en": "Demo Adama Legal Aid Desk",
                        "am": "የሙከራ አዳማ የሕግ እገዛ ዴስክ",
                        "om": "Deeskii Deeggarsa Seeraa Adaamaa (Demo)",
                        "ti": "ናይ መርኣዪ ኣዳማ ዴስክ ሕጋዊ ሓገዝ",
                        "so": "Miiska Gargaarka Sharciga ee Adama (Demo)",
                    },
                    category="legal",
                    region="Oromia",
                    zone="East Shewa",
                    address_text="Adama City (Demo Location)",
                    lat=8.54,
                    lng=39.27,
                    phone_numbers=[{"label": "Demo Legal", "number": "+251-22-000-0002"}],
                    accepts_referrals=False,
                    availability_verified=False,
                    accessibility_tags=[],
                    verification_status="pending",
                    source_provenance="Unverified Demo Submission",
                ),
            ]
        )

    existing_res = (await db.execute(select(Resource.id).limit(1))).scalar_one_or_none()
    if existing_res is None:
        db.add_all(
            [
                Resource(
                    category="emergency_contact",
                    title_i18n={
                        "en": "Demo National Support Helpline Guide",
                        "am": "የሙከራ የድጋፍ ስልክ መመሪያ",
                        "om": "Qajeelfama Sarara Deeggarsaa Biyyaalessaa (Demo)",
                        "ti": "መምርሒ ሃገራዊ መስመር ሓገዝ (ዲሞ)",
                        "so": "Hagaha Khadka Caawinta Qaranka (Demo)",
                    },
                    # Keep "am" omitted on this demo item: test_phase2_public_ecosystem verifies
                    # EN fallback when requesting "am" summary.
                    summary_i18n={
                        "en": "How to prepare safely before reaching out for help (Demo).",
                        "om": "Gargaarsa gaafachuu dura nageenyaan akkamitti akka qophaa'an (Demo).",
                        "ti": "ሓገዝ ቅድሚ ምሕታትኪ ብድሕነት ከመይ ከም እትዳለዊ (ዲሞ)።",
                        "so": "Sida si badbaado leh loogu diyaargaroobo ka hor intaanad caawimo weydiisan (Demo).",
                    },
                    body_i18n={
                        "en": (
                            "Demo placeholder content. Replace with verified Ethiopian helpline "
                            "numbers and safety steps after human review."
                        ),
                        "am": "የሙከራ ምትክ ይዘት። ከሰው ግምገማ በኋላ በተረጋገጡ የኢትዮጵያ የእርዳታ ስልክ ቁጥሮች እና የደህንነት ደረጃዎች ይተኩ።",
                        "om": "Qabiyyee bakka bu'aa agarsiisaa. Gamaaggama namaa booda lakkoofsota bilbilaa Itoophiyaa mirkanaa'aniin bakka buusi.",
                        "ti": "ናይ መርኣዪ ትሕዝቶ። ድሕሪ ናይ ሰብ ግምገማ ብዝተረጋገጹ ቁጽርታት ስልኪ ሓገዝ ኢትዮጵያን ስጉምትታት ድሕነትን ተክእዎ።",
                        "so": "Nuxur tijaabo ah. Ku beddel lambarrada khadka caawinta ee la xaqiijiyey ee Itoobiya iyo tallaabooyinka badbaadada dib-u-eegista aadanaha ka dib.",
                    },
                    translation_review_status={
                        "en": "human_reviewed",
                        "am": "draft",
                        "om": "draft",
                        "ti": "draft",
                        "so": "draft",
                    },
                    contacts=[{"label": "Demo 24h Helpline", "number": "0000-DEMO"}],
                    source_provenance="Hackathon Demo Seed",
                    source_type="curated",
                    status="published",
                    last_verified_at=now,
                ),
                Resource(
                    category="legal",
                    title_i18n={
                        "en": "Unreviewed Draft Legal Note (Hidden)",
                        "am": "ያልተገመገመ ረቂቅ የሕግ ማስታወሻ (የተደበቀ)",
                        "om": "Yaadannoo Seeraa Wixinee Hin Mirkanoofne (Dhokataa)",
                        "ti": "ዘይተገምገመ ረቂቕ ሕጋዊ መዘኻኸሪ (ዝተሓብአ)",
                        "so": "Qoraal Sharci oo Qabyo ah oo Aan La Eegin (Qarsoon)",
                    },
                    summary_i18n={
                        "en": "Pending human verification.",
                        "am": "የሰው ማረጋገጫ በመጠባበቅ ላይ።",
                        "om": "Mirkaneessa namaa eegaa jira.",
                        "ti": "ናይ ሰብ ምርግጋጽ ይጽበ ኣሎ።",
                        "so": "Waxay sugaysaa xaqiijinta aadanaha.",
                    },
                    body_i18n={
                        "en": "Should not appear publicly until approved.",
                        "am": "እስኪጸድቅ ድረስ በይፋ መታየት የለበትም።",
                        "om": "Hanga mirkanaa'utti ifatti mul'achuu hin qabu.",
                        "ti": "ክሳብ ዝጸድቕ ብግልጺ ክርአ የብሉን።",
                        "so": "Ma aha inuu si fagaare ah u soo baxo ilaa la ansixiyo.",
                    },
                    source_provenance="Web Research Draft",
                    source_type="researched",
                    status="pending_review",
                ),
            ]
        )

    existing_care = (await db.execute(select(SelfCareItem.id).limit(1))).scalar_one_or_none()
    if existing_care is None:
        db.add_all(
            [
                SelfCareItem(
                    item_type="breathing",
                    title_i18n={
                        "en": "4-4-6 Calming Breath",
                        "am": "የ4-4-6 እረፍት ትንፋሽ ልምምድ",
                        "om": "Hafura Tasgabbii 4-4-6",
                        "ti": "4-4-6 ዘህድእ ልምምድ ምስትንፋስ",
                        "so": "Neefsashada Dejinta ee 4-4-6",
                    },
                    content_i18n={
                        "en": "Breathe in gently for 4 seconds, hold for 4, and exhale for 6.",
                        "am": "ለ4 ሰከንዶች በቀስታ ወደ ውስጥ ይተንፍሱ፣ ለ4 ሰከንዶች ይያዙ፣ እና ለ6 ሰከንዶች ወደ ውጭ ይተንፍሱ።",
                        "om": "Sekondii 4f suuta ol fudhadhu, 4f qabadhu, sekondii 6f gad dhiisi.",
                        "ti": "ን4 ካልኢት ብህድኣት ኣስተንፍስ፣ ን4 ሓዝ፣ ን6 ካልኢት ድማ ኣውጽእ።",
                        "so": "Si tartiib ah neefta u qaado 4 ilbiriqsi, hay 4, oo neefta iska saar 6.",
                    },
                    translation_review_status={
                        "en": "human_reviewed",
                        "am": "draft",
                        "om": "draft",
                        "ti": "draft",
                        "so": "draft",
                    },
                    duration_minutes=3,
                    display_order=1,
                    is_published=True,
                ),
                SelfCareItem(
                    item_type="grounding",
                    title_i18n={
                        "en": "5-4-3-2-1 Grounding Check-In",
                        "am": "የ5-4-3-2-1 የመረጋጋት ልምምድ",
                        "om": "Hordoffii Tasgabbii 5-4-3-2-1",
                        "ti": "5-4-3-2-1 መርገጺ ህድኣት",
                        "so": "Hubinta Xasilloonida ee 5-4-3-2-1",
                    },
                    content_i18n={
                        "en": (
                            "Notice 5 things you can see, 4 you can touch, 3 you can hear, "
                            "2 you can smell, and 1 steady breath."
                        ),
                        "am": "ማየት የሚችሏቸውን 5 ነገሮች፣ መንካት የሚችሏቸውን 4፣ መስማት የሚችሏቸውን 3፣ ማሽተት የሚችሏቸውን 2 እና 1 የተረጋጋ ትንፋሽ ያስተውሉ።",
                        "om": "Wantoota arguu dandeessu 5, tuquu dandeessu 4, dhaga'uu dandeessu 3, fuunfachuun dandeessu 2 fi hafuura tasgabbaa'aa 1 hubadhu.",
                        "ti": "ክትርእዮም እትኽእሊ 5 ነገራት፣ ክትትንክፍዮም እትኽእሊ 4፣ ክትሰምዕዮም እትኽእሊ 3፣ ክትሸትዮም እትኽእሊ 2ን 1 ዝተረጋግአ ምስትንፋስን ኣስተብህሊ።",
                        "so": "Ogow 5 shay oo aad arki karto, 4 aad taaban karto, 3 aad maqli karto, 2 aad urin karto, iyo 1 neef deggan.",
                    },
                    translation_review_status={
                        "en": "human_reviewed",
                        "am": "draft",
                        "om": "draft",
                        "ti": "draft",
                        "so": "draft",
                    },
                    duration_minutes=4,
                    display_order=2,
                    is_published=True,
                ),
            ]
        )

    existing_v1 = (
        await db.execute(
            select(SelfAssessmentTemplate).where(SelfAssessmentTemplate.version == "v1.0")
        )
    ).scalar_one_or_none()
    if existing_v1 is not None and existing_v1.is_active:
        existing_v1.is_active = False

    existing_v2 = (
        await db.execute(
            select(SelfAssessmentTemplate).where(SelfAssessmentTemplate.version == "v2.0")
        )
    ).scalar_one_or_none()
    if existing_v2 is None:
        _domain_labels = {
            "respect_emotional": {
                "en": "Respect & Emotional Safety",
                "am": "መከባበርና ስሜታዊ ደህንነት",
                "om": "Kabajaa fi Nageenya Miiraa",
                "ti": "ምክብባርን ስምዒታዊ ድሕነትን",
                "so": "Ixtiraamka iyo Badbaadada Shucuurta",
            },
            "autonomy": {
                "en": "Autonomy & Connection",
                "am": "ነጻነትና ማህበራዊ ግንኙነት",
                "om": "Bilisa Ta’uu fi Walitti Dhufeenya",
                "ti": "ናጽነትን ማሕበራዊ ርክብን",
                "so": "Madax-bannaanida iyo Xiriirka Bulshada",
            },
            "economic": {
                "en": "Economic & Practical Freedom",
                "am": "የኢኮኖሚና የተግባር ነጻነት",
                "om": "Bilisummaa Diinagdee fi Qabatamaa",
                "ti": "ቁጠባውን ግብራውን ናጽነት",
                "so": "Xorriyadda Dhaqaalaha iyo Nolol-maalmeedka",
            },
            "digital": {
                "en": "Digital Privacy & Boundaries",
                "am": "የዲጂታል ግላዊነትና ድንበሮች",
                "om": "Iccitii Dijitaalaa fi Daangaa",
                "ti": "ናይ ዲጂታል ምስጢርነትን ዶባትን",
                "so": "Asturnaanta Dhijitaalka iyo Xuduudaha",
            },
            "bodily_autonomy": {
                "en": "Bodily & Health Autonomy",
                "am": "የአካልና የጤና ነጻነት",
                "om": "Bilisummaa Qaamaa fi Fayyaa",
                "ti": "ናጽነት ኣካልን ጥዕናን",
                "so": "Madax-bannaanida Jirka iyo Caafimaadka",
            },
            "physical_safety": {
                "en": "Physical Safety & Escalation",
                "am": "አካላዊ ደህንነት",
                "om": "Nageenya Qaamaa",
                "ti": "ኣካላዊ ድሕነት",
                "so": "Badbaadada Jirka",
            },
            "support_network": {
                "en": "Support & Mutual Care",
                "am": "የድጋፍ መረብ",
                "om": "Tajaajila Deeggarsaa fi Hirkoo",
                "ti": "መርበብ ደገፍ",
                "so": "Shabakadda Taageerada",
            },
        }
        db.add(
            SelfAssessmentTemplate(
                version="v2.0",
                title_i18n={
                    "en": "Relationship Safety & Respect Reflection",
                    "am": "የግንኙነት ደህንነትና መከባበር ነጸብራቅ",
                    "om": "Yaada Nageenyaa fi Kabaja Hariiroo",
                    "ti": "ነጸብራቕ ድሕነትን ምክብባርን ርክብ",
                    "so": "Milicsiga Badbaadada iyo Ixtiraamka Xiriirka",
                },
                disclaimer_i18n={
                    "en": (
                        "Informational reflection tool only. This is not a medical, psychological, "
                        "or legal diagnosis. Trust your own sense of safety."
                    ),
                    "am": (
                        "ይህ ለግንዛቤ የሚረዳ የራስ መመርመሪያ ብቻ ነው። የህክምና፣ የስነ-ልቦና ወይም የህግ ምርመራ አይደለም። "
                        "የራስዎን የደህንነት ስሜት ይመኑ።"
                    ),
                    "om": (
                        "Meeshaa yaada hubannoo qofaaf gargaaruudha. Qorannoo yaalaa, xiin-sammuu ykn seeraa miti. "
                        "Miira nageenyaa kee amanadhu."
                    ),
                    "ti": (
                        "እዚ ንግንዛበ ዝሕግዝ መርመራ ርእሲ ጥራይ እዩ። ናይ ሕክምና፣ ስነ-ልቦና ወይ ሕጊ ምርመራ ኣይኮነን። "
                        "ናይ ባዕልኺ ስምዒት ድሕነት እመኒ።"
                    ),
                    "so": (
                        "Kani waa qalab milicsi oo xog-ogaalnimo ah keliya. Ma aha baaritaan caafimaad, nafsi ah, "
                        "ama sharci. Aamin dareenkaaga badbaadada."
                    ),
                },
                questions=[
                    {
                        "id": "q4_belittling",
                        "category": "emotional",
                        "domain": "respect_emotional",
                        "domain_label_i18n": _domain_labels["respect_emotional"],
                        "weight": 2,
                        "quick_checkin": False,
                        "prompt_i18n": {
                            "en": (
                                "Does a partner or family member insult, mock, or blame you in ways "
                                "that leave you feeling small or doubting yourself?"
                            ),
                            "am": (
                                "አጋርዎ ወይም የቤተሰብ አባል ራስዎን ዝቅ አድርገው እንዲያዩ ወይም እንዲጠራጠሩ "
                                "በሚያደርግ መልኩ ይሰድብዎታል፣ ያፌዝብዎታል ወይም ይወቅስዎታል?"
                            ),
                            "om": (
                                "Hiriyaan ykn miseensi maatii si tuffachuun, sitti kolfuun ykn si komachuun "
                                "akka ofitti hin amanne si godhaa?"
                            ),
                            "ti": (
                                "መጻምድቲ ወይ ኣባል ስድራቤት ንዓኺ ብምንኣስ ወይ ብምጥርጣር ዘሕዝን ጸርፊ፣ ላግጺ ወይ ወቐሳ ይገብሩልኪ ድዮም?"
                            ),
                            "so": (
                                "Lammaanahaaga ama xubin qoyska ka tirsan miyuu ku caayaa, kugu jeesjeesaa, "
                                "ama kugu eedeeyaa si aad isu liiddo ama naftaada uga shakido?"
                            ),
                        },
                        "help_text_i18n": {
                            "en": "Healthy disagreements focus on an issue, not on attacking your worth.",
                            "am": "ጤናማ አለመግባባት በጉዳዩ ላይ እንጂ በክብርዎ ላይ አያነጣጥርም።",
                            "om": "Wal-dhabdeen fayyaa dhimma irratti malee kabaja kee hin tuqu.",
                            "ti": "ጥዕናዊ ዘይምስምማዕ ኣብ ጉዳይ እምበር ኣብ ክብርኺ ኣየተኩርን።",
                            "so": "Khilaafka caafimaadka qaba wuxuu diiradda saaraa arrinta, ma aha qiimahaaga.",
                        },
                    },
                    {
                        "id": "q2_fear",
                        "category": "safety",
                        "domain": "respect_emotional",
                        "domain_label_i18n": _domain_labels["respect_emotional"],
                        "weight": 3,
                        "quick_checkin": True,
                        "critical_min_frequency": "often",
                        "prompt_i18n": {
                            "en": (
                                "Do you feel afraid of how they will react if you disagree, say no, "
                                "or express your feelings?"
                            ),
                            "am": (
                                "ካልተስማሙ፣ እምቢ ካሉ ወይም ስሜትዎን ካጋሩ እንዴት ምላሽ ሊሰጡ እንደሚችሉ ይፈራሉ?"
                            ),
                            "om": (
                                "Yoo mormite, lakki jette ykn miira kee ibsite akkamitti akka deebisan ni sodaattaa?"
                            ),
                            "ti": (
                                "እንተዘይተሰማዕማዕኪ፣ ኣይፋል እንተበልኪ ወይ ስምዒትኪ እንተገሊጽኪ እንታይ ግብረ-መልሲ ከይህቡ ትፈርሒ ዲኺ?"
                            ),
                            "so": (
                                "Ma ka baqdaa sida ay uga falcelin doonaan haddii aad khilaafto, diiddo, "
                                "ama dareenkaaga sheegto?"
                            ),
                        },
                    },
                    {
                        "id": "q1_isolation",
                        "category": "control",
                        "domain": "autonomy",
                        "domain_label_i18n": _domain_labels["autonomy"],
                        "weight": 2,
                        "quick_checkin": True,
                        "prompt_i18n": {
                            "en": (
                                "Does a partner or family member monitor or restrict who you talk to, "
                                "see, or where you go?"
                            ),
                            "am": (
                                "አጋርዎ ወይም የቤተሰብ አባል ከማን ጋር እንደሚያወሩ፣ ማንን እንደሚያዩ ወይም የት እንደሚሄዱ "
                                "ይከታተላል ወይም ይገድባል?"
                            ),
                            "om": (
                                "Hiriyaan ykn miseensi maatii eenyuun akka haasoftu, argitu ykn eessa akka deemtu "
                                "ni to’ataa ykn ni daangessaa?"
                            ),
                            "ti": (
                                "መጻምድቲ ወይ ኣባል ስድራቤት ምስ መን ከም እትዛረቢ፣ መን ከም እትርእዪ ወይ ናበይ ከም እትኸዲ ይከታተሉ ወይ ይኽልክሉ ድዮም?"
                            ),
                            "so": (
                                "Lammaanahaaga ama xubin qoyska ka tirsan miyuu kormeeraa ama xaddidaa qofka aad la hadasho, "
                                "la kulanto, ama halka aad aaddo?"
                            ),
                        },
                    },
                    {
                        "id": "q5_decisions",
                        "category": "control",
                        "domain": "autonomy",
                        "domain_label_i18n": _domain_labels["autonomy"],
                        "weight": 2,
                        "quick_checkin": False,
                        "prompt_i18n": {
                            "en": (
                                "Do you need their permission for everyday choices—such as what you wear, "
                                "visiting relatives, or seeing a doctor?"
                            ),
                            "am": (
                                "ለዕለታዊ ምርጫዎች—ለምሳሌ የሚለብሱትን፣ ዘመዶችን መጠየቅን ወይም ሐኪም ጋር መሄድን—ፈቃዳቸውን ይፈልጋሉ?"
                            ),
                            "om": (
                                "Filannoo guyyaa guyyaaf—akka uffannaa, firoottan gaafachuu ykn mana yaalaa deemuu—"
                                "eeyyama isaanii si barbaachisaa?"
                            ),
                            "ti": (
                                "ንመዓልታዊ ምርጫታት—ከም ኣከዳድና፣ ኣዝማድ ምብጻሕ ወይ ናብ ሓኪም ምኻድ—ፍቓዶም የድልየኪ ድዩ?"
                            ),
                            "so": (
                                "Ma u baahantahay ogolaanshahooda go’aannada maalinlaha ah—sida waxa aad xidhato, "
                                "booqashada qaraabada, ama u tagista dhakhtar?"
                            ),
                        },
                    },
                    {
                        "id": "q3_finances",
                        "category": "economic",
                        "domain": "economic",
                        "domain_label_i18n": _domain_labels["economic"],
                        "weight": 2,
                        "quick_checkin": True,
                        "prompt_i18n": {
                            "en": (
                                "Are your money, earnings, phone, or important documents (like ID or bank cards) "
                                "controlled or kept from you without your consent?"
                            ),
                            "am": (
                                "ገንዘብዎ፣ ገቢዎ፣ ስልክዎ ወይም አስፈላጊ ሰነዶችዎ (መታወቂያ ወይም የባንክ ካርድ) ያለፈቃድዎ ይያዛሉ "
                                "ወይም ይቆጣጠሯቸዋል?"
                            ),
                            "om": (
                                "Maallaqni kee, galiin kee, bilbilli kee ykn ragaaleen barbaachisoo (akka waraqaa eenyummaa) "
                                "eeyyama kee malee ni qabamuu ykn ni to’atamuu?"
                            ),
                            "ti": (
                                "ገንዘብኪ፣ እቶትኪ፣ ተሌፎንኪ ወይ ኣገደስቲ ሰነዳትኪ (ከም መንነት ወይ ናይ ባንክ ካርድ) ብዘይ ፍቓድኪ ይተሓዙ ወይ ይቆጻጸሩ ድዮም?"
                            ),
                            "so": (
                                "Lacagtaada, dakhligaaga, taleefankaaga, ama dukumentiyada muhiimka ah (sida aqoonsiga) "
                                "miyaa la hayaa ama la maamulaa ogolaansho la’aan?"
                            ),
                        },
                    },
                    {
                        "id": "q6_work_study",
                        "category": "economic",
                        "domain": "economic",
                        "domain_label_i18n": _domain_labels["economic"],
                        "weight": 2,
                        "quick_checkin": False,
                        "prompt_i18n": {
                            "en": (
                                "Have they discouraged, pressured, or stopped you from working, studying, "
                                "or earning your own income?"
                            ),
                            "am": (
                                "ከመስራት፣ ከመማር ወይም የራስዎን ገቢ ከማግኘት ተስፋ አስቆርጠውዎታል፣ ጫና አድርገውብዎታል ወይም ከልክለውዎታል?"
                            ),
                            "om": (
                                "Akka hin hojjenne, hin baranne ykn galii mataa kee hin arganne abdii si kutachiisaniiru, "
                                "dhiibbaa sirraan ga’aniiru ykn si dhorkaniiruu?"
                            ),
                            "ti": (
                                "ካብ ምስራሕ፣ ምምሃር ወይ ናይ ባዕልኺ እቶት ምርካብ ተስፋ ኣቑሪጾምኺ፣ ጸቕጢ ገይሮምልኪ ወይ ከልኪሎምኺ ድዮም?"
                            ),
                            "so": (
                                "Miyay kaa niyad-jabiyeen, kugu cadaadiyeen, ama kaa joojiyeen inaad shaqeyso, "
                                "wax barato, ama dakhli gaar ah samaysato?"
                            ),
                        },
                    },
                    {
                        "id": "q7_digital",
                        "category": "digital",
                        "domain": "digital",
                        "domain_label_i18n": _domain_labels["digital"],
                        "weight": 2,
                        "quick_checkin": False,
                        "prompt_i18n": {
                            "en": (
                                "Do they demand your passwords, read your private messages, track your location, "
                                "or go through your phone without consent?"
                            ),
                            "am": (
                                "የይለፍ ቃልዎን ይጠይቃሉ፣ የግል መልዕክቶችዎን ያነባሉ፣ ያሉበትን ቦታ ይከታተላሉ ወይም ያለፈቃድዎ ስልክዎን ይፈትሻሉ?"
                            ),
                            "om": (
                                "Jecha darbii kee ni gaafatuu, ergaa dhuunfaa kee ni dubbisuu, bakka jirtu ni hordofuu "
                                "ykn eeyyama malee bilbila kee ni sakatta’uu?"
                            ),
                            "ti": (
                                "መሕለፊ ቃልኪ ይሓቱ፣ ግላዊ መልእኽትታትኪ የንብቡ፣ ቦታኺ ይከታተሉ ወይ ብዘይ ፍቓድኪ ተሌፎንኪ ይፍትሹ ድዮም?"
                            ),
                            "so": (
                                "Miyay dalbadaan erayadaada sirta ah, akhriyaan fariimahaaga gaarka ah, la socdaan goobtaada, "
                                "ama baadhaan taleefankaaga ogolaansho la’aan?"
                            ),
                        },
                    },
                    {
                        "id": "q8_threats_private",
                        "category": "digital",
                        "domain": "digital",
                        "domain_label_i18n": _domain_labels["digital"],
                        "weight": 3,
                        "quick_checkin": False,
                        "critical_min_frequency": "often",
                        "prompt_i18n": {
                            "en": (
                                "Have they threatened to share private photos, secrets, or rumors about you "
                                "if you do not do what they want?"
                            ),
                            "am": (
                                "የሚፈልጉትን ካላደረጉ የግል ፎቶዎችዎን፣ ሚስጥሮችዎን ወይም ወሬዎችን እናሰራጫለን ብለው አስፈራርተውዎታል?"
                            ),
                            "om": (
                                "Wantoota isaan barbaadan yoo hin goone suuraa dhuunfaa, iccitii ykn oduu si irratti "
                                "tamsaasna jedhanii si doorsisaniiruu?"
                            ),
                            "ti": (
                                "ዝደልይዎ እንተዘይገይርኪ ግላዊ ስእልታትኪ፣ ምስጢራትኪ ወይ ወረታት ክንዝርግሕ ኢና ብምባል ኣፈራሪሖምኺ ድዮም?"
                            ),
                            "so": (
                                "Miyay ku handadeen inay faafin doonaan sawirro gaar ah, sirtaada, ama warar been ah "
                                "haddii aadan samayn waxa ay rabaan?"
                            ),
                        },
                    },
                    {
                        "id": "q9_consent",
                        "category": "autonomy",
                        "domain": "bodily_autonomy",
                        "domain_label_i18n": _domain_labels["bodily_autonomy"],
                        "weight": 2,
                        "quick_checkin": False,
                        "prompt_i18n": {
                            "en": (
                                "Do you feel pressured, guilted, or unable to say no to physical intimacy, "
                                "pregnancy, or contraception choices?"
                            ),
                            "am": (
                                "በግንኙነት፣ በእርግዝና ወይም በወሊድ መከላከያ ምርጫዎች ላይ ጫና ይደረግብዎታል ወይም እምቢ ማለት ይከብድዎታል?"
                            ),
                            "om": (
                                "Wal-qunnamtii saalaa, ulfa ykn filannoo ittisa da’umsaa irratti dhiibbaan sirra ga’aa "
                                "ykn lakki jechuun si rakkisaa?"
                            ),
                            "ti": (
                                "ኣብ ስጋዊ ርክብ፣ ጥንሲ ወይ ምርጫ መከላኸሊ ጥንሲ ጸቕጢ ይግበረልኪ ወይ ኣይፋል ምባል ይኸብደኪ ድዩ?"
                            ),
                            "so": (
                                "Ma dareentaa cadaadis, eedeyn, ama inaadan diidi karin galmo, uur, "
                                "ama doorashooyinka ka-hortagga uurka?"
                            ),
                        },
                    },
                    {
                        "id": "q10_intimidation",
                        "category": "safety",
                        "domain": "physical_safety",
                        "domain_label_i18n": _domain_labels["physical_safety"],
                        "weight": 3,
                        "quick_checkin": False,
                        "critical_min_frequency": "often",
                        "prompt_i18n": {
                            "en": (
                                "Do they throw or break objects, block doorways, or threaten to hurt you, "
                                "your loved ones, or themselves during conflicts?"
                            ),
                            "am": (
                                "በግጭት ጊዜ እቃዎችን ይወረውራሉ ወይም ይሰብራሉ፣ መውጫ ይዘጋሉ፣ ወይም እርስዎን፣ የሚወዷቸውን ሰዎች "
                                "ወይም ራሳቸውን እንደሚጎዱ ያስፈራራሉ?"
                            ),
                            "om": (
                                "Yeroo wal-dhabdee mi’a darbatuu ykn cabsuu, balbala cufuu, ykn si, namoota jaallattu "
                                "ykn ofii isaanii miidhuuf ni doorsisuu?"
                            ),
                            "ti": (
                                "ኣብ ግዜ ግርጭት ኣቑሑ ይድርብዩ ወይ ይሰብሩ፣ መውጽኢ ይዓጽዉ፣ ወይ ንዓኺ፣ ንእትፈትውዮም ሰባት ወይ ንነብሶም ክጎድኡ የፈራርሑ ድዮም?"
                            ),
                            "so": (
                                "Miyay tuuraan ama jabiyaan alaab, xiraan albaabka, ama ku handadaan inay ku dhaawacaan, "
                                "waxyeellaan dadka aad jeceshahay, ama naftooda dhibaateeyaan?"
                            ),
                        },
                    },
                    {
                        "id": "q11_physical",
                        "category": "safety",
                        "domain": "physical_safety",
                        "domain_label_i18n": _domain_labels["physical_safety"],
                        "weight": 4,
                        "quick_checkin": True,
                        "critical_min_frequency": "sometimes",
                        "prompt_i18n": {
                            "en": "Has anyone in your household or relationship pushed, hit, slapped, restrained, or physically hurt you?",
                            "am": "በቤተሰብዎ ወይም በግንኙነትዎ ውስጥ ማንም ሰው ገፍትሮዎታል፣ መትቶዎታል፣ በጥፊ መትቶዎታል፣ አስሮዎታል ወይም በአካል ጎድቶዎታል?",
                            "om": "Maatii ykn hariiroo kee keessatti namni si dhiibe, si rukute, si kabale, si hidhe ykn qaamaan si miidhe jiraa?",
                            "ti": "ኣብ ስድራቤትኪ ወይ ርክብኪ ዝኾነ ሰብ ደፊኡኪ፣ ሃሪሙኪ፣ ጸፊዑኪ፣ ኣሲሩኪ ወይ ብኣካል ጎዲኡኪ ድዩ?",
                            "so": "Qof qoyskaaga ama xiriirkaaga ka tirsan miyuu ku riixay, ku dhuftay, ku dharbaaxay, ku xiray, ama jir ahaan ku dhaawacay?",
                        },
                    },
                    {
                        "id": "q12_support_network",
                        "category": "support",
                        "domain": "support_network",
                        "domain_label_i18n": _domain_labels["support_network"],
                        "weight": 1,
                        "quick_checkin": False,
                        "reverse_scored": True,
                        "prompt_i18n": {
                            "en": (
                                "Outside this relationship, do you have at least one trusted person you can "
                                "talk to openly or ask for help if you need it?"
                            ),
                            "am": (
                                "ከዚህ ግንኙነት ውጪ ሲያስፈልግዎ በግልጽ የሚያወሩት ወይም እርዳታ የሚጠይቁት ቢያንስ አንድ የሚታመን ሰው አለዎት?"
                            ),
                            "om": (
                                "Hariiroo kanaa alatti yoo si barbaachise nama amanamaa itti himattu ykn gargaarsa "
                                "gaafattu yoo xiqqaate tokko qabdaa?"
                            ),
                            "ti": (
                                "ካብዚ ርክብ ወጻኢ ምስ ኣድለየኪ ብግልጺ እተዛርብዮ ወይ ሓገዝ እትሓትዮ እንተወሓደ ሓደ እሙን ሰብ ኣለኪ ድዩ?"
                            ),
                            "so": (
                                "Xiriirkan dibaddiisa, ma haysataa ugu yaraan hal qof oo la aamino oo aad si furan ula hadli karto "
                                "ama caawimaad weydiisan karto haddii aad u baahato?"
                            ),
                        },
                        "help_text_i18n": {
                            "en": "Having someone you trust helps keep your options open—if not, Adey has confidential spaces.",
                            "am": "የሚታመን ሰው መኖሩ አማራጮችዎን ክፍት ያደርጋል—ከሌለም አደይ ሚስጥራዊ ቦታዎች አሏት።",
                            "om": "Nama amanamaa qabaachuun filannoowwan kee banaa taasisa—yoo hin qabaannes Adey bakka iccitii qabdi.",
                            "ti": "እሙን ሰብ ምህላው ኣማራጺታትኪ ክፉት ይገብር—እንተዘይብልኪ እውን ኣደይ ምስጢራዊ ቦታታት ኣለዋ።",
                            "so": "Helitaanka qof la aamino waxay furtaa ikhtiyaarradaada—haddii aadan haysanna Adey waxay leedahay meelo qarsoodi ah.",
                        },
                    },
                ],
                guidance_bands=[
                    {
                        "band": "low",
                        "max_score": 3,
                        "guidance_i18n": {
                            "en": (
                                "You reported fewer warning signs here. Feeling safe to disagree, keep your "
                                "privacy, and stay connected with others are signs of mutual respect. Still, "
                                "if anything ever feels uncomfortable, supportive resources are always available."
                            ),
                            "am": (
                                "እዚህ ላይ ጥቂት የማስጠንቀቂያ ምልክቶችን ሪፖርት አድርገዋል። ሳይፈሩ አለመስማማት፣ ግላዊነትዎን መጠበቅና "
                                "ከሌሎች ጋር መገናኘት የመከባበር ምልክቶች ናቸው። ሆኖም ምቾት የማይሰማዎት ነገር ካለ ድጋፍ ሁልጊዜ አለ።"
                            ),
                            "om": (
                                "Asitti mallattooleen akeekkachiisaa xiqqaadha. Sodaan malee yaada addaa qabaachuu, "
                                "iccitii kee eeggachuu fi namoota waliin wal qunnamuun mallattoo kabaja waliiti. "
                                "Yoo wanti sitti hin tolle jiraate garuu deeggarsi yeroo hunda jira."
                            ),
                            "ti": (
                                "ኣብዚ ውሑዳት ምልክታት መጠንቀቕታ ኣመልኪትኪ ኣለኺ። ብዘይ ፍርሒ ምፍልላይ፣ ምስጢርነትኪ ምሕላውን "
                                "ምስ ካልኦት ምርኻብን ምልክታት ምክብባር እዮም። እንተኾነ ዘይምቹእ ነገር እንተሃልዩ ደገፍ ኩሉ ግዜ ኣሎ።"
                            ),
                            "so": (
                                "Waxaad halkan ku sheegtay calaamado digniin ah oo yar. Inaad si nabad ah u khilaafi karto, "
                                "ilaashato asturnaantaada, oo aad la xidhiidho dadka kale waa calaamado ixtiraam wadaag ah. "
                                "Haddii wax ku dhibaan, taageero mar walba way diyaar tahay."
                            ),
                        },
                    },
                    {
                        "band": "moderate",
                        "max_score": 9,
                        "guidance_i18n": {
                            "en": (
                                "Some patterns you noted—such as limits on your voice, privacy, or independence—"
                                "can weigh on your wellbeing over time. Exploring your boundaries, writing in a "
                                "private diary, or talking confidentially with a counselor can help."
                            ),
                            "am": (
                                "ያስተዋሏቸው አንዳንድ ሁኔታዎች—እንደ ድምፅዎ፣ ግላዊነትዎ ወይም ነጻነትዎ መገደብ—በጊዜ ሂደት በደህንነትዎ ላይ "
                                "ጫና ሊፈጥሩ ይችላሉ። ድንበሮችዎን መመርመር፣ በግል ማስታወሻ መጻፍ ወይም ከአማካሪ ጋር በሚስጥር መነጋገር ይረዳል።"
                            ),
                            "om": (
                                "Haalli ati kaaste tokko tokko—akka daangeffama sagalee, iccitii ykn bilisummaa kee—"
                                "yeroo booda nageenya kee miidhuu danda’a. Daangaa kee hubachuun, yaadannoo dhuunfaa qabachuun "
                                "ykn gorsaa waliin icciitiidhaan mari’achuun ni gargaara."
                            ),
                            "ti": (
                                "ዘመልከትክዮም ገለ ኩነታት—ከም ምድራት ድምጽኺ፣ ምስጢርነትኪ ወይ ናጽነትኪ—ብግዜ ኣብ ደሓንነትኪ ጸቕጢ ክፈጥሩ ይኽእሉ። "
                                "ዶባትኪ ምርኣይ፣ ብግሊ መዝገብ ምሓዝ ወይ ምስ ኣማኻሪ ብምስጢር ምዝርራብ ይሕግዝ እዩ።"
                            ),
                            "so": (
                                "Qaababka qaarkood ee aad xustay—sida xaddidaadda codkaaga, asturnaantaada, ama madax-bannaanidaada—"
                                "waxay culeys ku keeni karaan fayo-qabkaaga. Inaad sahamiso xuduudahaaga, qorto xusuus-qor sir ah, "
                                "ama si qarsoodi ah ula hadasho la-taliye way ku caawin kartaa."
                            ),
                        },
                    },
                    {
                        "band": "elevated",
                        "max_score": 999,
                        "guidance_i18n": {
                            "en": (
                                "What you shared includes serious warning signs of control, intimidation, or "
                                "physical/emotional harm. Your safety matters, and none of this is your fault. "
                                "Consider reviewing discreet safety options or reaching a verified support centre "
                                "when it is safe to do so."
                            ),
                            "am": (
                                "ያጋሩት ነገር ከባድ የቁጥጥር፣ የማስፈራራት ወይም የአካል/የስሜት ጉዳት የማስጠንቀቂያ ምልክቶችን ያካትታል። "
                                "ደህንነትዎ አስፈላጊ ነው፤ ከዚህ ውስጥ አንዱም የእርስዎ ጥፋት አይደለም። ደህንነቱ በተጠበቀ ጊዜ ሚስጥራዊ የደህንነት "
                                "አማራጮችን ወይም የተረጋገጡ የድጋፍ ማዕከላትን ይመልከቱ።"
                            ),
                            "om": (
                                "Wanti ati qoodde mallattoolee cimaa to’annoo, doorsisaa ykn miidhaa qaamaa/miiraa agarsiisa. "
                                "Nageenyi kee barbaachisaadha; kunis dogoggora kee miti. Yeroo siif mijatu filannoowwan nageenyaa "
                                "iccitii ykn giddugala deeggarsaa mirkanaa’aa ilaali."
                            ),
                            "ti": (
                                "ዘካፈልክዮ ነገር ከበድቲ ምልክታት ቁጽጽር፣ ምፍርራሕ ወይ ኣካላዊ/ስምዒታዊ ጉድኣት የጠቓልል። "
                                "ድሕነትኪ ኣገዳሲ እዩ፤ እዚ ናትኪ ጌጋ ኣይኮነን። ኣብ ዝምቹእ ግዜ ምስጢራዊ ናይ ድሕነት ኣማራጺታት "
                                "ወይ ዝተረጋገጹ ማእከላት ደገፍ ተመልከቲ።"
                            ),
                            "so": (
                                "Waxa aad la wadaagtay waxaa ku jira calaamado halis ah oo xakamayn, handadaad, ama waxyeello "
                                "jir/shucuur ah. Badbaadadaadu waa muhiim, midna adigu ma lihid eedda. Marka ay kuu ammaan tahay, "
                                "eeg ikhtiyaarrada badbaadada ee qarsoodiga ah ama la xiriir xarun taageero oo la xaqiijiyay."
                            ),
                        },
                    },
                ],
                is_active=True,
            )
        )


async def _seed_educational_reading(db: AsyncSession) -> None:
    """Seed a verified professional author and starter daily reading posts idempotently."""
    now = datetime.now(UTC)
    pro_user = (
        await db.execute(select(UserAccount).where(UserAccount.phone == "+251900000005"))
    ).scalar_one_or_none()
    if pro_user is None:
        return

    demo_org = (
        await db.execute(
            select(Organization).where(Organization.name == "Demo Addis One-Stop Centre")
        )
    ).scalar_one_or_none()

    prof = (
        await db.execute(
            select(ProfessionalProfile).where(ProfessionalProfile.user_id == pro_user.id)
        )
    ).scalar_one_or_none()
    if prof is None:
        prof = ProfessionalProfile(
            user_id=pro_user.id,
            organization_id=demo_org.id if demo_org else None,
            specialty="medical",
            display_name="Dr. Selamawit Tadesse",
            photo_url="/professionals/selam.svg",
            public_contact="+251-11-555-0105 · selam.clinic@adey-demo.org",
            location_text=(
                "Kirkos One-Stop Health Wing, Room 204, Addis Ababa (Mon–Fri, 8:30–17:00)"
            ),
            languages=["English", "Amharic"],
            license_number_ref="ET-MOH-DEMO-001",
            bio_public=(
                "Women's health clinician offering compassionate clinical care, post-assault "
                "medical guidance, and safe recovery planning."
            ),
            verification_status="approved",
            verified_at=now,
        )
        db.add(prof)
        await db.flush()
    elif not prof.display_name:
        prof.display_name = "Dr. Selamawit Tadesse"
        prof.photo_url = "/professionals/selam.svg"
        prof.public_contact = "+251-11-555-0105 · selam.clinic@adey-demo.org"
        prof.location_text = (
            "Kirkos One-Stop Health Wing, Room 204, Addis Ababa (Mon–Fri, 8:30–17:00)"
        )
        prof.languages = ["English", "Amharic"]
        await db.flush()

    existing_titles = {
        str((row.title_i18n or {}).get("en") or "")
        for row in (await db.execute(select(EducationalContent))).scalars().all()
    }

    starter_posts: list[dict[str, object]] = [
        {
            "media_type": "article",
            "tags": ["body"],
            "title_i18n": {
                "en": "Your body. Your questions.",
                "am": "ሰውነትዎ። ጥያቄዎችዎ።",
                "om": "Qaama kee. Gaaffii kee.",
                "ti": "ኣካላትኪ። ሕቶታትኪ።",
                "so": "Jirkaaga. Su'aalahaaga.",
            },
            "summary_i18n": {
                "en": (
                    "Write down what you notice and bring clear questions to a trusted "
                    "health visit."
                ),
                "am": "ያስተዋሉትን ይጻፉ እና ለጤና ባለሙያ ግልጽ ጥያቄዎችን ይዘው ይቅረቡ።",
                "om": "Waan hubatte barreessii gaaffii ifaa gara ogeessa fayyaatti qabadhu.",
                "ti": "ዘስተብሃልክሉ ጽሓፊ እሞ ንባዓል ሞያ ጥዕና ግልጺ ሕቶታት ሒዝኪ ቅረቢ።",
                "so": "Qor waxa aad dareento oo su'aalo cad u la imow booqasho caafimaad oo la aamini karo.",
            },
            "body_i18n": {
                "en": (
                    "Write down what you have noticed and what you want to understand. You can "
                    "bring those questions to a qualified health professional. Community "
                    "experiences cannot diagnose your situation.\n\n"
                    "You can ask: “I noticed a change. What should I know, and what are my "
                    "options?”"
                ),
                "am": (
                    "ያስተዋሉትን እና ማወቅ የሚፈልጉትን ይጻፉ። ጥያቄዎቹን ለጤና ባለሙያ ማቅረብ ይችላሉ። "
                    "የማህበረሰብ ልምዶች የእርስዎን ሁኔታ መመርመር አይችሉም።\n\n"
                    "“ለውጥ አስተውያለሁ። ምን ማወቅ አለብኝ፣ ምን አማራጮች አሉኝ?” ብለው መጠየቅ ይችላሉ።"
                ),
                "om": (
                    "Waan hubattee fi waan beekuu barbaaddu barreessi. Gaaffii sana ogeessa "
                    "fayyaatti dhiheessuu dandeessa. Muuxannoon hawaasaa haala kee qorachuu hin "
                    "danda’u.\n\n"
                    "“Ani jijjiirama argeera. Maal beekuu qaba, filannoon koo maali?” jettee "
                    "gaafachuu dandeessa."
                ),
                "ti": (
                    "ዘስተብሃልክሉን ክትፈልጥዮ እትደልይን ጽሓፊ። እተን ሕቶታት ናብ ባዓል ሞያ ጥዕና ከተቕርብየን "
                    "ትኽእሊ። ተመኩሮ ማሕበረሰብ ንኹነታትኪ ክምርምር ኣይክእልን።\n\n"
                    "“ለውጢ ኣስተብሂለ። እንታይ ክፈልጥ ኣለኒ፣ እንታይ ኣማራጺታት ኣለዉኒ?” ኢልኪ ክትሓትቲ ትኽእሊ።"
                ),
                "so": (
                    "Qor waxa aad dareentay iyo waxa aad rabto inaad fahamto. Su'aalahaas waxaad "
                    "u keeni kartaa xirfadle caafimaad oo aqoon leh. Khibradaha bulshadu ma baari karaan xaaladdaada.\n\n"
                    "Waxaad weydiin kartaa: “Waxaan arkay isbeddel. Maxaan u baahanahay inaan ogaado, maxayse yihiin xulashooyinkaygu?”"
                ),
            },
        },
        {
            "media_type": "blog",
            "tags": ["mind"],
            "title_i18n": {
                "en": "You’re allowed to take a softer day.",
                "am": "ለእረፍት ጊዜ መስጠት ይችላሉ።",
                "om": "Guyyaa boqonnaa fudhachuu dandeessa.",
                "ti": "ንዕረፍቲ ግዜ ክትህቢ ትኽእሊ።",
                "so": "Waxaad xaq u leedahay inaad qaadato maalin dabacsan.",
            },
            "summary_i18n": {
                "en": (
                    "A gentle reminder that resting and choosing a smaller list is valid self-care."
                ),
                "am": "የሚሠሩትን ቀንሰው ለእረፍት ጊዜ መስጠት ተገቢ የራስ እንክብካቤ መሆኑን የሚያስታውስ ጽሑፍ።",
                "om": "Hojii hir’isanii boqonnaa fudhachuun of kunuunsuu sirrii ta’uu yaadachiisa.",
                "ti": "ዝርዝር ስራሕኪ ኣጉዲልኪ ንዕረፍቲ ግዜ ምሃብ ግቡእ ክንክን ነብሲ ምዃኑ መዘኻኸሪ።",
                "so": "Xusuusin deggan oo ah in nasashada iyo doorashada liis yar ay yihiin is-daryeel sax ah.",
            },
            "body_i18n": {
                "en": (
                    "Some days ask a lot of us. You can choose a smaller to-do list or a quiet "
                    "moment.\n\n"
                    "What is one expectation you could set down today? This is an invitation to "
                    "reflect, not a treatment or a task you must complete."
                ),
                "am": (
                    "አንዳንድ ቀናት ብዙ ይጠይቁናል። የሚሠሩትን ነገሮች መቀነስ ወይም ጸጥ ያለ ጊዜ መምረጥ ይችላሉ።\n\n"
                    "ዛሬ ሊተዉት የሚችሉት አንድ ግምት ምንድን ነው? ይህ ለማሰብ ግብዣ ነው፣ ሕክምና ወይም ግዴታ አይደለም።"
                ),
                "om": (
                    "Guyyoonni tokko tokko waan baay’ee nu gaafatu. Hojii kee hir’isuu yookaan "
                    "yeroo tasgabbaa’aa filachuu dandeessa.\n\n"
                    "Har’a waan of irraa eegdu keessaa maal dhiisuu dandeessa? Kun yaadaaf "
                    "affeerraa malee yaala yookaan dirqama miti."
                ),
                "ti": (
                    "ሓድሓደ መዓልታት ብዙሕ ይጠልባና። ዝርዝር ስራሕኪ ከተጉድሊ ወይ ጸጥታ ክትመርጺ ትኽእሊ።\n\n"
                    "ሎሚ ሓደ ክትገድፍዮ እትኽእሊ ትጽቢት እንታይ እዩ? እዚ ናይ ምሕሳብ ዕድመ እዩ፣ ሕክምና ወይ ግዴታ ኣይኮነን።"
                ),
                "so": (
                    "Maalmaha qaar wax badan bay naga codsadaan. Waxaad dooran kartaa liis shaqo oo yar "
                    "ama waqti degan.\n\n"
                    "Waa maxay hal filasho oo aad maanta dhigi karto? Tani waa martiqaad milicsi, "
                    "ma aha daaweyn ama hawl qasab ah inaad dhammaystirto."
                ),
            },
        },
        {
            "media_type": "guide",
            "tags": ["relationships"],
            "title_i18n": {
                "en": "A little practice in setting boundaries.",
                "am": "የግል ገደቦችን መግለጽ እንለማመድ።",
                "om": "Daangaa ofii kaa’uu haa shaakallu.",
                "ti": "ናይ ብሕቲ ዶባት ምግላጽ ንለማመድ።",
                "so": "Tababar yar oo ku saabsan dejinta xuduudaha.",
            },
            "summary_i18n": {
                "en": (
                    "Caring about someone and keeping personal privacy—like passwords—can "
                    "go together."
                ),
                "am": "ለሰው ማሰብና የግል የይለፍ ቃሎችን እና ገደቦችን መጠበቅ አብረው መሄድ እንደሚችሉ።",
                "om": (
                    "Namaaf yaaduu fi daangaa dhuunfaa—akka jecha iccitii—eeggachuun waliin deemu."
                ),
                "ti": "ንሰብ ምግዳስን ናይ ብሕቲ ዶባትን ቃላት ምስጢርን ምዕቃብን ብሓባር ከም ዝኸዱ።",
                "so": "Daryeelidda qof iyo ilaalinta asturnaanta shakhsi ahaaneed—sida ereyada sirta ah—way wada socon karaan.",
            },
            "body_i18n": {
                "en": (
                    "A friend or partner asks for your social-media password, saying it proves "
                    "trust. You would rather keep it private.\n\n"
                    "You can care about someone and still have boundaries. For example: “I care "
                    "about you, and I keep my passwords private.” If expressing a boundary could "
                    "put you at risk, explore support and choose what fits your situation."
                ),
                "am": (
                    "ጓደኛዎ ወይም አጋርዎ እምነትን ያሳያል በማለት የማህበራዊ ሚዲያ የይለፍ ቃልዎን ሊጠይቁ ይችላሉ። "
                    "እርስዎ ግን በግል ማቆየት ይፈልጋሉ።\n\n"
                    "ለሰው ማሰብና የግል ገደብ ማድረግ አብረው ሊሄዱ ይችላሉ። “አከብርሃለሁ፣ የይለፍ ቃሎቼን ግን በግል "
                    "አቆያለሁ” ማለት ይችላሉ። ገደብ መግለጽ አደጋ ሊያመጣ ከቻለ፣ ድጋፍ ያስሱ እና ለሁኔታዎ የሚስማማውን ይምረጡ።"
                ),
                "om": (
                    "Hiriyaan kee jecha iccitii miidiyaa hawaasaa gaafachuun amantaa mirkaneessa "
                    "jechuu danda’a. Ati garuu dhoksuu barbaadda.\n\n"
                    "Namaaf yaaduu fi daangaa qabaachuun waliin deemu. “Siif nan yaada; jecha "
                    "iccitii koo garuu dhuunfaatti nan eega” jechuu dandeessa. Daangaa ibsuun "
                    "balaaf si saaxila taanaan, deeggarsa barbaadii waan haala keef mijatu filadhu."
                ),
                "ti": (
                    "ዓርክኺ እምነት የርኢ ኢላ ናይ ማሕበራዊ ሚዲያ ቃል ምስጢርኪ ክትሓትት ትኽእል። ንስኺ ግን ብብሕቲ "
                    "ክትዕቅብዮ ትደልዪ።\n\n"
                    "ንሰብ ምግዳስን ዶባት ምህላውን ብሓባር ይከዱ። “እግደሰልኪ እየ፣ ቃላት ምስጢረይ ግን ብብሕቲ "
                    "እዕቅቦም” ክትብሊ ትኽእሊ። ዶብ ምግላጽ ሓደጋ ከምጽእ ዝኽእል እንተኾይኑ፣ ደገፍ ዳህስሲ እሞ ንኹነታትኪ ዝሰማማዕ ምረጺ።"
                ),
                "so": (
                    "Saaxiib ama lammaane ayaa ku weydiinaya ereygaaga sirta ah ee baraha bulshada, "
                    "isagoo leh wuxuu caddeynayaa kalsoonida. Adigu waxaad doorbideysaa inaad qarsoodi ka dhigto.\n\n"
                    "Waad daryeeli kartaa qof welina waad yeelan kartaa xuduudo. Tusaale ahaan: “Waan ku "
                    "danaynayaa, laakiin ereyadayda sirta ah qarsoodi baan ka dhigayaa.” Haddii muujinta xuduuddu ay khatar ku gelin karto, sahami taageerada oo dooro waxa ku habboon xaaladdaada."
                ),
            },
        },
        {
            "media_type": "blog",
            "tags": ["life"],
            "title_i18n": {
                "en": "Your online space belongs to you.",
                "am": "የመስመር ላይ ቦታዎ የእርስዎ ነው።",
                "om": "Bakki kee toora interneetii kan keeti.",
                "ti": "ናይ ኢንተርነት ቦታኺ ናትኪ እዩ።",
                "so": "Goobtaada internetka adigaa iska leh.",
            },
            "summary_i18n": {
                "en": (
                    "Practical habits for deciding what to share, checking personal details, "
                    "and staying safe."
                ),
                "am": "ምን እንደሚያጋሩ ለመወሰን፣ የግል መረጃን ለመፈተሽ እና በደህና ለመቆየት የሚረዱ ልማዶች።",
                "om": (
                    "Waan qooddu murteessuu, odeeffannoo dhuunfaa ilaaluu fi nageenya "
                    "eeggachuuf gargaara."
                ),
                "ti": "እንታይ ከም እተካፍሊ ንምውሳን፣ ናይ ብሕቲ ሓበሬታ ንምፍታሽን ብድሕነት ንምጽናሕን ዝሕግዝ።",
                "so": "Caadooyin wax ku ool ah oo lagu go'aansado waxa la wadaago, hubinta faahfaahinta shakhsi ahaaneed, iyo ilaalinta badbaadada.",
            },
            "body_i18n": {
                "en": (
                    "You choose how much you share. Before posting, check for details you may not "
                    "want strangers to know, such as your address or daily route.\n\n"
                    "Explore the block and report controls. You do not have to keep replying to an "
                    "uncomfortable conversation."
                ),
                "am": (
                    "ምን ያህል እንደሚያጋሩ እርስዎ ይወስናሉ። ከመለጠፍዎ በፊት አድራሻዎን ወይም ዕለታዊ መንገድዎን "
                    "የመሳሰሉ መረጃዎች መኖራቸውን ያረጋግጡ።\n\n"
                    "የማገድና የሪፖርት አማራጮችን ይወቁ። የማይመችዎትን ውይይት መቀጠል አይጠበቅብዎትም።"
                ),
                "om": (
                    "Hammam akka qooddu ati murteessita. Maxxansuu dura teessoo kee yookaan "
                    "karaa guyyaa kee namoonni hin beekneef qooduu barbaaddu ta’uu ilaali.\n\n"
                    "To’annoo ugguruu fi gabaasuu beeki. Marii si hin gammachiisneef deebii "
                    "kennuu itti fufuun dirqama miti."
                ),
                "ti": (
                    "ክንደይ ከተካፍሊ ንስኺ ትውስኒ። ቅድሚ ምልጣፍኪ ከም ኣድራሻኺ ወይ ዕለታዊ መንገድኺ ዝኣመሰለ "
                    "ሓበሬታ ኣሎ ድዩ ርአዪ።\n\n"
                    "ናይ ምዕጋትን ጸብጻብን ኣማራጺታት ፍለጢ። ዘይምቹእ ዝርርብ ክትቅጽሊ ኣይግድን።"
                ),
                "so": (
                    "Adigaa dooranaya inta aad wadaagayso. Ka hor intaadan soo dhigin, hubi "
                    "faahfaahinta aadan rabin in dadka qalaad ogaadaan, sida cinwaankaaga ama jidkaaga maalinlaha ah.\n\n"
                    "Baro kontoroolada xiridda iyo warbixinta. Kuma qasbanid inaad sii waddo ka jawaabista sheeko aan raaxo lahayn."
                ),
            },
        },
    ]

    for spec in starter_posts:
        title_i18n = spec["title_i18n"]
        assert isinstance(title_i18n, dict)
        if title_i18n["en"] in existing_titles:
            continue
        db.add(
            EducationalContent(
                author_professional_id=prof.id,
                organization_id=prof.organization_id,
                media_type=str(spec["media_type"]),
                title_i18n=title_i18n,
                summary_i18n=spec["summary_i18n"],
                body_i18n=spec["body_i18n"],
                translation_review_status={
                    "en": "human_reviewed",
                    "am": "draft",
                    "om": "draft",
                    "ti": "draft",
                    "so": "draft",
                },
                tags=list(spec["tags"]),  # type: ignore[arg-type]
                status="published",
                published_at=now,
            )
        )


async def _seed_consultation_professionals(db: AsyncSession) -> None:
    """Seed verified specialist profiles across consultation specialties."""
    now = datetime.now(UTC)
    demo_org = (
        await db.execute(
            select(Organization).where(Organization.name == "Demo Addis One-Stop Centre")
        )
    ).scalar_one_or_none()

    specs: list[dict[str, object]] = [
        {
            "phone": "+251900000011",
            "email": "mekdes.legal@bruhenat.local",
            "pseudonym": "advocate_mekdes",
            "display_name": "Mekdes Alemu",
            "specialty": "legal",
            "photo_url": "/professionals/mekdes.svg",
            "public_contact": "+251-11-555-0111 · legal-desk@adey-demo.org",
            "location_text": "Kazanchis Legal Aid Hub, Suite 3B, Addis Ababa (Mon–Fri, 9:00–17:00)",
            "languages": ["Amharic", "English"],
            "license": "ET-BAR-DEMO-102",
            "bio": (
                "Family and protection lawyer helping survivors understand restraining orders, "
                "custody rights, criminal reporting steps, and workplace protections."
            ),
        },
        {
            "phone": "+251900000012",
            "email": "hanna.therapist@bruhenat.local",
            "pseudonym": "hanna_counselor",
            "display_name": "Hanna Girma",
            "specialty": "therapist",
            "photo_url": "/professionals/hanna.svg",
            "public_contact": "+251-11-555-0112 · hanna.care@adey-demo.org",
            "location_text": "Bole Ruwanda Calm Listening Suite, Addis Ababa & confidential chat",
            "languages": ["Amharic", "Afaan Oromo", "English"],
            "license": "ET-PSY-DEMO-204",
            "bio": (
                "Trauma-informed therapist supporting emotional grounding, anxiety recovery, "
                "sleep support, and counseling at your own pace."
            ),
        },
        {
            "phone": "+251900000013",
            "email": "tigist.navigator@bruhenat.local",
            "pseudonym": "tigist_allround",
            "display_name": "Tigist Bekele",
            "specialty": "all_round",
            "photo_url": "/professionals/tigist.svg",
            "public_contact": "+251-11-555-0113 · intake@adey-demo.org",
            "location_text": "Kirkos One-Stop Integrated Center, Addis Ababa (Daily, 8:00–20:00)",
            "languages": ["Amharic", "Tigrinya", "English"],
            "license": "ET-OSC-DEMO-301",
            "bio": (
                "All-round case navigator coordinating medical referrals, emergency shelter, "
                "legal intake, and safety planning when everything feels overwhelming."
            ),
        },
        {
            "phone": "+251900000014",
            "email": "dawit.finance@bruhenat.local",
            "pseudonym": "dawit_finance",
            "display_name": "Dawit Tilahun",
            "specialty": "financial_advisor",
            "photo_url": "/professionals/dawit.svg",
            "public_contact": "+251-11-555-0114 · finance.support@adey-demo.org",
            "location_text": "Piassa Women's Economic Desk, Addis Ababa (Tue–Sat, 9:00–16:30)",
            "languages": ["Amharic", "English"],
            "license": "ET-FIN-DEMO-405",
            "bio": (
                "Financial empowerment advisor supporting independent accounts, emergency savings "
                "plans, micro-grant linkages, and navigating economic control."
            ),
        },
        {
            "phone": "+251900000015",
            "email": "rahel.relationships@bruhenat.local",
            "pseudonym": "rahel_advisor",
            "display_name": "Rahel Tesfaye",
            "specialty": "relationship_advisor",
            "photo_url": "/professionals/rahel.svg",
            "public_contact": "+251-11-555-0115 · relationships@adey-demo.org",
            "location_text": "Yeka Megenagna Family Counseling Annex, Addis Ababa",
            "languages": ["Amharic", "Afaan Oromo", "English"],
            "license": "ET-REL-DEMO-508",
            "bio": (
                "Relationship advisor helping you sort through red flags, coercive control, "
                "personal boundaries, and safe separation conversations."
            ),
        },
        {
            "phone": "+251900000016",
            "email": "abeba.children@bruhenat.local",
            "pseudonym": "abeba_children",
            "display_name": "Abeba Kebede",
            "specialty": "children_specialist",
            "photo_url": "/professionals/abeba.svg",
            "public_contact": "+251-11-555-0116 · child.safe@adey-demo.org",
            "location_text": (
                "Lideta Child & Mother Support Wing, Addis Ababa (Mon–Fri, 8:30–16:30)"
            ),
            "languages": ["Amharic", "Somali", "English"],
            "license": "ET-CHW-DEMO-612",
            "bio": (
                "Child & youth protection specialist supporting caregivers on children's "
                "emotional safety, school continuity, and custody logistics."
            ),
        },
        {
            "phone": "+251900000017",
            "email": "sara.tfgbv@bruhenat.local",
            "pseudonym": "sara_digital_safety",
            "display_name": "Sara Mohammed",
            "specialty": "tfgbv_advisor",
            "photo_url": "/professionals/sara.svg",
            "public_contact": "+251-11-555-0117 · digital.safety@adey-demo.org",
            "location_text": "Bole Tech-Safe Hub, Addis Ababa & 24h async chat guidance",
            "languages": ["Amharic", "Afaan Oromo", "Somali", "English"],
            "license": "ET-TFG-DEMO-709",
            "bio": (
                "TFGBV & digital safety advisor helping with online harassment, image-based "
                "threats, stalkerware checks, account security, and evidence preservation."
            ),
        },
        {
            "phone": "+251900000018",
            "email": "liya.social@bruhenat.local",
            "pseudonym": "liya_socialwork",
            "display_name": "Liya Yosef",
            "specialty": "social_work",
            "photo_url": "/professionals/liya.svg",
            "public_contact": "+251-11-555-0118 · shelter.care@adey-demo.org",
            "location_text": "Arada Social Support Desk, Addis Ababa (Mon–Sat, 8:30–17:30)",
            "languages": ["Amharic", "Tigrinya", "English"],
            "license": "ET-SWK-DEMO-815",
            "bio": (
                "Licensed social worker connecting women to safe housing transitions, "
                "community childcare vouchers, and essentials assistance."
            ),
        },
    ]

    for spec in specs:
        phone = str(spec["phone"])
        email = str(spec["email"])
        pseudonym = str(spec["pseudonym"])
        account = (
            await db.execute(select(UserAccount).where(UserAccount.phone == phone))
        ).scalar_one_or_none()
        if account is None:
            account = UserAccount(
                phone=phone,
                email=email,
                password_hash=hash_password("ProDemo!2026"),
                roles=["user", "verified_professional"],
            )
            db.add(account)
            await db.flush()

            profile = PublicProfile(
                user_id=account.id,
                pseudonym_handle=pseudonym,
                avatar_seed=secrets.token_hex(8),
                bio=str(spec["bio"])[:280],
            )
            db.add(profile)
            await db.flush()
        else:
            if "verified_professional" not in account.roles:
                account.roles = [*account.roles, "verified_professional"]

        existing_prof = (
            await db.execute(
                select(ProfessionalProfile).where(ProfessionalProfile.user_id == account.id)
            )
        ).scalar_one_or_none()
        if existing_prof is None:
            db.add(
                ProfessionalProfile(
                    user_id=account.id,
                    organization_id=demo_org.id if demo_org else None,
                    specialty=str(spec["specialty"]),
                    display_name=str(spec["display_name"]),
                    photo_url=str(spec["photo_url"]),
                    public_contact=str(spec["public_contact"]),
                    location_text=str(spec["location_text"]),
                    languages=list(spec["languages"]),  # type: ignore[arg-type]
                    license_number_ref=str(spec["license"]),
                    bio_public=str(spec["bio"]),
                    verification_status="approved",
                    verified_at=now,
                )
            )
        elif not existing_prof.display_name:
            existing_prof.display_name = str(spec["display_name"])
            existing_prof.photo_url = str(spec["photo_url"])
            existing_prof.public_contact = str(spec["public_contact"])
            existing_prof.location_text = str(spec["location_text"])
            existing_prof.languages = list(spec["languages"])  # type: ignore[arg-type]
            existing_prof.bio_public = str(spec["bio"])
    await db.flush()


async def _seed_demo_organizations_and_intakes(db: AsyncSession) -> None:
    """Seed verified demo support organizations (Organization schema) + intake staff accounts."""
    now = datetime.now(UTC)
    org_specs: list[dict[str, object]] = [
        {
            "name": "Demo Addis One-Stop Centre",
            "org_type": "one_stop_centre",
            "region": "Addis Ababa",
            "zone": "Kirkos",
            "woreda": "02",
            "public_contact_info": {
                "phone": "+251-11-000-0001 (DEMO)",
                "email": "intake.kirkos@adey-demo.org",
                "hours": "24/7 emergency intake & coordinated care (Demo)",
                "address": "Kirkos Subcity, near Gandhi Memorial Hospital corridor, Addis Ababa",
            },
            "description_i18n": {
                "en": (
                    "Integrated One-Stop Centre offering confidential emergency health intake, "
                    "legal referrals, and psychosocial stabilization under one roof."
                ),
                "am": "የሙከራ አንድ-መስኮት የድጋፍ ማዕከል (ዲሞ)።",
                "om": "Wiirtuu One-Stop qindaa'aa kan simannaa fayyaa balaa tasaa iccitii, ergguu seeraa fi tasgabbii xiin-sammuu baaxoo tokko jalatti kennu.",
                "ti": "ምስጢራዊ ህጹጽ ክንክን ጥዕና፣ ሕጋዊ መላኣኽትን ስነ-ኣእምሮኣዊ ደገፍን ኣብ ትሕቲ ሓደ ናሕሲ ዝህብ ዝተዋደደ ማእከል ሓደ-መስኮት።",
                "so": "Xarun Hal-Joojin oo isku-dhafan oo bixisa qaabilaadda caafimaadka degdegga ah ee qarsoodiga ah, gudbinta sharciga, iyo xasilloonida nafsiga hal saqaf hoostiis.",
            },
            "services_offered": ["medical", "legal", "psychosocial", "case_coordination"],
            "accessibility_tags": ["wheelchair", "24_7_intake", "private_room"],
            "intake_phone": "+251900000021",
            "intake_email": "intake.addis.osc@bruhenat.local",
            "intake_handle": "desk_addis_osc",
        },
        {
            "name": "Adama Legal Aid & Rights Clinic",
            "org_type": "legal_aid",
            "region": "Oromia",
            "zone": "East Shewa",
            "woreda": "Adama",
            "public_contact_info": {
                "phone": "+251-22-000-0102 (DEMO)",
                "email": "legal.adama@adey-demo.org",
                "hours": "Mon–Sat, 8:30–17:30 (Demo)",
                "address": "Adama Justice & Community Aid Annex, kebele 04",
            },
            "description_i18n": {
                "en": (
                    "Free legal counseling, protection order drafting, family law guidance, "
                    "and courtroom accompaniment in Oromia."
                ),
                "am": "በኦሮሚያ ነፃ የሕግ ምክር፣ የጥበቃ ትዕዛዝ ዝግጅት፣ የቤተሰብ ሕግ መመሪያ እና የፍርድ ቤት አጃቢ አገልግሎት።",
                "om": "Gorsa seeraa bilisaa, qopheessuu ajaja eegumsaa, qajeelfama seera maatii fi hordoffii mana murtii Oromiyaa keessatti.",
                "ti": "ኣብ ኦሮምያ ነጻ ሕጋዊ ምኽሪ፣ ምድላው ትእዛዝ ሓለዋ፣ መምርሒ ሕጊ ስድራቤትን ምስዓብ ቤት ፍርድን።",
                "so": "La-talin sharci oo bilaash ah, diyaarinta amarka ilaalinta, hagidda sharciga qoyska, iyo raacidda maxkamadda ee Oromiya.",
            },
            "services_offered": ["legal", "protection_orders", "family_law", "rights_counseling"],
            "accessibility_tags": ["amharic_afaan_oromo", "free_service", "private_room"],
            "intake_phone": "+251900000022",
            "intake_email": "intake.adama.legal@bruhenat.local",
            "intake_handle": "desk_adama_legal",
        },
        {
            "name": "Hawassa Safe Haven Shelter",
            "org_type": "shelter",
            "region": "Sidama",
            "zone": "Hawassa",
            "woreda": "Tabor",
            "public_contact_info": {
                "phone": "+251-46-000-0103 (DEMO)",
                "email": "safe.hawassa@adey-demo.org",
                "hours": "24/7 confidential intake screening via Adey chat or phone",
                "address": (
                    "Intake arranged safely via encrypted request (exact shelter undisclosed)"
                ),
            },
            "description_i18n": {
                "en": (
                    "Short-term confidential refuge, essentials for mothers and children, "
                    "safety planning, and livelihood transition linkages."
                ),
                "am": "የአጭር ጊዜ ሚስጥራዊ መጠለያ፣ ለእናቶችና ለሕፃናት መሠረታዊ አቅርቦቶች፣ የደህንነት ዕቅድ እና የኑሮ ማሻሻያ ትስስሮች።",
                "om": "Bakka kooluu iccitii yeroo gabaabaa, meeshaalee bu'uuraa haadholii fi daa'immaniif, karoora nageenyaa fi walitti hidhamiinsa jireenyaa.",
                "ti": "ናይ ሓጺር እዋን ምስጢራዊ መጽለሊ፣ ንኣዴታትን ቆልዑን መሰረታዊ ቀረባት፣ ትልሚ ድሕነትን ምትእስሳር መነባብሮን።",
                "so": "Hoy qarsoodi ah oo muddo gaaban ah, agabka aasaasiga ah ee hooyooyinka iyo carruurta, qorshaynta badbaadada, iyo xiriirrada nolol-maalmeedka.",
            },
            "services_offered": ["shelter", "child_support", "psychosocial", "economic"],
            "accessibility_tags": ["children_welcomed", "24_7_intake", "confidential_location"],
            "intake_phone": "+251900000023",
            "intake_email": "intake.hawassa.shelter@bruhenat.local",
            "intake_handle": "desk_hawassa_haven",
        },
        {
            "name": "Bahir Dar Women's Health & Recovery Unit",
            "org_type": "health_facility",
            "region": "Amhara",
            "zone": "Bahir Dar",
            "woreda": "Gish Abay",
            "public_contact_info": {
                "phone": "+251-58-000-0104 (DEMO)",
                "email": "care.bahirdar@adey-demo.org",
                "hours": "24/7 urgent clinical & PEP care (Demo)",
                "address": "Bahir Dar Women's Outpatient Wing, near Lake Tana avenue",
            },
            "description_i18n": {
                "en": (
                    "Survivor-centered clinical examinations, time-sensitive medical prophylaxis, "
                    "reproductive care, and confidential documentation."
                ),
                "am": "ተጎጂ-ተኮር ክሊኒካዊ ምርመራዎች፣ ጊዜ-ወሳኝ የሕክምና መከላከያ (PEP)፣ የሥነ-ተዋልዶ እንክብካቤ እና ሚስጥራዊ ሰነድ አያያዝ።",
                "om": "Qorannoo yaalaa miidhamaa giddugaleessa godhate, qoricha ittisaa yeroo murtaa'aa, kunuunsa walhormaataa fi galmeessa iccitii.",
                "ti": "ተጎዳኢ-ማእከል ክሊኒካዊ መርመራታት፣ ግዜ-ወሳኒ ሕክምናዊ መከላከሊ፣ ክንክን ስነ-ተዋልዶን ምስጢራዊ ምስናድን።",
                "so": "Baaritaanno caafimaad oo ku salaysan badbaadaha, daaweyn ka hortag ah oo waqtigu xaddidan yahay, daryeelka taranka, iyo diiwaangelin qarsoodi ah.",
            },
            "services_offered": ["medical", "urgent_pep", "documentation", "psychosocial"],
            "accessibility_tags": ["wheelchair", "female_clinicians", "24_7_intake"],
            "intake_phone": "+251900000024",
            "intake_email": "intake.bahirdar.health@bruhenat.local",
            "intake_handle": "desk_bahirdar_health",
        },
        {
            "name": "Adey Digital Safety & Empowerment NGO",
            "org_type": "ngo",
            "region": "Addis Ababa",
            "zone": "Bole",
            "woreda": "03",
            "public_contact_info": {
                "phone": "+251-11-000-0105 (DEMO)",
                "email": "tfgbv.ngo@adey-demo.org",
                "hours": "Daily 9:00–21:00 async & live support (Demo)",
                "address": "Bole Medhanialem Women's Hub & secure remote support",
            },
            "description_i18n": {
                "en": (
                    "Non-profit team supporting women facing online harassment, image-based "
                    "abuse, financial independence recovery, and digital device security."
                ),
                "am": "በመስመር ላይ ትንኮሳ፣ ምስል-ተኮር ጥቃት ለሚደርስባቸው ሴቶች፣ የፋይናንስ ነፃነት ማገገም እና የዲጂታል መሣሪያ ደህንነትን የሚደግፍ ለትርፍ ያልተቋቋመ ቡድን።",
                "om": "Garee bu'aa malee kan dubartoota doorsisa toora interneetii, miidhaa suuraa irratti hundaa'e, bilisummaa maallaqaa deebisuu fi nageenya meeshaa dijitaalaa irratti deeggaru.",
                "ti": "ብኦንላይን ምሽጋር፣ ብምስሊ ዝግበር መጥቃዕቲ ንዘጋጥመን ደቂ ኣንስትዮ፣ ቁጠባዊ ናጽነትን ድሕነት ዲጂታላዊ መሳርሕን ዝድግፍ ዘይትርፋዊ ጉጅለ።",
                "so": "Koox aan faa'iido doon ahayn oo taageerta haweenka la kulma dhibaataynta internetka, xadgudubka sawirrada ku salaysan, soo kabashada madax-bannaanida dhaqaale, iyo amniga qalabka dijitaalka ah.",
            },
            "services_offered": ["tfgbv_support", "economic", "psychosocial", "digital_safety"],
            "accessibility_tags": ["remote_chat", "multilingual", "youth_friendly"],
            "intake_phone": "+251900000025",
            "intake_email": "intake.adey.ngo@bruhenat.local",
            "intake_handle": "desk_adey_ngo",
        },
        {
            "name": "Mekelle Women & Children Protection Desk",
            "org_type": "police_unit",
            "region": "Tigray",
            "zone": "Mekelle",
            "woreda": "Hawelti",
            "public_contact_info": {
                "phone": "+251-34-000-0106 (DEMO)",
                "email": "protection.mekelle@adey-demo.org",
                "hours": "Mon–Sun, 7:30–20:00 (Demo)",
                "address": "Hawelti Family & Protection Desk, Mekelle",
            },
            "description_i18n": {
                "en": (
                    "Dedicated protection officers offering confidential statement intake, "
                    "safety escort coordination, and warm referrals to one-stop care."
                ),
                "am": "ሚስጥራዊ የቃል መግለጫ ቅበላ፣ የደህንነት አጃቢ ቅንጅት እና ወደ አንድ መስኮት እንክብካቤ ተገቢ ቅብብሎሾችን የሚሰጡ ልዩ የጥበቃ ባለሙያዎች።",
                "om": "Ogeeyyii eegumsaa addaa kan simannaa jecha ragaa iccitii, qindoomina eegumsa imalaa fi ergguu gara kunuunsa one-stop kennan.",
                "ti": "ምስጢራዊ ቃል ምቕባል፣ ውደባ ምዕጃብ ድሕነትን ናብ ማእከላት ሓደ-መስኮት ምልኣኽን ዝህቡ ውፉያት ኣባላት ሓለዋ።",
                "so": "Saraakiil ilaalin oo u heellan qaadashada warbixinta qarsoodiga ah, isku-duwidda gelbinta badbaadada, iyo gudbinta diirran ee daryeelka hal-joojinta.",
            },
            "services_offered": ["protection", "legal", "safety_escort", "case_coordination"],
            "accessibility_tags": ["private_room", "female_officers", "tigrinya_support"],
            "intake_phone": "+251900000026",
            "intake_email": "intake.mekelle.police@bruhenat.local",
            "intake_handle": "desk_mekelle_desk",
        },
    ]

    for spec in org_specs:
        name = str(spec["name"])
        org = (
            await db.execute(select(Organization).where(Organization.name == name))
        ).scalar_one_or_none()
        if org is None:
            org = Organization(
                name=name,
                org_type=str(spec["org_type"]),
                region=str(spec["region"]),
                zone=str(spec["zone"]),
                woreda=str(spec["woreda"]),
                public_contact_info=dict(spec["public_contact_info"]),  # type: ignore[arg-type]
                description_i18n=dict(spec["description_i18n"]),  # type: ignore[arg-type]
                services_offered=list(spec["services_offered"]),  # type: ignore[arg-type]
                allows_assistance_requests=True,
                accessibility_tags=list(spec["accessibility_tags"]),  # type: ignore[arg-type]
                verification_status="approved",
                verified_at=now,
            )
            db.add(org)
            await db.flush()
        elif name == "Demo Addis One-Stop Centre":
            # Enrich existing demo org with full public contact info if missing address/hours
            merged_contact = dict(spec["public_contact_info"])  # type: ignore[arg-type]
            merged_contact.update(org.public_contact_info or {})
            org.public_contact_info = merged_contact
            await db.flush()

        intake_phone = str(spec["intake_phone"])
        intake_acc = (
            await db.execute(select(UserAccount).where(UserAccount.phone == intake_phone))
        ).scalar_one_or_none()
        if intake_acc is None:
            intake_acc = UserAccount(
                phone=intake_phone,
                email=str(spec["intake_email"]),
                password_hash=hash_password("OrgDemo!2026"),
                roles=["user"],
            )
            db.add(intake_acc)
            await db.flush()
            db.add(
                PublicProfile(
                    user_id=intake_acc.id,
                    pseudonym_handle=str(spec["intake_handle"]),
                    avatar_seed=secrets.token_hex(8),
                )
            )
            await db.flush()

        existing_member = (
            await db.execute(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == org.id,
                    OrganizationMember.user_id == intake_acc.id,
                )
            )
        ).scalar_one_or_none()
        if existing_member is None:
            db.add(
                OrganizationMember(
                    organization_id=org.id,
                    user_id=intake_acc.id,
                    org_role="org_admin",
                )
            )
    await db.flush()


async def _seed_community_posts(db: AsyncSession) -> None:
    """Seed pseudonymous peer and verified-professional posts, replies, and likes idempotently."""
    peer_specs: tuple[dict[str, str], ...] = (
        {
            "phone": "+251911000201",
            "email": "abeba.peer@bruhenat.local",
            "pseudonym": "abeba_rose",
            "bio": "Taking life one gentle step at a time. Here to listen and share encouragement.",
        },
        {
            "phone": "+251911000202",
            "email": "tigist.peer@bruhenat.local",
            "pseudonym": "tigist_sunrise",
            "bio": "Coffee lover, sisterhood believer, learning healthy boundaries every day.",
        },
        {
            "phone": "+251911000203",
            "email": "selam.peer@bruhenat.local",
            "pseudonym": "selam_bloom",
            "bio": "Sharing everyday wins, quiet mornings, and practical ways to feel grounded.",
        },
        {
            "phone": "+251911000204",
            "email": "mekdi.peer@bruhenat.local",
            "pseudonym": "mekdi_hope",
            "bio": "Student and sister in Addis. Grateful for a calm, respectful space to talk.",
        },
    )

    for spec in peer_specs:
        account = (
            await db.execute(select(UserAccount).where(UserAccount.phone == spec["phone"]))
        ).scalar_one_or_none()
        if account is None:
            account = UserAccount(
                phone=spec["phone"],
                email=spec["email"],
                password_hash=hash_password("CommunityDemo!2026"),
                roles=["user"],
            )
            db.add(account)
            await db.flush()
            db.add(
                PublicProfile(
                    user_id=account.id,
                    pseudonym_handle=spec["pseudonym"],
                    avatar_seed=secrets.token_hex(8),
                    bio=spec["bio"],
                )
            )
            await db.flush()

    profiles = (await db.execute(select(PublicProfile))).scalars().all()
    profile_by_handle = {p.pseudonym_handle: p for p in profiles}

    approved_profs = (
        (
            await db.execute(
                select(ProfessionalProfile).where(
                    ProfessionalProfile.verification_status == "approved"
                )
            )
        )
        .scalars()
        .all()
    )
    prof_by_user_id = {p.user_id: p for p in approved_profs}

    circles = (await db.execute(select(Circle))).scalars().all()
    circle_by_slug = {c.slug: c for c in circles}

    existing_memberships = {
        (m.circle_id, m.user_id)
        for m in (await db.execute(select(CircleMembership))).scalars().all()
    }

    def ensure_member(circle_id: object, user_id: object) -> None:
        key = (circle_id, user_id)
        if key not in existing_memberships:
            existing_memberships.add(key)  # type: ignore[arg-type]
            db.add(
                CircleMembership(
                    circle_id=circle_id,  # type: ignore[arg-type]
                    user_id=user_id,  # type: ignore[arg-type]
                    status="active",
                )
            )

    now = datetime.now(UTC)
    post_specs: list[dict[str, object]] = [
        {
            "circle": "healing-and-self-care",
            "author": "abeba_rose",
            "hours_ago": 42,
            "title": "What small evening ritual helps you unwind after a heavy day?",
            "body": (
                "Some evenings my mind keeps replaying every worry from the day. Lately I have "
                "been making warm tea, putting my phone in another room for 20 minutes, and "
                "writing down three small things I got through.\n\n"
                "What gentle habits help you slow down before sleep?"
            ),
            "likes": ["tigist_sunrise", "selam_bloom", "acacia_fayda_1", "mekdi_hope"],
            "replies": [
                (
                    "tigist_sunrise",
                    40,
                    "Warm water on my face and ten slow breaths before bed has helped me so much. "
                    "You are doing enough just by making it through the day.",
                ),
                (
                    "hanna_counselor",
                    36,
                    "Keeping a consistent wind-down cue—like tea and stepping away from screens—"
                    "signals to your nervous system that you are safe to rest. Even five minutes "
                    "of quiet breathing counts.",
                ),
                (
                    "selam_bloom",
                    28,
                    "I write tomorrow's top two priorities on paper so my brain stops trying to "
                    "hold everything overnight.",
                ),
            ],
        },
        {
            "circle": "healing-and-self-care",
            "author": "mekdi_hope",
            "hours_ago": 14,
            "title": "Giving myself permission to rest without guilt",
            "body": (
                "I used to feel like if I wasn't constantly helping everyone around me, I was "
                "being selfish. Taking a quiet Saturday afternoon just to read and nap felt "
                "strange at first, but I woke up feeling like myself again."
            ),
            "likes": ["abeba_rose", "olive_fayda_2", "selam_bloom"],
            "replies": [
                (
                    "abeba_rose",
                    11,
                    "Rest is part of caring for yourself, not something you have to earn. Proud of "
                    "you for taking that afternoon.",
                ),
                (
                    "olive_fayda_2",
                    7,
                    "Needed this reminder today too. Thank you for sharing it here.",
                ),
            ],
        },
        {
            "circle": "knowing-your-rights",
            "author": "advocate_mekdes",
            "hours_ago": 54,
            "title": "Questions to ask before speaking with a legal aid desk",
            "body": (
                "If you are considering reaching out to a legal aid clinic for the first time, "
                "it can feel intimidating. You can always ask upfront:\n\n"
                "1. Is this initial consultation confidential and free?\n"
                "2. Can I speak with a female advocate or in my preferred language?\n"
                "3. What options do I have without filing a formal report yet?\n\n"
                "You stay in control of what steps you take and when."
            ),
            "likes": [
                "tigist_sunrise",
                "mekdi_hope",
                "abeba_rose",
                "selam_bloom",
                "acacia_fayda_1",
            ],
            "replies": [
                (
                    "tigist_sunrise",
                    48,
                    "Knowing I can ask questions without immediately filing anything takes away "
                    "a lot of the fear. Thank you for laying this out clearly.",
                ),
                (
                    "mekdi_hope",
                    32,
                    "Bookmarking these questions for my cousin. Having them written down helps.",
                ),
            ],
        },
        {
            "circle": "knowing-your-rights",
            "author": "selam_bloom",
            "hours_ago": 19,
            "title": "Do I need to bring original documents on a first consultation?",
            "body": (
                "I want to ask about a family property and custody question, but keeping original "
                "papers with me feels risky at home. Can I bring photos or copies for a first talk?"
            ),
            "likes": ["acacia_fayda_1", "abeba_rose", "tigist_sunrise"],
            "replies": [
                (
                    "advocate_mekdes",
                    16,
                    "Clear photos or copies are completely fine for an initial consultation. "
                    "Prioritize your safety—never put yourself at risk trying to retrieve "
                    "originals first; a legal aid desk can help plan safe next steps.",
                ),
                (
                    "acacia_fayda_1",
                    10,
                    "I brought photos on my first visit and they walked me through "
                    "everything calmly.",
                ),
            ],
        },
        {
            "circle": "relationships-and-boundaries",
            "author": "tigist_sunrise",
            "hours_ago": 46,
            "title": "Saying 'no' kindly when family expectations feel overwhelming",
            "body": (
                "I love my family deeply, yet sometimes every weekend gets filled with requests "
                "before I even catch my breath. How do you set a respectful boundary without "
                "starting an argument?"
            ),
            "likes": ["abeba_rose", "mekdi_hope", "selam_bloom", "olive_fayda_2"],
            "replies": [
                (
                    "rahel_advisor",
                    41,
                    "Short, warm, and steady statements work best: 'I care about you and want to "
                    "help, and I can come by on Sunday afternoon for an hour.' Offering what you "
                    "can do keeps the boundary clear without over-explaining.",
                ),
                (
                    "abeba_rose",
                    35,
                    "Saying what I *can* do instead of apologizing repeatedly made a huge "
                    "difference for me.",
                ),
            ],
        },
        {
            "circle": "relationships-and-boundaries",
            "author": "acacia_fayda_1",
            "hours_ago": 18,
            "title": "How do you tell the difference between care and control?",
            "body": (
                "Sometimes someone says they check your phone or ask where you are every hour "
                "because they 'worry about you.' Reading the check-in questions here made me "
                "pause and think."
            ),
            "likes": ["tigist_sunrise", "olive_fayda_2", "selam_bloom"],
            "replies": [
                (
                    "rahel_advisor",
                    15,
                    "Care respects your autonomy and leaves you feeling supported, even when "
                    "you disagree. Control uses guilt, fear, or constant monitoring so you feel "
                    "smaller or unable to choose freely. Trust how your body feels around them.",
                ),
                (
                    "olive_fayda_2",
                    9,
                    "That distinction—supported vs. smaller—really resonates. Sending warmth.",
                ),
            ],
        },
        {
            "circle": "health-and-wellbeing",
            "author": "mekdi_hope",
            "hours_ago": 38,
            "title": "Preparing questions for a clinic visit when I feel nervous",
            "body": (
                "Whenever I sit in a clinic room I forget half of what I wanted to ask. Writing "
                "a 3-line note on my phone before going in helped me actually get answers today."
            ),
            "likes": ["selam_bloom", "abeba_rose", "tigist_sunrise", "acacia_fayda_1"],
            "replies": [
                (
                    "dr_selam_health",
                    34,
                    "As clinicians, we genuinely appreciate written notes—it helps us focus on "
                    "what matters most to you! You can also ask for a female clinician or a "
                    "summary written down before you leave.",
                ),
                (
                    "selam_bloom",
                    24,
                    "Yes! Asking the nurse to write down medication timing saved me "
                    "so much stress.",
                ),
            ],
        },
        {
            "circle": "health-and-wellbeing",
            "author": "olive_fayda_2",
            "hours_ago": 12,
            "title": "Gentle ways to track energy and sleep without pressure",
            "body": (
                "I started checking in with my mood here each morning and noticed how much "
                "dehydration and skipped lunches affect my afternoon energy. Small water breaks "
                "have been easier than trying a huge routine all at once."
            ),
            "likes": ["abeba_rose", "mekdi_hope"],
            "replies": [
                (
                    "dr_selam_health",
                    8,
                    "Small, sustainable habits—hydration, regular meals, and steady sleep windows—"
                    "support both physical recovery and emotional steadiness.",
                ),
            ],
        },
        {
            "circle": "digital-safety",
            "author": "sara_digital_safety",
            "hours_ago": 50,
            "title": "Quick checklist for securing WhatsApp, Telegram, and shared phones",
            "body": (
                "A few simple steps if you share a device or want extra peace of mind:\n\n"
                "• Turn on two-step verification (PIN) in WhatsApp & Telegram.\n"
                "• Check 'Linked Devices' in settings and sign out any session you "
                "don't recognize.\n"
                "• Use the Quick Exit button at the top here whenever you need a neutral cover."
            ),
            "likes": [
                "mekdi_hope",
                "tigist_sunrise",
                "selam_bloom",
                "abeba_rose",
                "acacia_fayda_1",
            ],
            "replies": [
                (
                    "mekdi_hope",
                    44,
                    "Checked Linked Devices just now and found an old browser session I forgot "
                    "about. Thank you for the reminder!",
                ),
                (
                    "tigist_sunrise",
                    29,
                    "Two-step verification took less than two minutes to turn on.",
                ),
            ],
        },
        {
            "circle": "digital-safety",
            "author": "selam_bloom",
            "hours_ago": 15,
            "title": "Someone keeps creating new accounts to message me — what helped you?",
            "body": (
                "Blocking one number isn't stopping them from making new profiles. I don't want "
                "to reply, just protect my peace while keeping proof in case I need it later."
            ),
            "likes": ["abeba_rose", "acacia_fayda_1", "tigist_sunrise", "mekdi_hope"],
            "replies": [
                (
                    "sara_digital_safety",
                    12,
                    "Don't engage or reply, set message privacy to 'Contacts only' where "
                    "available, and save dated screenshots in a private folder (or our private "
                    "Incident Log) before blocking each new account. You can also message our "
                    "digital safety desk if you'd like help walking through device settings.",
                ),
                (
                    "abeba_rose",
                    6,
                    "Turning off message previews on my lock screen also gave me immediate relief.",
                ),
            ],
        },
        {
            "circle": "everyday-support",
            "author": "abeba_rose",
            "hours_ago": 30,
            "title": "Share one small win from this week, however quiet",
            "body": (
                "Mine: I finally booked a checkup I had been putting off for months and treated "
                "myself to buna afterwards. Big or tiny, what went well for you this week?"
            ),
            "likes": [
                "selam_bloom",
                "mekdi_hope",
                "tigist_sunrise",
                "acacia_fayda_1",
                "olive_fayda_2",
            ],
            "replies": [
                (
                    "selam_bloom",
                    26,
                    "I finished a tough assignment on time and still got seven hours of sleep!",
                ),
                (
                    "mekdi_hope",
                    21,
                    "I asked a friend for help carrying groceries instead of pretending I could "
                    "do everything alone.",
                ),
                (
                    "tigist_sunrise",
                    14,
                    "Checked in on a sister who seemed quiet at work—we ended up having a warm "
                    "talk.",
                ),
            ],
        },
        {
            "circle": "everyday-support",
            "author": "acacia_fayda_1",
            "hours_ago": 9,
            "title": "Walking home together feels lighter — grateful for this space",
            "body": (
                "Tried the Walking Buddy feature with a trusted companion for an evening commute "
                "this week. Just knowing someone is checking in on the route makes such a "
                "difference."
            ),
            "likes": ["olive_fayda_2", "abeba_rose", "selam_bloom"],
            "replies": [
                (
                    "olive_fayda_2",
                    5,
                    "So glad that went smoothly! Safe travels always, sister.",
                ),
                (
                    "abeba_rose",
                    2,
                    "Community really makes everyday journeys feel calmer.",
                ),
            ],
        },
    ]

    for spec in post_specs:
        circle = circle_by_slug.get(str(spec["circle"]))
        author_profile = profile_by_handle.get(str(spec["author"]))
        if circle is None or author_profile is None:
            continue

        title = str(spec["title"])
        existing_post = (
            await db.execute(
                select(ForumPost).where(
                    ForumPost.circle_id == circle.id,
                    ForumPost.title == title,
                )
            )
        ).scalar_one_or_none()
        if existing_post is not None:
            continue

        ensure_member(circle.id, author_profile.user_id)
        author_prof = prof_by_user_id.get(author_profile.user_id)
        post_created = now - timedelta(hours=int(spec["hours_ago"]))  # type: ignore[arg-type]
        post = ForumPost(
            circle_id=circle.id,
            author_profile_id=author_profile.id,
            author_professional_id=author_prof.id if author_prof else None,
            title=title,
            body=str(spec["body"]),
            visibility_status="visible",
            created_at=post_created,
            updated_at=post_created,
        )
        db.add(post)
        await db.flush()

        for like_handle in spec["likes"]:  # type: ignore[attr-defined]
            liker = profile_by_handle.get(str(like_handle))
            if liker is None:
                continue
            ensure_member(circle.id, liker.user_id)
            db.add(ForumPostLike(post_id=post.id, user_id=liker.user_id))

        for reply_handle, reply_hours_ago, reply_body in spec["replies"]:  # type: ignore[attr-defined]
            replier = profile_by_handle.get(str(reply_handle))
            if replier is None:
                continue
            ensure_member(circle.id, replier.user_id)
            replier_prof = prof_by_user_id.get(replier.user_id)
            reply_created = now - timedelta(hours=int(reply_hours_ago))
            db.add(
                ForumComment(
                    post_id=post.id,
                    author_profile_id=replier.id,
                    author_professional_id=replier_prof.id if replier_prof else None,
                    body=str(reply_body),
                    visibility_status="visible",
                    created_at=reply_created,
                    updated_at=reply_created,
                )
            )

    await db.flush()


async def _seed_showcase_portals_and_analytics(db: AsyncSession) -> None:
    """Populate realistic showcase data for Policymaker, Institution, and Professional portals."""
    marker = (
        await db.execute(
            select(AuditEvent.id).where(AuditEvent.action == "seed.showcase_v1").limit(1)
        )
    ).scalar_one_or_none()
    if marker is not None:
        return

    now = datetime.now(UTC)
    enc = FieldEncryptor()

    # 1. Diverse community accounts across languages, Fayda status, camouflage & months
    lang_cycle = [
        "am",
        "am",
        "en",
        "om",
        "om",
        "ti",
        "so",
        "en",
        "am",
        "om",
        "am",
        "ti",
        "so",
        "en",
        "am",
    ]
    showcase_users: list[UserAccount] = []
    for idx in range(1, 16):
        phone = f"+251922000{idx:03d}"
        existing = (
            await db.execute(select(UserAccount).where(UserAccount.phone == phone))
        ).scalar_one_or_none()
        created_ts = now - timedelta(days=idx * 9)
        if existing is None:
            acc = UserAccount(
                phone=phone,
                email=f"showcase.member{idx}@bruhenat.local",
                password_hash=hash_password("ShowcaseDemo!2026"),
                roles=["user", "restricted_user"] if idx <= 10 else ["user"],
                is_fayda_verified_dummy=(idx <= 10),
                fayda_dummy_ref=f"FAYDA-SHOW-{idx:03d}" if idx <= 10 else None,
                preferred_lang=lang_cycle[idx - 1],
                camouflage_enabled=(idx % 2 == 0),
                duress_pin_hash=hash_password("9090") if idx <= 8 else None,
                created_at=created_ts,
                updated_at=created_ts,
            )
            db.add(acc)
            await db.flush()
            db.add(
                PublicProfile(
                    user_id=acc.id,
                    pseudonym_handle=f"showcase_sister_{idx:02d}",
                    avatar_seed=secrets.token_hex(8),
                )
            )
            showcase_users.append(acc)
        else:
            showcase_users.append(existing)

        if idx <= 12:
            token_ts = now - timedelta(days=2 if idx <= 6 else 18)
            db.add(
                RefreshToken(
                    user_id=showcase_users[-1].id,
                    token_hash=secrets.token_hex(32),
                    family_id=uuid.uuid4(),
                    expires_at=now + timedelta(days=14),
                    created_at=token_ts,
                )
            )

    mekdes_user = (
        await db.execute(select(UserAccount).where(UserAccount.phone == "+251900000011"))
    ).scalar_one_or_none()
    mekdes_profile_obj = (
        (
            await db.execute(
                select(ProfessionalProfile).where(ProfessionalProfile.user_id == mekdes_user.id)
            )
        ).scalar_one_or_none()
        if mekdes_user
        else None
    )

    hanna_user = (
        await db.execute(select(UserAccount).where(UserAccount.phone == "+251900000012"))
    ).scalar_one_or_none()
    hanna_profile_obj = (
        (
            await db.execute(
                select(ProfessionalProfile).where(ProfessionalProfile.user_id == hanna_user.id)
            )
        ).scalar_one_or_none()
        if hanna_user
        else None
    )

    fayda1 = (
        await db.execute(select(UserAccount).where(UserAccount.phone == "+251911000101"))
    ).scalar_one_or_none()
    fayda2 = (
        await db.execute(select(UserAccount).where(UserAccount.phone == "+251911000102"))
    ).scalar_one_or_none()

    orgs = (
        (
            await db.execute(
                select(Organization).where(Organization.verification_status == "approved")
            )
        )
        .scalars()
        .all()
    )
    org_by_name = {o.name: o for o in orgs}
    addis_org = org_by_name.get("Demo Addis One-Stop Centre") or (orgs[0] if orgs else None)

    if mekdes_profile_obj and addis_org and not mekdes_profile_obj.organization_id:
        mekdes_profile_obj.organization_id = addis_org.id

    # 2. Anonymous guest session audit counts (zero PII)
    for g_idx in range(18):
        db.add(
            AuditEvent(
                actor_type="guest",
                actor_id=None,
                actor_role="guest",
                action="auth.guest_issued",
                resource_type="guest_session",
                metadata_safe={"preferred_lang": lang_cycle[g_idx % len(lang_cycle)]},
                created_at=now - timedelta(days=g_idx * 4),
            )
        )

    # 3. Assistance requests across orgs, GBV/help categories, statuses & months
    if addis_org is not None:
        addis_listing = (
            await db.execute(
                select(ServiceListing)
                .where(ServiceListing.organization_id == addis_org.id)
                .limit(1)
            )
        ).scalar_one_or_none()
        intake_addis_user = (
            await db.execute(select(UserAccount).where(UserAccount.phone == "+251900000021"))
        ).scalar_one_or_none()

        request_plan: list[tuple[str, str, str, int, int, str]] = [
            (
                "Demo Addis One-Stop Centre",
                "legal_aid",
                "submitted",
                1,
                0,
                "Seeking confidential family protection order advice.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "medical_support",
                "submitted",
                2,
                0,
                "Urgent medical check-in request after incident.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "psychosocial",
                "acknowledged",
                5,
                4,
                "Would like to speak with a trauma counselor this week.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "physical_violence",
                "in_progress",
                11,
                6,
                "Coordinating medical care and safe transport.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "digital_tfgbv",
                "closed",
                24,
                3,
                "Completed account safety plan & harassment documentation.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "legal_aid",
                "closed",
                42,
                8,
                "Legal consultation and intake referral completed.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "safe_shelter",
                "acknowledged",
                65,
                5,
                "Temporary housing inquiry for mother and child.",
            ),
            (
                "Demo Addis One-Stop Centre",
                "emotional_abuse",
                "closed",
                92,
                12,
                "Completed counseling orientation.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                "legal_aid",
                "acknowledged",
                6,
                9,
                "Legal clinic consultation request.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                "legal_aid",
                "closed",
                19,
                14,
                "Protection petition prepared.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                "legal_aid",
                "submitted",
                3,
                0,
                "Need legal rights overview in Afaan Oromoo.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                "physical_violence",
                "in_progress",
                28,
                7,
                "Warm referral to regional support clinic.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                "economic_abuse",
                "closed",
                55,
                16,
                "Property & financial documentation advice.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                "economic_abuse",
                "acknowledged",
                78,
                11,
                "Support accessing independent documentation.",
            ),
            (
                "Hawassa Safe Haven Shelter",
                "safe_shelter",
                "acknowledged",
                4,
                3,
                "Emergency refuge screening requested.",
            ),
            (
                "Hawassa Safe Haven Shelter",
                "safe_shelter",
                "in_progress",
                14,
                5,
                "Short-term placement coordination.",
            ),
            (
                "Hawassa Safe Haven Shelter",
                "safe_shelter",
                "closed",
                36,
                4,
                "Safe stay and transition support completed.",
            ),
            (
                "Hawassa Safe Haven Shelter",
                "safe_shelter",
                "closed",
                68,
                6,
                "Family safety plan completed.",
            ),
            (
                "Hawassa Safe Haven Shelter",
                "physical_violence",
                "acknowledged",
                85,
                5,
                "Emergency intake screening.",
            ),
            (
                "Hawassa Safe Haven Shelter",
                "harmful_practices",
                "closed",
                104,
                10,
                "Community mediation & safe housing referral.",
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                "medical_support",
                "acknowledged",
                3,
                2,
                "Confidential urgent medical care request.",
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                "medical_support",
                "closed",
                17,
                3,
                "Clinical support and follow-up completed.",
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                "medical_support",
                "closed",
                39,
                4,
                "PEP intake and counseling completed.",
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                "sexual_violence",
                "in_progress",
                58,
                2,
                "Survivor-centered clinical & psychosocial intake.",
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                "sexual_violence",
                "closed",
                82,
                3,
                "Coordinated clinical & legal follow-up.",
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                "physical_violence",
                "closed",
                115,
                5,
                "Emergency stabilization completed.",
            ),
            (
                "Adey Digital Safety & Empowerment NGO",
                "digital_tfgbv",
                "submitted",
                1,
                0,
                "Online blackmail and account takeover help.",
            ),
            (
                "Adey Digital Safety & Empowerment NGO",
                "digital_tfgbv",
                "acknowledged",
                8,
                4,
                "Phone privacy check & takedown steps.",
            ),
            (
                "Adey Digital Safety & Empowerment NGO",
                "digital_tfgbv",
                "closed",
                29,
                5,
                "Secured social accounts & saved evidence.",
            ),
            (
                "Adey Digital Safety & Empowerment NGO",
                "digital_tfgbv",
                "closed",
                74,
                7,
                "Resolved TFGBV incident & digital safety setup.",
            ),
            (
                "Adey Digital Safety & Empowerment NGO",
                "economic_abuse",
                "in_progress",
                48,
                12,
                "Independent savings & grant orientation.",
            ),
            (
                "Adey Digital Safety & Empowerment NGO",
                "psychosocial",
                "closed",
                95,
                8,
                "Completed peer support linkage.",
            ),
            (
                "Mekelle Women & Children Protection Desk",
                "physical_violence",
                "acknowledged",
                12,
                6,
                "Requested protection desk escort.",
            ),
            (
                "Mekelle Women & Children Protection Desk",
                "sexual_violence",
                "closed",
                44,
                5,
                "Warm referral to medical & protection desk.",
            ),
            (
                "Mekelle Women & Children Protection Desk",
                "harmful_practices",
                "closed",
                102,
                9,
                "Family intervention referral.",
            ),
        ]

        for idx, (org_name, help_cat, req_status, days_ago, resp_hours, req_note) in enumerate(
            request_plan
        ):
            target_org = org_by_name.get(org_name, addis_org)
            created_ts = now - timedelta(days=days_ago)
            updated_ts = (
                created_ts
                if req_status == "submitted"
                else created_ts + timedelta(hours=resp_hours)
            )
            requester = showcase_users[idx % len(showcase_users)]
            db.add(
                AssistanceRequest(
                    organization_id=target_org.id,
                    service_listing_id=(
                        addis_listing.id
                        if (addis_listing and target_org.id == addis_org.id)
                        else None
                    ),
                    help_category=help_cat,
                    requester_type="user",
                    requester_id=requester.id,
                    contact_info_encrypted=enc.encrypt_text(f"Safe callback +{idx:02d}"),
                    note_encrypted=enc.encrypt_text(req_note),
                    status=req_status,
                    created_at=created_ts,
                    updated_at=updated_ts,
                )
            )

        # 4. Private institutional reviews
        review_specs: list[tuple[str, int, int, list[str], list[str], str | None, str | None]] = [
            (
                "Demo Addis One-Stop Centre",
                5,
                4,
                ["childcare"],
                ["limited_hours"],
                "Kind intake nurses and private room.",
                "Thank you — we are expanding weekend childcare coverage.",
            ),
            (
                "Demo Addis One-Stop Centre",
                4,
                4,
                ["legal_counsel"],
                ["language_barrier"],
                "Helpful coordination, waited 30 min for translator.",
                None,
            ),
            (
                "Demo Addis One-Stop Centre",
                4,
                5,
                ["shelter_bed"],
                [],
                "Wheelchair ramp worked well and staff were respectful.",
                None,
            ),
            (
                "Demo Addis One-Stop Centre",
                5,
                4,
                ["sign_language_interpreter"],
                ["no_private_room"],
                "Appreciate confidential follow-up call.",
                None,
            ),
            (
                "Demo Addis One-Stop Centre",
                4,
                3,
                ["medical_supplies", "childcare"],
                ["limited_hours"],
                "Need clearer evening clinic directions.",
                None,
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                4,
                4,
                ["legal_counsel"],
                ["language_barrier"],
                "Free petition review in Afaan Oromoo.",
                "We added two Afaan Oromoo legal interns.",
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                5,
                4,
                ["legal_counsel", "childcare"],
                [],
                "Clear explanation of protection order process.",
                None,
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                4,
                3,
                ["sign_language_interpreter"],
                ["limited_hours"],
                "Saturday desk hours are very helpful.",
                None,
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                4,
                4,
                ["legal_counsel"],
                ["no_private_room"],
                "Staff respectful and calm.",
                None,
            ),
            (
                "Adama Legal Aid & Rights Clinic",
                5,
                4,
                ["legal_counsel"],
                ["language_barrier"],
                "Fast legal callback.",
                None,
            ),
            (
                "Hawassa Safe Haven Shelter",
                5,
                4,
                ["shelter_bed", "childcare"],
                ["limited_hours"],
                "Safe environment for my children.",
                None,
            ),
            (
                "Hawassa Safe Haven Shelter",
                4,
                4,
                ["shelter_bed", "medical_supplies"],
                [],
                "Clean rooms and caring staff.",
                None,
            ),
            (
                "Hawassa Safe Haven Shelter",
                4,
                3,
                ["shelter_bed", "sign_language_interpreter"],
                ["language_barrier"],
                "Helpful intake screening.",
                None,
            ),
            (
                "Hawassa Safe Haven Shelter",
                5,
                4,
                ["childcare"],
                ["no_private_room"],
                "Respectful counseling support.",
                None,
            ),
            (
                "Hawassa Safe Haven Shelter",
                4,
                4,
                ["shelter_bed"],
                ["limited_hours"],
                "Warm reception.",
                None,
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                5,
                5,
                ["medical_supplies"],
                [],
                "Female doctor available immediately.",
                None,
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                4,
                4,
                ["medical_supplies", "sign_language_interpreter"],
                ["limited_hours"],
                "Confidential clinical examination.",
                None,
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                4,
                4,
                ["medical_supplies", "childcare"],
                ["no_private_room"],
                "Very supportive nursing team.",
                None,
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                5,
                4,
                ["medical_supplies"],
                ["language_barrier"],
                "Appreciate gentle care.",
                None,
            ),
            (
                "Bahir Dar Women's Health & Recovery Unit",
                4,
                4,
                ["sign_language_interpreter"],
                ["no_private_room"],
                "Timely lab and follow-up instructions.",
                None,
            ),
        ]
        for idx, (org_name, q_s, a_s, miss, acc_iss, comment_txt, org_reply) in enumerate(
            review_specs
        ):
            target_org = org_by_name.get(org_name, addis_org)
            rev_ts = now - timedelta(days=idx * 5 + 1)
            db.add(
                InstitutionalReview(
                    organization_id=target_org.id,
                    service_quality_score=q_s,
                    accessibility_score=a_s,
                    missing_services=miss,
                    accessibility_issues=acc_iss,
                    comment_sanitized=comment_txt,
                    escalated_to_admin=(idx % 9 == 0),
                    institution_response=org_reply,
                    responded_at=(rev_ts + timedelta(days=1)) if org_reply else None,
                    created_at=rev_ts,
                )
            )

        # 5. Organization support chats & submitted org guide
        if intake_addis_user is not None and fayda1 is not None:
            conv_org_1 = Conversation(
                initiator_user_id=fayda1.id,
                recipient_user_id=intake_addis_user.id,
                organization_id=addis_org.id,
                conversation_type="user_to_organization",
                status="active",
                created_at=now - timedelta(hours=14),
                updated_at=now - timedelta(hours=2),
            )
            db.add(conv_org_1)
            await db.flush()
            db.add_all(
                [
                    Message(
                        conversation_id=conv_org_1.id,
                        sender_user_id=fayda1.id,
                        body_encrypted=enc.encrypt_text(
                            "Hello, are walk-in legal consultations open tomorrow morning?"
                        ),
                        created_at=now - timedelta(hours=14),
                    ),
                    Message(
                        conversation_id=conv_org_1.id,
                        sender_user_id=intake_addis_user.id,
                        body_encrypted=enc.encrypt_text(
                            "Yes, our legal advocate is available 9:00–17:00 in Suite 2. "
                            "Let us know what works safely for you."
                        ),
                        created_at=now - timedelta(hours=2),
                    ),
                ]
            )
        if intake_addis_user is not None and fayda2 is not None:
            conv_org_2 = Conversation(
                initiator_user_id=fayda2.id,
                recipient_user_id=intake_addis_user.id,
                organization_id=addis_org.id,
                conversation_type="user_to_organization",
                status="active",
                created_at=now - timedelta(hours=5),
                updated_at=now - timedelta(hours=5),
            )
            db.add(conv_org_2)
            await db.flush()
            db.add(
                Message(
                    conversation_id=conv_org_2.id,
                    sender_user_id=fayda2.id,
                    body_encrypted=enc.encrypt_text(
                        "Hi, I would like information about confidential medical support "
                        "and transport."
                    ),
                    created_at=now - timedelta(hours=5),
                )
            )

        existing_org_res = (
            await db.execute(
                select(Resource).where(
                    Resource.source_provenance == "Demo Addis One-Stop Centre Intake"
                )
            )
        ).scalar_one_or_none()
        if existing_org_res is None and intake_addis_user is not None:
            db.add(
                Resource(
                    category="legal",
                    title_i18n={
                        "en": "What to expect during a One-Stop intake visit",
                        "am": "በአንድ መስኮት ማዕከል ጉብኝት ወቅት ምን እንደሚጠበቅ",
                        "om": "Yeroo daawwannaa simannaa One-Stop maal akka eegamu",
                        "ti": "ኣብ ምብጻሕ ማእከል ሓደ-መስኮት እንታይ ከም ዝጽበ",
                        "so": "Waxa laga filayo inta lagu jiro booqashada qaabilaadda Hal-Joojinta",
                    },
                    summary_i18n={
                        "en": (
                            "Step-by-step confidential overview before visiting our "
                            "Addis Ababa centre."
                        ),
                        "am": "የአዲስ አበባ ማዕከላችንን ከመጎብኘትዎ በፊት ደረጃ በደረጃ ሚስጥራዊ አጠቃላይ እይታ።",
                        "om": "Wiirtuu keenya Finfinnee daawwachuu dura ibsa iccitii sadarkaa sadarkaan.",
                        "ti": "ቅድሚ ናብ ማእከልና ኣዲስ ኣበባ ምምጻእኪ ደረጃ-ብደረጃ ምስጢራዊ ሓፈሻዊ መግለጺ።",
                        "so": "Dulmar qarsoodi ah oo tallaab-tallaabo ah ka hor intaadan booqan xaruntayada Addis Ababa.",
                    },
                    body_i18n={
                        "en": (
                            "You do not need documents to ask questions. You choose which "
                            "services—medical, legal, or counseling—you want to speak with first."
                        ),
                        "am": "ጥያቄዎችን ለመጠየቅ ሰነዶች አያስፈልጉዎትም። መጀመሪያ የትኞቹን አገልግሎቶች—ሕክምና፣ ሕግ ወይም የምክር አገልግሎት—ማነጋገር እንደሚፈልጉ እርስዎ ይመርጣሉ።",
                        "om": "Gaaffii gaafachuuf ragaaleen si hin barbaachisan. Tajaajila kam—yaalaa, seeraa ykn gorsaa—dursa haasofsiisuu akka barbaaddu ati filatta.",
                        "ti": "ሕቶታት ንምሕታት ሰነዳት ኣየድልዩኽን። መጀመርታ ምስ ኣየናይ ኣገልግሎት—ሕክምና፣ ሕጊ ወይ ምኽሪ—ክትዘራረቢ ከም እትደልዪ ንስኺ ትመርጺ።",
                        "so": "Uma baahnid dukumeentiyo si aad su'aalo u weydiiso. Adigaa dooranaya adeegyada—caafimaadka, sharciga, ama la-talinta—ee aad rabto inaad marka hore la hadasho.",
                    },
                    translation_review_status={
                        "en": "human_reviewed",
                        "am": "draft",
                        "om": "draft",
                        "ti": "draft",
                        "so": "draft",
                    },
                    source_provenance="Demo Addis One-Stop Centre Intake",
                    source_type="partner_submitted",
                    status="approved",
                    last_verified_at=now,
                    created_by_user_id=intake_addis_user.id,
                )
            )

    # 6. Professional consultation chats & authored educational guides (Mekdes Alemu)
    if mekdes_user is not None and mekdes_profile_obj is not None:
        consult_senders = [u for u in (fayda1, fayda2, showcase_users[0]) if u is not None]
        sample_questions = [
            (
                "Hello Mekdes, can you explain how a civil protection order works "
                "and whether I need police first?"
            ),
            (
                "Hi, if someone threatens to share private photos unless I pay, "
                "can legal aid document that safely?"
            ),
            "Good afternoon, what documents help when requesting child support mediation?",
        ]
        for idx, sender in enumerate(consult_senders):
            conv = Conversation(
                initiator_user_id=sender.id,
                recipient_user_id=mekdes_user.id,
                conversation_type="user_to_professional",
                status="active",
                created_at=now - timedelta(days=idx * 6 + 1),
                updated_at=now - timedelta(hours=idx * 5 + 1),
            )
            db.add(conv)
            await db.flush()
            db.add(
                Message(
                    conversation_id=conv.id,
                    sender_user_id=sender.id,
                    body_encrypted=enc.encrypt_text(sample_questions[idx]),
                    created_at=now - timedelta(hours=idx * 5 + 2),
                )
            )
            if idx == 0:
                db.add(
                    Message(
                        conversation_id=conv.id,
                        sender_user_id=mekdes_user.id,
                        body_encrypted=enc.encrypt_text(
                            "You do not need a police report before speaking with legal aid. "
                            "We can help outline safe options at your own pace."
                        ),
                        created_at=now - timedelta(hours=1),
                    )
                )

        if hanna_user is not None and fayda1 is not None:
            conv_h = Conversation(
                initiator_user_id=fayda1.id,
                recipient_user_id=hanna_user.id,
                conversation_type="user_to_professional",
                status="active",
                created_at=now - timedelta(days=34),
                updated_at=now - timedelta(days=33),
            )
            db.add(conv_h)
            await db.flush()
            db.add(
                Message(
                    conversation_id=conv_h.id,
                    sender_user_id=fayda1.id,
                    body_encrypted=enc.encrypt_text(
                        "Hi Hanna, looking for grounding exercises for panic at night."
                    ),
                    created_at=now - timedelta(days=34),
                )
            )

        db.add_all(
            [
                EducationalContent(
                    author_professional_id=mekdes_profile_obj.id,
                    organization_id=mekdes_profile_obj.organization_id,
                    media_type="guide",
                    title_i18n={
                        "en": "Understanding Protection Orders & Safe Documentation",
                        "am": "የጥበቃ ትዕዛዞችን እና ደህንነቱ የተጠበቀ ሰነድ አያያዝን መረዳት",
                        "om": "Ajaja Eegumsaa fi Galmeessa Nageenya Qabu Hubachuu",
                        "ti": "ትእዛዛት ሓለዋን ውሑስ ምስናድን ምርዳእ",
                        "so": "Fahamka Amarada Ilaalinta & Diiwaangelinta Badbaadada Leh",
                    },
                    summary_i18n={
                        "en": (
                            "A clear overview of how civil protection orders work and what "
                            "evidence helps."
                        ),
                        "am": "የሲቪል ጥበቃ ትዕዛዞች እንዴት እንደሚሠሩ እና ምን ዓይነት ማስረጃ እንደሚረዳ ግልጽ አጠቃላይ እይታ።",
                        "om": "Ibsa ifaa waa'ee akkaataa ajajni eegumsaa siivilii itti hojjetuu fi ragaan maal akka gargaaru.",
                        "ti": "ናይ ሲቪል ትእዛዛት ሓለዋ ከመይ ከም ዝሰርሑን እንታይ መርትዖ ከም ዝሕግዝን ንጹር ሓፈሻዊ መግለጺ።",
                        "so": "Dulmar cad oo ku saabsan sida amarada ilaalinta madaniga ahi u shaqeeyaan iyo caddaynta waxtarka leh.",
                    },
                    body_i18n={
                        "en": (
                            "Keep screenshots, dates, and medical intake summaries in an encrypted "
                            "diary. Legal aid desks can help prepare statements confidentially."
                        ),
                        "am": "ስክሪንሾቶችን፣ ቀናትን እና የሕክምና ቅበላ ማጠቃለያዎችን በተመሰጠረ ማስታወሻ ውስጥ ያስቀምጡ። የሕግ እገዛ ዴስኮች መግለጫዎችን በሚስጥር ለማዘጋጀት ሊረዱ ይችላሉ።",
                        "om": "Iskiriinshootii, guyyaa fi cuunfaa yaalaa galmee iccitii keessatti eegi. Deeskoonni deeggarsa seeraa jecha ragaa iccitiin qopheessuuf gargaaruu danda'u.",
                        "ti": "ስክሪንሾታት፣ ዕለታትን ሕክምናዊ ጽማቕን ኣብ ዝተመስጠረ መዝገብ ኣቐምጡ። ዴስክታት ሕጋዊ ሓገዝ ቃላት ብምስጢር ንምድላው ክሕግዙ ይኽእሉ።",
                        "so": "Ku hayso screenshots, taariikho, iyo soo-koobidda caafimaadka xusuus-qor sir ah. Miisaska gargaarka sharcigu waxay ka caawin karaan diyaarinta warbixinnada si qarsoodi ah.",
                    },
                    translation_review_status={
                        "en": "human_reviewed",
                        "am": "draft",
                        "om": "draft",
                        "ti": "draft",
                        "so": "draft",
                    },
                    tags=["life", "legal"],
                    status="published",
                    published_at=now - timedelta(days=7),
                ),
                EducationalContent(
                    author_professional_id=mekdes_profile_obj.id,
                    organization_id=mekdes_profile_obj.organization_id,
                    media_type="article",
                    title_i18n={
                        "en": "Digital Blackmail & Workplace Protections Checklist",
                        "am": "የዲጂታል ማስፈራሪያ እና የሥራ ቦታ ጥበቃዎች ማረጋገጫ ዝርዝር",
                        "om": "Tarree Sakatta'iinsa Doorsisa Diijitaalaa fi Eegumsa Bakka Hojii",
                        "ti": "ዝርዝር ምፍታሽ ዲጂታላዊ ምፍርራሕን ሓለዋ ቦታ ስራሕን",
                        "so": "Liiska Hubinta Baadda Dijitaalka ah & Ilaalinta Goobta Shaqada",
                    },
                    summary_i18n={
                        "en": (
                            "Practical steps when facing online threats or coercion around "
                            "employment."
                        ),
                        "am": "ከሥራ ጋር የተያያዙ የመስመር ላይ ዛቻዎች ወይም ማስገደዶች ሲያጋጥሙ የሚወሰዱ ተግባራዊ እርምጃዎች።",
                        "om": "Yeroo doorsisni toora interneetii ykn dirqisiisuun hojiin walqabatu mudatu tarkaanfiiwwan qabatamaa fudhataman.",
                        "ti": "ምስ ስራሕ ዝተኣሳሰር ናይ ኦንላይን ምፍርራሕ ወይ ጸቕጢ ከጋጥም ከሎ ዝውሰዱ ግብራዊ ስጉምትታት።",
                        "so": "Tallaabooyin wax ku ool ah marka la wajaho hanjabaado internetka ah ama qasab la xiriira shaqada.",
                    },
                    body_i18n={
                        "en": (
                            "Preserve original URLs and timestamps before blocking. Speak with an "
                            "advocate before notifying external parties so safety comes first."
                        ),
                        "am": "ከማገድዎ በፊት ዋና ዋና ሊንኮችን (URLs) እና የጊዜ ማህተሞችን ያስቀምጡ። ደህንነት እንዲቀድም ለውጭ አካላት ከማሳወቅዎ በፊት ከጠበቃ ጋር ይነጋገሩ።",
                        "om": "Ugguruu dura URL jalqabaa fi yeroo (timestamps) olkaa'i. Nageenyi akka dursuuf qaamolee alaa beeksisuu dura ogeessa deeggarsaa waliin haasa'i.",
                        "ti": "ቅድሚ ምዕጋትኪ ኦሪጂናል URLsን ግዜታትን ዓቅቢ። ድሕነት ቅድሚት ክስራዕ ንግዳማውያን ኣካላት ቅድሚ ምሕባርኪ ምስ ተጣባቒ ተዘራረቢ።",
                        "so": "Kaydi URL-yada asalka ah iyo waqtiyada ka hor intaadan xirin. La hadal u-doode ka hor intaadan ogeysiin dhinacyada dibadda si badbaadadu u horrayso.",
                    },
                    translation_review_status={
                        "en": "human_reviewed",
                        "am": "draft",
                        "om": "draft",
                        "ti": "draft",
                        "so": "draft",
                    },
                    tags=["life", "mind"],
                    status="pending_review",
                ),
            ]
        )

        if hanna_profile_obj is not None:
            gs1 = GroupSession(
                host_professional_id=mekdes_profile_obj.id,
                organization_id=mekdes_profile_obj.organization_id,
                title_i18n={
                    "en": "Know Your Legal Options: Q&A Circle",
                    "am": "ሕጋዊ አማራጮችዎን ይወቁ: የጥያቄና መልስ መድረክ",
                    "om": "Filannoowwan Seeraa Kee Beeki: Garee Gaaffii fi Deebii",
                    "ti": "ሕጋዊ ኣማራጺታትኪ ፍለጢ: ክቢ ሕቶን መልስን",
                    "so": "Ogow Xulashooyinkaaga Sharciga: Goobta Su'aalaha & Jawaabaha",
                },
                description_i18n={
                    "en": "Confidential moderated Q&A on family and protection rights.",
                    "am": "ስለ ቤተሰብ እና የጥበቃ መብቶች ሚስጥራዊ እና የተመራ የጥያቄና መልስ መድረክ።",
                    "om": "Gaaffii fi deebii iccitii fi to'annoo qabu waa'ee mirga maatii fi eegumsaa.",
                    "ti": "ብዛዕባ መሰላት ስድራቤትን ሓለዋን ምስጢራዊ ዝተመርሐ ሕቶን መልስን።",
                    "so": "Su'aalo iyo jawaabo qarsoodi ah oo la dhexdhexaadiyay oo ku saabsan xuquuqda qoyska iyo ilaalinta.",
                },
                scheduled_at=now + timedelta(days=5),
                duration_mins=60,
                meeting_url_encrypted=enc.encrypt_text("https://meet.example.org/adey-legal-qa"),
                eligibility_policy="open_registered",
                max_participants=25,
                status="scheduled",
                created_at=now - timedelta(days=10),
            )
            gs2 = GroupSession(
                host_professional_id=hanna_profile_obj.id,
                organization_id=addis_org.id if addis_org else None,
                title_i18n={
                    "en": "Gentle Grounding & Breathwork Session",
                    "am": "ረጋ ያለ የመረጋጋት እና የትንፋሽ ልምምድ ክፍለ-ጊዜ",
                    "om": "Sagantaa Tasgabbii fi Shaakala Hafuuraa Laafaa",
                    "ti": "ህዱእ ክፍለ-ግዜ ምርግጋእን ምስትንፋስን",
                    "so": "Fadhiga Xasilloonida & Neefsashada Debecsan",
                },
                description_i18n={
                    "en": "Trauma-informed relaxation and peer encouragement session.",
                    "am": "ሥነ-ልቦናዊ ጉዳትን ያገናዘበ የመዝናናት እና የእኩዮች ማበረታቻ ክፍለ-ጊዜ።",
                    "om": "Sagantaa boqonnaa fi jajjabina hiriyaa miidhaa sammuu hubannoo keessa galche.",
                    "ti": "ስምብራት ኣብ ግምት ዘእተወ ክፍለ-ግዜ ምዝንጋዕን ምትብባዕ መዛኑን።",
                    "so": "Fadhi nasasho iyo dhiirrigelin asaag ah oo xog-ogaal u ah dhaawaca nafsiga ah.",
                },
                scheduled_at=now + timedelta(days=12),
                duration_mins=45,
                meeting_url_encrypted=enc.encrypt_text("https://meet.example.org/adey-calm"),
                eligibility_policy="open_registered",
                max_participants=20,
                status="scheduled",
                created_at=now - timedelta(days=20),
            )
            db.add_all([gs1, gs2])
            await db.flush()
            for u in showcase_users[:4]:
                pub_u = (
                    await db.execute(select(PublicProfile).where(PublicProfile.user_id == u.id))
                ).scalar_one_or_none()
                if pub_u is None:
                    continue
                db.add(
                    GroupSessionParticipant(
                        session_id=gs1.id,
                        user_id=u.id,
                        public_profile_id=pub_u.id,
                        joined_at=now - timedelta(days=4),
                    )
                )

    # 7. Regional Safety Events (SOS & Duress) and Alert Deliveries
    safety_plan: list[tuple[str, str, str, str, int]] = [
        ("Addis Ababa", "sos", "button", "resolved", 2),
        ("Addis Ababa", "sos", "button", "resolved", 8),
        ("Addis Ababa", "sos", "voice", "delivered", 15),
        ("Addis Ababa", "sos", "button", "cancelled", 27),
        ("Addis Ababa", "sos", "shake", "resolved", 45),
        ("Addis Ababa", "sos", "voice", "resolved", 72),
        ("Addis Ababa", "sos", "button", "false_alarm", 105),
        ("Addis Ababa", "duress", "shake", "delivered", 4),
        ("Addis Ababa", "duress", "button", "resolved", 19),
        ("Addis Ababa", "duress", "voice", "delivered", 38),
        ("Addis Ababa", "duress", "shake", "resolved", 64),
        ("Addis Ababa", "duress", "button", "delivered", 98),
        ("Oromia", "sos", "button", "resolved", 5),
        ("Oromia", "sos", "voice", "resolved", 14),
        ("Oromia", "sos", "button", "delivered", 31),
        ("Oromia", "sos", "shake", "resolved", 60),
        ("Oromia", "sos", "button", "cancelled", 90),
        ("Oromia", "duress", "shake", "delivered", 7),
        ("Oromia", "duress", "button", "resolved", 22),
        ("Oromia", "duress", "voice", "delivered", 49),
        ("Oromia", "duress", "shake", "resolved", 80),
        ("Oromia", "duress", "button", "delivered", 112),
        ("Amhara", "sos", "button", "resolved", 6),
        ("Amhara", "sos", "voice", "resolved", 18),
        ("Amhara", "sos", "shake", "delivered", 35),
        ("Amhara", "sos", "button", "resolved", 52),
        ("Amhara", "sos", "voice", "cancelled", 83),
        ("Amhara", "sos", "button", "resolved", 120),
        ("Amhara", "duress", "shake", "delivered", 29),
        ("Sidama", "sos", "button", "resolved", 9),
        ("Sidama", "sos", "voice", "resolved", 25),
        ("Sidama", "sos", "button", "delivered", 47),
        ("Sidama", "sos", "shake", "resolved", 76),
        ("Sidama", "sos", "button", "resolved", 108),
        ("Tigray", "sos", "button", "resolved", 16),
        ("Tigray", "sos", "voice", "delivered", 62),
    ]
    for idx, (reg, ev_type, trig_m, ev_st, days_ago) in enumerate(safety_plan):
        owner = showcase_users[idx % len(showcase_users)]
        ev_ts = now - timedelta(days=days_ago)
        ev = SafetyEvent(
            user_id=owner.id,
            event_type=ev_type,
            trigger_method=trig_m,
            status=ev_st,
            region=reg,
            created_at=ev_ts,
            resolved_at=(ev_ts + timedelta(minutes=25)) if ev_st == "resolved" else None,
            cancelled_at=(
                (ev_ts + timedelta(minutes=3)) if ev_st in ("cancelled", "false_alarm") else None
            ),
        )
        db.add(ev)
        await db.flush()
        db.add(
            AlertDelivery(
                safety_event_id=ev.id,
                recipient_type="designated_helpline",
                recipient_ref="designated-24h-helpline (demo)",
                channel="simulated_helpline",
                is_simulated=True,
                delivery_status="delivered",
                status_detail="Simulated 24h helpline relay logged",
                attempted_at=ev_ts,
            )
        )
        if idx % 2 == 0:
            db.add(
                AlertDelivery(
                    safety_event_id=ev.id,
                    recipient_type="trusted_contact",
                    recipient_ref="Trusted Contact",
                    channel="sms",
                    is_simulated=True,
                    delivery_status="delivered",
                    status_detail="Discreet SMS simulated",
                    attempted_at=ev_ts,
                )
            )
        if idx % 3 == 0 and ev_type == "sos":
            db.add(
                AlertDelivery(
                    safety_event_id=ev.id,
                    recipient_type="nearby_user",
                    recipient_ref="Nearby Responder",
                    channel="in_app_nearby",
                    is_simulated=True,
                    delivery_status="delivered",
                    status_detail="Nearby alert delivered",
                    attempted_at=ev_ts,
                )
            )

    # 8. Opt-in self-assessment records, resource bookmarks & walking buddy matches
    template = (await db.execute(select(SelfAssessmentTemplate).limit(1))).scalar_one_or_none()
    t_ver = template.version if template else "v1"
    bands = ["low"] * 6 + ["moderate"] * 7 + ["high"] * 5
    for idx, band in enumerate(bands):
        owner = showcase_users[idx % len(showcase_users)]
        db.add(
            SelfAssessmentRecord(
                subject_type="user",
                subject_id=owner.id,
                template_version=t_ver,
                responses_encrypted=enc.encrypt_text("{}"),
                reflection_band=band,
                created_at=now - timedelta(days=idx * 4),
            )
        )

    resources_list = (
        (await db.execute(select(Resource).where(Resource.status == "approved"))).scalars().all()
    )
    if resources_list:
        by_cat: dict[str, Resource] = {}
        for r in resources_list:
            by_cat.setdefault(r.category, r)
        for cat_res in list(by_cat.values())[:5]:
            for u in showcase_users[:6]:
                db.add(
                    ResourceBookmark(
                        subject_type="user",
                        subject_id=u.id,
                        resource_id=cat_res.id,
                        created_at=now - timedelta(days=10),
                    )
                )

    if fayda1 is not None and fayda2 is not None:
        pub1 = (
            await db.execute(select(PublicProfile).where(PublicProfile.user_id == fayda1.id))
        ).scalar_one()
        pub2 = (
            await db.execute(select(PublicProfile).where(PublicProfile.user_id == fayda2.id))
        ).scalar_one()
        for m_idx in range(5):
            r_a = WalkingBuddyRequest(
                user_id=fayda1.id,
                public_profile_id=pub1.id,
                origin_area="Kirkos",
                destination_area="Mexico Square",
                departure_window_start=now - timedelta(days=m_idx * 7 + 1),
                departure_window_end=now - timedelta(days=m_idx * 7 + 1) + timedelta(hours=1),
                status="matched",
            )
            r_b = WalkingBuddyRequest(
                user_id=fayda2.id,
                public_profile_id=pub2.id,
                origin_area="Kirkos",
                destination_area="Mexico Square",
                departure_window_start=now - timedelta(days=m_idx * 7 + 1),
                departure_window_end=now - timedelta(days=m_idx * 7 + 1) + timedelta(hours=1),
                status="matched",
            )
            db.add_all([r_a, r_b])
            await db.flush()
            db.add(
                WalkingBuddyMatch(
                    request_a_id=r_a.id,
                    request_b_id=r_b.id,
                    user_a_id=fayda1.id,
                    user_b_id=fayda2.id,
                    consent_a=True,
                    consent_b=True,
                    status="completed",
                    created_at=now - timedelta(days=m_idx * 7 + 1),
                )
            )

    db.add(
        AuditEvent(
            actor_type="system",
            actor_id=None,
            actor_role="system",
            action="seed.showcase_v1",
            resource_type="seed",
            metadata_safe={"version": 1},
        )
    )
    await db.flush()


async def _main() -> None:
    async with AsyncSessionLocal() as session:
        await seed_demo_data(session, include_community_posts=True)
    print("Seeded BRUH-Enat demo data and community posts.")


if __name__ == "__main__":
    asyncio.run(_main())
