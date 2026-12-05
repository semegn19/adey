"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Brand, Bloom } from "@/components/brand";
import { ButtonLink } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Icon } from "@/components/ui/icon";
import { type Language } from "@/lib/i18n";
import { languages } from "@/lib/prototype-content";

interface LandingCopy {
  navFeatures: string;
  navCalendar: string;
  navPreview: string;
  navSignIn: string;
  eyebrow: string;
  heroTitleStart: string;
  heroTitleEm: string;
  heroBody: string;
  heroPrimary: string;
  heroSecondary: string;
  heroMore: string;
  heroNote: string;
  tagOne: string;
  tagTwo: string;
  gardenCaption: string;
  aboutEyebrow: string;
  aboutTitle: string;
  aboutBody: string;
  cardOneTitle: string;
  cardOneBody: string;
  cardOneCap: string;
  cardTwoTitle: string;
  cardTwoBody: string;
  cardTwoCap: string;
  cardThreeTitle: string;
  cardThreeBody: string;
  cardThreeCap: string;
  ctaEyebrow: string;
  ctaTitle: string;
  ctaBody: string;
  ctaButton: string;
  footerText: string;
  footerTeam: string;
  langAria: string;
  brandAria: string;
  navAria: string;
  gardenAria: string;
}

const LANDING_COPY: Record<Language, LandingCopy> = {
  en: {
    navFeatures: "Features",
    navCalendar: "Period calendar",
    navPreview: "Preview app",
    navSignIn: "Sign in",
    eyebrow: "Period & cycle wellness",
    heroTitleStart: "Track your cycle with",
    heroTitleEm: "clarity.",
    heroBody:
      "Log period dates, monitor cramps and mood shifts, and get gentle forecasts for upcoming cycles. Adey is a calm period tracker built to keep you in tune with your monthly rhythm.",
    heroPrimary: "Start tracking",
    heroSecondary: "Open period calendar",
    heroMore: "Explore cycle features",
    heroNote: "Simple daily flow logs, cycle predictions, and PMS reminders.",
    tagOne: "Period & symptom logs",
    tagTwo: "Cycle phase insights",
    gardenCaption: "YOUR CYCLE, YOUR RHYTHM",
    aboutEyebrow: "Built for your monthly rhythm",
    aboutTitle: "Everything your period calendar needs.",
    aboutBody:
      "Follow your cycle stages, understand symptoms, and plan ahead with clean daily notes.",
    cardOneTitle: "Period & flow logging",
    cardOneBody:
      "Record period start and end days, flow levels, cramps, sleep, and mood shifts in just a few taps.",
    cardOneCap: "SIMPLE DAILY CHECK-INS",
    cardTwoTitle: "Cycle length & PMS predictions",
    cardTwoBody:
      "See estimated start dates, average cycle length, and gentle phase reminders before your next period arrives.",
    cardTwoCap: "PLAN AHEAD WITH EASE",
    cardThreeTitle: "Menstrual health articles",
    cardThreeBody:
      "Read clear wellness notes on cycle nutrition, cramp comfort, hormone phases, and everyday self-care.",
    cardThreeCap: "BODY LITERACY & CARE",
    ctaEyebrow: "Private cycle companion",
    ctaTitle: "Start tracking your cycle today.",
    ctaBody: "Open the calendar immediately or create your personal log in under a minute.",
    ctaButton: "Create cycle log",
    footerText: "Period tracking, cycle predictions, and everyday wellbeing.",
    footerTeam: "Built with care by Team Yeha",
    langAria: "Choose language",
    brandAria: "Adey home",
    navAria: "Main navigation",
    gardenAria: "Golden and pink blossoms illustrating monthly rhythm and everyday wellbeing",
  },
  am: {
    navFeatures: "ባህሪያት",
    navCalendar: "የወር አበባ ቀን መቁጠሪያ",
    navPreview: "ቅድመ እይታ",
    navSignIn: "ይግቡ",
    eyebrow: "የወር አበባ እና የዑደት ደህንነት",
    heroTitleStart: "የወር አበባ ዑደትዎን በግልጽ",
    heroTitleEm: "ይከታተሉ።",
    heroBody:
      "የወር አበባ ቀናትን ይመዝግቡ፣ የህመምና የስሜት ለውጦችን ይከታተሉ፣ እና ለሚቀጥለው ዑደትዎ ቀላል ግምት ያግኙ። አደይ የዕለት ተዕለት የዑደት መከታተያ ነው።",
    heroPrimary: "መከታተል ይጀምሩ",
    heroSecondary: "የቀን መቁጠሪያ ክፈት",
    heroMore: "ባህሪያትን ይመልከቱ",
    heroNote: "ቀላል የዕለት ምዝገባ፣ የዑደት ግምት እና የቅድመ-ወር አበባ ማስታወሻዎች።",
    tagOne: "የወር አበባ እና የምልክት ምዝገባ",
    tagTwo: "የዑደት ደረጃ መረጃ",
    gardenCaption: "የእርስዎ ዑደት፣ የእርስዎ ምት",
    aboutEyebrow: "ለወርሃዊ ምትዎ የተዘጋጀ",
    aboutTitle: "የወር አበባ ቀን መቁጠሪያዎ የሚፈልገው ሁሉ።",
    aboutBody: "የዑደትዎን ደረጃዎች ይከታተሉ፣ ምልክቶችን ይረዱ እና በቀላል ማስታወሻዎች አስቀድመው ያቅዱ።",
    cardOneTitle: "የወር አበባ ምዝገባ",
    cardOneBody: "የወር አበባ መጀመሪያ እና መጨረሻ ቀናትን፣ መጠንን፣ ህመምን እና ስሜትን በጥቂት መታዎች ይመዝግቡ።",
    cardOneCap: "ቀላል ዕለታዊ ምዝገባ",
    cardTwoTitle: "የዑደት ርዝመት ግምት",
    cardTwoBody: "ቀጣዩ የወር አበባ ከመድረሱ በፊት የሚገመትበትን ቀን እና አማካይ የዑደት ርዝመት ይመልከቱ።",
    cardTwoCap: "በቀላሉ ያቅዱ",
    cardThreeTitle: "የወር አበባ ጤና መረጃ",
    cardThreeBody: "ስለ አመጋገብ፣ ህመም ማስታገሻ፣ የሆርሞን ለውጦች እና ራስን ስለመንከባከብ ግልጽ ማስታወሻዎችን ያንብቡ።",
    cardThreeCap: "የሰውነት ግንዛቤ",
    ctaEyebrow: "የግል የዑደት ጓደኛ",
    ctaTitle: "ዛሬ ዑደትዎን መከታተል ይጀምሩ።",
    ctaBody: "ቀን መቁጠሪያውን ወዲያውኑ ይክፈቱ ወይም በአንድ ደቂቃ ውስጥ የግል መለያ ይፍጠሩ።",
    ctaButton: "መለያ ይፍጠሩ",
    footerText: "የወር አበባ ክትትል፣ የዑደት ግምት እና የዕለት ተዕለት ደህንነት።",
    footerTeam: "በቲም የሀ በጥንቃቄ የተሰራ",
    langAria: "ቋንቋ ይምረጡ",
    brandAria: "የአደይ መነሻ",
    navAria: "ዋና ማውጫ",
    gardenAria: "ወርሃዊ ምትን እና የዕለት ተዕለት ደህንነትን የሚያሳዩ ወርቃማ እና ሮዝ አበቦች",
  },
  om: {
    navFeatures: "Amaloota",
    navCalendar: "Kalaandarii laguu",
    navPreview: "Ilaalcha duraa",
    navSignIn: "Seeni",
    eyebrow: "Fayyaa laguu fi marsaa",
    heroTitleStart: "Marsaa laguu kee ifaan",
    heroTitleEm: "hordofi.",
    heroBody:
      "Guyyoota laguu galmeessi, dhukkubbii fi jijjiirama miiraa hordofi, tilmaama marsaa itti aanuu argadhu. Adey hordoffii marsaa laguu guyyaa guyyaaf qophaa'edha.",
    heroPrimary: "Hordoffii jalqabi",
    heroSecondary: "Kalaandarii bani",
    heroMore: "Amaloota ilaali",
    heroNote: "Galmee salphaa, tilmaama marsaa fi yaadachiisaa PMS.",
    tagOne: "Galmee laguu fi mallattoo",
    tagTwo: "Hubannoo sadarkaa marsaa",
    gardenCaption: "MARSAA KEE, YAADA KEE",
    aboutEyebrow: "Marsaa ji'aa keetiif kan hojjetame",
    aboutTitle: "Waan kalaandariin laguu kee barbaadu hunda.",
    aboutBody: "Sadarkaa marsaa kee hordofi, mallattoolee hubadhuu dursee qophaa'i.",
    cardOneTitle: "Galmee laguu fi dhangala'aa",
    cardOneBody: "Guyyaa jalqabaa fi xumuraa, hamma dhiigaa, dhukkubbii fi miira kee salphaatti galmeessi.",
    cardOneCap: "GALMEE SALPHAA",
    cardTwoTitle: "Tilmaama marsaa laguu",
    cardTwoBody: "Guyyaa laguun itti aanu eegaluu fi dheerina marsaa giddugaleessaa argi.",
    cardTwoCap: "DURSA QOPHAA'I",
    cardThreeTitle: "Barreeffama fayyaa laguu",
    cardThreeBody: "Waa'ee nyaataa, boqonnaa fi kunuunsa ofii barreeffamoota ifaa dubbisi.",
    cardThreeCap: "HUBANNOO QAAMAA",
    ctaEyebrow: "Michuu marsaa dhuunfaa",
    ctaTitle: "Har'a marsaa kee hordofuu jalqabi.",
    ctaBody: "Kalaandarii ammuma bani ykn daqiiqaa tokko gadi keessatti galmee dhuunfaa uumi.",
    ctaButton: "Galmee uumi",
    footerText: "Hordoffii laguu, tilmaama marsaa fi fayyaa guyyaa guyyaa.",
    footerTeam: "Team Yeha irraa of eeggannoodhaan",
    langAria: "Afaan filadhu",
    brandAria: "Mana Adey",
    navAria: "Qajeelfama ijoo",
    gardenAria: "Daraaraa warqee fi diimaa marsaa ji'aa fi fayyaa guyyaa guyyaa agarsiisu",
  },
  ti: {
    navFeatures: "ባህርያት",
    navCalendar: "ዓውደ-ኣዋርሕ ጽግያት",
    navPreview: "ቅድመ-ትርኢት",
    navSignIn: "እተው",
    eyebrow: "ጥዕና ጽግያትን ዑደትን",
    heroTitleStart: "ዑደት ጽግያትኪ ብንጹር",
    heroTitleEm: "ተኸታተሊ።",
    heroBody:
      "መዓልታት ጽግያት መዝግቢ፣ ቃንዛን ለውጢ ስምዒትን ተኸታተሊ፣ ከምኡ'ውን ቀጻሊ ዑደትኪ ብቐሊሉ ተገምጊ። ኣደይ ንመዓልታዊ ዑደት ዝተዳለወ እዩ።",
    heroPrimary: "ምክትታል ጀምሪ",
    heroSecondary: "ዓውደ-ኣዋርሕ ክፈቲ",
    heroMore: "ባህርያት ርኣዪ",
    heroNote: "ቀሊል መዓልታዊ ምዝገባ፣ ግምት ዑደትን መዘኻኸሪታትን።",
    tagOne: "ምዝገባ ጽግያትን ምልክታትን",
    tagTwo: "ሓበሬታ ደረጃ ዑደት",
    gardenCaption: "ዑደትኪ፣ መስርሕኪ",
    aboutEyebrow: "ንወርሓዊ ዑደትኪ ዝተዳለወ",
    aboutTitle: "ዓውደ-ኣዋርሕ ጽግያትኪ ዘድልዮ ኩሉ።",
    aboutBody: "ደረጃታት ዑደትኪ ተኸታተሊ፣ ምልክታት ተረዲእኪ ኣቐዲምኪ ተዳለዊ።",
    cardOneTitle: "ምዝገባ ጽግያት",
    cardOneBody: "መጀመርታን መወዳእታን መዓልታት፣ መጠን ፍሰት፣ ቃንዛን ድቃስን ብቐሊሉ መዝግቢ።",
    cardOneCap: "ቀሊል ምዝገባ",
    cardTwoTitle: "ግምት ንውሓት ዑደት",
    cardTwoBody: "ቀጻሊ ጽግያት መዓስ ከም ዝመጽእን ማእከላይ ንውሓት ዑደትን ርኣዪ።",
    cardTwoCap: "ኣቐዲምኪ ተዳለዊ",
    cardThreeTitle: "ጽሑፋት ጥዕና ጽግያት",
    cardThreeBody: "ብዛዕባ ኣመጋግባ፣ ምቅላል ቃንዛን ክንክን ነብስን ንጹራት መዘኻኸሪታት ኣንብቢ።",
    cardThreeCap: "ግንዛበ ጥዕና",
    ctaEyebrow: "ብሕታዊ መጻምድቲ ዑደት",
    ctaTitle: "ሎሚ ዑደትኪ ምክትታል ጀምሪ።",
    ctaBody: "ዓውደ-ኣዋርሕ ብቐጥታ ክፈቲ ወይ ኣብ ትሕቲ ሓደ ደቒቕ መዝገብኪ ፍጠሪ።",
    ctaButton: "መዝገብ ፍጠሪ",
    footerText: "ምክትታል ጽግያት፣ ግምት ዑደትን መዓልታዊ ጥዕናን።",
    footerTeam: "ብTeam Yeha ብጥንቃቐ ዝተሰርሐ",
    langAria: "ቋንቋ ምረጺ",
    brandAria: "መእተዊ ኣደይ",
    navAria: "ቀንዲ መወከሲ",
    gardenAria: "ወርሓዊ መስርሕን መዓልታዊ ጥዕናን ዘርእዩ ወርቃውን ሮዝን ዕምባባታት",
  },
  so: {
    navFeatures: "Astaamaha",
    navCalendar: "Kalandarka caadada",
    navPreview: "Horudhac",
    navSignIn: "Soo gal",
    eyebrow: "Caafimaadka caadada & wareegga",
    heroTitleStart: "Si cad ula soco",
    heroTitleEm: "wareeggaaga.",
    heroBody:
      "Qor maalmaha caadada, la soco xanuunka iyo isbeddelka dareenka, oo hel saadaal fudud oo ku saabsan wareegga soo socda.",
    heroPrimary: "Bilow la socoshada",
    heroSecondary: "Fur kalandarka",
    heroMore: "Eeg astaamaha",
    heroNote: "Diiwaangelin maalinle ah oo fudud iyo xasuusin PMS.",
    tagOne: "Diiwaanka caadada & calaamadaha",
    tagTwo: "Fahamka wareegga",
    gardenCaption: "WAREEGGAAGA, QAABKAAGA",
    aboutEyebrow: "Loogu talagalay wareeggaaga bisha",
    aboutTitle: "Wax kasta oo kalandarka caadadu u baahan yahay.",
    aboutBody: "La soco marxaladaha wareeggaaga, faham calaamadaha, una diyaargarow horay.",
    cardOneTitle: "Diiwaangelinta caadada",
    cardOneBody: "Si degdeg ah u diiwaangeli bilowga, dhammaadka, qulqulka, xanuunka, iyo hurdada.",
    cardOneCap: "HUBIN MAALINLE AH",
    cardTwoTitle: "Saadaasha dhererka wareegga",
    cardTwoBody: "Arag taariikhaha la filayo iyo celceliska dhererka wareegga ka hor intaan caadadu bilaaban.",
    cardTwoCap: "HORAY U DIYAARGAROW",
    cardThreeTitle: "Maqaallo caafimaadka caadada",
    cardThreeBody: "Akhri talooyin cad oo ku saabsan nafaqada, nasashada, iyo daryeelka nafta.",
    cardThreeCap: "CILMI & DARYEEL",
    ctaEyebrow: "Saaxiibka gaarka ah ee wareegga",
    ctaTitle: "Bilow la socoshada maanta.",
    ctaBody: "Hadda fur kalandarka ama samayso akoon gaar ah wax ka yar hal daqiiqo.",
    ctaButton: "Samayso akoon",
    footerText: "La socoshada caadada, saadaasha wareegga, iyo fayoobaanta.",
    footerTeam: "Waxaa si taxaddar leh u dhisay Team Yeha",
    langAria: "Dooro luqadda",
    brandAria: "Hoyga Adey",
    navAria: "Hagaha weyn",
    gardenAria: "Ubaxyo dahabi ah iyo kuwa casaan ah oo muujinaya wareegga bisha iyo fayoobaanta",
  },
};

function persistLanguageCookie(code: Language) {
  document.cookie = `adey_language=${code}; Path=/; SameSite=Lax; Max-Age=31536000${location.protocol === "https:" ? "; Secure" : ""}`;
  window.dispatchEvent(new Event("adey:language"));
}

export function PublicLanding({
  initialLanguage,
  showPreview,
}: {
  initialLanguage: Language;
  showPreview: boolean;
}) {
  const [lang, setLang] = useState<Language>(initialLanguage);
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const t = LANDING_COPY[lang] ?? LANDING_COPY.en;

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  useEffect(() => {
    if (!menuOpen) return;
    const onPointerDown = (e: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(e.target as Node)) {
        setMenuOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [menuOpen]);

  function selectLanguage(code: Language) {
    setLang(code);
    setMenuOpen(false);
    persistLanguageCookie(code);
  }

  return (
    <>
      <header className="site-header">
        <Brand label={t.brandAria} />
        <nav aria-label={t.navAria}>
          {showPreview && (
            <ButtonLink href="/dashboard" variant="secondary">
              {t.navPreview}
            </ButtonLink>
          )}
          <Link href="#about" className="nav-about">
            {t.navFeatures}
          </Link>
          <ButtonLink href="/calendar" variant="secondary">
            {t.navCalendar}
          </ButtonLink>
          <div className="header-lang-menu" ref={menuRef}>
            <button
              type="button"
              className="header-lang-btn"
              aria-label={t.langAria}
              aria-haspopup="listbox"
              aria-expanded={menuOpen}
              onClick={() => setMenuOpen((o) => !o)}
            >
              <span>{lang.toUpperCase()}</span>
              <span aria-hidden="true">▾</span>
            </button>
            {menuOpen && (
              <div
                className="header-lang-dropdown"
                role="listbox"
                aria-label={t.langAria}
              >
                {languages.map((entry) => {
                  const code = entry.code as Language;
                  const selected = lang === code;
                  return (
                    <button
                      key={entry.code}
                      type="button"
                      role="option"
                      aria-selected={selected}
                      className={`header-lang-option ${selected ? "selected" : ""}`}
                      onClick={() => selectLanguage(code)}
                    >
                      <span className="header-lang-code">{entry.code.toUpperCase()}</span>
                      <span>{entry.name}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>
          <ButtonLink href="/signin" variant="secondary">
            {t.navSignIn} <Icon name="arrow" />
          </ButtonLink>
        </nav>
      </header>
      <main id="main-content">
        <section className="hero page-width" aria-labelledby="hero-title">
          <div className="hero-copy">
            <span className="eyebrow">
              <span className="little-flower" aria-hidden="true">
                ✳
              </span>{" "}
              {t.eyebrow}
            </span>
            <h1 id="hero-title">
              {t.heroTitleStart} <em>{t.heroTitleEm}</em>
            </h1>
            <p>{t.heroBody}</p>
            <div className="hero-actions">
              <ButtonLink href="/signup">
                {t.heroPrimary} <Icon name="arrow" />
              </ButtonLink>
              <ButtonLink href="/calendar" variant="secondary">
                {t.heroSecondary}
              </ButtonLink>
              <Link className="text-link" href="#about">
                {t.heroMore}
              </Link>
            </div>
            <p className="hero-note">{t.heroNote}</p>
          </div>
          <div
            className="garden"
            role="img"
            aria-label={t.gardenAria}
          >
            <div className="garden-orbit" />
            <div className="garden-stem stem-one" />
            <div className="garden-stem stem-two" />
            <div className="garden-leaf leaf-one" />
            <div className="garden-leaf leaf-two" />
            <div className="garden-leaf leaf-three" />
            <Bloom className="garden-gold" />
            <Bloom className="garden-pink" />
            <span className="garden-tag tag-one">
              <Icon name="heart" /> {t.tagOne}
            </span>
            <span className="garden-tag tag-two">
              <Icon name="leaf" /> {t.tagTwo}
            </span>
            <span className="garden-caption">{t.gardenCaption}</span>
          </div>
        </section>

        <section className="about-section page-width" id="about" aria-labelledby="about-title">
          <div className="section-heading">
            <div>
              <span className="eyebrow">{t.aboutEyebrow}</span>
              <h2 id="about-title">{t.aboutTitle}</h2>
            </div>
            <p>{t.aboutBody}</p>
          </div>
          <div className="feature-grid">
            <Card className="feature-card feature-rose">
              <span className="feature-icon">
                <Icon name="heart" />
              </span>
              <h3>{t.cardOneTitle}</h3>
              <p>{t.cardOneBody}</p>
              <span className="feature-caption">{t.cardOneCap}</span>
            </Card>
            <Card className="feature-card feature-sage">
              <span className="feature-icon">
                <Icon name="leaf" />
              </span>
              <h3>{t.cardTwoTitle}</h3>
              <p>{t.cardTwoBody}</p>
              <span className="feature-caption">{t.cardTwoCap}</span>
            </Card>
            <Card className="feature-card feature-gold">
              <span className="feature-icon">
                <Icon name="book" />
              </span>
              <h3>{t.cardThreeTitle}</h3>
              <p>{t.cardThreeBody}</p>
              <span className="feature-caption">{t.cardThreeCap}</span>
            </Card>
          </div>
        </section>

        <section className="invitation page-width">
          <Bloom />
          <div>
            <span className="eyebrow">{t.ctaEyebrow}</span>
            <h2>{t.ctaTitle}</h2>
            <p>{t.ctaBody}</p>
          </div>
          <ButtonLink href="/signup">
            {t.ctaButton} <Icon name="arrow" />
          </ButtonLink>
        </section>
      </main>
      <footer className="site-footer page-width">
        <Brand label={t.brandAria} />
        <p>{t.footerText}</p>
        <span>{t.footerTeam}</span>
      </footer>
    </>
  );
}
