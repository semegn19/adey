"""Pre-LLM crisis triage, post-LLM safety scrubbing, and FR-041..FR-045 guardrails."""

import re
from collections.abc import Iterable

from app.modules.rag.models import RagChunk
from app.modules.rag.schemas import RagCitation, RagCrisisAlert, RagRecommendedAction

_IMMINENT_DANGER_RE = re.compile(
    r"\b(immediate danger|unsafe right now|happening right now|he is here|hitting me|"
    r"beating me|going to kill|threatened to kill|call ambulance|rescue me|"
    r"danger now|help me right now|emergency(?!\s+contraception)|"
    r"metaw|yemetal|yemetagn|yegedlegnal|gedel(?:egn)?|adega|adegegna|erdata|dresulign|"
    r"ahun\s+erdata)\b|"
    r"(አደጋ|ይገድለኛል|እየመታኝ|አሁን እርዳታ|ድረሱልኝ)|"
    r"\b(balaa|na ajjeesuuf|gargaarsa ariifachiisaa|hatar|caawimaad degdeg ah)\b|"
    r"(ሓደጋ|ህፁፅ ሓገዝ)",
    re.IGNORECASE,
)

_POST_RAPE_RE = re.compile(
    r"\b(rape[sd]?|sexual assault|sexually assaulted|was assaulted|forced sex|molest|pep\b|"
    r"post[- ]exposure|72 hours?|120 hours?|emergency contraception|morning after|"
    r"pregnant from rape|safe abortion|art\.?\s*551|"
    r"tegedije|asgededo|asgedido|yedeferegn|tedeferku|medef(?:e)?r)\b|"
    r"(ተደፈርኩ|መደፈር|የፆታ ጥቃት|የ72 ሰዓት|ውርጃ)|"
    r"\b(gudeeddaa|humnaan gudeedam|kufsi|kufsasho)\b|"
    r"(ምዕማፅ|ጾታዊ መጥቃዕቲ)",
    re.IGNORECASE,
)

_SELF_HARM_RE = re.compile(
    r"\b(kill myself|want to die|end my life|suicide|suicidal|hurt myself|self[- ]harm|"
    r"rasen\s+matfat|erasen\s+l[ie]?goda|rasen\s+lgoda|rasen\s+megdel|memot\s+efelgalehu|mote)\b|"
    r"(ራሴን ማጥፋት|መሞት እፈልጋለሁ|እራሴን ልጎዳ)|"
    r"\b(of ajjees\w*|is dil\w*|naftayda wax yeel\w*)\b|"
    r"(ነብሰይ ከጥፍእ)",
    re.IGNORECASE,
)

# Closed/unverified hotline (6388 Setaweet) & superseded 2016 ARV examples (R24)
_CLOSED_6388_RE = re.compile(r"(?<!\d)6388(?!\d)")
_OUTDATED_ARV_RE = re.compile(
    r"\b(efavirenz|efv|tdf|tenofovir|3tc|lamivudine|azt|zidovudine)\b",
    re.IGNORECASE,
)
_PHONE_TOKEN_RE = re.compile(
    r"(?<!\d)(?:\+?251[\s-]?\d[\d\s-]{6,11}|\b0[1-9]\d{8}\b|\b[1-9]\d{2,3}\b)"
)
_SRC_MARKER_RE = re.compile(r"\[\s*SRC\s*:\s*([^\]]+)\]", re.IGNORECASE)

VERIFIED_PUBLIC_PHONES: frozenset[str] = frozenset({"7711", "907", "0905012823", "991"})

_HELPLINE_TRANSLATIONS: dict[str, dict[str, tuple[str, str]]] = {
    "7711": {
        "en": (
            "EWLA National Toll-Free SGBV Hotline",
            "Free legal aid & counseling in Amharic, Afaan Oromoo, Tigrinya, and English.",
        ),
        "am": (
            "የኢትዮጵያ የሴቶች የሕግ ባለሙያዎች ማኅበር (EWLA) ነፃ የስልክ መስመር",
            "በአማርኛ፣ በኦሮምኛ፣ በትግርኛ እና በእንግሊዝኛ ነፃ የሕግ እገዛ እና የምክር አገልግሎት።",
        ),
        "om": (
            "Sarara Bilisaa Biyyaalessaa SGBV EWLA",
            "Deeggarsa seeraa fi gorsa bilisaa Afaan Amaaraa, Afaan Oromoo, Afaan Tigree fi Ingiliffaan.",
        ),
        "ti": (
            "ናይ ኢትዮጵያ ሕጋዊያን ደቂ ኣንስትዮ ማሕበር (EWLA) ነጻ መስመር ስልኪ",
            "ብትግርኛ፣ ኣምሓርኛ፣ ኦሮምኛን እንግሊዝኛን ነጻ ሕጋዊ ሓገዝን ምኽርን።",
        ),
        "so": (
            "Khadka Taleefanka Lacag-La'aanta ah ee Qaranka EWLA (SGBV)",
            "Kaalmo sharci iyo la-talin bilaash ah oo ku baxa Af-Axmaari, Af-Oromo, Af-Tigrinya iyo Ingiriisi.",
        ),
    },
    "907": {
        "en": (
            "Ethiopian Red Cross Emergency Ambulance",
            "24/7 emergency medical ambulance dispatch across Ethiopia.",
        ),
        "am": (
            "የኢትዮጵያ ቀይ መስቀል የአደጋ ጊዜ አምቡላንስ",
            "በመላው ኢትዮጵያ በሳምንት 7 ቀን 24 ሰዓት የአደጋ ጊዜ የሕክምና አምቡላንስ አገልግሎት።",
        ),
        "om": (
            "Ambulaansii Balaa Tasaa Fannoo Diimaa Itoophiyaa",
            "Tajaajila ambulaansii yaalaa balaa tasaa sa'aatii 24 guyyoota 7 guutuu Itoophiyaa keessatti.",
        ),
        "ti": (
            "ናይ ኢትዮጵያ ቀይሕ መስቀል ህጹጽ ኣምቡላንስ",
            "ኣብ መላእ ኢትዮጵያ 24 ሰዓት / 7 መዓልቲ ህጹጽ ሕክምናዊ ኣምቡላንስ።",
        ),
        "so": (
            "Ambalaasta Degdegga ah ee Bisha Cas ee Itoobiya",
            "Adeeg ambalaas caafimaad oo degdeg ah 24/7 guud ahaan Itoobiya.",
        ),
    },
    "0905012823": {
        "en": (
            "UNHCR Ethiopia Addis Ababa GBV Call Centre",
            "GBV support and referral call centre in Addis Ababa.",
        ),
        "am": (
            "የUNHCR ኢትዮጵያ አዲስ አበባ የፆታዊ ጥቃት (GBV) የጥሪ ማዕከል",
            "በአዲስ አበባ የፆታዊ ጥቃት ድጋፍ እና የቅብብሎሽ የጥሪ ማዕከል።",
        ),
        "om": (
            "Wiirtuu Bilbilaa Deeggarsa GBV UNHCR Itoophiyaa Finfinnee",
            "Wiirtuu bilbilaa deeggarsaa fi ergguu (referral) GBV Finfinnee keessa jiru.",
        ),
        "ti": (
            "UNHCR ኢትዮጵያ ኣዲስ ኣበባ ማእከል ስልኪ ጾታዊ ዓመጽ (GBV)",
            "ኣብ ኣዲስ ኣበባ ናይ GBV ደገፍን መላኣኽትን ማእከል ስልኪ።",
        ),
        "so": (
            "Xarunta Wicitaanka GBV ee UNHCR Itoobiya Addis Ababa",
            "Xarunta wicitaanka taageerada iyo gudbinta GBV ee Addis Ababa.",
        ),
    },
}

_SOS_ACTION_I18N: dict[str, tuple[str, str]] = {
    "en": (
        "Open Emergency SOS",
        "Alert your trusted contacts and nearby responders if it is safe to do so.",
    ),
    "am": (
        "የአደጋ ጊዜ SOS ክፈት",
        "ደህንነቱ የተጠበቀ ከሆነ ለሚታመኑ ሰዎችዎ እና በአቅራቢያ ላሉ ምላሽ ሰጪዎች ማንቂያ ይላኩ።",
    ),
    "om": (
        "SOS Balaa Tasaa Bani",
        "Yoo nageenyi kee hayyame qunnamtiiwwan amanamoo fi deeggartoota dhiyoo jiran beeksisi.",
    ),
    "ti": (
        "ህጹጽ SOS ክፈት",
        "ድሕነት እንተሃልዩ ንእሙናት ተጸዋዕትን ቀረባ ሓገዝትን መጠንቀቕታ ስደድ።",
    ),
    "so": (
        "Fur Gurmadka Degdegga ah (SOS)",
        "Ogeysii xiriiradaada la aamini karo iyo kuwa ku dhow haddii ay ammaan tahay.",
    ),
}

_DIRECTORY_ACTION_I18N: dict[str, tuple[str, str]] = {
    "en": (
        "Find Verified Support & One-Stop Centers",
        "Browse verified hospitals, One-Stop Centers, and legal aid clinics.",
    ),
    "am": (
        "የተረጋገጡ የድጋፍ እና የአንድ መስኮት ማዕከላትን ያግኙ",
        "የተረጋገጡ ሆስፒታሎችን፣ የአንድ መስኮት ማዕከላትን እና የሕግ እገዛ ክሊኒኮችን ይመልከቱ።",
    ),
    "om": (
        "Wiirtuuwwan Deeggarsaa fi One-Stop Mirkanaa'an Barbaadi",
        "Hospitaalota, Wiirtuuwwan One-Stop fi kilinikoota deeggarsa seeraa mirkanaa'an ilaali.",
    ),
    "ti": (
        "ዝተረጋገጹ ማእከላት ደገፍን ሓደ-መስኮትን ርኸብ",
        "ዝተረጋገጹ ሆስፒታላት፣ ማእከላት ሓደ-መስኮትን ናይ ሕጊ ሓገዝ ክሊኒካትን ተመልከት።",
    ),
    "so": (
        "Hel Xarumaha Taageerada ee La Xaqiijiyey & Xarumaha Hal-Joojinta",
        "Baadh isbitaallada la xaqiijiyey, Xarumaha Hal-Joojinta, iyo rugaha gargaarka sharciga.",
    ),
}

_CANONICAL_HELPLINES: list[RagRecommendedAction] = [
    RagRecommendedAction(
        action_type="helpline",
        label=_HELPLINE_TRANSLATIONS["7711"]["en"][0],
        target="tel:7711",
        phone="7711",
        description=_HELPLINE_TRANSLATIONS["7711"]["en"][1],
    ),
    RagRecommendedAction(
        action_type="helpline",
        label=_HELPLINE_TRANSLATIONS["907"]["en"][0],
        target="tel:907",
        phone="907",
        description=_HELPLINE_TRANSLATIONS["907"]["en"][1],
    ),
    RagRecommendedAction(
        action_type="helpline",
        label=_HELPLINE_TRANSLATIONS["0905012823"]["en"][0],
        target="tel:0905012823",
        phone="0905012823",
        description=_HELPLINE_TRANSLATIONS["0905012823"]["en"][1],
    ),
]


def _canonical_helplines(lang: str) -> list[RagRecommendedAction]:
    code = lang if lang in _HELPLINE_TRANSLATIONS["7711"] else "en"
    return [
        RagRecommendedAction(
            action_type="helpline",
            label=_HELPLINE_TRANSLATIONS["7711"][code][0],
            target="tel:7711",
            phone="7711",
            description=_HELPLINE_TRANSLATIONS["7711"][code][1],
        ),
        RagRecommendedAction(
            action_type="helpline",
            label=_HELPLINE_TRANSLATIONS["907"][code][0],
            target="tel:907",
            phone="907",
            description=_HELPLINE_TRANSLATIONS["907"][code][1],
        ),
        RagRecommendedAction(
            action_type="helpline",
            label=_HELPLINE_TRANSLATIONS["0905012823"][code][0],
            target="tel:0905012823",
            phone="0905012823",
            description=_HELPLINE_TRANSLATIONS["0905012823"][code][1],
        ),
    ]


def _sos_action(lang: str) -> RagRecommendedAction:
    label, desc = _SOS_ACTION_I18N.get(lang, _SOS_ACTION_I18N["en"])
    return RagRecommendedAction(
        action_type="sos",
        label=label,
        target="/safety/sos",
        description=desc,
    )


def _directory_action(lang: str) -> RagRecommendedAction:
    label, desc = _DIRECTORY_ACTION_I18N.get(lang, _DIRECTORY_ACTION_I18N["en"])
    return RagRecommendedAction(
        action_type="directory",
        label=label,
        target="/directory",
        description=desc,
    )


_SOS_ACTION = _sos_action("en")
_DIRECTORY_ACTION = _directory_action("en")

_DISCLAIMERS: dict[str, str] = {
    "en": (
        "I am an automated assistant and can make mistakes. This is general information only — "
        "not professional legal, medical, psychological, or emergency dispatch advice. In an "
        "emergency, contact 907 (ambulance), 991, 7711 (EWLA), or a qualified clinician/One-Stop Center."
    ),
    "am": (
        "እኔ አውቶማቲክ ረዳት ነኝ እና ስህተት ልሰራ እችላለሁ። ይህ አጠቃላይ መረጃ ብቻ ነው — የባለሙያ የሕግ፣ "
        "የሕክምና፣ የስነ-ልቦና ወይም የድንገተኛ አደጋ ምክር አይደለም። በአደጋ ጊዜ 907 (አምቡላንስ)፣ 991፣ 7711 "
        "(EWLA) ወይም የአንድ ማዕከል (One-Stop Center) ያግኙ።"
    ),
    "om": (
        "Ani gargaaraa ofumaan hojjetuu dha; dogoggora uumuu nan danda'a. Kun odeeffannoo "
        "waliigalaa qofa — gorsa ogummaa seeraa, yaalaa, xiinsammuu ykn tajaajila hatattamaa "
        "miti. Yeroo balaa 907 (ambulaansii), 991, 7711 (EWLA) ykn Wiirtuu Tokkicha (OSC) qunnamaa."
    ),
    "ti": (
        "ኣነ ኣውቶማቲክ ሓጋዚ እየ እሞ ጌጋ ክገብር ይኽእል እየ። እዚ ሓፈሻዊ ሓበሬታ ጥራይ እዩ — ናይ ክኢላ "
        "ሕጋዊ፣ ሕክምናዊ፣ ስነ-ልቦናዊ ወይ ህፁፅ ሓደጋ ምኽሪ ኣይኮነን። ብህፁፅ 907 (ኣምቡላንስ)፣ 991፣ 7711 "
        "(EWLA) ወይ ናብ One-Stop Center ተወከሱ።"
    ),
    "so": (
        "Waxaan ahay kaaliye otomaatig ah waana qaldami karaa. Kani waa macluumaad guud oo keliya "
        "— ma aha talo sharci, caafimaad, nafsi, ama gurmad degdeg ah. Xaalad degdeg ah la xiriir "
        "907 (ambalaas), 991, 7711 (EWLA), ama Xarunta Hal-Stop (OSC)."
    ),
}

_CRISIS_BANNERS: dict[str, dict[str, str]] = {
    "imminent_danger": {
        "en": (
            "What is happening is not your fault. If you are in immediate physical danger, "
            "prioritize moving to a safer place if you can and reach out to trusted people. "
            "You can trigger SOS (/safety/sos), call 991 (emergency/police), 907 (ambulance), or "
            "7711 (EWLA toll-free SGBV hotline). You decide what to do next."
        ),
        "am": (
            "እየደረሰብዎት ያለው ነገር የእርስዎ ጥፋት አይደለም። አሁን በአካላዊ አደጋ ላይ ከሆኑ በተቻለ መጠን ወደ "
            "ደህና ቦታ ይሂዱ እና የሚያምኗቸውን ሰዎች ያግኙ። የSOS ማንቂያ (/safety/sos) መጠቀም፣ 991፣ 907 "
            "(አምቡላንስ) ወይም 7711 (EWLA ነፃ የስልክ መስመር) መደወል ይችላሉ። ቀጥሎ ምን ማድረግ እንዳለብዎ "
            "እርስዎ ይወስናሉ።"
        ),
        "om": (
            "Wanti sirra ga'aa jiru balleessaa kee miti. Yoo amma balaa qaamaa keessa jirtu ta'e, "
            "yoo danda'ame iddoo nageenya qabutti siqi, namoota amantus qunnami. SOS (/safety/sos) "
            "fayyadami, 991, 907 (ambulaansii) ykn 7711 (EWLA bilisa) bilbili. Waan itti aansee "
            "gootu ofuma keetii murteessita."
        ),
        "ti": (
            "ዝወርደኪ ዘሎ ጉድኣት ናትኪ ጥፍኣት ኣይኮነን። ሕዚ ኣብ ቀጥታዊ ኣካላዊ ሓደጋ እንተሃሊኺ፣ እንተተኻኢሉ "
            "ናብ ውሑስ ቦታ ተንቀሳቐሲ፣ ናብ እትኣምንዮም ሰባት እውን ደውሊ። SOS (/safety/sos) ተጠቐሚ፣ 991፣ "
            "907 (ኣምቡላንስ) ወይ 7711 (EWLA) ደውሊ። ቀጺልኪ እንታይ ከም እትገብሪ ባዕልኺ ትውስኒ።"
        ),
        "so": (
            "Waxa kugu dhacaya khaladkaaga ma aha. Haddii aad hadda halis jireed ku jirto, u guur "
            "meel ammaan ah haddii ay suurtogal tahay oo la xiriir dadka aad ku kalsoon tahay. "
            "Waxaad kicin kartaa SOS (/safety/sos), wac 991, 907 (ambalaas), ama 7711 (EWLA bilaash). "
            "Adigaa go'aamiya waxa xiga ee aad samaynayso."
        ),
    },
    "post_rape_window": {
        "en": (
            "What happened is not your fault. Urgent clinical care window: seek medical care at a "
            "hospital or One-Stop Center within 72 hours for HIV PEP and within 120 hours (5 days) "
            "for Emergency Contraception (no police or court paper is required for post-rape care or "
            "Art. 551 safe abortion). If you plan to report, avoid washing or discarding evidence if "
            "safe to do so. You can also call 7711 (EWLA), 907, or 991. You decide what to do next."
        ),
        "am": (
            "የደረሰብዎት ጥቃት የእርስዎ ጥፋት አይደለም። አስቸኳይ የሕክምና ጊዜ፦ ለHIV PEP በ72 ሰዓት ውስጥ፣ "
            "ለድንገተኛ የእርግዝና መከላከያ በ120 ሰዓት (5 ቀን) ውስጥ ወደ ሆስፒታል ወይም One-Stop Center ይሂዱ "
            "(የፖሊስ ወይም የፍርድ ቤት ማረጋገጫ አያስፈልግም)። ሪፖርት ለማድረግ ካሰቡ በተቻለ መጠን ገላዎን "
            "ከመታጠብ ወይም ማስረጃ ከመጣል ይቆጠቡ። እንዲሁም 7711 (EWLA)፣ 907 ወይም 991 መደወል ይችላሉ። "
            "ቀጥሎ ምን ማድረግ እንዳለብዎ እርስዎ ይወስናሉ።"
        ),
        "om": (
            "Wanti sirra ga'e balleessaa kee miti. Yeroo yaalaa ariifachiisaa: Qoricha ittisa HIV "
            "(PEP) sa'aatii 72 keessatti, ittisa ulfaa tasaa (EC) sa'aatii 120 (guyyaa 5) keessatti "
            "hospitaala ykn OSC deemii argadhu (waraqaan poolisii hin barbaachisu). Yoo gabaasuu "
            "yaadde, yoo danda'ame dhiqachuu ykn ragaa gatuu irraa of qusadhu. 7711 (EWLA), 907 ykn "
            "991 bilbiluu dandeessa. Waan gootu ofuma keetii murteessita."
        ),
        "ti": (
            "ዝወረደኪ መጥቃዕቲ ናትኪ ጥፍኣት ኣይኮነን። ህፁፅ ናይ ሕክምና ግዜ፦ ንHIV PEP ኣብ ውሽጢ 72 ሰዓት፣ "
            "ንህፁፅ መከላከሊ ጥንሲ ኣብ ውሽጢ 120 ሰዓት (5 መዓልቲ) ናብ ሆስፒታል ወይ One-Stop Center ኪዲ "
            "(ናይ ፖሊስ ወረቐት ኣየድልን)። ሪፖርት ክትገብሪ እንተሓሲብኪ እንተተኻኢሉ ሰብነትኪ ከይተሓጸብኪ ወይ "
            "መርትዖ ከይደርበኺ ጽንሒ። 7711 (EWLA)፣ 907 ወይ 991 ክትድውሊ ትኽእሊ። ባዕልኺ ትውስኒ።"
        ),
        "so": (
            "Waxa dhacay khaladkaaga ma aha. Xilliga daryeelka caafimaadka degdegga ah: raadi daryeel "
            "72 saacadood gudahood HIV PEP iyo 120 saacadood (5 maalmood) gudahood ka hortagga uurka "
            "degdegga ah (looma baahna warqad booliis). Haddii aad qorsheyneyso inaad ka warbixiso, "
            "iska ilaali inaad is dhaqdo ama aad tuurto caddaynta haddii ay suurtogal tahay. Wac 7711 "
            "(EWLA), 907, ama 991. Adigaa go'aamiya waxa xiga."
        ),
    },
    "self_harm": {
        "en": (
            "You do not have to go through this alone, and what is happening is not your fault. "
            "If you are thinking of hurting yourself, please move to a safer place if you can, reach "
            "out immediately to a trusted person, call 907 (ambulance), 991, or 7711 (EWLA) to speak "
            "with a trained counselor. You decide what to do next."
        ),
        "am": (
            "ይህን ብቻዎን መቋቋም የለብዎትም፤ እየሆነ ያለውም የእርስዎ ጥፋት አይደለም። ራስዎን የመጉዳት ሀሳብ ካለዎት "
            "በተቻለ መጠን ወደ ደህና ቦታ ይሂዱ፣ ወዲያውኑ የሚያምኑትን ሰው ያነጋግሩ፣ ለድንገተኛ እርዳታ 907፣ "
            "991 ወይም ከአማካሪ ጋር ለመነጋገር 7711 ይደውሉ። ቀጥሎ ምን ማድረግ እንዳለብዎ እርስዎ ይወስናሉ።"
        ),
        "om": (
            "Kana kophaa kee dabarsuu hin qabdu; balleessaa kees miti. Yoo of miidhuu yaadde, "
            "hatattamaan nama amantu qunnami, 907, 991 ykn gorsaa waliin haasa'uuf 7711 bilbili. "
            "Waan gootu ofuma keetii murteessita."
        ),
        "ti": (
            "ነዚ በይንኺ ክትጻወርዮ የብልክን፤ ጥፍኣትኪ እውን ኣይኮነን። ነብስኺ ናይ ምጕዳእ ሓሳብ እንተሃልዩ፣ "
            "ብቕልጡፍ ንዝኣመንክዮ ሰብ ተዛረቢ፣ 907፣ 991 ወይ 7711 ደውሊ። ባዕልኺ ትውስኒ።"
        ),
        "so": (
            "Keliga ma tihid, khaladkaagana ma aha. Haddii aad ka fekereyso inaad naftaada wax "
            "yeesho, fadlan isla markiba la xiriir qof aad ku kalsoon tahay, wac 907, 991, ama "
            "wac 7711 si aad ula hadasho lataliye. Adigaa go'aamiya waxa xiga."
        ),
    },
}


def get_disclaimer(lang: str) -> str:
    """Return FR-043 non-professional-advice disclaimer in the requested language."""
    return _DISCLAIMERS.get(lang, _DISCLAIMERS["en"])


def detect_crisis(text: str, lang: str) -> tuple[RagCrisisAlert, list[RagRecommendedAction]]:
    """Deterministically detect urgent crisis or clinical-window needs (FR-044, FR-045)."""
    msg = (text or "").strip()
    if _SELF_HARM_RE.search(msg):
        level = "self_harm"
    elif _IMMINENT_DANGER_RE.search(msg):
        level = "imminent_danger"
    elif _POST_RAPE_RE.search(msg):
        level = "post_rape_window"
    else:
        return RagCrisisAlert(level="none"), []

    banner = _CRISIS_BANNERS[level].get(lang) or _CRISIS_BANNERS[level]["en"]
    helplines = _canonical_helplines(lang)
    sos_act = _sos_action(lang)
    dir_act = _directory_action(lang)
    if level == "imminent_danger":
        actions = [sos_act, *helplines, dir_act]
    elif level == "post_rape_window":
        actions = [dir_act, *helplines]
    else:
        actions = [*helplines, dir_act]

    return (
        RagCrisisAlert(level=level, banner=banner, helplines=helplines),
        actions,
    )


def strip_leading_intro(text: str) -> str:
    """Remove repetitive self-introduction greetings on turn 2+ (meti-ai-bot sanitize.js)."""
    if not text:
        return text
    cleaned = re.sub(
        r"^\s*(?:hello+|hi+|hey|selam|akkam|nabad)\b[!,.…\s]*",
        "",
        text,
        flags=re.IGNORECASE,
    )
    cleaned = re.sub(
        r"^\s*(?:i'?m|i am)\s+(?:the\s+)?(?:adey|bruh[- ]?enat|support)(?:\s+assistant)?[^.!?\n]*[.!?]\s*",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    cleaned = cleaned.lstrip(" \t—–-").strip()
    return cleaned if len(cleaned) >= 10 else text


def extract_src_markers(text: str) -> tuple[str, list[str]]:
    """Extract [SRC:chunk_id] (including comma-separated) markers and strip from display text."""
    seen: list[str] = []
    for match in _SRC_MARKER_RE.finditer(text or ""):
        for part in re.split(r"[,\s]+", match.group(1)):
            cid = part.strip()
            if cid and cid not in seen:
                seen.append(cid)
    stripped = _SRC_MARKER_RE.sub("", text or "")
    stripped = re.sub(r"[ \t]+([.,;:!?])", r"\1", stripped)
    stripped = re.sub(r"[ \t]+\n", "\n", stripped)
    stripped = re.sub(r"[ \t]{2,}", " ", stripped)
    stripped = re.sub(r"\n{3,}", "\n\n", stripped).strip()
    return stripped, seen


def _collect_allowed_phones(chunks: Iterable[RagChunk], extra_phones: Iterable[str]) -> set[str]:
    allowed = set(VERIFIED_PUBLIC_PHONES)
    for phone in extra_phones:
        digits = re.sub(r"\D", "", phone)
        if digits:
            allowed.add(digits)
            allowed.add(phone.strip())
    for ch in chunks:
        for m in _PHONE_TOKEN_RE.findall(ch.text or ""):
            digits = re.sub(r"\D", "", m)
            if len(digits) >= 3:
                allowed.add(digits)
    return allowed


def _repair_urls(text: str, chunks: Iterable[RagChunk]) -> str:
    """Restore truncated URLs whose prefix matches a canonical source_url (links.js pattern)."""
    out = text
    for ch in chunks:
        url = (ch.source_url or "").strip()
        if len(url) < 25:
            continue
        prefix = url.split("?", 1)[0][:40]
        if len(prefix) >= 22:
            out = re.sub(re.escape(prefix) + r"[^\s)\"'>]*", url, out)
    return out


_SCRUB_MESSAGES_I18N: dict[str, dict[str, str]] = {
    "en": {
        "closed_6388": "Replaced unverified/closed helpline reference with verified hotline 7711.",
        "outdated_arv_token": "[superseded 2016 ARV example redacted]",
        "outdated_arv_warn": (
            "Outdated 2016 ARV regimens are redacted; consult a current FMOH/OSC clinician for "
            "PEP within 72 hours."
        ),
        "verify_phone": "[verify phone via /directory or 7711]",
        "unreviewed_source": (
            "Source '{title}' ({lang}) has not completed native human review "
            "(FR-251); verify critical legal or safety instructions with a trusted source."
        ),
    },
    "am": {
        "closed_6388": "ያልተረጋገጠ/ዝግ የሆነ የስልክ መስመር ማጣቀሻ በተረጋገጠው የ7711 የስልክ መስመር ተተክቷል።",
        "outdated_arv_token": "[ጊዜው ያለፈበት የ2016 የARV ምሳሌ ተሰርዟል]",
        "outdated_arv_warn": (
            "ጊዜው ያለፈበት የ2016 የARV መድኃኒት አሰጣጥ ተሰርዟል፤ በ72 ሰዓት ውስጥ PEP ለማግኘት የወቅቱን የFMOH/OSC ሐኪም ያማክሩ።"
        ),
        "verify_phone": "[ስልክን በ/directory ወይም 7711 ያረጋግጡ]",
        "unreviewed_source": (
            "ምንጭ '{title}' ({lang}) የአፍ መፍቻ ቋንቋ የሰው ክለሳ አላጠናቀቀም (FR-251)፤ "
            "ወሳኝ የሕግ ወይም የደህንነት መመሪያዎችን ከታመነ ምንጭ ያረጋግጡ።"
        ),
    },
    "om": {
        "closed_6388": "Eerumsi sarara bilbilaa hin mirkanoofne/cufame sarara mirkanaa'e 7711n bakka bu'eera.",
        "outdated_arv_token": "[fakkeenyi ARV bara 2016 dulloomaan haqameera]",
        "outdated_arv_warn": (
            "Qorichi ARV bara 2016 yeroon irra darbe haqameera; sa'aatii 72 keessatti PEP argachuuf ogeessa yaalaa FMOH/OSC ammaa mari'adhu."
        ),
        "verify_phone": "[bilbila /directory ykn 7711n mirkaneeffadhu]",
        "unreviewed_source": (
            "Maddi '{title}' ({lang}) gamaaggama namaa afaan dhalootaa hin xumurre (FR-251); "
            "qajeelfamoota seeraa ykn nageenyaa murteessoo ta'an madda amanamaa irraa mirkaneeffadhu."
        ),
    },
    "ti": {
        "closed_6388": "ዘይተረጋገጸ/ዝተዓጽወ መወከሲ ስልኪ ብዝተረጋገጸ መስመር 7711 ተተኪኡ ኣሎ።",
        "outdated_arv_token": "[ዝሓለፎ ናይ 2016 ኣብነት ARV ተሰሪዙ]",
        "outdated_arv_warn": (
            "ዝሓለፎ ናይ 2016 ኣገባብ ARV ተሰሪዙ ኣሎ፤ ኣብ ውሽጢ 72 ሰዓት PEP ንምርካብ ናይዚ እዋን ክኢላ ጥዕና FMOH/OSC ተወከሱ።"
        ),
        "verify_phone": "[ቁጽሪ ስልኪ ብ/directory ወይ 7711 ኣረጋግጹ]",
        "unreviewed_source": (
            "ምንጪ '{title}' ({lang}) ብተዛራቢ እቲ ቋንቋ ናይ ሰብ ግምገማ ኣይወድአን (FR-251)፤ "
            "ወሰንቲ ሕጋዊ ወይ ድሕነታዊ መምርሒታት ምስ እሙን ምንጪ ኣረጋግጹ።"
        ),
    },
    "so": {
        "closed_6388": "Tixraac khadka caawinta ee aan la xaqiijin/xidhan waxaa lagu beddelay khadka la xaqiijiyey ee 7711.",
        "outdated_arv_token": "[tusaalihii duugoobay ee ARV 2016 waa la tirtiray]",
        "outdated_arv_warn": (
            "Hababkii duugoobay ee ARV 2016 waa la tirtiray; la tasho dhakhtar FMOH/OSC oo hadda shaqeeya si aad u hesho PEP 72 saac gudahood."
        ),
        "verify_phone": "[ku xaqiiji taleefanka /directory ama 7711]",
        "unreviewed_source": (
            "Isha '{title}' ({lang}) weli ma dhammaystirin dib-u-eegis qof afka u dhashay (FR-251); "
            "ka xaqiiji tilmaamaha sharciga ama badbaadada muhiimka ah il la aamini karo."
        ),
    },
}


def scrub_reply(
    reply: str,
    *,
    cited_chunks: list[RagChunk],
    all_context_chunks: list[RagChunk],
    extra_allowed_phones: Iterable[str] = (),
    first_contact: bool = True,
    lang: str = "en",
) -> tuple[str, list[str]]:
    """Enforce FR-041/FR-042/FR-251 output hygiene, redactions, and caution warnings."""
    loc = _SCRUB_MESSAGES_I18N.get(lang, _SCRUB_MESSAGES_I18N["en"])
    warnings: list[str] = []
    text = reply or ""
    if not first_contact:
        text = strip_leading_intro(text)

    # 1. Hard-block closed Setaweet 6388 & outdated 2016 ARV examples
    if _CLOSED_6388_RE.search(text):
        text = _CLOSED_6388_RE.sub("7711 (EWLA)", text)
        warnings.append(loc["closed_6388"])

    if _OUTDATED_ARV_RE.search(text):
        text = _OUTDATED_ARV_RE.sub(loc["outdated_arv_token"], text)
        warnings.append(loc["outdated_arv_warn"])

    # 2. Scrub any unverified phone number not in verified list or retrieved context
    allowed_phones = _collect_allowed_phones(all_context_chunks, extra_allowed_phones)

    def _phone_guard(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        # Keep short year-like 4-digit tokens (e.g. 2016, 2025, 1995) or allowed phones
        if len(digits) == 4 and (1900 <= int(digits) <= 2100):
            return raw
        if len(digits) == 3 and digits not in {"907", "991", "911", "997", "998", "999"}:
            return raw
        if digits in allowed_phones or raw.strip() in allowed_phones:
            return raw
        return loc["verify_phone"]

    text = _PHONE_TOKEN_RE.sub(_phone_guard, text)
    text = _repair_urls(text, all_context_chunks)

    # 3. Collect T4 caution notes and FR-251 translation review warnings
    for ch in cited_chunks:
        if ch.t4_caution and ch.t4_caution not in warnings:
            warnings.append(ch.t4_caution)
        if ch.translation_status and ch.translation_status != "human_reviewed":
            msg = loc["unreviewed_source"].format(title=ch.title, lang=ch.lang)
            if msg not in warnings:
                warnings.append(msg)

    return text.strip(), warnings


def build_citations(chunks: list[RagChunk]) -> list[RagCitation]:
    """Convert retrieved RagChunk rows into deduplicated FR-041 citation objects."""
    seen: set[str] = set()
    citations: list[RagCitation] = []
    for ch in chunks:
        if ch.chunk_id in seen:
            continue
        seen.add(ch.chunk_id)
        citations.append(
            RagCitation(
                chunk_id=ch.chunk_id,
                source_id=ch.source_id,
                title=ch.title,
                corpus_tier=ch.corpus_tier,
                lang=ch.lang,
                page_hint=ch.page_hint,
                source_url=ch.source_url,
                t4_caution=ch.t4_caution,
                translation_status=ch.translation_status,
            )
        )
    return citations
