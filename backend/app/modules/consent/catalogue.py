"""Consent purpose catalogue (FR-151, FR-156) with 5-language support."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class ConsentPurposeSpec:
    """Definition of a single unbundled optional consent purpose."""

    purpose: str
    title: str
    description: str
    policy_version: str
    retention_on_withdrawal: str
    title_i18n: dict[str, str] = field(default_factory=dict)
    description_i18n: dict[str, str] = field(default_factory=dict)
    retention_i18n: dict[str, str] = field(default_factory=dict)

    def localized_title(self, lang: str = "en") -> str:
        return self.title_i18n.get(lang) or self.title

    def localized_description(self, lang: str = "en") -> str:
        return self.description_i18n.get(lang) or self.description

    def localized_retention(self, lang: str = "en") -> str:
        return self.retention_i18n.get(lang) or self.retention_on_withdrawal


CONSENT_CATALOGUE: dict[str, ConsentPurposeSpec] = {
    "location_discovery": ConsentPurposeSpec(
        purpose="location_discovery",
        title="Nearby Service Discovery Location",
        title_i18n={
            "en": "Nearby Service Discovery Location",
            "am": "በአቅራቢያ ያሉ አገልግሎቶችን መፈለጊያ ቦታ",
            "om": "Bakka Tajaajila Dhiyoo Barbaaduu",
            "ti": "ኣብ ቀረባ ዘለዉ ኣገልግሎታት መናደዪ ቦታ",
            "so": "Goobta Raadinta Adeegyada Dhow",
        },
        description=(
            "Use your current device coordinates temporarily to sort support listings by distance. "
            "Not stored as location history."
        ),
        description_i18n={
            "en": (
                "Use your current device coordinates temporarily to sort support listings by "
                "distance. Not stored as location history."
            ),
            "am": (
                "የድጋፍ ዝርዝሮችን በርቀት ለመደርደር የመሣሪያዎን የአሁኑን ቦታ ለጊዜው ይጠቀማል። "
                "እንደ የቦታ ታሪክ አይቀመጥም።"
            ),
            "om": (
                "Tarree deeggarsaa fageenyaan tartiibessuuf koordineetii meeshaa kee ammaa "
                "yeroof fayyadama. Akka seenaa bakkaatti hin kuufamu."
            ),
            "ti": (
                "ዝርዝር ደገፋት ብርሕቀት ንምስራዕ ናይ መሳርሒኺ ናይ ሕዚ ቦታ ንግዚኡ ይጥቀም። "
                "ከም ታሪኽ ቦታ ኣይዕቀብን።"
            ),
            "so": (
                "Si ku meel gaar ah u isticmaal goobta qalabkaaga si liiska taageerada loogu "
                "kala saaro fogaanta. Looma kaydiyo sidii taariikh goobeed."
            ),
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "No coordinates are retained; future nearby queries will require region selection."
        ),
        retention_i18n={
            "en": (
                "No coordinates are retained; future nearby queries will require region selection."
            ),
            "am": "ምንም የቦታ መረጃ አይቀመጥም፤ ለወደፊት በአቅራቢያ ፍለጋዎች ክልል መምረጥ ያስፈልጋል።",
            "om": "Koordineetiin kamiyyuu hin kuufamu; barbaacha fuulduraatiif naannoo filachuun barbaachisa.",
            "ti": "ዝኾነ ሓበሬታ ቦታ ኣይዕቀብን፤ ንቀጻሊ ድሌት ክልል ምምራጽ የድሊ።",
            "so": "Wax xog goobeed ah lama hayo; raadinta mustaqbalka waxay u baahan doontaa doorashada gobolka.",
        },
    ),
    "live_location_sharing": ConsentPurposeSpec(
        purpose="live_location_sharing",
        title="Live Location Sharing",
        title_i18n={
            "en": "Live Location Sharing",
            "am": "የቀጥታ ቦታ ማጋራት",
            "om": "Qoodinsa Bakka Kallattii",
            "ti": "ቀጥታ ምክፋል ቦታ",
            "so": "Wadaagga Goobta Tooska ah",
        },
        description=(
            "Share your live location only with recipients you explicitly choose for a "
            "time-bounded session."
        ),
        description_i18n={
            "en": (
                "Share your live location only with recipients you explicitly choose for a "
                "time-bounded session."
            ),
            "am": "በግልጽ ከመረጧቸው ተቀባዮች ጋር ብቻ ለተወሰነ ጊዜ የቀጥታ ቦታዎን ያጋሩ።",
            "om": "Bakka kee kallattii namoota ifatti filatte qofaaf yeroo murtaa’eef qoodi.",
            "ti": "ብንጹር ምስ ዝመረጽክዮም ተቐበልቲ ጥራይ ንዝተወሰነ ግዜ ቀጥታ ቦታኺ ኣካፍሊ።",
            "so": "La wadaag goobtaada tooska ah dadka aad si cad u dooratay oo keliya muddo xaddidan.",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "Active sharing stops immediately and recipients lose access to updates."
        ),
        retention_i18n={
            "en": "Active sharing stops immediately and recipients lose access to updates.",
            "am": "ንቁ ማጋራት ወዲያውኑ ይቆማል እና ተቀባዮች መረጃ ማግኘታቸውን ያቆማሉ።",
            "om": "Qoodinsi hojii irra jiru battalumatti dhaabbata; fudhattoonnis argachuu dhaabu.",
            "ti": "ንጡፍ ምክፋል ብቕልጡፍ ደው ይብል፤ ተቐበልቲ ድማ ሓድሽ ሓበሬታ ምርካብ የቋርጹ።",
            "so": "Wadaagga firfircoon isla markiiba wuu joogsadaa dadka kalena way waayaan helitaanka.",
        },
    ),
    "sos_audio_recording": ConsentPurposeSpec(
        purpose="sos_audio_recording",
        title="SOS Audio Recording",
        title_i18n={
            "en": "SOS Audio Recording",
            "am": "የSOS ድምፅ ቀረጻ",
            "om": "Waraabbii Sagalee SOS",
            "ti": "ምቕራጽ ድምጺ SOS",
            "so": "Duubista Codka SOS",
        },
        description="Capture and encrypt audio during an active SOS emergency alert.",
        description_i18n={
            "en": "Capture and encrypt audio during an active SOS emergency alert.",
            "am": "በንቁ የSOS የአደጋ ጊዜ ማንቂያ ወቅት ድምፅን ይቀርጻል እና ያመስጥራል።",
            "om": "Yeroo beeksisa hatattamaa SOS hojii irra jirutti sagalee waraabee icciitiin eega.",
            "ti": "ኣብ እዋን ንጡፍ ህጹጽ ምልክት SOS ድምጺ ይቐርጽን የመስጥርን።",
            "so": "Duub oo qarsoodi ka dhig codka inta lagu jiro digniinta degdegga ah ee SOS.",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "Future SOS alerts will not record audio; existing clips can be deleted by you."
        ),
        retention_i18n={
            "en": "Future SOS alerts will not record audio; existing clips can be deleted by you.",
            "am": "የወደፊት የSOS ማንቂያዎች ድምፅ አይቀርጹም፤ ያሉትን ቅጂዎች እርስዎ መሰረዝ ይችላሉ።",
            "om": "Beeksisni SOS fuulduraa sagalee hin waraabu; kan jiran ofuma keetii haquu dandeessa.",
            "ti": "ናይ መጻኢ ምልክታት SOS ድምጺ ኣይቀርጹን፤ ዘለዉ ቅዳሓት ብዓልኺ ክትድምስስዮም ትኽእሊ።",
            "so": "Digniinaha SOS ee mustaqbalka cod ma duubi doonaan; kuwa jira adiga ayaa tirtiri kara.",
        },
    ),
    "duress_audio_recording": ConsentPurposeSpec(
        purpose="duress_audio_recording",
        title="Duress Audio Recording",
        title_i18n={
            "en": "Duress Audio Recording",
            "am": "የድብቅ አደጋ (Duress) ድምፅ ቀረጻ",
            "om": "Waraabbii Sagalee Sodaa",
            "ti": "ምቕራጽ ድምጺ ስግኣት",
            "so": "Duubista Codka Halista Qarsoon",
        },
        description="Capture and encrypt audio when a discreet duress trigger is activated.",
        description_i18n={
            "en": "Capture and encrypt audio when a discreet duress trigger is activated.",
            "am": "ስውር የድብቅ አደጋ ማንቂያ ሲነሳ ድምፅን ይቀርጻል እና ያመስጥራል።",
            "om": "Yeroo kakaastuun sodaa dhokataan banamu sagalee waraabee icciitiin eega.",
            "ti": "ስውር መበገሲ ስግኣት ምስ ዝውላዕ ድምጺ ይቐርጽን የመስጥርን።",
            "so": "Duub oo qarsoodi ka dhig codka marka la kiciyo digniinta halista qarsoon.",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "Future duress activations will not record audio; existing clips remain under "
            "your deletion control."
        ),
        retention_i18n={
            "en": (
                "Future duress activations will not record audio; existing clips remain under "
                "your deletion control."
            ),
            "am": "የወደፊት የድብቅ አደጋ ማንቂያዎች ድምፅ አይቀርጹም፤ ያሉትን ቅጂዎች እርስዎ መሰረዝ ይችላሉ።",
            "om": "Kakaastuun sodaa fuulduraa sagalee hin waraabu; kan jiran to’annoo haquu kee jala turu.",
            "ti": "ናይ መጻኢ ስግኣት ምልክታት ድምጺ ኣይቀርጹን፤ ዘለዉ ቅዳሓት ኣብ ትሕቲ ቁጽጽርኪ ይጸንሑ።",
            "so": "Kicinta halista ee mustaqbalka cod ma duubi doonaan; kuwa jira adigaa maamula tirtirkooda.",
        },
    ),
    "incident_diary_audio": ConsentPurposeSpec(
        purpose="incident_diary_audio",
        title="Incident Diary Voice Attachments",
        title_i18n={
            "en": "Incident Diary Voice Attachments",
            "am": "የክስተት ማስታወሻ የድምፅ አባሪዎች",
            "om": "Maxxantuu Sagalee Yaadannoo Taatee",
            "ti": "መላግቦ ድምጺ መዝገብ ፍጻመ",
            "so": "Lifaaqyada Codka ee Diiwaanka Dhacdooyinka",
        },
        description="Store encrypted voice recordings attached to your private incident diary.",
        description_i18n={
            "en": "Store encrypted voice recordings attached to your private incident diary.",
            "am": "ከግል የክስተት ማስታወሻዎ ጋር የተያያዙ የተመሰጠሩ የድምፅ ቅጂዎችን ያስቀምጣል።",
            "om": "Waraabbii sagalee icciitiin eegame kan yaadannoo taatee dhuunfaa keetti maxxane kuusa.",
            "ti": "ምስ ብሕታዊ መዝገብ ፍጻመኺ ዝተላገቡ ምስጢራዊ ቅዳሓት ድምጺ የዕቅብ።",
            "so": "Kaydi duubista codka qarsoon ee ku lifaaqan diiwaankaaga dhacdooyinka gaarka ah.",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "New voice attachments are blocked; existing diary entries remain private until "
            "you delete them."
        ),
        retention_i18n={
            "en": (
                "New voice attachments are blocked; existing diary entries remain private until "
                "you delete them."
            ),
            "am": "አዲስ የድምፅ አባሪዎች ይታገዳሉ፤ ያሉት የማስታወሻ ግቤቶች እስኪሰርዟቸው ድረስ በሚስጥር ይቆያሉ።",
            "om": "Maxxantuun sagalee haaraan ni dhorkama; galmeewwan jiran hanga haqtutti icciitiin turu.",
            "ti": "ሓደስቲ መላግቦታት ድምጺ ይኽልከሉ፤ ዘለዉ ምዝገባታት ክሳብ እትድምስስዮም ብምስጢር ይጸንሑ።",
            "so": "Lifaaqyada codka ee cusub waa la xannibaa; qoraallada jira way qarsoonaadaan ilaa aad tirtirto.",
        },
    ),
    "trusted_contact_sharing": ConsentPurposeSpec(
        purpose="trusted_contact_sharing",
        title="Trusted Contact Notifications",
        title_i18n={
            "en": "Trusted Contact Notifications",
            "am": "ለሚታመኑ ሰዎች ማሳወቂያዎች",
            "om": "Beeksisa Namoota Amanamoo",
            "ti": "ምልክታታት እሙናት ሰባት",
            "so": "Ogeysiisyada Dadka la Aamini Karo",
        },
        description="Allow sending discreet status or emergency updates to your trusted contacts.",
        description_i18n={
            "en": "Allow sending discreet status or emergency updates to your trusted contacts.",
            "am": "ለሚታመኑ ሰዎችዎ ስውር የሁኔታ ወይም የአደጋ ጊዜ መረጃዎችን መላክ ይፈቅዳል።",
            "om": "Odeeffannoo haalaa ykn balaa dhokataan namoota amanamoo keetti erguu eeyyama.",
            "ti": "ንእሙናት ሰባትኪ ስውር ሓበሬታ ኩነታት ወይ ህጹጽ ሓደጋ ምልኣኽ ይፈቅድ።",
            "so": "Oggolow in xaalad qarsoon ama cusboonaysiinta degdegga ah loo diro dadkaaga la aamini karo.",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "No further notifications will be sent to your designated contacts."
        ),
        retention_i18n={
            "en": "No further notifications will be sent to your designated contacts.",
            "am": "ለተመረጡት ሰዎች ተጨማሪ ማሳወቂያዎች አይላኩም።",
            "om": "Beeksisni dabalataa namoota filatametti hin ergamu.",
            "ti": "ናብ ዝተመደቡ ሰባት ተወሳኺ ምልክታታት ኣይልኣኹን።",
            "so": "Wax ogeysiis ah oo dambe looma diri doono dadkaaga aad dooratay.",
        },
    ),
    "self_assessment_save": ConsentPurposeSpec(
        purpose="self_assessment_save",
        title="Save Self-Assessment Reflections",
        title_i18n={
            "en": "Save Self-Assessment Reflections",
            "am": "የራስ ግምገማ ሀሳቦችን አስቀምጥ",
            "om": "Yaada Of-Madaallii Olkaa’i",
            "ti": "ምስትንታን ርእሰ-ግምገማ ዓቅቢ",
            "so": "Kaydi Milicsiga Is-Qiimeynta",
        },
        description=(
            "Optionally save your self-assessment checklist responses to your account "
            "(stateless by default)."
        ),
        description_i18n={
            "en": (
                "Optionally save your self-assessment checklist responses to your account "
                "(stateless by default)."
            ),
            "am": "በአማራጭ የራስ ግምገማ መልሶችዎን በመለያዎ ውስጥ ያስቀምጡ (በነባሪነት አይቀመጥም)።",
            "om": "Filannoodhaan deebii of-madaallii kee akkaawuntii keetti olkaa’i (durtii hin kuufamu).",
            "ti": "ብኣማራጺ መልስታት ርእሰ-ግምገማኺ ኣብ መለያኺ ዓቅቢ (ብልሙድ ኣይዕቀብን)።",
            "so": "Ikhtiyaari u kaydi jawaabahaaga is-qiimeynta akoonkaaga (lama kaydiyo sida caadiga ah).",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "Future self-assessments will run statelessly without saving responses."
        ),
        retention_i18n={
            "en": "Future self-assessments will run statelessly without saving responses.",
            "am": "የወደፊት የራስ ግምገማዎች መልሶችን ሳያስቀምጡ ይሠራሉ።",
            "om": "Of-madaalliin fuulduraa deebii osoo hin kuusin hojjeta.",
            "ti": "ናይ መጻኢ ርእሰ-ግምገማታት መልስታት ከይዓቀቡ ይሰርሑ።",
            "so": "Is-qiimeynta mustaqbalku waxay shaqayn doontaa iyadoon la kaydin jawaabaha.",
        },
    ),
    "aggregate_analytics": ConsentPurposeSpec(
        purpose="aggregate_analytics",
        title="Anonymous Aggregate Statistics",
        title_i18n={
            "en": "Anonymous Aggregate Statistics",
            "am": "ስም-አልባ ድምር ስታቲስቲክስ",
            "om": "Istaatistiksii Waliigalaa Maqaa Malee",
            "ti": "ስም-ኣልቦ ሓፈሻዊ ስታቲስቲክስ",
            "so": "Tirakoobka Guud ee Qarsoon",
        },
        description=(
            "Include non-identifying, threshold-suppressed category counts in policymaker reports."
        ),
        description_i18n={
            "en": (
                "Include non-identifying, threshold-suppressed category counts in policymaker "
                "reports."
            ),
            "am": "ማንነትን የማይገልጹ የምድብ ቆጠራዎችን በፖሊሲ አውጪ ሪፖርቶች ውስጥ ያካትታል።",
            "om": "Lakkoofsa gosa eenyummaa hin ibsine gabaasa imaammataa keessatti dabala.",
            "ti": "መንነት ዘይገልጹ ቁጽርታት ምድብ ኣብ ጸብጻባት ፖሊሲ የካትት።",
            "so": "Ku dar tirada qaybaha aan aqoonsiga lahayn warbixinnada siyaasad-dejiyeyaasha.",
        },
        policy_version="2026-11-v1",
        retention_on_withdrawal=(
            "Your future activity will be excluded from aggregate report counts; previously "
            "published non-identifying totals remain aggregate."
        ),
        retention_i18n={
            "en": (
                "Your future activity will be excluded from aggregate report counts; previously "
                "published non-identifying totals remain aggregate."
            ),
            "am": "የወደፊት እንቅስቃሴዎ ከድምር ሪፖርት ቆጠራዎች ይወጣል፤ ቀደም ሲል የታተሙ ማንነት-አልባ ድምሮች እንደተጠበቁ ይቆያሉ።",
            "om": "Sochiin kee fuulduraa lakkoofsa gabaasaa keessaa haqama; ida’amni duraanii maqaa malee tura.",
            "ti": "ናይ መጻኢ ንጥፈትኪ ካብ ሓፈሻዊ ጸብጻብ ይወጽእ፤ ቅድሚ ሕዚ ዝተሓተሙ ድምራት ስም-ኣልቦ ኮይኖም ይጸንሑ።",
            "so": "Dhaqdhaqaaqaaga mustaqbalka waa laga saarayaa tirada warbixinta; wadarta hore ee aan aqoonsiga lahayn way sii jirtaa.",
        },
    ),
    "nearby_sos_broadcast": ConsentPurposeSpec(
        purpose="nearby_sos_broadcast",
        title="Nearby Community Responder SOS Broadcast",
        title_i18n={
            "en": "Nearby Community Responder SOS Broadcast",
            "am": "በአቅራቢያ ላሉ የማህበረሰብ ምላሽ ሰጪዎች የSOS ስርጭት",
            "om": "Tamsaasa SOS Deebii Kennitoota Hawaasaa Dhiyoo",
            "ti": "ናብ ቀረባ ዘለዉ መላስቲ ማሕበረሰብ ምዝርጋሕ SOS",
            "so": "Baahinta SOS ee Caawiyeyaasha Bulshada ee Dhow",
        },
        description=(
            "When triggering an SOS (never duress), automatically notify up to 5 eligible, "
            "opted-in nearby community responders using a coarse area grid and approximate "
            "distance. Your pseudonymous handle is only shown to responders who acknowledge."
        ),
        description_i18n={
            "en": (
                "When triggering an SOS (never duress), automatically notify up to 5 eligible, "
                "opted-in nearby community responders using a coarse area grid and approximate "
                "distance. Your pseudonymous handle is only shown to responders who acknowledge."
            ),
            "am": (
                "SOS ሲነሳ (ድብቅ አደጋ በፍጹም አይደለም) እስከ 5 የሚደርሱ ብቁና ፈቃደኛ በአቅራቢያ ያሉ "
                "የማህበረሰብ ምላሽ ሰጪዎችን በግምታዊ አካባቢ ያሳውቃል። የብዕር ስምዎ የሚታየው ምላሽ ለሰጡ ብቻ ነው።"
            ),
            "om": (
                "Yeroo SOS kakaafamu (sodaa dhokataa hin dabalatu), deebii kennitoota hawaasaa "
                "dhiyoo hayyama qaban hanga 5tti fageenya tilmaamaatiin beeksisa. Maqaan dhokataan "
                "kee warra deebii kennan qofaaf mul’ata."
            ),
            "ti": (
                "SOS ምስ ዝውላዕ (ምስጢራዊ ስግኣት ኣይኮነን) ክሳብ 5 ብቑዓትን ፍቓደኛታትን ኣብ ቀረባ ዘለዉ "
                "መላስቲ ማሕበረሰብ ብግምታዊ ርሕቀት የፍልጥ። ምስጢራዊ ስምኪ ነቶም ዝተቐበሉ ጥራይ ይረአ።"
            ),
            "so": (
                "Marka SOS la kiciyo (ma aha halista qarsoon), waxay si toos ah u wargelisaa ilaa 5 "
                "caawiye bulsho oo u qalma oo dhow iyadoo la adeegsanayo fogaan qiyaas ah. Magacaaga "
                "qarsoon waxaa loo muujiyaa kuwa aqoonsada keliya."
            ),
        },
        policy_version="2026-12-v1",
        retention_on_withdrawal=(
            "Nearby SOS broadcasts stop immediately and any temporary alert anchor coordinates "
            "are deleted."
        ),
        retention_i18n={
            "en": (
                "Nearby SOS broadcasts stop immediately and any temporary alert anchor coordinates "
                "are deleted."
            ),
            "am": "በአቅራቢያ ያሉ የSOS ስርጭቶች ወዲያውኑ ይቆማሉ እና ጊዜያዊ የቦታ መረጃዎች ይሰረዛሉ።",
            "om": "Tamsaasni SOS dhiyoo battalumatti dhaabbata; koordineetiin yeroos ni haqama.",
            "ti": "ኣብ ቀረባ ዝግበር ምዝርጋሕ SOS ብቕልጡፍ ደው ይብል፤ ግዜያዊ ሓበሬታ ቦታ ድማ ይድምሰስ።",
            "so": "Baahinta SOS ee dhow isla markiiba way joogsataa goobaha ku meel gaarka ahna waa la tirtiraa.",
        },
    ),
    "nearby_sos_responder": ConsentPurposeSpec(
        purpose="nearby_sos_responder",
        title="Opt-In Nearby SOS Community Responder",
        title_i18n={
            "en": "Opt-In Nearby SOS Community Responder",
            "am": "በአቅራቢያ ላለ SOS የማህበረሰብ ምላሽ ሰጪ ተሳትፎ",
            "om": "Hirmaannaa Deebii Kennaa SOS Hawaasaa Dhiyoo",
            "ti": "ፍቓደኛ መላሲ ማሕበረሰብ SOS ቀረባ",
            "so": "Ka Qaybqaadashada Caawiyaha Bulshada ee SOS Dhow",
        },
        description=(
            "Store temporary, coarse grid-rounded presence coordinates (max 30 minutes per "
            "check-in) to receive nearby SOS alerts. Voluntary only—never an obligation to "
            "intervene physically; optionally share live approach distance if you agree on respond."
        ),
        description_i18n={
            "en": (
                "Store temporary, coarse grid-rounded presence coordinates (max 30 minutes per "
                "check-in) to receive nearby SOS alerts. Voluntary only—never an obligation to "
                "intervene physically; optionally share live approach distance if you agree on respond."
            ),
            "am": (
                "በአቅራቢያ ያሉ የSOS ማንቂያዎችን ለመቀበል ጊዜያዊ እና ግምታዊ የቦታ መረጃን (ቢበዛ ለ30 ደቂቃ) "
                "ያስቀምጣል። በፈቃደኝነት ብቻ — በአካል ጣልቃ የመግባት ግዴታ የለበትም።"
            ),
            "om": (
                "Beeksisa SOS dhiyoo argachuuf koordineetii tilmaamaa yeroof (ol’aanaan daqiiqaa 30) "
                "kuusa. Fedhiidhaan qofa — dirqamni qaamaan gidduu seenuu hin jiru."
            ),
            "ti": (
                "ኣብ ቀረባ ዘለዉ ምልክታት SOS ንምቕባል ግዜያውን ግምታውን ሓበሬታ ቦታ (ዝበዝሐ 30 ደቒቕ) "
                "የዕቅብ። ብፍቓደኝነት ጥራይ — ብኣካል ናይ ምእታው ግዴታ የብሉን።"
            ),
            "so": (
                "Kaydi goob qiyaas ah oo ku meel gaar ah (ugu badnaan 30 daqiiqo) si aad u hesho "
                "digniinaha SOS ee dhow. Waa ikhtiyaari keliya — ma jirto waajibaad faragelin jireed ah."
            ),
        },
        policy_version="2026-12-v1",
        retention_on_withdrawal=(
            "Responder availability stops immediately and stored presence coordinates are deleted."
        ),
        retention_i18n={
            "en": (
                "Responder availability stops immediately and stored presence coordinates are "
                "deleted."
            ),
            "am": "የምላሽ ሰጪነት ዝግጁነት ወዲያውኑ ይቆማል እና የተቀመጡ የቦታ መረጃዎች ይሰረዛሉ።",
            "om": "Qophiin deebii kennaa battalumatti dhaabbata; koordineetiin kuufames ni haqama.",
            "ti": "ድልውነት መላሲ ብቕልጡፍ ደው ይብል፤ ዝተዓቀበ ሓበሬታ ቦታ ድማ ይድምሰስ።",
            "so": "Diyaar-ahaanshaha caawiyaha isla markiiba wuu joogsadaa xogta goobta la kaydiyeyna waa la tirtiraa.",
        },
    ),
}
