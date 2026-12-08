// Page logic of the rules demo. Text is only ever written with textContent, never as HTML.
(function () {
  "use strict";
  const { findAll, pseudonymize } = window.PlaceholderRules;

  // Synthetic examples; the first one is the example sentence of the project page.
  const EXAMPLES = [
    [
      "Reminder",
      "Sehr geehrte Frau Lindner, bitte überweisen Sie den offenen Betrag bis zum 15.03.2026 auf " +
        "DE89 3704 0044 0532 0130 00. Rückfragen gern an j.lindner@example.de.",
    ],
    [
      "Letter",
      "Anna Berger\nLindengasse 14\n1070 Wien\n\nSehr geehrter Herr Dr. Jonas Weber,\n\n" +
        "danke für Ihren Anruf vom 7. Oktober 2024. Sie erreichen mich unter +43 1 234 5678.\n\n" +
        "Mit freundlichen Grüßen\n\nAnna Berger",
    ],
    [
      "Club e-mail",
      "Von: Maria Hofstätter <m.hofstaetter@example.com>\nAn: Vorstand Sportverein\n\n" +
        "Hallo zusammen, Jana kommt am 12.03.2024 mit. Treffpunkt ist der Rosenweg 21a.\nLG Maria Hofstätter",
    ],
  ];

  const input = document.getElementById("input");
  const marked = document.getElementById("marked");
  const output = document.getElementById("output");
  const mapping = document.getElementById("mapping");

  function el(tag, text, className) {
    const node = document.createElement(tag);
    node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function render() {
    const text = input.value;
    const findings = findAll(text);
    marked.replaceChildren();
    let pos = 0;
    for (const f of findings) {
      marked.append(text.slice(pos, f.start));
      const m = el("mark", text.slice(f.start, f.end), f.certain ? "" : "maybe");
      m.title = `${f.kind}, ${f.certain ? "replaced" : "review"}`;
      marked.append(m);
      pos = f.end;
    }
    marked.append(text.slice(pos));
    const [outgoing, table] = pseudonymize(text, findings);
    output.textContent = outgoing;
    mapping.replaceChildren(
      ...Object.entries(table).map(([placeholder, value]) => {
        const tr = document.createElement("tr");
        tr.append(el("td", placeholder), el("td", value));
        return tr;
      })
    );
  }

  const buttons = document.getElementById("examples");
  for (const [label, text] of EXAMPLES) {
    const b = el("button", label);
    b.type = "button";
    b.addEventListener("click", () => {
      input.value = text;
      render();
    });
    buttons.append(b);
  }
  input.addEventListener("input", render);
  input.value = EXAMPLES[0][1];
  render();
})();
