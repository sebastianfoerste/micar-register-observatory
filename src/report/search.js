"use strict";
// The register search of docs/index.html. The rows are in the page, so it works
// offline. Register values are untrusted text: they are only ever set as text or as
// the href of a link that report/search.py marked as one, never parsed as HTML.

const PAGE_ROWS = 50;

// Lower case without accents, so that "societe" finds "Société".
function fold(text) {
  return text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

function readRows(data) {
  return data.rows.map((cells) => {
    const row = Object.fromEntries(data.columns.map((column, i) => [column, cells[i]]));
    row.haystack = fold([row.name, row.commercial_name, row.lei, row.link].join("\n"));
    return row;
  });
}

// Rows that match every filter that is set; `text` is a list of words, all of which
// must occur in the name, the commercial name, the LEI or the link.
function filterRows(rows, { text = "", register = "", state = "", service = "" }) {
  const words = fold(text).split(/\s+/).filter(Boolean);
  return rows.filter(
    (row) =>
      (!register || row.register === register) &&
      (!state || row.member_state === state) &&
      (!service || row.services.includes(service)) &&
      words.every((word) => row.haystack.includes(word))
  );
}

function start() {
  const byId = (id) => document.getElementById(id);
  const data = JSON.parse(byId("search-data").textContent);
  const rows = readRows(data);
  const form = byId("search-form");
  const more = byId("search-more");
  let showAll = false;

  function cell(line, ...parts) {
    const td = document.createElement("td");
    td.append(...parts.filter(Boolean));
    line.append(td);
  }

  function small(text) {
    const element = document.createElement("small");
    element.textContent = text;
    return element;
  }

  function link(row) {
    if (!row.is_link) return row.link;
    const anchor = document.createElement("a");
    anchor.href = row.link.includes("://") ? row.link : "https://" + row.link;
    anchor.rel = "noopener noreferrer nofollow";
    anchor.textContent = row.link;
    return anchor;
  }

  function line(row) {
    const tr = document.createElement("tr");
    const other = row.commercial_name === row.name ? "" : row.commercial_name;
    cell(tr, row.name, other && small(other), row.lei && small("LEI " + row.lei));
    cell(tr, data.registers[row.register]);
    cell(tr, row.member_state);
    cell(tr, row.services ? [...row.services].join(", ") : data.formats[row.format] || "");
    cell(
      tr,
      row.authorised && small("authorised " + row.authorised),
      row.withdrawn && small("withdrawn " + row.withdrawn)
    );
    cell(tr, link(row));
    return tr;
  }

  function update() {
    const found = filterRows(rows, {
      text: byId("search-text").value,
      register: byId("search-register").value,
      state: byId("search-state").value,
      service: byId("search-service").value,
    });
    const shown = showAll ? found : found.slice(0, PAGE_ROWS);
    byId("search-rows").replaceChildren(...shown.map(line));
    byId("search-count").textContent =
      `${found.length} of ${rows.length} rows match` +
      (shown.length < found.length ? `; the first ${shown.length} are shown.` : ".");
    more.hidden = shown.length === found.length;
    more.textContent = `Show all ${found.length} rows`;
  }

  form.addEventListener("input", () => {
    showAll = false;
    update();
  });
  form.addEventListener("submit", (event) => event.preventDefault());
  // A reset event fires before the fields are cleared.
  form.addEventListener("reset", () => {
    showAll = false;
    setTimeout(update, 0);
  });
  more.addEventListener("click", () => {
    showAll = true;
    update();
  });
  byId("search-tools").hidden = false;
  update();
}

if (typeof document !== "undefined") start();
