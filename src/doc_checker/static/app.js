// Upload client for Visa Document Checker. Plain DOM, no framework.
const form = document.getElementById("form");
const fileInput = document.getElementById("files");
const fileList = document.getElementById("file-list");
const drop = document.getElementById("drop");
const visaSelect = document.getElementById("visa");
const submit = document.getElementById("submit");
const result = document.getElementById("result");
let files = [];

const LABELS = {
  ready: "Ready to submit",
  needs_attention: "Needs attention",
  not_ready: "Not ready",
};
const DOC_LABELS = {
  passport: "Passport",
  bank_statement: "Bank statement",
  employment_letter: "Employment letter",
  other: "Unrecognized",
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = text;
  return node;
}

async function loadVisas() {
  const res = await fetch("/api/visas");
  const data = await res.json();
  for (const [id, visa] of Object.entries(data.visas)) {
    const opt = el("option", null, visa.name);
    opt.value = id;
    visaSelect.appendChild(opt);
  }
  document.getElementById("disclaimer").textContent = data.disclaimer;
}

function renderFiles() {
  fileList.replaceChildren(...files.map((f, i) => {
    const li = el("li", null, `${f.name} (${(f.size / 1024).toFixed(0)} KB) `);
    const remove = el("button", "link", "remove");
    remove.type = "button";
    remove.onclick = () => { files.splice(i, 1); renderFiles(); };
    li.appendChild(remove);
    return li;
  }));
}

function addFiles(list) {
  files = files.concat(Array.from(list));
  renderFiles();
}

fileInput.addEventListener("change", () => { addFiles(fileInput.files); fileInput.value = ""; });
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("over"); });
drop.addEventListener("dragleave", () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  drop.classList.remove("over");
  addFiles(e.dataTransfer.files);
});

function renderReport(report) {
  result.replaceChildren();
  const head = el("div", `verdict ${report.readiness}`);
  head.appendChild(el("strong", null, LABELS[report.readiness]));
  head.appendChild(el("span", "score", `${report.score}/100`));
  result.appendChild(head);

  const list = el("ul", "findings");
  for (const f of report.findings) {
    const li = el("li", f.severity);
    li.appendChild(el("span", "badge", f.severity));
    const body = el("div");
    body.appendChild(el("div", null, f.message));
    if (f.fix) body.appendChild(el("div", "fix", `Fix: ${f.fix}`));
    if (f.document) body.appendChild(el("div", "doc", f.document));
    li.appendChild(body);
    list.appendChild(li);
  }
  result.appendChild(list);

  const details = el("details", "extracted");
  details.appendChild(el("summary", null, "What the AI read from each document"));
  for (const d of report.documents) {
    const x = d.extraction;
    details.appendChild(el("h3", null, `${d.filename} — ${DOC_LABELS[x.document_type]}`));
    const fields = x.passport || x.bank_statement || x.employment_letter || {};
    const table = el("table");
    for (const [k, v] of Object.entries(fields)) {
      const tr = el("tr");
      tr.appendChild(el("th", null, k.replace(/_/g, " ")));
      tr.appendChild(el("td", null, v === null ? "—" : String(v)));
      table.appendChild(tr);
    }
    details.appendChild(table);
    if (x.notes) details.appendChild(el("p", "note", x.notes));
  }
  result.appendChild(details);
  result.classList.remove("hidden");
}

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!files.length) return;
  const body = new FormData();
  body.append("visa", visaSelect.value);
  for (const f of files) body.append("files", f);
  submit.disabled = true;
  submit.textContent = "Reading documents…";
  try {
    const res = await fetch("/api/check", { method: "POST", body });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    renderReport(data);
  } catch (err) {
    result.replaceChildren(el("p", "error", err.message));
    result.classList.remove("hidden");
  } finally {
    submit.disabled = false;
    submit.textContent = "Check documents";
  }
});

loadVisas();
