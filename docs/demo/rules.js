// Rule-based detection and placeholder replacement for the browser demo.
// A port of placeholder_bridge.marking (patterns, names, addresses, find_all without a model)
// and placeholder_bridge.briefing.pseudonymize. Runs locally and sends nothing.
// scripts/demo_parity.py checks it against the Python rules and writes parity.json.
// Differences to Python: \d matches ASCII digits only, and positions count UTF-16 code units.
(function (root) {
  "use strict";

  // Python's \w (Unicode letters, digits, underscore), its negation and [^\W\d_].
  const W = "[\\p{L}\\p{N}_]";
  const W_IN = "\\p{L}\\p{N}_"; // for use inside a character class
  const LETTER = "[\\p{L}\\p{Nl}\\p{No}]";
  const re = (source, flags = "") => new RegExp(source, "u" + flags);
  const escape = (s) => s.replace(/[.*+?^${}()|[\]\\\/]/g, "\\$&");

  const finding = (kind, start, end, value, certain = true) => ({ kind, start, end, value, certain });

  function* matches(regex, text) {
    const g = new RegExp(regex.source, regex.flags.includes("g") ? regex.flags : regex.flags + "g");
    for (const m of text.matchAll(g)) yield m;
  }

  // ---------- patterns ----------

  function isValidIban(compact) {
    if (compact.length < 15 || compact.length > 34 || !/^[A-Za-z0-9]+$/.test(compact)) return false;
    const rearranged = compact.slice(4) + compact.slice(0, 4);
    let rest = 0;
    for (const c of rearranged) {
      for (const d of String(parseInt(c, 36))) rest = (rest * 10 + Number(d)) % 97;
    }
    return rest === 1;
  }

  function validatePhone(value) {
    if (value.includes("/")) {
      const tail = value.slice(value.lastIndexOf("/") + 1).replace(/ /g, "");
      if (/^(?:19|20)\d\d$/.test(tail)) return false;
    }
    const digits = [...value.replace(/\(0\)/g, "")].filter((c) => /[0-9]/.test(c)).length;
    return digits >= 8 && digits <= 15;
  }

  const MONTHS = {
    Januar: 1, "Jänner": 1, Februar: 2, Feber: 2, "März": 3, April: 4, Mai: 5, Juni: 6,
    Juli: 7, August: 8, September: 9, Oktober: 10, November: 11, Dezember: 12,
  };

  function validateDate(value) {
    const [dayText, monthText, yearText] = value.replace(/\. /g, ".").replace(/ /g, ".").split(".");
    const month = /^[0-9]+$/.test(monthText) ? Number(monthText) : MONTHS[monthText];
    const day = Number(dayText);
    const year = Number(yearText);
    if (year < 1 || month < 1 || month > 12 || day < 1) return false;
    const d = new Date(Date.UTC(2000, month - 1, day));
    d.setUTCFullYear(year);
    return d.getUTCMonth() === month - 1 && d.getUTCDate() === day;
  }

  const SVNR_WEIGHTS = [3, 7, 9, 0, 5, 8, 4, 2, 1, 6];

  function validateSvnr(value) {
    const digits = [...value.replace(/ /g, "")].map(Number);
    const checksum = digits.reduce((sum, d, i) => sum + d * SVNR_WEIGHTS[i], 0) % 11;
    return checksum !== 10 && checksum === digits[3];
  }

  const PATTERNS = [
    ["email", re(`[${W_IN}.%+-]+@[${W_IN}-]+(?:\\.[${W_IN}-]+)*\\.${LETTER}{2,}`), null],
    [
      "iban",
      re(
        "(?<![A-Za-z0-9])[A-Z]{2}\\d{2}" +
          "(?:(?: [A-Z0-9]{4}){2,7}(?: [A-Z0-9]{1,4})?|[A-Z0-9]{11,30})" +
          "(?![A-Za-z0-9])"
      ),
      (v) => isValidIban(v.replace(/ /g, "")),
    ],
    [
      "phone",
      re(
        "(?<![A-Za-z0-9.,])(?:" +
          "(?:(?:\\+|00)(?:41|43|49) ?(?:\\(0\\) ?)?[1-9]\\d{0,4}|0[1-9]\\d{0,4})" +
          " / \\d(?:[ -]?\\d)*(?! ?/ ?\\d)" +
          "|(?:\\+(?:41|43|49)|00(?:41|43|49)|0[1-9])(?: ?\\(0\\))?(?:[ /-]?\\d)+)(?![A-Za-z0-9])"
      ),
      validatePhone,
    ],
    [
      "date",
      re(
        `(?<![${W_IN}.])(?:\\d{1,2}\\.\\d{1,2}\\.\\d{4}|\\d{1,2}\\. (?:` +
          Object.keys(MONTHS).join("|") +
          `) \\d{4})(?!${W})`
      ),
      validateDate,
    ],
    ["svnr", re(`(?<![${W_IN}.])\\d{4} ?\\d{6}(?!${W})`), validateSvnr],
  ];

  function resolveOverlaps(findings) {
    const order = [...findings].sort((a, b) => (a.start - a.end) - (b.start - b.end) || a.start - b.start);
    const kept = [];
    for (const f of order) {
      let i = 0;
      while (i < kept.length && kept[i].start < f.start) i++;
      if (i > 0 && kept[i - 1].end > f.start) continue;
      if (i < kept.length && kept[i].start < f.end) continue;
      kept.splice(i, 0, f);
    }
    return kept;
  }

  function findFailedChecks(text) {
    const out = [];
    for (const [kind, regex, validator] of PATTERNS) {
      if ((kind !== "iban" && kind !== "svnr") || !validator) continue;
      for (const m of matches(regex, text)) {
        if (!validator(m[0])) out.push(finding(kind, m.index, m.index + m[0].length, m[0], false));
      }
    }
    return out;
  }

  function findPatterns(text) {
    const out = [];
    for (const [kind, regex, validator] of PATTERNS) {
      for (const m of matches(regex, text)) {
        if (!validator || validator(m[0])) out.push(finding(kind, m.index, m.index + m[0].length, m[0]));
      }
    }
    return resolveOverlaps(out);
  }

  // ---------- names ----------

  const LATIN = Array.from({ length: 0x250 - 0x41 }, (_, i) => String.fromCodePoint(0x41 + i));
  const UP = LATIN.filter((c) => /\p{Uppercase}/u.test(c)).join("");
  const LOW = LATIN.filter((c) => /\p{Lowercase}/u.test(c)).join("");
  const PART = `[${UP}][${LOW}]+`;
  const WORD = `${PART}(?:-${PART})?(?!${W})`;
  const PW = `(?:(?:von|van|de|der|den|zu|vom|zum|zur) )*${WORD}`;
  const PW_FIRST = `(?:(?:von|van|de|zu) (?:(?:der|den|dem|la) )?)?${WORD}`;
  const INITIAL = `[${UP}]\\.`;
  const NOT_PRONOUN = `(?!(?:(?:Dein|Euer|Ihr|Unser)e?|Der|Die|Das)(?!${W}))`;
  const NAME_BODY = `(?:${INITIAL} ${WORD}(?: ${WORD})?|${WORD}(?: ${WORD}){1,2})`;
  const NAME_2_3 = `${NOT_PRONOUN}(?<name>${NAME_BODY})`;
  const TITLE = "(?:Dr|Mag|Ing|Prof)\\.";
  const SALUTATION = "(?:Herrn?|Frau|Familie|Hr\\.|Fr\\.)";
  const GREETING =
    "(?:Mit freundlichen Grüßen|(?:Freundliche|Viele|Liebe|Beste|Herzliche) Grüße" +
    "|Danke und Grüße|Danke|MfG|Lg|LG)";
  const CAPS_WORD = `[${UP}]{2,}(?!${W})`;
  const CAPS_NAME = `(?!(?:${CAPS_WORD} )*(?:GMBH|KG|AG|OG)(?!${W}))${CAPS_WORD}(?: ${CAPS_WORD}){1,2}`;
  const LABEL =
    "(?:Name|Kund(?:e|in)" +
    "|(?:Antragsteller|Ansprechpartner|Sachbearbeiter|Empfänger|Absender)(?:in)?)";
  const COMPANY = "(?:GmbH|KG|AG|OG|mbH|e\\.U\\.)";

  const NAME_REGEXES = [
    re(
      `(?<!${W})(?:${SALUTATION} (?:${TITLE} )*|${TITLE} )` +
        `(?<name>(?:${INITIAL} )?${PW_FIRST}(?: ${PW}){0,2})`,
      "d"
    ),
    re(`^${GREETING}[!,]?[ \\t]*\\n(?:[ \\t]*\\n)*${NAME_2_3}`, "dm"),
    re(`^(?:L[gG] |(?:Gruß|${GREETING}), )(?!(?:${SALUTATION}|${TITLE}) )${NAME_2_3}`, "dm"),
    re(
      `^${NOT_PRONOUN}(?<name>${NAME_BODY}|${CAPS_NAME})[ \\t]*\\n` +
        `${LETTER}+ \\d+(?:/\\d+)?[ \\t]*\\n\\d{4,5} [A-ZÄÖÜ]`,
      "dm"
    ),
    re(
      `^${LABEL}: (?![^\\n]*(?<!${W})${COMPANY}(?!${W}))` +
        `(?<name>${WORD}, ${WORD}(?: ${WORD})?|${WORD}(?: ${WORD}){0,2})(?=,|[ \\t]*$)`,
      "dm"
    ),
    re(`^(?:Von|An|Cc|From|To): (?<name>${WORD}(?: ${WORD}){0,2}) <`, "dm"),
  ];

  const byStart = (a, b) => a.start - b.start;
  const byLengthDesc = (a, b) => [...b].length - [...a].length;

  function findNames(text) {
    let found = [];
    for (const regex of NAME_REGEXES) {
      for (const m of matches(regex, text)) {
        const [start, end] = m.indices.groups.name;
        found.push(finding("name", start, end, m.groups.name));
      }
    }
    found = resolveOverlaps(found);
    const full = new Set(found.filter((f) => f.value.includes(" ")).map((f) => f.value));
    const terms = new Set(full);
    for (const f of found) {
      for (const word of f.value.split(/\s+/).filter(Boolean)) terms.add(word.replace(/^,+|,+$/g, ""));
    }
    if (terms.size === 0) return found;
    const repeats = re(
      `(?<!${W})(?:${[...terms].sort(byLengthDesc).map(escape).join("|")})(?!${W})`
    );
    const extra = [];
    for (const m of matches(repeats, text)) {
      const start = m.index;
      const end = start + m[0].length;
      if (!found.some((f) => start < f.end && f.start < end)) {
        extra.push(finding("name", start, end, m[0], full.has(m[0])));
      }
    }
    return [...found, ...extra].sort(byStart);
  }

  // ---------- addresses ----------

  const COUNTRY = "(?:(?:AT|DE|CH|FL|LI|A|D)-)";
  const CITY = `(?:St\\. )?${WORD}(?: ${WORD})?(?: (?:am|an der|im|in|ob der|bei) ${WORD})?`;
  const NOT_CITY =
    "Euro|Franken|Dollar|Stück|Stunden|Minuten|Sekunden|Tage|Wochen|Monate|Jahre|Seiten|Punkte" +
    "|Exemplare|Kilometer|Meter|Liter|Mal|Teil|Final|Beta|Erledigt";
  const POSTAL_CITY = re(
    `(?<![${W_IN}.,/-])(?<country>${COUNTRY}?)\\d{4,5} (?!(?:${NOT_CITY})(?!${W}))${CITY}`
  );
  // Python's "$" without MULTILINE also matches before a final newline.
  const END = "(?=\\n?$)";
  const NOT_POSTAL = re(
    "(?<!\\S)(?:seit|bis|ab|im|vom|von|um|über|rund|ca\\.|etwa|Jahre?n?|Nr\\.?|Tel\\.|Fax|Telefon" +
      "|Formular|Build|Version|Ticket|Artikel|Auftrag|Rechnung|Vorgang|Aktenzeichen|Code|Seite" +
      "|Gesamt|Beitrag|Lieferung|Dauer|\\S*nummer) *" + END,
    "i"
  );
  const FIELD_LABEL = re(
    `(?<!${W})(?:Anschrift|Adresse|Wohnort|Ort|PLZ/Ort|Lieferadresse|Rechnungsadresse): *` + END
  );
  const NUM = "\\d{1,4}";
  const HOUSE = `${NUM}(?: ?[A-Za-z](?!${W}))?(?:[-/]${NUM}[A-Za-z]?)*(?:/(?:Stiege|Tür|Top) \\d+)*(?!\\d)`;
  const WINDOW = 80;
  const STRONG_END = "straße|strasse|str\\.|gasse|allee|zeile|ufer|kai|lände|gürtel|promenade|chaussee";
  const WEAK_END = "weg|platz|ring|hof|feld|berg|markt|graben|damm|steig|pfad|park|höhe|hang|winkel|tor|wall";
  const STRONG_WORD = "Straße|Strasse|Str\\.|Gasse|Allee|Zeile|Ufer|Kai|Lände|Gürtel|Promenade";
  const WEAK_WORD = "Weg|Platz|Ring|Markt|Graben|Wall|Damm|Steig|Berg|Hof";
  const PREPOSITION =
    "Am|An der|An den|Auf der|Auf dem|Im|In der|Zum|Zur|Unter den|Hinter der|Vor dem|Bei der|Beim";
  const SUFFIXED = `[${UP}][${LOW}]+`;
  const STRONG_STREET = re(
    `(?<!${W})(?:(?:${SUFFIXED}(?:${STRONG_END})|${WORD} (?:${STRONG_WORD})` +
      `|Straße (?:der|des) ${WORD}) ${HOUSE}|Postfach \\d+(?!\\d))`
  );
  const ADJECTIVE = `[${UP}][${LOW}]*(?:er|e|es|en|em)`;
  const WEAK_STREET = re(
    `(?<!${W})(?:${SUFFIXED}(?:${WEAK_END})|${ADJECTIVE} (?:${WEAK_WORD})` +
      `|(?:${PREPOSITION}) ${WORD}(?: ${WORD})?|Platz (?:der|des) ${WORD}) ${HOUSE}`
  );
  const ANCHORED_STREET = re(`(?<!${W})${WORD} ${HOUSE}`);
  const STREET_FORMS = [
    [STRONG_STREET, true, true],
    [WEAK_STREET, false, true],
    [ANCHORED_STREET, false, false],
  ];
  const DETAIL = "(?:(?: ?/ ?|,? )(?:\\d+\\. (?:Stock|OG)|EG|DG)|, (?:Hinterhaus|Hof|(?:Tür|Stiege|Top) \\d+))";
  const LINK = re(`${DETAIL}{0,2}(?:, |\\r?\\n(?:[ \\t]*\\r?\\n)*)`, "y");
  const CARE_OF = re(`(?<!${W})c/o ([${UP}]${W}*(?: [${UP}]${W}*){0,3})`, "d");
  const NOT_STREET = new Set(
    (
      "Parkplatz Stellplatz Arbeitsplatz Sitzplatz Spielplatz Bahnsteig Innenhof Bauhof Eingabefeld" +
      " Textfeld Rechtsweg Dienstweg Fluchtweg Seite Zimmer Raum Kapitel Abschnitt Punkt Pos. Nr." +
      " Tür Stiege Top Jahr Woche Tag Monat Version Gleis Termin Montag Dienstag Mittwoch" +
      " Donnerstag Freitag" +
      " Samstag Sonntag Januar Jänner Februar März April Mai Juni Juli August September Oktober" +
      " November Dezember"
    ).split(" ")
  );

  function linkEnd(text, pos) {
    LINK.lastIndex = pos;
    const m = LINK.exec(text);
    return m ? m.index + m[0].length : -1;
  }

  const before = (text, start) => text.slice(Math.max(0, start - WINDOW), start);

  function findStreets(text, postalStarts) {
    const found = [];
    for (const [regex, always, keep] of STREET_FORMS) {
      for (const m of matches(regex, text)) {
        if (m[0].split(/\s+/).some((word) => NOT_STREET.has(word))) continue;
        const end = m.index + m[0].length;
        const certain =
          always || postalStarts.has(linkEnd(text, end)) || FIELD_LABEL.test(before(text, m.index));
        if (certain || keep) found.push(finding("street", m.index, end, m[0], certain));
      }
    }
    return found.sort((a, b) => Number(!a.certain) - Number(!b.certain));
  }

  function streetRepeats(text, streets) {
    const houseEnd = re(` ${HOUSE}$`);
    const names = new Set(
      streets
        .filter((s) => s.certain && !s.value.startsWith("Postfach"))
        .map((s) => s.value.replace(houseEnd, ""))
    );
    if (names.size === 0) return [];
    const regex = re(`(?<!${W})(?:${[...names].sort(byLengthDesc).map(escape).join("|")})(?!${W})`);
    return [...matches(regex, text)].map((m) =>
      finding("street", m.index, m.index + m[0].length, m[0], false)
    );
  }

  function postalMatches(text) {
    const found = [];
    for (const m of matches(POSTAL_CITY, text)) {
      const b = before(text, m.index);
      if (!NOT_POSTAL.test(b)) found.push([m, Boolean(m.groups.country || FIELD_LABEL.test(b))]);
    }
    return found;
  }

  function findAddresses(text) {
    const postals = postalMatches(text);
    const streets = findStreets(text, new Set(postals.map(([m]) => m.index)));
    const afterStreet = new Set(streets.map((s) => linkEnd(text, s.end)));
    const postalCities = postals.map(([m, anchored]) =>
      finding("postal_city", m.index, m.index + m[0].length, m[0], anchored || afterStreet.has(m.index))
    );
    const careOf = [...matches(CARE_OF, text)].map((m) =>
      finding("address", m.indices[1][0], m.indices[1][1], m[1], false)
    );
    return resolveOverlaps([...postalCities, ...streets, ...careOf, ...streetRepeats(text, streets)]);
  }

  // ---------- all rules together (find_all without a model) ----------

  function findAll(text) {
    const names = [...findNames(text), ...findAddresses(text)];
    const patterns = findPatterns(text);
    const failed = findFailedChecks(text);
    const certain = resolveOverlaps([...patterns, ...names.filter((n) => n.certain)]);
    const uncertain = resolveOverlaps(
      [...failed, ...names.filter((n) => !n.certain)].filter(
        (u) => !certain.some((c) => u.start < c.end && c.start < u.end)
      )
    );
    return [...certain, ...uncertain].sort(byStart);
  }

  // ---------- placeholders ----------

  function pseudonymize(text, findings) {
    const ordered = findings.filter((f) => f.certain).sort((a, b) => a.start - b.start || a.end - b.end);
    const parts = [];
    const mapping = {};
    const placeholders = new Map();
    const counters = {};
    let pos = 0;
    for (const f of ordered) {
      if (f.start < pos) throw new Error(`overlapping finding of kind ${f.kind} at ${f.start}-${f.end}`);
      const key = `${f.kind}\u0000${f.value}`;
      let placeholder = placeholders.get(key);
      if (placeholder === undefined) {
        counters[f.kind] = (counters[f.kind] || 0) + 1;
        placeholder = `[${f.kind.toUpperCase()}_${counters[f.kind]}]`;
        placeholders.set(key, placeholder);
        mapping[placeholder] = f.value;
      }
      parts.push(text.slice(pos, f.start), placeholder);
      pos = f.end;
    }
    parts.push(text.slice(pos));
    return [parts.join(""), mapping];
  }

  const api = { findAll, pseudonymize };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PlaceholderRules = api;
})(this);
