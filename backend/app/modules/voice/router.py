"""Stateless Voice Intent Router (F-21, FR-210 to FR-213)."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field

from app.core.dependencies import ActorContext, get_optional_actor
from app.core.exceptions import ForbiddenError
from app.modules.auth.schemas import SupportedLang
from app.modules.rag.voice_io import match_wake_phrase_in_memory

voice_router = APIRouter(prefix="/voice", tags=["voice-interaction"])

_INTENT_RULES: tuple[tuple[str, str, dict[str, str], tuple[str, ...]], ...] = (
    (
        "trigger_sos",
        "/safety/sos",
        {
            "en": "Opening emergency SOS options. Remember you can also tap the SOS button directly.",
            "am": "የአደጋ ጊዜ SOS አማራጮችን በመክፈት ላይ። የSOS ቁልፉን በቀጥታ መንካትም እንደሚችሉ ያስታውሱ።",
            "om": "Filannoo SOS hatattamaa banaa jira. Qabduu SOS kallattiin tuquus akka dandeessu yaadadhu.",
            "ti": "ኣማራጺታት ህጹጽ SOS ይኽፈት ኣሎ። ቁልፊ SOS ብቐጥታ ክትጠውቒ ከም እትኽእሊ ዘክሪ።",
            "so": "Furaya xulashooyinka degdegga ah ee SOS. Xusuusnow inaad sidoo kale si toos ah u taaban karto badhanka SOS.",
        },
        (
            "sos", "help me", "emergency", "danger",
            "እርዳታ", "አደጋ", "ድረሱልኝ",
            "gargaarsa", "balaa", "na gargaaraa",
            "ሓገዝ", "ሓደጋ", "ህጹጽ",
            "caawimo", "gurmad", "halis",
        ),
    ),
    (
        "quick_exit",
        "/camouflage",
        {
            "en": "Switching to safe camouflage view.",
            "am": "ወደ ደህንነቱ የተጠበቀ የሽፋን እይታ በመቀየር ላይ።",
            "om": "Gara mul’ata dhokataa nageenya qabuutti jijjiiraa jira.",
            "ti": "ናብ ውሑስ መሸፈኒ ገጽ ይቕይር ኣሎ።",
            "so": "U beddelaya muuqaalka qarsoon ee ammaanka ah.",
        },
        (
            "exit", "hide", "camouflage",
            "ውጣ", "ደብቅ", "ዝጋ",
            "ba'i", "dhoksi",
            "ውጻእ", "ሕብእ",
            "ka bax", "qari",
        ),
    ),
    (
        "open_directory",
        "/directory",
        {
            "en": "Opening support services directory and map.",
            "am": "የድጋፍ አገልግሎቶች ማውጫን እና ካርታን በመክፈት ላይ።",
            "om": "Tarree tajaajila deeggarsaa fi kaartaa banaa jira.",
            "ti": "ዝርዝር ኣገልግሎታት ደገፍን ካርታን ይኽፈት ኣሎ።",
            "so": "Furaya liiska adeegyada taageerada iyo khariidadda.",
        },
        (
            "directory", "map", "clinic", "police", "center",
            "ማዕከል", "ካርታ", "ፖሊስ", "ክሊኒክ",
            "buufata", "kaartaa", "poolisii",
            "ማእከል", "ካርታ", "ክሊኒክ",
            "xarun", "khariidad", "booliis",
        ),
    ),
    (
        "open_resources",
        "/resources",
        {
            "en": "Opening verified legal, health, and emergency resources.",
            "am": "የተረጋገጡ የሕግ፣ የጤና እና የአደጋ ጊዜ ግብዓቶችን በመክፈት ላይ።",
            "om": "Qabeenya seeraa, fayyaa fi balaa mirkanaa’an banaa jira.",
            "ti": "ዝተረጋገጹ ናይ ሕጊ፣ ጥዕናን ህጹጽ ሓገዝን ሓበሬታታት ይኽፈት ኣሎ።",
            "so": "Furaya ilaha sharciga, caafimaadka, iyo gurmadka ee la xaqiijiyey.",
        },
        (
            "resource", "legal", "rights", "law",
            "መረጃ", "ሕግ", "መብት",
            "seera", "mirga", "qajeelfama",
            "ሓበሬታ", "ሕጊ", "መሰል",
            "sharci", "xuquuq", "tilmaamo",
        ),
    ),
    (
        "open_self_care",
        "/self-care",
        {
            "en": "Opening self-care breathing and grounding tools.",
            "am": "ራስን የመንከባከብ የትንፋሽ እና የማረጋጋት መሣሪያዎችን በመክፈት ላይ።",
            "om": "Meeshaalee kunuunsa ofii hafuuraa fi tasgabbii banaa jira.",
            "ti": "ናይ ርእሰ-ክንክን መሳርሒታት ትንፋስን ምርግጋእን ይኽፈት ኣሎ።",
            "so": "Furaya qalabka is-daryeelka ee neefsashada iyo degganaanshaha.",
        },
        (
            "breathe", "calm", "self care", "grounding",
            "እረፍት", "ትንፋሽ", "መረጋጋት",
            "boqonnaa", "hafuura", "tasgabbii",
            "ዕረፍቲ", "ትንፋስ", "ምርግጋእ",
            "neefsasho", "nasasho", "degganaansho",
        ),
    ),
    (
        "open_diary",
        "/diary",
        {
            "en": "Opening your private incident diary.",
            "am": "የግል የክስተት ማስታወሻዎን በመክፈት ላይ።",
            "om": "Yaadannoo taatee dhuunfaa kee banaa jira.",
            "ti": "ብሕታዊ መዝገብ ፍጻመኺ ይኽፈት ኣሎ።",
            "so": "Furaya diiwaankaaga dhacdooyinka gaarka ah.",
        },
        (
            "diary", "record", "journal",
            "ማስታወሻ", "መዝገብ",
            "yaadannoo", "galmee",
            "መዝገብ", "ፍጻመ",
            "diiwaan", "xusuus-qor",
        ),
    ),
)

_NON_VOICE_MATCH_FALLBACK: dict[str, str] = {
    "en": "All features remain fully available via standard touch/keyboard navigation.",
    "am": "ሁሉም ባህሪያት በመደበኛ የንክኪ ወይም የቁልፍ ሰሌዳ አሰሳ ሙሉ በሙሉ ይገኛሉ።",
    "om": "Amaloonni hundi karaa tuqaatii fi kiiboordii idileetiin guutummaatti ni argamu.",
    "ti": "ኩሎም ባህርያት ብልሙድ ምትንካፍን ኪቦርድን ምሉእ ብምሉእ ይርከቡ።",
    "so": "Dhammaan astaamaha waxaa si buuxda loogu heli karaa taabasho ama kiiboodhka caadiga ah.",
}

_UNKNOWN_GUIDANCE: dict[str, str] = {
    "en": "Could not match a specific command. Opening home menu.",
    "am": "የተወሰነ ትእዛዝ ማዛመድ አልተቻለም። የመነሻ ምናሌን በመክፈት ላይ።",
    "om": "Ajaja addaa walsimsiisuu hin dandeenye. Meenuu manaatti deebi’aa jira.",
    "ti": "ፍሉይ ትእዛዝ ክዛመድ ኣይከኣለን። መነሻ ምናሌ ይኽፈት ኣሎ።",
    "so": "Lama heli karin amar gaar ah. Furaya liiska hoyga.",
}

_UNKNOWN_FALLBACK: dict[str, str] = {
    "en": "Use the navigation menu or quick-action buttons on screen.",
    "am": "በማያ ገጹ ላይ ያለውን የማውጫ ምናሌ ወይም ፈጣን ቁልፎችን ይጠቀሙ።",
    "om": "Meenuu qajeelfamaa ykn qabduuwwan ariifachiisaa iskiriinii irraa fayyadami.",
    "ti": "ኣብ ስክሪን ዘሎ መወከሲ ምናሌ ወይ ቅልጡፍ ቁልፍታት ተጠቐሚ።",
    "so": "Isticmaal liiska hagidda ama badhamada degdegga ah ee shaashadda.",
}


class VoiceInterpretRequest(BaseModel):
    transcript: str = Field(..., min_length=1, max_length=500)
    language: SupportedLang = "en"
    mic_permission_confirmed: bool = False


class VoiceInterpretResponse(BaseModel):
    intent: str
    target_route: str
    spoken_guidance: str
    non_voice_fallback: str
    language: str
    audio_retained: bool = False


class WakeCheckResponse(BaseModel):
    matched: bool
    transcript: str = ""
    confidence: str = "low"
    used_reference_audio: bool = False
    audio_retained: bool = False


@voice_router.post("/wake-check", response_model=WakeCheckResponse)
async def check_wake_phrase_audio(
    _: Annotated[ActorContext | None, Depends(get_optional_actor)],
    audio: UploadFile = File(...),
    phrase: str = Form("Adey"),
    language: SupportedLang = Form("en"),
    mic_permission_confirmed: bool = Form(False),
) -> WakeCheckResponse:
    """Statelessly check live microphone audio against the target phrase (and data/adey.aac)."""
    if not mic_permission_confirmed:
        raise ForbiddenError(
            "Microphone permission confirmation is required before processing voice input.",
            code="mic_permission_required",
        )
    audio_bytes = await audio.read()
    result = await match_wake_phrase_in_memory(
        audio_bytes,
        audio.content_type or "audio/webm",
        phrase,
        language,
    )
    return WakeCheckResponse(
        matched=bool(result.get("matched")),
        transcript=str(result.get("transcript") or ""),
        confidence=str(result.get("confidence") or "low"),
        used_reference_audio=bool(result.get("used_reference_audio")),
        audio_retained=False,
    )


@voice_router.post("/interpret", response_model=VoiceInterpretResponse)
async def interpret_voice_command(
    payload: VoiceInterpretRequest,
    _: Annotated[ActorContext | None, Depends(get_optional_actor)],
) -> VoiceInterpretResponse:
    """Statelessly map spoken transcript to safe app navigation without retaining audio."""
    if not payload.mic_permission_confirmed:
        raise ForbiddenError(
            "Microphone permission confirmation is required before processing voice input.",
            code="mic_permission_required",
        )

    lowered = payload.transcript.strip().lower()
    lang = payload.language
    for intent, route, guidance_i18n, keywords in _INTENT_RULES:
        if any(kw in lowered for kw in keywords):
            return VoiceInterpretResponse(
                intent=intent,
                target_route=route,
                spoken_guidance=guidance_i18n.get(lang, guidance_i18n["en"]),
                non_voice_fallback=_NON_VOICE_MATCH_FALLBACK.get(
                    lang, _NON_VOICE_MATCH_FALLBACK["en"]
                ),
                language=lang,
            )

    return VoiceInterpretResponse(
        intent="unknown",
        target_route="/",
        spoken_guidance=_UNKNOWN_GUIDANCE.get(lang, _UNKNOWN_GUIDANCE["en"]),
        non_voice_fallback=_UNKNOWN_FALLBACK.get(lang, _UNKNOWN_FALLBACK["en"]),
        language=lang,
    )
